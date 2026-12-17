"""write_atomically: gerçek dosya sistemiyle (tmp_path). Atomik yazma ≠ idempotency.

Idempotency (ikinci koşu hiçbir şey değiştirmez) ayrıca test edilir:
test_input_file_integration.py::test_second_run_changes_nothing
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from input_file_job import write_atomically

pytestmark = pytest.mark.integration


def leftovers(directory: Path) -> list[str]:
    return sorted(p.name for p in directory.iterdir() if p.name.endswith(".tmp"))


@pytest.mark.parametrize("fsync", [False, True])
def test_replaces_content_and_leaves_no_temp_file(tmp_path: Path, fsync: bool) -> None:
    target = tmp_path / "a.xml"
    target.write_text("eski", encoding="utf-8")

    assert write_atomically(target, "yeni", fsync=fsync) is True

    assert target.read_text(encoding="utf-8") == "yeni"
    assert leftovers(tmp_path) == []


def test_temp_file_is_created_next_to_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # os.replace sadece AYNI dosya sisteminde atomik: geçici dosya hedefle aynı klasörde olmalı.
    # mutmut bulgusu: `mkstemp(dir=None)` mutantı (sistem /tmp'i) önceki testlerden sağ çıkıyordu.
    # Tek, dar seam (kural 34): os.replace'in kaynağını gözlemleyip gerçeğini çağırıyoruz.
    real_replace = os.replace
    sources: list[Path] = []

    def spy(src: str, dst: Path) -> None:
        sources.append(Path(src))
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy)
    target = tmp_path / "sub" / "a.xml"
    target.parent.mkdir()

    write_atomically(target, "yeni")

    assert [s.parent for s in sources] == [target.parent]


def test_creates_missing_file(tmp_path: Path) -> None:
    assert write_atomically(tmp_path / "a.xml", "yeni") is True
    assert (tmp_path / "a.xml").read_text(encoding="utf-8") == "yeni"


def test_same_content_does_not_touch_file(tmp_path: Path) -> None:
    target = tmp_path / "a.xml"
    target.write_text("aynı", encoding="utf-8")
    before = target.stat().st_mtime_ns

    assert write_atomically(target, "aynı") is False

    assert target.stat().st_mtime_ns == before


def test_failure_cleans_up_temp_file_and_raises(tmp_path: Path) -> None:
    target = tmp_path / "klasor.xml"
    target.mkdir()  # hedef bir klasör: os.replace başarısız olur

    # Linux: IsADirectoryError, Windows: PermissionError
    with pytest.raises((IsADirectoryError, PermissionError)):
        write_atomically(target, "yeni")

    assert leftovers(tmp_path) == []
