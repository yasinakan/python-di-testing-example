"""Performans GERİLEMESİ testleri (pytest-benchmark): dosya başına süre, kayıtlı baseline'a göre.

cProfile (test_profile_job.py) "zaman nereye gidiyor?" sorusunu cevaplar; bu dosya "dünden
yavaş mı?" sorusunu. Normal koşuda çalışmaz (`benchmark` marker'ı, `-m "not ... benchmark"`).

    uv run pytest -m benchmark --no-cov                                   # sadece ölç
    uv run pytest -m benchmark --no-cov --benchmark-autosave              # baseline kaydet
    uv run pytest -m benchmark --no-cov --benchmark-compare \\
        --benchmark-compare-fail=median:25%                               # gerilemede FAIL

Baseline'lar `.benchmarks/` altında ve makineye özeldir: aynı makinede (aynı CI runner) karşılaştır.
Test kodunda sabit süre eşiği YOK; eşik sadece karşılaştırma komutunda, baseline'a göredir.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fakes import FakeInputFileValidator
from pytest_benchmark.fixture import BenchmarkFixture
from xml_samples import input_file_xml

from input_file_job import InputFileJob, Outcome, process_input_file

pytestmark = pytest.mark.benchmark(group="input_file")


def test_benchmark_process_input_file_in_memory(benchmark: BenchmarkFixture) -> None:
    # Saf karar yolu (parse + doğrulama + set_status), disk yok: en kararlı ölçüm
    xml = input_file_xml("180", "5", "draft")
    validator = FakeInputFileValidator()

    result, new_xml = benchmark(process_input_file, "a.xml", xml, validator)

    assert result.outcome is Outcome.CHANGED
    assert new_xml is not None


def test_benchmark_one_file_end_to_end(benchmark: BenchmarkFixture, tmp_path: Path) -> None:
    # Gerçek dosya: oku → işle → atomik yaz. Her turdan önce dosya eski hâline döner (setup),
    # yoksa ikinci turdan itibaren dosya zaten "approved" olur ve yazma ölçülmez.
    path = tmp_path / "a.xml"
    original = input_file_xml("180", "5", "draft").encode("utf-8")
    job = InputFileJob(FakeInputFileValidator())

    def reset() -> tuple[tuple[list[Path]], dict[str, object]]:
        path.write_bytes(original)
        return ([path],), {}

    # pedantic tip bilgisi olmayan bir API (pytest-benchmark); dönüşü aşağıda kontrol ediliyor
    results = benchmark.pedantic(  # type: ignore[no-untyped-call]
        job.run, setup=reset, rounds=200, warmup_rounds=10
    )

    assert [r.outcome for r in results] == [Outcome.CHANGED]
