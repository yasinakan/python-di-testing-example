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

Çıktılar: rapor (stdout) + çıkış kodu = sözleşme (Robot Framework bunlara bakar).
Log (logging, stderr) = teşhis; her input file için tek satır, formatı sözleşme DEĞİLDİR.

Bu modül prod-only `vendor_lib`'i İMPORT ETMEZ; dev'de ve testlerde her zaman yüklenir.
Gerçek adapter + factory + CLI: app.py. Detaylar: README.md.
"""

from __future__ import annotations

import logging
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol
from xml.parsers import expat

logger = logging.getLogger(__name__)  # yapılandırma (handler/format) SADECE app.py'de

# ================================================================ 1. DATA (frozen dataclass)
APPROVED = "approved"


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
# XML kuralları (README §5.3):
# - Parser: sadece stdlib ElementTree (ek bağımlılık yok). DOCTYPE/entity tanımı içeren dosya
#   reddedilir (input file'ların DTD'ye ihtiyacı yok; billion laughs/XXE kapıları kapalı).
# - Encoding: sadece UTF-8 (BOM'lu veya BOM'suz). Bayt → metin çevirisi decode_input_file'da.
# - Yazarken: kökten önceki her şey (BOM, XML bildirimi, yorumlar) ve kökten sonraki her şey
#   AYNEN korunur; satır sonu stili (CRLF/LF) korunur. Kökün içi ElementTree ile yeniden
#   yazılır: yorumlar ve metinler korunur, ama tırnak stili, `<a></a>` → `<a />`, entity/
#   karakter referansları gibi biçim detayları normalize edilebilir.
_DECLARED_ENCODING = re.compile(r"""\A\ufeff?<\?xml[^>]*?encoding\s*=\s*["']([^"']+)["']""")
_PROLOG = re.compile(r"\ufeff?(?:\s+|<\?.*?\?>|<!--.*?-->)*", re.DOTALL)


def decode_input_file(data: bytes) -> str:
    """Dosya baytlarını metne çevirir. UTF-8 değilse InputFileError (item hatası).

    BOM metinde kalır ve set_status onu korur. Satır sonları çevrilmez (read_text'in aksine).
    """
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputFileError(f"not UTF-8: {exc.reason} at byte {exc.start}") from exc
    declared = _DECLARED_ENCODING.match(text)
    if declared and declared.group(1).lower().replace("_", "-") not in ("utf-8", "utf8"):
        raise InputFileError(f"unsupported encoding: {declared.group(1)} (only UTF-8)")
    return text


class _ForbiddenXMLError(ValueError):
    """Ön kontrol handler'larından fırlatılır; _parse_root bunu InputFileError'a çevirir."""


def _forbid_doctype(name: str, *_: object) -> None:
    raise _ForbiddenXMLError(f"DOCTYPE {name!r} is not allowed")


def _reject_dtd(xml: str) -> None:
    """DTD/entity yasağı, sadece stdlib ile (defusedxml'in forbid_dtd'sinin karşılığı).

    Gerçek bir DOCTYPE metinde mutlaka `<!DOCTYPE` olarak geçer; yoksa hiçbir maliyet yok.
    Geçiyorsa (yorumun içinde de olabilir) ayrı bir expat parser'ı karar verir: DOCTYPE'ı gördüğü
    anda, entity'ler açılmadan ÖNCE handler çağrılır ve fırlatılan exception ayrıştırmayı durdurur.
    Entity tanımı sadece DOCTYPE içinde yapılabildiği için bu tek kilit entity'leri de kapatır.
    (ElementTree'nin C parser'ı expat handler'larına erişim vermez; bu yüzden ayrı ön kontrol.)
    """
    if "<!DOCTYPE" not in xml:
        return
    checker = expat.ParserCreate()
    checker.StartDoctypeDeclHandler = _forbid_doctype
    try:
        checker.Parse(xml, True)
    except expat.ExpatError as exc:
        raise InputFileError(f"invalid XML: {exc}") from exc


def _parse_root(xml: str) -> ET.Element:
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))  # iç yorumlar korunur
    try:
        _reject_dtd(xml)
        return ET.fromstring(xml, parser=parser)
    except ET.ParseError as exc:
        raise InputFileError(f"invalid XML: {exc}") from exc
    except _ForbiddenXMLError as exc:
        raise InputFileError(f"forbidden XML construct: {exc}") from exc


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
    """<status> metni değiştirilmiş yeni XML metni.

    Kökten önceki/sonraki metin aynen, satır sonu stili korunur (kurallar: yukarıdaki not).
    """
    # Bilerek ikinci parse (parse_input_file de parse etti): profil okuma örneği, README §7.2
    root = _parse_root(xml)
    status = root.find("status")
    if status is None:
        raise InputFileError("missing <status>")
    status.text = new_status
    prolog_match = _PROLOG.match(xml)
    assert prolog_match is not None  # desen boş eşleşmeye izin verir, match hep başarılı
    prolog = prolog_match.group(0)
    # Parse başarılı ve <status> çocuğu var → kök kapanış etiketiyle biter.
    root_end = xml.index(">", xml.rindex(f"</{root.tag}")) + 1
    body = ET.tostring(root, encoding="unicode")  # parser satır sonlarını \n'e çevirmiştir
    if "\r\n" in xml:
        body = body.replace("\n", "\r\n")
    return prolog + body + xml[root_end:]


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
                result = self._run_one(path)
            except BatchError as exc:
                logger.error("batch aborted after %d input files: %s", len(results), exc)
                raise BatchAbortedError(exc, results) from exc
            _log_result(result)
            results.append(result)
        return results

    def _run_one(self, path: Path) -> InputFileResult:
        # Politika: okunamayan/yazılamayan (OSError) ya da UTF-8 olmayan (InputFileError) tek
        # dosya item hatasıdır, diğerleri etkilenmez.
        try:
            xml = decode_input_file(path.read_bytes())
            result, new_xml = process_input_file(str(path), xml, self._validator)
            if new_xml is not None:
                write_atomically(path, new_xml)
        except (OSError, InputFileError) as exc:
            return InputFileResult(str(path), Outcome.FAILED, f"{type(exc).__name__}: {exc}")
        return result


def _log_result(result: InputFileResult) -> None:
    """Her input file için TEK yapılandırılmış log satırı. FAILED → WARNING, diğerleri INFO.

    `extra` alanları log toplayıcıda (JSON formatter vb.) filtrelemek için; testler caplog
    ile bunlara bakar, mesaj metnine değil.
    """
    level = logging.WARNING if result.outcome is Outcome.FAILED else logging.INFO
    logger.log(
        level,
        "input_file outcome=%s path=%s detail=%s",
        result.outcome.value,
        result.path,
        result.detail,
        extra={"input_file": result.path, "outcome": result.outcome.value},
    )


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
    """Raporu stdout'a basar, çıkış kodunu döner. app.main sadece argv + gerçek job verir.

    `print` burada bilerek kullanılır: rapor programın ÇIKTISIDIR (Robot'un okuduğu sözleşme),
    log değildir. Teşhis bilgisi logger ile gider.
    """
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
