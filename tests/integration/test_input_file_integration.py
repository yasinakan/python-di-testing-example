"""İnce entegrasyon katmanı: InputFileJob + gerçek XML dosyaları (tmp_path).

Dev'de: fake doğrulayıcı + gerçek dosyalar. Prod'da (`prod` marker'ı): gerçek kütüphane (app.main).
    uv run pytest -m integration           # sadece bunlar
    uv run pytest -m "not integration"     # unit + contract
Sistem seviyesi senaryolar Robot Framework'te; burada sadece kritik yollar var.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fakes import FakeInputFileValidator
from xml_samples import input_file_xml

from input_file_job import APPROVED, InputFileJob, Outcome, ValidatorError, find_input_files

pytestmark = pytest.mark.integration


@pytest.fixture
def input_files(tmp_path: Path) -> Path:
    files = {
        "01_valid.xml": input_file_xml("180", "5", "draft"),  # → CHANGED
        "02_lib_error.xml": input_file_xml("150", "7", "draft"),  # → FAILED (kütüphane hata verir)
        "03_too_hot.xml": input_file_xml("300", "5", "draft"),  # → UNCHANGED
        "04_broken.xml": "<input_file><temperature>",  # → FAILED (bozuk XML)
        "05_approved.xml": input_file_xml("200", "1", APPROVED),  # → UNCHANGED (idempotent)
        "06_valid.xml": input_file_xml(
            "120", "2", "draft"
        ),  # → CHANGED (hatalardan SONRA da işlenir)
    }
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    (tmp_path / "notlar.txt").write_text("xml değil, atlanmalı")
    return tmp_path


def run_dev(directory: Path) -> dict[str, Outcome]:
    validator = FakeInputFileValidator(answers={(150.0, 7.0): ValidatorError("license expired")})
    results = InputFileJob(validator).run(find_input_files(directory))
    return {Path(r.path).name: r.outcome for r in results}


def test_loop_continues_after_errors_and_tracks_every_input_file(input_files: Path) -> None:
    before = {p.name: p.read_bytes() for p in input_files.iterdir()}

    outcomes = run_dev(input_files)

    assert outcomes == {
        "01_valid.xml": Outcome.CHANGED,
        "02_lib_error.xml": Outcome.FAILED,
        "03_too_hot.xml": Outcome.UNCHANGED,
        "04_broken.xml": Outcome.FAILED,
        "05_approved.xml": Outcome.UNCHANGED,
        "06_valid.xml": Outcome.CHANGED,
    }
    # Sadece CHANGED dosyalar yeniden yazıldı; diğerleri bayt bayt aynı
    after = {p.name: p.read_bytes() for p in input_files.iterdir()}
    changed = {n for n, o in outcomes.items() if o is Outcome.CHANGED}
    assert {n for n in before if before[n] != after[n]} == changed
    assert (input_files / "06_valid.xml").read_text() == input_file_xml("120", "2", APPROVED)
    assert not list(input_files.glob("*.tmp"))  # geçici dosya kalmadı


def test_second_run_changes_nothing(input_files: Path) -> None:
    run_dev(input_files)

    assert Outcome.CHANGED not in run_dev(input_files).values()


def test_unreadable_file_is_recorded_and_loop_continues(input_files: Path) -> None:
    missing = input_files / "00_missing.xml"  # listede var ama diskte yok (ör. bu arada silindi)

    results = InputFileJob(FakeInputFileValidator()).run([missing, input_files / "01_valid.xml"])

    assert [r.outcome for r in results] == [Outcome.FAILED, Outcome.CHANGED]
    assert results[0].detail.startswith("FileNotFoundError")


# ================================================================ prod: gerçek kütüphane
@pytest.mark.prod
def test_prod_cli_end_to_end(input_files: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pytest.importorskip("vendor_lib", reason="vendor_lib sadece prod'da kurulu")
    from app import main

    exit_code = main([str(input_files)])

    report = capsys.readouterr().out.splitlines()
    assert exit_code == 1  # bozuk XML var → en az bir FAILED
    assert report[-1].startswith("TOTAL\t")
    assert len(report) == 7  # 6 input file + özet satırı


@pytest.mark.prod
def test_prod_cli_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    pytest.importorskip("vendor_lib", reason="vendor_lib sadece prod'da kurulu")
    from app import main

    assert main([]) == 2
    assert "usage" in capsys.readouterr().err
