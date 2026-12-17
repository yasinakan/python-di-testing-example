"""Composition root: prod-only adapter + factory + CLI.

`vendor_lib` sadece prod ortamında kurulu. Bu modül onu en üstte import eder,
bu yüzden dev'de import EDİLEMEZ; testler `pytest.importorskip("vendor_lib")` ile korur.
Dev'de prod'u simüle etmek için: PYTHONPATH=prod_sim (README'ye bakın).

Çalıştırma (prod):  python app.py INPUT_KLASÖRÜ
Çıkış kodu: 0 = hata yok, 1 = en az bir input file FAILED, 2 = kullanım hatası.
"""

from __future__ import annotations

import sys
from pathlib import Path

import vendor_lib  # sadece prod'da var

from input_file_job import (
    InputFileJob,
    InputFileValidator,
    ValidatorError,
    find_input_files,
    render_report,
    summarize,
)


# ================================================================ ADAPTER (prod-only)
class VendorInputFileValidator(InputFileValidator):
    """vendor_lib'e dokunan TEK yer: isimleri ve hataları bizim port'umuza çevirir. Mantık yok."""

    def __init__(self, checker: vendor_lib.InputFileChecker | None = None) -> None:
        self._checker = checker or vendor_lib.InputFileChecker()

    def is_valid(self, temperature: float, pressure: float) -> bool:
        try:
            result: bool = self._checker.check(temperature, pressure)
        except Exception as exc:  # vendor'ın tüm hataları sınırda bizim tipimize çevrilir
            raise ValidatorError(str(exc)) from exc
        return result


# ================================================================ FACTORY + CLI
def create_job() -> InputFileJob:
    return InputFileJob(VendorInputFileValidator())


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python app.py INPUT_DIR", file=sys.stderr)
        return 2
    results = create_job().run(find_input_files(Path(argv[0])))
    print(render_report(results), end="")
    return 1 if summarize(results).failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
