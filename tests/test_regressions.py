import unittest

from tests import (
    regressions_core,
    regressions_custom_hardware,
    regressions_layout,
    regressions_monitoring,
    regressions_ui,
)


def load_tests(loader, tests, pattern):
    suite = unittest.TestSuite()
    for module in (
        regressions_monitoring,
        regressions_core,
        regressions_ui,
        regressions_layout,
        regressions_custom_hardware,
    ):
        suite.addTests(loader.loadTestsFromModule(module))
    return suite


if __name__ == "__main__":
    unittest.main()
