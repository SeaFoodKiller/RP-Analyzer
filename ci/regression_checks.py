"""Small controls for the regression gate itself. These never count as Analyzer methods."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from test.rp_analyzer_quality.evals import checks
from .regression import GROUPS, count_groups


def pass_case():
    pass


def fail_case():
    raise AssertionError("controlled failure")


def skip_case():
    raise unittest.SkipTest("controlled skip")


def fixture(name, action=pass_case):
    case = unittest.FunctionTestCase(action)
    case.id = lambda: name
    return case


class RegressionGate(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.destination = Path(directory) / "methods.json"
        self.history = {label: [label] for label in GROUPS}
        self.suites = {label: unittest.TestSuite([fixture(label)]) for label in GROUPS}

    def run_groups(self) -> tuple[int, dict]:
        with (patch.object(checks, "required_groups", return_value=self.suites),
              redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
            status = checks.main(self.destination)
        return status, json.loads(self.destination.read_bytes())

    def test_addition_keeps_all_historical_methods(self):
        self.suites["runner"].addTest(fixture("extra"))
        status, methods = self.run_groups()
        self.assertEqual(0, status)
        self.assertEqual(1, count_groups(methods, self.history)["runner"]["added"])

    def test_absent_group_fails_even_when_all_remaining_methods_pass(self):
        del self.suites["contract"]
        status, methods = self.run_groups()
        self.assertNotEqual(0, status)
        with self.assertRaisesRegex(ValueError, "group"):
            count_groups(methods, self.history)

    def test_empty_group_fails(self):
        self.suites["producer"] = unittest.TestSuite()
        self.assertNotEqual(0, self.run_groups()[0])

    def test_failed_method_fails_but_later_groups_still_run(self):
        self.suites["unit"] = unittest.TestSuite([fixture("unit", fail_case)])
        status, methods = self.run_groups()
        self.assertNotEqual(0, status)
        self.assertEqual(["unit"], methods["unit"]["failed"])
        self.assertEqual(["runner"], methods["runner"]["passed"])

    def test_skip_is_not_a_pass(self):
        self.suites["system"] = unittest.TestSuite([fixture("system", skip_case)])
        status, methods = self.run_groups()
        self.assertNotEqual(0, status)
        self.assertEqual(["system"], methods["system"]["skipped"])

    def test_error_cannot_be_reported_as_an_assertion_failure(self):
        def broken_method():
            raise RuntimeError("controlled error")

        self.suites["contract"] = unittest.TestSuite([fixture("contract", broken_method)])
        status, methods = self.run_groups()
        self.assertNotEqual(0, status)
        self.assertEqual(["contract"], methods["contract"]["errors"])
        self.assertEqual([], methods["contract"]["failed"])

    def test_two_failed_subtests_count_as_one_failed_method(self):
        class TwoFailures(unittest.TestCase):
            def runTest(self):
                for n in range(2):
                    with self.subTest(n=n):
                        self.fail("controlled subtest")

        case = TwoFailures()
        self.suites["unit"] = unittest.TestSuite([case])
        status, methods = self.run_groups()
        self.assertNotEqual(0, status)
        self.assertEqual([case.id()], methods["unit"]["failed"])

    def test_equal_total_cannot_cover_a_replaced_method(self):
        self.suites["grader"] = unittest.TestSuite([fixture("substitute")])
        status, methods = self.run_groups()
        self.assertEqual(0, status)
        with self.assertRaisesRegex(ValueError, "missing FIX-03"):
            count_groups(methods, self.history)

    def test_execution_substitution_fails_even_when_all_methods_report_success(self):
        suite = self.suites["unit"]
        suite.addTest(fixture("second"))
        repeated = unittest.TestSuite([fixture("unit"), fixture("unit")])
        with patch.object(suite, "run", repeated.run):
            self.assertNotEqual(0, self.run_groups()[0])


class LocalDocker(unittest.TestCase):
    """Engine calls stop at a fake image lookup or list an empty local store."""

    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = self.work / "store"
        self.store.mkdir()
        (self.store / "owner").write_text("a" * 32)
        (self.store / "daemon").write_text("local")
        pg = Path("test/rp_analyzer_quality/evals/m22_postgres.sh").resolve()
        self.setup = [pg, self.work / "new"]
        self.cleanup = [pg, "--cleanup", self.store]
        self.linux = [Path("ci/regression.sh").resolve(), "linux"]
        self.stub("git", 'test "$1" = status')
        self.stub("openssl", "exit 1")
        self.stub("docker", """
