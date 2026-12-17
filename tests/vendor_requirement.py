"""Prod koşusunda gerçek vendor kütüphanesinin GERÇEKTEN kurulu olduğunu zorunlu kılar.

Sorun: `pytest.importorskip("vendor_lib")` dev'de doğru davranıştır (SKIPPED), ama prod CI'da
kütüphane kurulamamışsa prod testleri de sessizce SKIPPED olur ve job "yeşil" görünür.
Çözüm: prod job'ında REQUIRE_VENDOR=1 verilir; vendor import edilemezse pytest hiçbir test
koşmadan kullanım hatasıyla (çıkış kodu 4) durur. tests/conftest.py bunu her koşuda çağırır.
"""

from __future__ import annotations

import importlib
from collections.abc import Mapping

import pytest

REQUIRE_VENDOR_ENV = "REQUIRE_VENDOR"
VENDOR_MODULE = "vendor_lib"


def require_vendor(environ: Mapping[str, str], module: str = VENDOR_MODULE) -> None:
    """REQUIRE_VENDOR=1 ise `module` import edilebilmeli; edilemezse pytest.UsageError."""
    if environ.get(REQUIRE_VENDOR_ENV) != "1":
        return
    try:
        importlib.import_module(module)
    except ImportError as exc:
        raise pytest.UsageError(
            f"{REQUIRE_VENDOR_ENV}=1 ama '{module}' import edilemedi: {exc}. "
            "Prod testleri SKIPPED olmak yerine çalışmalıydı; vendor kurulumunu kontrol edin."
        ) from exc
