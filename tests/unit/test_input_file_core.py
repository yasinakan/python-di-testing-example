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
    decode_input_file,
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
        (  # DTD/entity yasak: input file'ların DTD'ye ihtiyacı yok (billion laughs, XXE)
            '<!DOCTYPE input_file [<!ENTITY t "180">]>' + input_file_xml("&t;").split("?>", 1)[1],
            "forbidden XML construct: DOCTYPE 'input_file'",
        ),
        ("<!-- <!DOCTYPE --><input_file>", "invalid XML"),  # ön kontrol de bozuk XML'i yakalar
    ],
    ids=[
        "bozuk-xml",
        "sicaklik-yok",
        "basinc-bos",
        "sicaklik-sayi-degil",
        "status-yok",
        "dtd",
        "dtd-kontrolunde-bozuk-xml",
    ],
)
def test_parse_input_file_rejects_bad_input(xml: str, message: str) -> None:
    with pytest.raises(InputFileError, match=message):
        parse_input_file(xml)


def test_doctype_text_inside_comment_is_not_rejected() -> None:
    # Ön kontrol metin aramasıyla başlar ama kararı parser verir: yorumdaki "<!DOCTYPE" sorun değil
    xml = input_file_xml().replace("operatör notu", "<!DOCTYPE yok>")

    assert parse_input_file(xml).status == "draft"


# ================================================================ decide_status
@pytest.mark.parametrize(
    ("is_valid", "current", "expected"),
    [
        (True, "draft", APPROVED),  # geçerli + onaysız → değiştir
        (True, APPROVED, None),  # zaten onaylı → dokunma (idempotent)
        (False, "draft", None),  # geçersiz → dokunma
        (False, APPROVED, None),
    ],
    ids=[
        "gecerli-taslak-onaylanir",
        "zaten-onayli-dokunulmaz",
        "gecersiz-dokunulmaz",
        "gecersiz-onayli-dokunulmaz",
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


def test_set_status_keeps_everything_outside_root_verbatim() -> None:
    # Bildirim (tek tırnak), kökten önceki/sonraki yorumlar ve satır sonu AYNEN kalmalı
    prolog = "<?xml version='1.0' encoding='UTF-8'?>\n<!-- üretici -->\n"
    epilog = "\n<!-- son -->\n"
    original = prolog + input_file_xml().split("?>\n", 1)[1].rstrip("\n") + epilog

    updated = set_status(original, APPROVED)

    assert updated == original.replace("<status>draft</status>", f"<status>{APPROVED}</status>")


@pytest.mark.parametrize(
    ("bom", "newline"),
    [("", "\n"), ("\ufeff", "\n"), ("", "\r\n"), ("\ufeff", "\r\n")],
    ids=["lf", "bom-lf", "crlf", "bom-crlf"],
)
def test_set_status_keeps_bom_and_line_endings(bom: str, newline: str) -> None:
    original = bom + input_file_xml().replace("\n", newline)

    updated = set_status(original, APPROVED)

    assert updated == original.replace("<status>draft</status>", f"<status>{APPROVED}</status>")


def test_set_status_requires_status_element() -> None:
    with pytest.raises(InputFileError, match="missing <status>"):
        set_status("<input_file/>", APPROVED)


# ================================================================ decode_input_file
@pytest.mark.parametrize(
    "data",
    [
        input_file_xml().encode("utf-8"),
        b"\xef\xbb\xbf" + input_file_xml().encode("utf-8"),  # BOM metinde kalır
        input_file_xml().replace('encoding="utf-8"', "encoding='UTF8'").encode("utf-8"),
        b"<input_file/>",  # bildirim yoksa XML varsayılanı UTF-8
    ],
    ids=["utf8", "utf8-bom", "utf8-yazim-farki", "bildirimsiz"],
)
def test_decode_input_file_accepts_utf8(data: bytes) -> None:
    assert decode_input_file(data) == data.decode("utf-8")


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ("<a>ölçüm</a>".encode("latin-1"), "not UTF-8"),
        (b'<?xml version="1.0" encoding="ISO-8859-1"?><a/>', "unsupported encoding: ISO-8859-1"),
    ],
    ids=["latin1-baytlari", "baska-encoding-bildirimi"],
)
def test_decode_input_file_rejects_non_utf8(data: bytes, message: str) -> None:
    with pytest.raises(InputFileError, match=message):
        decode_input_file(data)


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


# ================================================================ XML property (Hypothesis)
# Rastgele ama GEÇERLİ input file'lar: BOM, satır sonu, bildirim tırnağı, kök dışı yorumlar ve
# Türkçe karakterli yorum metni değişir. Kurallar: README §5.3.
words = st.text(st.characters(categories=["L", "N"]), min_size=1, max_size=12)
comment_text = st.lists(words, min_size=1, max_size=4).map(" ".join)


@st.composite
def input_file_docs(draw: st.DrawFn) -> tuple[str, str]:
    """(xml metni, status değeri)."""
    newline = draw(st.sampled_from(["\n", "\r\n"]))
    quote = draw(st.sampled_from(['"', "'"]))
    status = draw(words)
    prolog = draw(st.sampled_from(["", "\ufeff"]))
    if draw(st.booleans()):
        prolog += f"<?xml version={quote}1.0{quote} encoding={quote}UTF-8{quote}?>{newline}"
    if draw(st.booleans()):
        prolog += f"<!-- {draw(comment_text)} -->{newline}"
    epilog = draw(
        st.sampled_from(["", newline, f"{newline}<!-- {draw(comment_text)} -->{newline}"])
    )
    body = newline.join(
        [
            f'<input_file name="{draw(words)}">',
            f"  <!-- {draw(comment_text)} -->",
            f"  <temperature>{draw(st.integers(-500, 500))}</temperature>",
            f"  <pressure>{draw(st.integers(-50, 50))}</pressure>",
            f"  <status>{status}</status>",
            "</input_file>",
        ]
    )
    return prolog + body + epilog, status


@given(doc=input_file_docs())
def test_property_same_status_round_trip_is_identical(doc: tuple[str, str]) -> None:
    # Oku + aynı değerle geri yaz → metin (dolayısıyla UTF-8 baytları) birebir aynı
    xml, status = doc

    assert set_status(xml, status) == xml
    assert decode_input_file(xml.encode("utf-8")) == xml


@given(doc=input_file_docs(), new=words)
def test_property_set_status_changes_only_status_element(doc: tuple[str, str], new: str) -> None:
    xml, old = doc

    updated = set_status(xml, new)

    # <status> dışındaki her karakter aynı: yorumlar, BOM, bildirim, satır sonları, diğer değerler
    assert updated == xml.replace(f"<status>{old}</status>", f"<status>{new}</status>")
    assert parse_input_file(updated).status == new
