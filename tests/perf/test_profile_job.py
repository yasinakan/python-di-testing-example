"""Profiling testi (cProfile): darboğazları görmek için, hız ölçmek için DEĞİL.

Normal koşuda çalışmaz (`perf` marker'ı, pyproject.toml'da `-m "not perf"`). Elle:
    uv run pytest -m perf --no-cov -s                                # ilk 25 fonksiyon ekrana
    PERF_FILES=5000 PERF_OUT=.perf uv run pytest -m perf --no-cov -s  # çok dosya, .prof kalır
`--no-cov` şart: coverage izleme profili bozar. `-s`: tabloyu ekranda görmek için.
.prof dosyası: `python -m pstats DOSYA` ya da (kuruluysa) `snakeviz DOSYA` ile incelenir.

Bilerek süre assert'i YOK: makineye göre değişir ve test kırılgan olur. Test sadece işin
tamamlandığını ve profilin beklenen fonksiyonları içerdiğini doğrular.

Bellek (tracemalloc, stdlib): dosya başına bellek BİRİKMİYOR mu (sızıntı)? Eşik bilerek geniş.
"""

from __future__ import annotations

import cProfile
import gc
import io
import logging
import os
import pstats
import tracemalloc
from pathlib import Path

import pytest
from fakes import FakeInputFileValidator
from xml_samples import input_file_xml

from input_file_job import InputFileJob, Outcome, find_input_files

pytestmark = pytest.mark.perf

TOP_N = 25


def _make_input_files(directory: Path, count: int) -> None:
    # Gerçekçi karışım: çoğu değişir, bir kısmı geçersiz değerli, bir kısmı bozuk XML
    for i in range(count):
        if i % 10 == 9:
            text = "<input_file><temperature>"
        elif i % 10 == 8:
            text = input_file_xml("999", "5")
        else:
            text = input_file_xml(str(100 + i % 150), str(i % 10), name=f"R-{i}")
        (directory / f"{i:06d}.xml").write_text(text, encoding="utf-8")


def test_profile_batch(tmp_path: Path) -> None:
    count = int(os.environ.get("PERF_FILES", "500"))
    out_dir = Path(os.environ.get("PERF_OUT", str(tmp_path)))
    out_dir.mkdir(parents=True, exist_ok=True)
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    _make_input_files(input_dir, count)
    job = InputFileJob(FakeInputFileValidator())

    profiler = cProfile.Profile()
    profiler.enable()
    results = job.run(find_input_files(input_dir))
    profiler.disable()

    prof_file = out_dir / "input_file_job.prof"
    profiler.dump_stats(prof_file)
    text = io.StringIO()
    stats = pstats.Stats(profiler, stream=text).strip_dirs().sort_stats("cumulative")
    stats.print_stats(TOP_N)
    report = text.getvalue()
    (out_dir / "input_file_job.prof.txt").write_text(report, encoding="utf-8")
    print(f"\n{count} input file, profil: {prof_file}\n{report}")

    assert len(results) == count
    assert sum(r.outcome is Outcome.FAILED for r in results) == count // 10
    assert "process_input_file" in report  # profil gerçekten işi kapsıyor


# Sızıntı eşiği: ısınmadan sonraki iki batch arasındaki kalıcı büyüme. Bilerek geniş (gürültüye
# dayanıklı); dosya başına ≥ 1 KiB tutan gerçek bir sızıntı 500 dosyada ~500 KiB olur ve yakalanır.
LEAK_BUDGET_BYTES = 256 * 1024
# pytest'in log yakalama eklentisi her kaydı test boyunca saklar: bizim sızıntımız değil.
_IGNORED = [
    tracemalloc.Filter(False, tracemalloc.__file__),
    tracemalloc.Filter(False, logging.__file__),
]


def _retained_after_run(job: InputFileJob, directory: Path) -> tracemalloc.Snapshot:
    job.run(find_input_files(directory))  # sonuçlar bilerek tutulmaz
    gc.collect()
    return tracemalloc.take_snapshot().filter_traces(_IGNORED)


def test_memory_does_not_grow_per_file(tmp_path: Path) -> None:
    count = int(os.environ.get("PERF_FILES", "500"))
    batches = [tmp_path / name for name in ("warmup", "first", "second")]
    for directory in batches:
        directory.mkdir()
        _make_input_files(directory, count)
    job = InputFileJob(FakeInputFileValidator())

    tracemalloc.start()
    try:
        _retained_after_run(job, batches[0])  # ısınma: import, regex/parser cache'leri
        tracemalloc.reset_peak()
        before = _retained_after_run(job, batches[1])
        after = _retained_after_run(job, batches[2])
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    diff = after.compare_to(before, "lineno")
    growth = sum(stat.size_diff for stat in diff)
    print(f"\n{count} input file/batch: tepe {peak / 1024:.0f} KiB, kalıcı büyüme {growth} B")
    for stat in diff[:5]:
        print(f"  {stat}")
    # Sızıntı yoksa her batch sonrası kalan bellek aynı seviyede kalır
    assert growth < LEAK_BUDGET_BYTES
