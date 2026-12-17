"""Kontrol katmanı (process_input_file) unit testleri: fake doğrulayıcı ile, dosya yok."""

from __future__ import annotations

from fakes import FakeInputFileValidator
from xml_samples import input_file_xml

from input_file_job import APPROVED, InputFileResult, Outcome, ValidatorError, process_input_file


def test_valid_draft_input_file_is_changed() -> None:
    result, new_xml = process_input_file(
        "a.xml", input_file_xml("180", "5", "draft"), FakeInputFileValidator()
    )

    assert result == InputFileResult("a.xml", Outcome.CHANGED, f"status: draft -> {APPROVED}")
    assert new_xml == input_file_xml("180", "5", APPROVED)


def test_invalid_input_file_is_unchanged() -> None:
    result, new_xml = process_input_file(
        "a.xml", input_file_xml("999", "5"), FakeInputFileValidator()
    )

    assert result.outcome is Outcome.UNCHANGED
    assert new_xml is None


def test_already_approved_input_file_is_unchanged() -> None:
    result, new_xml = process_input_file(
        "a.xml", input_file_xml(status=APPROVED), FakeInputFileValidator()
    )

    assert (result.outcome, new_xml) == (Outcome.UNCHANGED, None)


def test_validator_error_is_recorded_not_raised() -> None:
    # Girdiye göre cevap: bu (sıcaklık, basınç) için kütüphane hata fırlatıyor
    validator = FakeInputFileValidator(answers={(180.0, 5.0): ValidatorError("license expired")})

    result, new_xml = process_input_file("a.xml", input_file_xml("180", "5"), validator)

    assert result == InputFileResult("a.xml", Outcome.FAILED, "ValidatorError: license expired")
    assert new_xml is None


def test_bad_xml_is_recorded_not_raised() -> None:
    result, _ = process_input_file("a.xml", "<input_file>", FakeInputFileValidator())

    assert result.outcome is Outcome.FAILED
    assert result.detail.startswith("InputFileError: invalid XML")
