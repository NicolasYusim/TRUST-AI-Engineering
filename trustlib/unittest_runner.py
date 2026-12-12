"""Child process for the declared unittest invocation; the report belongs to this run."""

import json
import sys
import unittest
from pathlib import Path


class OutcomeResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.outcomes = {}

    def startTest(self, test):
        super().startTest(test)
        name = test.id()
        self.outcomes[name] = "duplicate" if name in self.outcomes else "incomplete"

    def addSuccess(self, test):
        super().addSuccess(test)
        if self.outcomes[test.id()] != "duplicate":
            self.outcomes[test.id()] = "passed"

    def report(self):
        for status, cases in (
            ("skipped", self.skipped),
            ("expectedFailure", self.expectedFailures),
            ("failed", self.failures),
            ("error", self.errors),
            ("unexpectedSuccess", [(test, None) for test in self.unexpectedSuccesses]),
        ):
            for test, _ in cases:
                # unittest reports skipped or failed subtests separately from their parent.
                parent = getattr(test, "test_case", test)
                self.outcomes[parent.id()] = status
        return self.outcomes


class OutcomeRunner(unittest.TextTestRunner):
    resultclass = OutcomeResult


if __name__ == "__main__":
    report = Path(sys.argv[1])
    sys.path[0] = str(Path.cwd())
    program = unittest.main(
        module=None, argv=["unittest", *sys.argv[2:]], testRunner=OutcomeRunner, exit=False
    )
    report.write_text(json.dumps(program.result.report()), encoding="utf-8")
    sys.exit(0 if program.result.wasSuccessful() else 1)
