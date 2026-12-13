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


class CollectionRunner(unittest.TextTestRunner):
    """Use the same loader, module paths and load_tests hooks without running cases."""

    def run(self, test):
        result = self._makeResult()
        result.ids = []

        def visit(item):
            if isinstance(item, unittest.TestSuite):
                for child in item:
                    visit(child)
            else:
                result.ids.append(item.id())

        visit(test)
        return result


if __name__ == "__main__":
    report = Path(sys.argv[1])
    sys.path[0] = str(Path.cwd())
    collect = sys.argv[2] == "collect"
    loader = unittest.TestLoader()
    program = unittest.main(
        module=None, argv=["unittest", *sys.argv[3:]], testLoader=loader,
        testRunner=CollectionRunner if collect else OutcomeRunner, exit=False
    )
    if collect:
        if loader.errors:
            print(*loader.errors, sep="\n", file=sys.stderr)
            sys.exit(1)
        data = program.result.ids
    else:
        data = program.result.report()
    report.write_text(json.dumps(data), encoding="utf-8")
    sys.exit(0 if program.result.wasSuccessful() else 1)
