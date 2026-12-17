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


class InputFileError(ValueError):
    """InputFile XML'i okunamadı veya eksik/geçersiz alan var."""


class ValidatorError(RuntimeError):
    """Doğrulayıcı (3rd party) bu input file için hata verdi.

    Adapter vendor hatasını buna çevirir.
    """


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
        """Hata durumunda ValidatorError fırlatır."""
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


def write_atomically(path: Path, text: str) -> None:
    """Önce geçici dosyaya yaz, sonra tek adımda değiştir: yarım yazılmış input file kalmaz."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


class InputFileJob:
    """Döngü + dosya I/O. Kararları saf fonksiyonlara, doğrulamayı enjekte edilen port'a bırakır."""

    def __init__(self, validator: InputFileValidator) -> None:
        self._validator = validator

    def run(self, paths: Iterable[Path]) -> list[InputFileResult]:
        return [
            self._run_one(path) for path in paths
        ]  # bir input file'ın hatası diğerlerini durdurmaz

    def _run_one(self, path: Path) -> InputFileResult:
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
    """Klasördeki *.xml dosyaları, deterministik sırada."""
    return sorted(directory.glob("*.xml"))
