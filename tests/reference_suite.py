"""Run only the named saved tests, preserving the modules pinned by published profiles."""

import importlib.util
import sys
import unittest
from unittest.mock import patch

import helpers


def deferred_example(relative, name):
    spec = importlib.util.spec_from_file_location(name, helpers.ROOT / relative)
    spec.loader = importlib.util.LazyLoader(spec.loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_tests(loader, tests, pattern):
    # The saved commands use fully qualified IDs as -k arguments. Loading
    # by ID avoids inspecting unrelated lazy modules during discovery.
    names = [item.strip("*") for item in loader.testNamePatterns or ()]
    if not names or any(name.count(".") != 2 or not name.startswith("test_examples") for name in names):
        raise ValueError("the reference suite requires exact test IDs")
    with patch.object(helpers, "load_module", deferred_example):
        return unittest.TestSuite(loader.loadTestsFromNames(names))
