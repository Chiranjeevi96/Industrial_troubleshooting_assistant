"""Fixtures shared by all test files. pytest loads this file automatically."""

from pathlib import Path

import pytest

from troubleshooter.manual_reader import read_manual

ABB_MANUAL = (
    Path(__file__).parent.parent
    / "data"
    / "manuals"
    / "ABB_IRC5_Troubleshooting_3HAC020738-001_RevK.pdf"
)


@pytest.fixture(scope="session")
def abb_manual_path():
    """Path to the ABB manual. Skips the test if it has not been downloaded.

    The manual is copyrighted and not in the repository, so tests that need
    it only run on a machine where it has been downloaded.
    """
    if not ABB_MANUAL.exists():
        pytest.skip("ABB manual not downloaded to data/manuals/")
    return ABB_MANUAL


@pytest.fixture(scope="session")
def abb_pages(abb_manual_path):
    """The ABB manual's pages, read once per test run because reading takes several seconds."""
    return read_manual(abb_manual_path, "3HAC020738-001", "K")
