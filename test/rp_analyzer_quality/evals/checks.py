"""Run each required group explicitly. Empty and skipped checks cannot pass."""

from argparse import ArgumentParser
from collections.abc import Iterator
import json
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def required_groups() -> dict[str, unittest.TestSuite]:
    load = unittest.defaultTestLoader
    groups = {
        name: load.discover(str(HERE.parent / name), top_level_dir=str(ROOT))
        for name in ("unit", "contract", "system")
    }
    groups["producer"] = load.loadTestsFromNames([
        __package__ + ".datasets.dev.test_make_m1", __package__ + ".datasets.dev.test_r1",
    ])
    groups["grader"] = load.discover(str(HERE / "graders"), top_level_dir=str(ROOT))
    groups["runner"] = load.loadTestsFromNames([__package__ + "." + path.stem
                                                 for path in sorted(HERE.glob("test_*.py"))])
    return groups


def method_ids(suite: unittest.TestSuite) -> Iterator[str]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from method_ids(item)
        else:
            yield item.id()


class Execution(unittest.TextTestResult):
    """Record the methods actually started and passed during this run."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.started = []
        self.passed = []

    def startTest(self, test):
        self.started.append(test.id())
        super().startTest(test)

    def addSuccess(self, test):
        self.passed.append(test.id())
        super().addSuccess(test)


def outcomes(result: Execution, collected: list[str]) -> dict[str, list[str]]:
    """Count failures by method, even when multiple subtests fail in one method."""
    def affected(events):
        return sorted({getattr(test, "test_case", test).id() for test, _ in events})

    failures = affected(result.failures + result.expectedFailures)
    failures.extend(test.id() for test in result.unexpectedSuccesses)
    return dict(collected=collected, executed=sorted(result.started), passed=sorted(result.passed),
                failed=sorted(failures), errors=affected(result.errors), skipped=affected(result.skipped))


def main(inventory: Path | None = None) -> int:
    results = {}
    methods = {}
    groups = required_groups()
    success = set(groups) == {"unit", "contract", "system", "producer", "grader", "runner"}
    for label, suite in groups.items():
        ids = sorted(method_ids(suite))
        found = suite.countTestCases()
        result = unittest.TextTestRunner(verbosity=0, resultclass=Execution).run(suite)
        methods[label] = outcomes(result, ids)
        results[label] = {key: len(value) for key, value in methods[label].items()}
        if (not found or found != result.testsRun or result.skipped or not result.wasSuccessful()
                or len(set(ids)) != found or sorted(result.started) != ids or sorted(result.passed) != ids):
            success = False
    if inventory is not None:
        with inventory.open("x") as output:
            json.dump(methods, output, indent=2)
    print(json.dumps(results))
    return 0 if success else 1


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, help="Fresh, private method-level evidence file")
    raise SystemExit(main(parser.parse_args().inventory))