if test "$1" = context; then
    case "$*" in
        *" -- default") echo "${DOCKER_HOST:-unix:///var/run/docker.sock}" ;;
        *" -- remote") echo ssh://remote ;;
        *" -- local") echo unix:///named.sock ;;
        *" -- missing") echo unix:///stale.sock; exit 1 ;;
        *) echo "${DOCKER_HOST:-$CURRENT}" ;;
    esac
    exit
fi
echo "$DOCKER_CONTEXT|$DOCKER_HOST|$1" >> "$LOG"
case "$1" in
    image) exit 81 ;;
    info) echo local ;;
    container) test "$2" = ls ;;
    *) exit 82 ;;
esac
""")

    def stub(self, name: str, body: str) -> None:
        path = self.work / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o700)

    def run_entry(self, entry, *, context="", host="", current="unix:///active.sock"):
        log = self.work / "calls"
        log.write_text("")
        env = dict(PATH=f"{self.work}:/usr/bin:/bin", LOG=log, CURRENT=current,
                   DOCKER_CONTEXT=context, DOCKER_HOST=host, M2_A_WORK=self.work, M2_A_WHEELS=self.work)
        result = subprocess.run(["sh", *entry], cwd=self.store, env=env, capture_output=True, timeout=10)
        return result.returncode, log.read_text().splitlines()

    def test_remote_context_blocks_even_first_engine_read_and_revokes_login(self):
        login = self.store / "pg.env"
        login.touch()
        for entry in (self.setup, self.linux, self.cleanup):
            with self.subTest(entry=entry):
                self.assertEqual((1, []), self.run_entry(entry, context="remote", host="unix:///direct.sock"))
        self.assertFalse(login.exists())
        self.assertTrue((self.store / "owner").exists())

    def test_missing_or_nonlocal_endpoint_never_uses_a_fallback(self):
        for selection in (dict(context="missing"), dict(host="tcp://remote:2375"),
                          dict(current=""), dict(current="unix://relative"), dict(current="ssh://remote"),
                          dict(current="unix:///a.sock\nssh://remote"), dict(host="unix:///a.sock,unix:///b.sock"),
                          dict(context="default", host="tcp://remote:2375")):
            with self.subTest(**selection):
                self.assertEqual((1, []), self.run_entry(self.setup, **selection))

    def test_engine_calls_use_the_selected_socket_with_context_cleared(self):
        self.assertEqual((81, ["|unix:///var/run/docker.sock|image"]),
                         self.run_entry(self.setup, context="default", current="ssh://remote"))
        for entry in (self.setup, self.linux):
            with self.subTest(entry=entry):
                self.assertEqual((81, ["|unix:///named.sock|image"]),
                                 self.run_entry(entry, context="local", host="ssh://remote"))
                self.assertEqual((81, ["|unix:///direct.sock|image"]),
                                 self.run_entry(entry, host="unix:///direct.sock", current="ssh://remote"))

    def test_cleanup_pins_the_active_socket_and_checks_daemon_before_listing(self):
        calls = [f"|unix:///active.sock|{op}" for op in ("info", "container", "container")]
        self.assertEqual((0, calls), self.run_entry(self.cleanup))
        (self.store / "daemon").write_text("other")
        self.assertEqual((1, calls[:1]), self.run_entry(self.cleanup))


if __name__ == "__main__":
    unittest.main()
