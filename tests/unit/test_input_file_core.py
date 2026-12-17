"""Functional core unit testleri: saf fonksiyonlar, double yok, dosya yok."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st
from xml_samples import input_file_xml

from input_file_job import (
    APPROVED,
    InputFileError,
    InputFileResult,
    InputFileValues,
    Outcome,
    decide_status,
    parse_input_file,
    render_report,
    set_status,
    summarize,
)


# ================================================================ parse_input_file
def test_parse_input_file_extracts_values() -> None:
    assert parse_input_file(input_file_xml("180", "5.5", "draft", "R-7")) == InputFileValues(
        name="R-7", temperature=180.0, pressure=5.5, status="draft"
    )


@pytest.mark.parametrize(
    ("xml", "message"),
    [
        ("<input_file><temperature>1</temperature", "invalid XML"),
        (
            "<input_file><pressure>1</pressure><status>x</status></input_file>",
            "missing <temperature>",
        ),
        (input_file_xml(pressure="  "), "missing <pressure>"),
        (input_file_xml(temperature="sıcak"), "not a number"),
        (
            "<input_file><temperature>1</temperature><pressure>1</pressure></input_file>",
            "missing <status>",
        ),
    ],
)
def test_parse_input_file_rejects_bad_input(xml: str, message: str) -> None:
    with pytest.raises(InputFileError, match=message):
        parse_input_file(xml)


# ================================================================ decide_status
@pytest.mark.parametrize(
    ("is_valid", "current", "expected"),
    [
        (True, "draft", APPROVED),  # geçerli + onaysız → değiştir
        (True, APPROVED, None),  # zaten onaylı → dokunma (idempotent)
        (False, "draft", None),  # geçersiz → dokunma
        (False, APPROVED, None),
    ],
)
def test_decide_status(is_valid: bool, current: str, expected: str | None) -> None:
    values = InputFileValues("R", 180.0, 5.0, current)
    assert decide_status(values, is_valid) == expected


# ================================================================ set_status
def test_set_status_changes_only_status_and_keeps_comments() -> None:
    original = input_file_xml(status="draft")

    updated = set_status(original, APPROVED)

    assert updated == original.replace("<status>draft</status>", f"<status>{APPROVED}</status>")


def test_set_status_requires_status_element() -> None:
    with pytest.raises(InputFileError, match="missing <status>"):
        set_status("<input_file/>", APPROVED)


statuses = st.text(st.characters(categories=["L", "N"]), min_size=1, max_size=15)


@given(old=statuses, new=statuses, temp=st.integers(-500, 500), pressure=st.integers(-50, 50))
def test_set_status_roundtrip_property(old: str, new: str, temp: int, pressure: int) -> None:
    # Property: status güncellenir, diğer değerler aynen kalır.
    before = parse_input_file(input_file_xml(str(temp), str(pressure), old))

    after = parse_input_file(set_status(input_file_xml(str(temp), str(pressure), old), new))

    assert after == InputFileValues(before.name, before.temperature, before.pressure, new)


# ================================================================ rapor
def test_summarize_and_render_report() -> None:
    results = [
        InputFileResult("a.xml", Outcome.CHANGED, "status: draft -> approved"),
        InputFileResult("b.xml", Outcome.UNCHANGED, "valid=False status=draft"),
        InputFileResult("c.xml", Outcome.FAILED, "ValidatorError: boom"),
    ]

    summary = summarize(results)

    assert (summary.changed, summary.unchanged, summary.failed) == (
        ("a.xml",),
        ("b.xml",),
        ("c.xml",),
    )
    assert render_report(results).splitlines() == [
        "CHANGED\ta.xml\tstatus: draft -> approved",
        "UNCHANGED\tb.xml\tvalid=False status=draft",
        "FAILED\tc.xml\tValidatorError: boom",
        "TOTAL\tchanged=1\tunchanged=1\tfailed=1",
    ]
