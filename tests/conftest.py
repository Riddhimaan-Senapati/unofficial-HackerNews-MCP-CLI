"""Shared test fixtures."""

from __future__ import annotations

import pytest

from hn.client import clear_cache


@pytest.fixture(autouse=True)
def _clear_hn_cache():
    clear_cache()
    yield
    clear_cache()
