"""XML input file'ları toplu işleyen, test edilebilir script.

Akış (her input file için, döngüde):
  XML oku → değerleri çıkar → 3rd party doğrulayıcıyı çağır (True/False)
  → sonuca göre <status> değerini değiştir → dosyayı yerinde yaz
  → sonucu kaydet: CHANGED / UNCHANGED / FAILED.
  Hata olursa kaydet ve SONRAKİ input file ile devam et.
Sonunda özet rapor: değişen, değişmeyen, hata alan.

Yapı (DCI'dan esinlenerek):
  DATA        : frozen dataclass'lar (InputFileValues, InputFileResult, Summary), davranışsız
  ALGORİTMA   : saf, durumsuz fonksiyonlar (functional core), double gerekmez
  SINIR       : Protocol (InputFileValidator) + adapter; sınıf SADECE sınırlarda
  KONTROL     : InputFileJob (imperative shell), bağımlılıkları constructor'dan alır,
                döngü + dosya I/O

Bu modül prod-only `vendor_lib`'i İMPORT ETMEZ; dev'de ve testlerde her zaman yüklenir.
Gerçek adapter + factory + CLI: app.py. Detaylar: README.md.
"""

from __future__ import annotations

import os
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol

# ================================================================ 1. DATA (frozen dataclass)
APPROVED = "approved"
XML_DECLARATION = '<?xml version="1.0" encoding="utf-8"?>\n'


class Outcome(Enum):
    CHANGED = "CHANGED"
    UNCHANGED = "UNCHANGED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class InputFileValues:
    """XML'den çıkarılan değerler."""

    name: str
    temperature: float
    pressure: float
    status: str


@dataclass(frozen=True)
class InputFileResult:
    """Bir input file için ne oldu: hangi dosya, değişti mi, neden."""

    path: str
    outcome: Outcome
    detail: str


@dataclass(frozen=True)
class Summary:
    changed: tuple[str, ...]
    unchanged: tuple[str, ...]
    failed: tuple[str, ...]


# ---------------------------------------------------------------- hata türleri
# ITEM seviyesi (kurtarılabilir): o input file FAILED olarak kaydedilir, döngü devam eder.
# BATCH seviyesi (ölümcül): devam etmek anlamsız; iş durur, o ana kadarki sonuçlar raporlanır.
# Bunların dışındaki her exception (TypeError, AttributeError ...) programlama hatasıdır:
# yakalanmaz.


class InputFileError(ValueError):
    """[item] Input file XML'i geçersiz ya da eksik/geçersiz alan var."""


class ValidatorError(RuntimeError):
    """[item] Doğrulayıcı bu input file'ın değerlerini reddetti.

    Adapter, bilinen vendor hatasını buna çevirir.
    """


class BatchError(RuntimeError):
    """[batch] İşin tamamını durduran hata."""


class InputDirectoryError(BatchError):
    """[batch] Input klasörü yok ya da klasör değil (eksik konfigürasyon gibi)."""


class ValidatorUnavailableError(BatchError):
    """[batch] Doğrulayıcıya hiç ulaşılamıyor (ör. lisans/servis bağlantısı koptu)."""


class BatchAbortedError(BatchError):
    """Döngü ortasında BatchError oldu. O ana kadar tamamlanan sonuçları taşır."""

    def __init__(self, cause: BatchError, completed: Sequence[InputFileResult]) -> None:
        super().__init__(f"{cause} (stopped after {len(completed)} input files)")
        self.cause = cause
        self.completed = tuple(completed)


# ============================================================ 2. ALGORİTMALAR (saf fonksiyonlar)
def _parse_root(xml: str) -> ET.Element:
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))  # yorumlar korunur
    try:
        return ET.fromstring(xml, parser=parser)
    except ET.ParseError as exc:
        raise InputFileError(f"invalid XML: {exc}") from exc


def _required_text(root: ET.Element, tag: str) -> str:
    element = root.find(tag)
    if element is None or element.text is None or not element.text.strip():
        raise InputFileError(f"missing <{tag}>")
    return element.text.strip()


def _number(root: ET.Element, tag: str) -> float:
    text = _required_text(root, tag)
    try:
        return float(text)
    except ValueError as exc:
        raise InputFileError(f"<{tag}> is not a number: {text!r}") from exc


def parse_input_file(xml: str) -> InputFileValues:
    """XML metninden değerleri çıkarır. Geçersizse InputFileError."""
    root = _parse_root(xml)
    return InputFileValues(
        name=root.get("name", ""),
        temperature=_number(root, "temperature"),
        pressure=_number(root, "pressure"),
        status=_required_text(root, "status"),
    )


def decide_status(values: InputFileValues, is_valid: bool) -> str | None:
    """Yeni status değeri; değişiklik gerekmiyorsa None.

    İdempotent: aynı input file ikinci kez işlenirse hiçbir şey değişmez.
    """
    if is_valid and values.status != APPROVED:
        return APPROVED
    return None


def set_status(xml: str, new_status: str) -> str:
    """<status> metni değiştirilmiş yeni XML metni. Diğer her şey (yorumlar dahil) korunur."""
    root = _parse_root(xml)
    status = root.find("status")
    if status is None:
        raise InputFileError("missing <status>")
    status.text = new_status
    body = ET.tostring(root, encoding="unicode")
    prefix = XML_DECLARATION if xml.lstrip().startswith("<?xml") else ""
    return prefix + body + ("\n" if xml.endswith("\n") else "")


