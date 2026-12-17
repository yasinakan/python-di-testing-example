"""Logging testleri (caplog): her input file için TEK yapılandırılmış satır.

Mesaj metnine değil, kayıt alanlarına bakılır (levelname, input_file, outcome): mesaj
biçimi değişebilir, alanlar log toplayıcının dayandığı yapıdır.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from fakes import FakeInputFileValidator
from xml_samples import input_file_xml

from input_file_job import BatchAbortedError, InputFileJob, find_input_files

pytestmark = pytest.mark.integration


@pytest.fixture
def three_files(tmp_path: Path) -> Path:
    (tmp_path / "1_valid.xml").write_text(input_file_xml("180", "5"), encoding="utf-8")
    (tmp_path / "2_broken.xml").write_text("<input_file>", encoding="utf-8")
    (tmp_path / "3_too_hot.xml").write_text(input_file_xml("300", "5"), encoding="utf-8")
    return tmp_path


def test_one_structured_log_record_per_input_file(
    three_files: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="input_file_job")

    InputFileJob(FakeInputFileValidator()).run(find_input_files(three_files))

    # `extra` alanları kaydın __dict__'ine eklenir; vars() ile tip-güvenli okunur
    fields = [(vars(r), r.levelname) for r in caplog.records if "input_file" in vars(r)]
    assert [(Path(f["input_file"]).name, f["outcome"], level) for f, level in fields] == [
        ("1_valid.xml", "CHANGED", "INFO"),
        ("2_broken.xml", "FAILED", "WARNING"),  # FAILED görünür olsun diye WARNING
        ("3_too_hot.xml", "UNCHANGED", "INFO"),
    ]


def test_batch_abort_is_logged_as_error(
    three_files: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="input_file_job")

    with pytest.raises(BatchAbortedError):
        InputFileJob(FakeInputFileValidator(online=False)).run(find_input_files(three_files))

    assert [(r.levelname, r.getMessage()) for r in caplog.records] == [
        ("ERROR", "batch aborted after 0 input files: license server unreachable"),
    ]
