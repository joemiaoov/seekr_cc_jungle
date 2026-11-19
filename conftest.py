"""Shared pytest fixtures / markers.

Tests marked with ``@pytest.mark.slow`` run the AI against itself or a
baseline for many plies and are skipped by default. Run them with::

    python -m pytest tests/test_ai_strength.py -m slow
"""

import pytest


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "slow: slow tests (self-play matches, regression harnesses)",
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("-m", default="") == "slow":
        return
    skip_slow = pytest.mark.skip(reason="needs -m slow to run")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip_slow)
