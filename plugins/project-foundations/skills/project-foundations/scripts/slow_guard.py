"""Pytest guard for the slow tier: a test over a bound without @pytest.mark.slow is listed at the end of the run, or fails it.

Copy it to `tests/slow_guard.py` and load its hooks from `tests/conftest.py`:

    from slow_guard import (pytest_addoption, pytest_configure, pytest_runtest_logreport,  # noqa: F401
                            pytest_runtest_makereport, pytest_terminal_summary)

Both bounds are the project's own, measured (references/testing.md, section 1), and have no default:

    [tool.pytest.ini_options]
    slow_soft_s = "2"     # listed: the bound the rule in AGENTS.md states
    slow_hard_s = "30"    # fails: far enough above the slowest correct unmarked test that a loaded machine cannot trip it

Only the call phase of passing, unmarked tests is timed (set-up and skipped tests are not). Works under pytest-xdist.
PYTEST_SLOW_HARD_S overrides the hard bound to see a whole list (e.g. inf); never use it to get a run through.
"""
import os

import pytest

_SEEN: list = []   # (test id, seconds) of the unmarked slow tests, collected where the reports arrive


def pytest_addoption(parser):
    parser.addini("slow_soft_s", "seconds: an unmarked test slower than this is listed at the end of the run")
    parser.addini("slow_hard_s", "seconds: an unmarked test slower than this fails")


def _bound(config, name: str) -> float:
    raw = (os.environ.get("PYTEST_SLOW_HARD_S") if name == "slow_hard_s" else None) or config.getini(name)
    try:
        return float(raw)
    except (TypeError, ValueError):
        raise pytest.UsageError(f"{name} = {raw!r}: set it to a number of seconds in the pytest configuration "
                                "(measure first: pytest --durations=30)") from None


def pytest_configure(config):
    if _bound(config, "slow_soft_s") > _bound(config, "slow_hard_s"):   # a missing or bad bound fails here, before any test
        raise pytest.UsageError("slow_soft_s is above slow_hard_s")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    rep = (yield).get_result()
    if rep.when != "call" or not rep.passed or item.get_closest_marker("slow") or rep.duration <= _bound(item.config, "slow_soft_s"):
        return
    rep.user_properties.append(("unmarked_slow_s", rep.duration))   # travels from an xdist worker to the controller
    if rep.duration > (hard := _bound(item.config, "slow_hard_s")):
        rep.outcome = "failed"
        rep.longrepr = f"{item.nodeid} took {rep.duration:.1f} s without @pytest.mark.slow (slow_hard_s = {hard:g}): make it faster or mark it slow"


def pytest_runtest_logreport(report):
    if report.when == "call":
        _SEEN.extend((report.nodeid, v) for k, v in report.user_properties if k == "unmarked_slow_s")


def pytest_terminal_summary(terminalreporter, config):
    if _SEEN and not hasattr(config, "workerinput"):
        terminalreporter.section("unmarked slow tests")
        terminalreporter.write_line(f"over slow_soft_s = {_bound(config, 'slow_soft_s'):g} s without @pytest.mark.slow; make them faster or mark them in this commit:")
        for test, seconds in sorted(_SEEN, key=lambda t: -t[1]):
            terminalreporter.write_line(f"  {seconds:7.1f} s  {test}")
