"""Optional pytest adapter. Executed with the target project's interpreter."""

import json
import sys
from pathlib import Path

import pytest


class Reports:
    def __init__(self):
        self.collected = []
        self.missing_fixture = False
        self.phases = {}
        self.subtest_failures = {}

    def pytest_collection_finish(self, session):
        self.collected = [item.nodeid for item in session.items]
        if session.config.option.collectonly:
            for item in session.items:
                info = getattr(item, "_fixtureinfo", None)
                if info and any(name != "request" and not info.name2fixturedefs.get(name)
                                for name in info.names_closure):
                    self.missing_fixture = True

    def pytest_runtest_logreport(self, report):
        phases = self.phases.setdefault(report.nodeid, {})
        status = report.outcome
        if getattr(report, "wasxfail", None) is not None:
            status = "xpass" if report.passed else "xfail"
        # pytest and pytest-subtests emit child reports under the parent's node ID.
        if hasattr(report, "context") and type(report).__name__.lower() == "subtestreport":
            if status != "passed":
                self.subtest_failures[report.nodeid] = status
            return
        if report.when in phases:
            status = "duplicate"
        phases[report.when] = status

    def outcomes(self):
        outcomes = {}
        for nodeid, phases in self.phases.items():
            for phase in ("setup", "call", "teardown"):
                state = phases.get(phase, "incomplete")
                if state != "passed":
                    outcomes[nodeid] = state
                    break
            else:
                outcomes[nodeid] = self.subtest_failures.get(nodeid, "passed")
        return outcomes


if __name__ == "__main__":
    sys.path[0] = str(Path.cwd())
    dest, mode, *args = sys.argv[1:]
    plugin = Reports()
    status = pytest.main(args, plugins=[plugin])
    data = plugin.collected if mode == "collect" else plugin.outcomes()
    Path(dest).write_text(json.dumps(data), encoding="utf-8")
    sys.exit(status or int(plugin.missing_fixture))
