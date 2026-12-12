"""Run each required group explicitly. Empty and skipped checks cannot pass."""

import json
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def main() -> int:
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
    results = {}
    success = True
    for label, suite in groups.items():
        found = suite.countTestCases()
        result = unittest.TextTestRunner(verbosity=0).run(suite)
        results[label] = dict(found=found, ran=result.testsRun, skipped=len(result.skipped),
                              failed=len(result.errors) + len(result.failures))
        if not found or found != result.testsRun or result.skipped or not result.wasSuccessful():
            success = False
    print(json.dumps(results))
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
