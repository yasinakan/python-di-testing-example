"""REQUIRE_VENDOR=1 kontrolü: vendor yoksa prod koşusu sessizce SKIP edilmez, başarısız olur."""

from __future__ import annotations

import pytest
from vendor_requirement import require_vendor


@pytest.mark.parametrize("environ", [{}, {"REQUIRE_VENDOR": "0"}, {"REQUIRE_VENDOR": ""}])
def test_not_required_by_default_even_if_module_missing(environ: dict[str, str]) -> None:
    require_vendor(environ, module="olmayan_vendor_modulu")  # dev: hata yok, testler SKIP edilir


def test_required_and_missing_fails_the_run() -> None:
    with pytest.raises(pytest.UsageError, match="olmayan_vendor_modulu"):
        require_vendor({"REQUIRE_VENDOR": "1"}, module="olmayan_vendor_modulu")


def test_required_and_installed_passes() -> None:
    require_vendor({"REQUIRE_VENDOR": "1"}, module="json")  # her zaman kurulu bir modül
