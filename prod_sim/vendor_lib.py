"""SİMÜLASYON: sadece prod'da kurulu olan 3rd party kütüphanenin yerine geçer.

Gerçek projede bu dosya OLMAZ. Prod yolunu (app.py + `prod` testleri) dev makinesinde
denemek için var:  PYTHONPATH=prod_sim uv run pytest -m prod --no-cov
API'sini değiştiremediğinizi varsayın (isimler bilerek bizim port'umuzdan farklı).
"""

from __future__ import annotations


class CheckError(Exception):
    """Bu değerler kontrol edilemedi (girdiye özgü)."""


class ServiceUnavailable(Exception):
    """Lisans/servis bağlantısı yok (hiçbir çağrı çalışmaz)."""


class InputFileChecker:
    MIN_TEMP, MAX_TEMP, MAX_PRESSURE = 100.0, 250.0, 10.0

    def __init__(self, online: bool = True) -> None:
        self._online = online

    def check(self, temperature: float, pressure: float) -> bool:
        if not self._online:
            raise ServiceUnavailable("license server unreachable")
        if pressure < 0:
            raise CheckError(f"negative pressure: {pressure}")
        return self.MIN_TEMP <= temperature <= self.MAX_TEMP and pressure <= self.MAX_PRESSURE
