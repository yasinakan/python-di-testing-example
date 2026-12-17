"""SİMÜLASYON: sadece prod'da kurulu olan 3rd party kütüphanenin yerine geçer.

Gerçek projede bu dosya OLMAZ. Prod yolunu (app.py + `prod` testleri) dev makinesinde
denemek için var:  PYTHONPATH=prod_sim uv run pytest -m prod --no-cov
API'sini değiştiremediğinizi varsayın (isimler bilerek bizim port'umuzdan farklı).
"""

from __future__ import annotations


class CheckError(Exception):
    pass


class InputFileChecker:
    MIN_TEMP, MAX_TEMP, MAX_PRESSURE = 100.0, 250.0, 10.0

    def check(self, temperature: float, pressure: float) -> bool:
        if pressure < 0:
            raise CheckError(f"negative pressure: {pressure}")
        return self.MIN_TEMP <= temperature <= self.MAX_TEMP and pressure <= self.MAX_PRESSURE
