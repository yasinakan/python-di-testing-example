"""Satır satır süre (line_profiler): cProfile fonksiyonu bulduktan SONRA içine bakmak için.

line_profiler projeye bağımlılık olarak EKLENMEZ; tek seferlik ortamla çalıştırılır:
    uv run --with line_profiler python tools/line_profile.py KLASÖR
    uv run --with line_profiler python tools/line_profile.py KLASÖR set_status parse_input_file
    PYTHONPATH=prod_sim uv run --with line_profiler python tools/line_profile.py --prod KLASÖR

Kod değişikliği (@profile dekoratörü) gerekmez. DİKKAT: klasördeki dosyalar gerçekten işlenir
(status değişir); kopyası üzerinde çalıştırın.
Varsayılan doğrulayıcı tests/fakes.py'deki fake'tir; --prod gerçek vendor ile (app.create_job).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from line_profiler import LineProfiler  # noqa: E402  (tek seferlik araç, bağımlılık değil)

import input_file_job  # noqa: E402

DEFAULT_FUNCTIONS = ["process_input_file", "set_status", "write_atomically"]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="line_profiler ile satır satır süre")
    parser.add_argument("directory", type=Path)
    parser.add_argument("functions", nargs="*", default=DEFAULT_FUNCTIONS)
    parser.add_argument("--prod", action="store_true", help="gerçek vendor (app.create_job)")
    args = parser.parse_args(argv)

    if args.prod:
        from app import create_job

        job = create_job()
    else:
        from fakes import FakeInputFileValidator

        job = input_file_job.InputFileJob(FakeInputFileValidator())

    profiler = LineProfiler(*(getattr(input_file_job, name) for name in args.functions))
    profiler.runcall(job.run, input_file_job.find_input_files(args.directory))
    profiler.print_stats(output_unit=1e-3)  # milisaniye
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
