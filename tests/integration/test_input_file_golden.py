"""Golden dosya testleri: tests/data/input_files içindeki gerçekçi XML'ler, BAYT BAYT.

Neden ayrı: encoding, BOM, CRLF, bildirim biçimi ve kök dışındaki yorumlar sadece gerçek
baytlarla güvenilir test edilir (tests/data/README.md). Dosyalar tmp_path'e kopyalanır;
depodaki örnekler asla değişmez.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fakes import FakeInputFileValidator

from input_file_job import InputFileJob, Outcome

pytestmark = pytest.mark.integration

DATA = Path(__file__).parent.parent / "data" / "input_files"


@pytest.mark.parametrize(
    ("name", "outcome", "detail_start"),
    [
        ("lf_valid_draft", Outcome.CHANGED, "status: draft -> approved"),
        ("crlf_bom_valid_draft", Outcome.CHANGED, "status: draft -> approved"),
        ("latin1_rejected", Outcome.FAILED, "InputFileError: not UTF-8"),
        ("entity_bomb_rejected", Outcome.FAILED, "InputFileError: forbidden XML construct"),
    ],
)
def test_golden_input_file(tmp_path: Path, name: str, outcome: Outcome, detail_start: str) -> None:
    source = DATA / f"{name}.xml"
    expected_file = DATA / f"{name}.expected.xml"
    expected = (expected_file if expected_file.exists() else source).read_bytes()
    work = shutil.copy(source, tmp_path / source.name)

    [result] = InputFileJob(FakeInputFileValidator()).run([Path(work)])

    assert (result.outcome, result.detail.startswith(detail_start)) == (outcome, True)
    assert Path(work).read_bytes() == expected
