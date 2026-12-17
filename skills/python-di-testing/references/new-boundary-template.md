# Yeni dış sınır şablonu (Protocol + adapter + fake + testler)

SKILL.md kural 38'in tam metni. Yeni, **değiştirilebilir veya davranışı etkileyen** bir dış bağımlılık
eklerken (kural 8) bu dosyadaki parçaların **hepsi** yazılır, bu sırayla. Küçük, deterministik bir yardımcı
için şablon kullanılmaz; doğrudan çağrılır.

Aşağıdaki örnek **temsilîdir**: `MaterialLimits` portu, vendor'daki `vendor_lib.LimitTable` sınıfını sarar.
`prod_sim/vendor_lib.py` içinde böyle bir sınıf yok; gerçek bir sınır eklerken isimleri değiştir, yapıyı koru.
Hazır, çalışan örnek: `InputFileValidator` / `VendorInputFileValidator` / `FakeInputFileValidator`.

## 0. Önce karar ver (kod yazmadan)

| Soru | Örnek cevap |
|---|---|
| Port hangi işi yapıyor, bizim isimlerimizle? | `max_temperature(material) -> float` |
| Hangi vendor hataları var, item mı batch mı? (README §5.1 tablosuna ekle) | `vendor_lib.NotFound` → item; `vendor_lib.ServiceUnavailable` → batch |
| Fake'in basit kuralı ne? | Sözlükteki malzeme için sabit limit |
| Prod-only mu? | Evet → adapter `app.py`'de |

## 1. Port + hata tipleri (`input_file_job.py`, sınır bölümü)

```python
class UnknownMaterialError(RuntimeError):
    """[item] Vendor bu malzemeyi tanımıyor."""


class LimitsUnavailableError(BatchError):
    """[batch] Limit servisine hiç ulaşılamıyor."""


class MaterialLimits(Protocol):
    """SİZİN arayüzünüz. Gerçeği app.py'de, testte FakeMaterialLimits."""

    def max_temperature(self, material: str) -> float:
        """Bilinmeyen malzemede UnknownMaterialError, servis yoksa LimitsUnavailableError."""
        ...
```

Kontrol katmanı item hatasını yakalayıp `FAILED` kaydeder (`process_input_file`'daki `except` listesine eklenir);
`BatchError` alt sınıfı olduğu için batch hatası otomatik olarak işi durdurur.

## 2. Adapter (`app.py`, prod-only)

```python
class VendorMaterialLimits(MaterialLimits):
    """vendor_lib.LimitTable'a dokunan TEK yer. İş kuralı yok, except Exception yok."""

    def __init__(self, table: vendor_lib.LimitTable | None = None) -> None:
        self._table = table or vendor_lib.LimitTable()

    def max_temperature(self, material: str) -> float:
        try:
            limit: float = self._table.lookup(material)
        except vendor_lib.NotFound as exc:
            raise UnknownMaterialError(str(exc)) from exc
        except vendor_lib.ServiceUnavailable as exc:
            raise LimitsUnavailableError(str(exc)) from exc
        return limit
```

`create_job()` içinde bağla: `InputFileJob(VendorInputFileValidator(), VendorMaterialLimits())`.

## 3. Fake (`tests/fakes.py`)

```python
class FakeMaterialLimits(MaterialLimits):
    LIMITS = {"steel": 250.0, "aluminium": 150.0}  # gerçeğin basit, ÇALIŞAN hâli

    def __init__(
        self, answers: Mapping[str, float | Exception] | None = None, *, online: bool = True
    ) -> None:
        self._answers = dict(answers or {})
        self._online = online

    def max_temperature(self, material: str) -> float:
        if not self._online:
            raise LimitsUnavailableError("limit service unreachable")
        answer = self._answers.get(material)
        if isinstance(answer, Exception):
            raise answer
        if answer is not None:
            return answer
        if material not in self.LIMITS:
            raise UnknownMaterialError(material)
        return self.LIMITS[material]
```

## 4. Contract testleri (`tests/contract/test_material_limits_contract.py`)

```python
@pytest.fixture(params=["fake", pytest.param("vendor", marks=pytest.mark.prod)])
def limits(request: pytest.FixtureRequest) -> MaterialLimits:
    if request.param == "fake":
        return FakeMaterialLimits()
    pytest.importorskip("vendor_lib", reason="vendor_lib sadece prod'da kurulu")
    from app import VendorMaterialLimits

    return VendorMaterialLimits()


@pytest.mark.parametrize(
    ("material", "expected"), [("steel", 250.0), ("aluminium", 150.0)], ids=["celik", "aluminyum"]
)
def test_known_material_limit(limits: MaterialLimits, material: str, expected: float) -> None:
    assert limits.max_temperature(material) == expected


def test_unknown_material_is_item_error(limits: MaterialLimits) -> None:
    with pytest.raises(UnknownMaterialError):
        limits.max_temperature("unobtainium")
```

Servis yokken davranış (`online=False` ↔ `ServiceUnavailable`) için de bir contract testi yaz
(mevcut örnek: `tests/contract/test_contracts.py`, offline fixture).

## 5. Adapter etkileşim testleri (aynı dosya, `prod`) — üç parça

```python
@pytest.mark.prod
def test_adapter_calls_lookup_with_material() -> None:
    vendor_lib = pytest.importorskip("vendor_lib", reason="vendor_lib sadece prod'da kurulu")
    from app import VendorMaterialLimits

    table = create_autospec(vendor_lib.LimitTable, instance=True, spec_set=True)
    VendorMaterialLimits(table).max_temperature("steel")

    table.lookup.assert_called_once_with("steel")  # dönüş değeri kontrol EDİLMEZ (mock echo yasak)
```

Ayrıca: (b) her bilinen vendor hatası doğru tipe çevriliyor (`parametrize`, `side_effect`),
(c) `TypeError` **çevrilmeden** yukarı çıkıyor.

## 6. Unit testler (`tests/unit/`)

- Yeni karar saf fonksiyondaysa (ör. `decide_status(values, is_valid, max_temp)`): `test_input_file_core.py`'de
  `parametrize` + sınır değerler, double yok.
- `process_input_file`: fake ile; bilinmeyen malzeme → `FAILED` kaydedildi; `online=False` → batch hatası
  **yutulmadı** (`pytest.raises(LimitsUnavailableError)`).

## 7. Integration testi (`tests/integration/`)

Mevcut karışık batch fixture'ına bir dosya ekle: bilinmeyen malzemeli dosya `FAILED`, sonraki dosyalar işlenmeye
devam ediyor; limit servisi döngü ortasında düşerse iş duruyor ve sonraki dosyalara dokunulmuyor.

## 8. Bitirmeden

- README §5.1 tablosu, §5 mimari diyagramı ve §7 tablosu güncellendi.
- mypy override gerekiyorsa sadece o vendor modülü için.
- `references/done-checklist.md` geçti.