def summarize(results: Sequence[InputFileResult]) -> Summary:
    def paths(outcome: Outcome) -> tuple[str, ...]:
        return tuple(r.path for r in results if r.outcome is outcome)

    return Summary(paths(Outcome.CHANGED), paths(Outcome.UNCHANGED), paths(Outcome.FAILED))


def render_report(results: Sequence[InputFileResult]) -> str:
    s = summarize(results)
    lines = [f"{r.outcome.value}\t{r.path}\t{r.detail}" for r in results]
    lines.append(
        f"TOTAL\tchanged={len(s.changed)}\tunchanged={len(s.unchanged)}\tfailed={len(s.failed)}"
    )
    return "\n".join(lines) + "\n"


# ================================================================ 3. SINIR: Protocol (port)
class InputFileValidator(Protocol):
    """SİZİN arayüzünüz. Gerçeği prod-only vendor_lib (app.py), testte FakeInputFileValidator."""

    def is_valid(self, temperature: float, pressure: float) -> bool:
        """Değerler reddedilirse ValidatorError, servise ulaşılamazsa ValidatorUnavailableError."""
        ...


# ================================================================ 4. KONTROL (imperative shell)
def process_input_file(
    path: str, xml: str, validator: InputFileValidator
) -> tuple[InputFileResult, str | None]:
    """Tek input file: (sonuç, yazılacak yeni XML veya None). Dosyaya dokunmaz."""
    try:
        values = parse_input_file(xml)
        is_valid = validator.is_valid(values.temperature, values.pressure)
    except (InputFileError, ValidatorError) as exc:
        return InputFileResult(path, Outcome.FAILED, f"{type(exc).__name__}: {exc}"), None
    new_status = decide_status(values, is_valid)
    if new_status is None:
        return InputFileResult(
            path, Outcome.UNCHANGED, f"valid={is_valid} status={values.status}"
        ), None
    detail = f"status: {values.status} -> {new_status}"
    return InputFileResult(path, Outcome.CHANGED, detail), set_status(xml, new_status)


def write_atomically(path: Path, text: str, *, fsync: bool = False) -> bool:
    """Dosyayı güvenle değiştirir. Yazdıysa True, içerik zaten aynıysa False (dosyaya dokunmaz).

    - Geçici dosya HEDEFLE AYNI klasörde oluşturulur: os.replace sadece aynı dosya
      sisteminde atomiktir.
    - Hata olursa geçici dosya silinir; hedef dosya ya eski ya yeni hâlindedir, asla yarım değil.
    - fsync=True: elektrik kesintisine karşı veriyi diske zorlar (yavaş, bu yüzden isteğe bağlı).
    """
    data = text.encode("utf-8")
    if path.is_file() and path.read_bytes() == data:
        return False
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as tmp:
            tmp.write(data)
            if fsync:
                tmp.flush()
                os.fsync(tmp.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return True


class InputFileJob:
    """Döngü + dosya I/O. Kararları saf fonksiyonlara, doğrulamayı enjekte edilen port'a bırakır."""

    def __init__(self, validator: InputFileValidator) -> None:
        self._validator = validator

    def run(self, paths: Iterable[Path]) -> list[InputFileResult]:
        """Item hataları kaydedilip devam edilir; BatchError olursa BatchAbortedError fırlatılır."""
        results: list[InputFileResult] = []
        for path in paths:
            try:
                results.append(self._run_one(path))
            except BatchError as exc:
                raise BatchAbortedError(exc, results) from exc
        return results

    def _run_one(self, path: Path) -> InputFileResult:
        # Politika: okunamayan/yazılamayan tek dosya (OSError) item hatasıdır, diğerleri etkilenmez.
        try:
            result, new_xml = process_input_file(
                str(path), path.read_text(encoding="utf-8"), self._validator
            )
            if new_xml is not None:
                write_atomically(path, new_xml)
        except OSError as exc:
            return InputFileResult(str(path), Outcome.FAILED, f"{type(exc).__name__}: {exc}")
        return result


def find_input_files(directory: Path) -> list[Path]:
    """Klasördeki *.xml dosyaları, deterministik sırada.

    Klasör yoksa InputDirectoryError (batch seviyesi).
    """
    if not directory.is_dir():
        raise InputDirectoryError(f"input directory not found: {directory}")
    return sorted(directory.glob("*.xml"))


# ============================================================ 5. CLI mantığı (dev'de test edilir)
EXIT_OK, EXIT_ITEMS_FAILED, EXIT_USAGE, EXIT_ABORTED = 0, 1, 2, 3


def run_cli(directory: Path, job: InputFileJob) -> int:
    """Raporu stdout'a basar, çıkış kodunu döner. app.main sadece argv + gerçek job verir."""
    try:
        results = job.run(find_input_files(directory))
    except BatchAbortedError as exc:
        print(render_report(exc.completed), end="")
        print(f"ABORTED: {exc}", file=sys.stderr)
        return EXIT_ABORTED
    except BatchError as exc:
        print(f"ABORTED: {exc}", file=sys.stderr)
        return EXIT_ABORTED
    print(render_report(results), end="")
    return EXIT_ITEMS_FAILED if summarize(results).failed else EXIT_OK
