"""Tüm testler için ortak pytest ayarı. Fixture'lar ihtiyaç duyulan yerde tanımlanır."""

from __future__ import annotations

import os

import pytest
from vendor_requirement import require_vendor


def pytest_configure(config: pytest.Config) -> None:
    # Prod job'ında REQUIRE_VENDOR=1: vendor yoksa sessiz SKIP yerine koşu başarısız olur.
    require_vendor(os.environ)
