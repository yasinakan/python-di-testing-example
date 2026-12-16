"""Tek dosyada: kontrolünüzde OLMAYAN, bool dönen dış bağımlılık + testler.

Katmanlar:
  1. Functional core   : saf karar fonksiyonu, test double gerektirmez
  2. Port (Protocol)   : SİZİN arayüzünüz
  3. Adapter           : 3rd party'ye dokunan tek yer
  4. Imperative shell  : I/O'yu yapar, kararı çekirdeğe bırakır
  5. Factory           : gerçek nesneleri bağlar

Çalıştırma:  python backup_job.py
Test:        pytest -q backup_job.py
Tip kontrol: mypy --strict backup_job.py

Detaylar için README.md'ye bakın.
"""
from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Protocol
from unittest.mock import create_autospec

import pytest


# ================================================================ 3RD PARTY (SİMÜLASYON)
# Gerçek projede bu bölüm OLMAZ; yerine şu satır olur:
#     from vendor_lib import DiskChecker
# Bu sınıfı değiştiremediğinizi varsayın.
class DiskChecker:
    def check(self, path: str, mb: int) -> bool:
        return shutil.disk_usage(path).free >= mb * 1024 * 1024


# ================================================================ 1. FUNCTIONAL CORE
REQUIRED_MB = 500
STARTED = "STARTED"
SKIPPED = "SKIPPED: not enough disk space"


def decide(has_space: bool) -> str:
    """Saf fonksiyon: I/O yok, yan etki yok. İş kuralları burada büyür."""
    return STARTED if has_space else SKIPPED


# ================================================================ 2. PORT
class SpaceChecker(Protocol):
    """SİZİN arayüzünüz: sizin isimleriniz, sizin imzanız."""

    def has_free_space(self, path: str, required_mb: int) -> bool: ...


# ================================================================ 3. ADAPTER
class VendorSpaceChecker(SpaceChecker):  # açık miras → mypy uyumu doğrular
    """3rd party kütüphaneye dokunan TEK yer. İçinde mantık yok."""

    def __init__(self, checker: DiskChecker | None = None) -> None:
        self._checker = checker or DiskChecker()

    def has_free_space(self, path: str, required_mb: int) -> bool:
        return self._checker.check(path, required_mb)


# ================================================================ 4. IMPERATIVE SHELL
class BackupJob:
    """Sadece I/O'yu yapar ve kararı çekirdeğe bırakır. İçinde if yok."""

    def __init__(self, disk: SpaceChecker) -> None:
        self._disk = disk

    def run(self, target: str) -> str:
        return decide(self._disk.has_free_space(target, REQUIRED_MB))


# ================================================================ 5. FACTORY
def create_job() -> BackupJob:
    return BackupJob(VendorSpaceChecker())


if __name__ == "__main__":
    print(create_job().run("."))


# ################################################################ TESTLER
# ================================================================ FAKE
class FakeSpaceChecker(SpaceChecker):  # açık miras → mypy uyumu doğrular
    """In-memory fake. Contract testlerle gerçek adapter'a karşı doğrulanır."""

    def __init__(self, free_mb: int) -> None:
        self.free_mb = free_mb
        self.calls: list[tuple[str, int]] = []

    def has_free_space(self, path: str, required_mb: int) -> bool:
        self.calls.append((path, required_mb))
        return self.free_mb >= required_mb


# ================================================================ A. ÇEKİRDEK: double yok
@pytest.mark.parametrize("has_space, expected", [(True, STARTED), (False, SKIPPED)])
def test_decide(has_space: bool, expected: str) -> None:
    assert decide(has_space) == expected


# ================================================================ B. KABUK: fake ile
@pytest.mark.parametrize(
    "free_mb, expected",
    [(REQUIRED_MB, STARTED), (REQUIRED_MB - 1, SKIPPED)],
)
def test_job_uses_disk_result(free_mb: int, expected: str) -> None:
    disk = FakeSpaceChecker(free_mb)

    assert BackupJob(disk).run("/backup") == expected
    assert disk.calls == [("/backup", REQUIRED_MB)]


# ================================================================ C. CONTRACT: fake == gerçek
# Aynı testler hem fake'e hem gerçek adapter'a karşı çalışır.
# Fake gerçeğinden uzaklaşırsa burada kırılır ("verified fake").
IMPOSSIBLE_MB = 10**12  # ~1 EB


@pytest.fixture(params=["fake", "vendor"])
def checker_and_path(
    request: pytest.FixtureRequest, tmp_path: Path
) -> Iterator[tuple[SpaceChecker, str]]:
    impl: SpaceChecker
    if request.param == "fake":
        impl = FakeSpaceChecker(free_mb=1_000)
    else:
        impl = VendorSpaceChecker()  # gerçek kütüphane, gerçek klasör
    yield impl, str(tmp_path)


def test_contract_zero_requirement_is_always_satisfied(
    checker_and_path: tuple[SpaceChecker, str],
) -> None:
    checker, path = checker_and_path
    assert checker.has_free_space(path, 0) is True


def test_contract_impossible_requirement_is_never_satisfied(
    checker_and_path: tuple[SpaceChecker, str],
) -> None:
    checker, path = checker_and_path
    assert checker.has_free_space(path, IMPOSSIBLE_MB) is False


# ================================================================ D. ADAPTER SINIRI: autospec
@pytest.mark.parametrize("vendor_result", [True, False])
def test_adapter_delegates_to_vendor(vendor_result: bool) -> None:
    # 3rd party sınıftan autospec: kütüphanenin API'si değişirse bu test kırılır
    vendor = create_autospec(DiskChecker, instance=True)
    vendor.check.return_value = vendor_result

    result = VendorSpaceChecker(vendor).has_free_space("/x", 500)

    assert result is vendor_result
    vendor.check.assert_called_once_with("/x", 500)
