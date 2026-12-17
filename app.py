"""Composition root: prod-only adapter + factory + CLI girişi.

`vendor_lib` sadece prod ortamında kurulu. Bu modül onu en üstte import eder,
bu yüzden dev'de import EDİLEMEZ; testler `pytest.importorskip("vendor_lib")` ile korur.
Dev'de prod'u simüle etmek için: PYTHONPATH=prod_sim (README'ye bakın).

Çalıştırma (prod):  python app.py INPUT_KLASÖRÜ
Çıkış kodu: 0 = hata yok, 1 = en az bir input file FAILED, 2 = kullanım hatası,
            3 = iş durduruldu (klasör yok / doğrulayıcıya ulaşılamıyor).
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import vendor_lib  # sadece prod'da var

from input_file_job import (
    EXIT_USAGE,
    InputFileJob,
    InputFileValidator,
    ValidatorError,
    ValidatorUnavailableError,
    run_cli,
)


# ================================================================ ADAPTER (prod-only)
class VendorInputFileValidator(InputFileValidator):
    """vendor_lib'e dokunan TEK yer. Sadece BİLİNEN vendor hatalarını bizim tiplerimize çevirir.

    Bilinmeyen exception'lar (TypeError, AttributeError ...) bilerek yakalanmaz: bunlar
    programlama hatasıdır ve gizlenmemelidir.
    """

    def __init__(self, checker: vendor_lib.InputFileChecker | None = None) -> None:
        self._checker = checker or vendor_lib.InputFileChecker()

    def is_valid(self, temperature: float, pressure: float) -> bool:
        try:
            result: bool = self._checker.check(temperature, pressure)
        except vendor_lib.CheckError as exc:  # bu input file'a özgü → item hatası
            raise ValidatorError(str(exc)) from exc
        except vendor_lib.ServiceUnavailable as exc:  # hiçbir dosya işlenemez → batch hatası
            raise ValidatorUnavailableError(str(exc)) from exc
        return result


# ================================================================ FACTORY + CLI
def create_job() -> InputFileJob:
    return InputFileJob(VendorInputFileValidator())


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python app.py INPUT_DIR", file=sys.stderr)
        return EXIT_USAGE
    return run_cli(Path(argv[0]), create_job())


LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


if __name__ == "__main__":
    # Logging yapılandırması SADECE giriş noktasında; kütüphane kodu (input_file_job) sadece
    # logger.info/... çağırır. Log stderr'e gider, stdout'taki rapor temiz kalır.
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    raise SystemExit(main(sys.argv[1:]))
