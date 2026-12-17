"""Elle yazılmış, GİRDİYE GÖRE cevap veren fake'ler (gMock tarzı beklenti yok).

Fake, gerçeğin basit ama ÇALIŞAN kopyasıdır. İki kullanım:
  1. Varsayılan: gerçek kütüphanenin kuralının basit hâli (contract testler aynı olduğunu kanıtlar).
  2. `answers`: belirli girdi için belirli cevap ya da exception (senaryo kurmak için;
     ör. döngünün ortasındaki input file'da hata). Kim çağırdı / kaç kez diye beklenti YAZILMAZ.
Unit ve entegrasyon testleri aynı fake'i kullanır:  from fakes import ...
"""

from __future__ import annotations

from collections.abc import Mapping

from input_file_job import InputFileValidator, ValidatorError, ValidatorUnavailableError

Answer = bool | Exception


class FakeInputFileValidator(InputFileValidator):  # açık miras → mypy uyumu doğrular
    MIN_TEMP, MAX_TEMP, MAX_PRESSURE = 100.0, 250.0, 10.0

    def __init__(
        self, answers: Mapping[tuple[float, float], Answer] | None = None, *, online: bool = True
    ) -> None:
        self._answers = dict(answers or {})
        self._online = online  # False: gerçek kütüphanenin servise ulaşamaması gibi davranır

    def is_valid(self, temperature: float, pressure: float) -> bool:
        if not self._online:
            raise ValidatorUnavailableError("license server unreachable")
        answer = self._answers.get((temperature, pressure))
        if isinstance(answer, Exception):
            raise answer
        if answer is not None:
            return answer
        if pressure < 0:
            raise ValidatorError(f"negative pressure: {pressure}")
        return self.MIN_TEMP <= temperature <= self.MAX_TEMP and pressure <= self.MAX_PRESSURE
