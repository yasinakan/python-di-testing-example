"""Contract testler: AYNI testler hem fake'e hem gerçek adapter'a karşı çalışır.

Fake gerçeğinden uzaklaşırsa burada kırılır ("verified fake").
Gerçek taraf prod-only kütüphane gerektirdiği için `prod` marker'ı taşır ve
`pytest.importorskip("vendor_lib")` ile dev'de otomatik atlanır (SKIPPED, hata değil).
Kütüphane prod'da davranış değiştirirse bu testler kırılır → fake güncellenir.
"""

from __future__ import annotations

import pytest
from fakes import FakeInputFileValidator
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from input_file_job import InputFileValidator, ValidatorError


@pytest.fixture(params=["fake", pytest.param("vendor", marks=pytest.mark.prod)])
def validator(request: pytest.FixtureRequest) -> InputFileValidator:
    if request.param == "fake":
        return FakeInputFileValidator()
    pytest.importorskip("vendor_lib", reason="vendor_lib sadece prod'da kurulu")
    from app import VendorInputFileValidator

    return VendorInputFileValidator()


@pytest.mark.parametrize(
    ("temperature", "pressure", "expected"),
    [
        (180.0, 5.0, True),
        (100.0, 10.0, True),  # sınırlar dahil
        (250.0, 0.0, True),
        (99.9, 5.0, False),
        (250.1, 5.0, False),
        (180.0, 10.1, False),
    ],
)
def test_known_inputs(
    validator: InputFileValidator, temperature: float, pressure: float, expected: bool
) -> None:
    assert validator.is_valid(temperature, pressure) is expected


def test_negative_pressure_raises_our_error(validator: InputFileValidator) -> None:
    with pytest.raises(ValidatorError):
        validator.is_valid(180.0, -1.0)


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    temperature=st.floats(-1e6, 1e6, allow_nan=False),
    pressure=st.floats(0, 1e6, allow_nan=False),
)
def test_deterministic_bool(
    validator: InputFileValidator, temperature: float, pressure: float
) -> None:
    # Property: geçerli girdi için her zaman bool döner ve aynı girdi aynı cevabı verir.
    first = validator.is_valid(temperature, pressure)
    assert isinstance(first, bool)
    assert validator.is_valid(temperature, pressure) is first


# ================================================================ prod adapter sınırı: autospec
@pytest.mark.prod
def test_adapter_delegates_and_translates_errors() -> None:
    vendor_lib = pytest.importorskip("vendor_lib", reason="vendor_lib sadece prod'da kurulu")
    from unittest.mock import create_autospec

    from app import VendorInputFileValidator

    checker = create_autospec(vendor_lib.InputFileChecker, instance=True)
    checker.check.return_value = True
    adapter = VendorInputFileValidator(checker)

    assert adapter.is_valid(180.0, 5.0) is True
    checker.check.assert_called_once_with(180.0, 5.0)

    checker.check.side_effect = vendor_lib.CheckError("boom")
    with pytest.raises(ValidatorError, match="boom"):
        adapter.is_valid(1.0, 1.0)
