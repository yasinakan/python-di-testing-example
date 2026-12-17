---
name: python-di-testing
description: Bu depoda yeni özellik, yeni 3rd party çağrısı veya test eklerken kullan. Frozen dataclass + saf fonksiyon + Protocol/adapter + girdiye göre cevap veren fake yapısını, unit/contract/entegrasyon testlerini ve prod-only kütüphane için importorskip kurallarını uygular.
---

# Python DI + test yapısı (bu depo için kurallar)

Her kuralın **nedeni** `README.md`'de (bölüm numaraları parantez içinde). Kurallar zorunludur;
bir kuralı çiğnemen gerekiyorsa önce kullanıcıya sor.

## Fonksiyon mu, sınıf mı (README §4)
1. **Veri** → `@dataclass(frozen=True)` (veya `Enum`), davranışsız. Değiştirme; yeni nesne üret.
2. **Algoritma / iş kuralı** → modül seviyesinde **saf, durumsuz fonksiyon**. I/O yok, global durum yok.
3. **Sınıf sadece** şunlar için: Protocol + adapter + fake (sınırlar) ve bağımlılıkları constructor'dan alan
   ince kontrol sınıfı (`InputFileJob`). Algoritmalar için sınıf hiyerarşisi kurma.
4. Gerçek nesneler sadece `app.create_job()` içinde bağlanır. DI container kullanma.

## Sınırlar ve hatalar (README §5, §8)
5. Her dış bağımlılık için **kendi** `typing.Protocol`'ünü ve **kendi** exception tipini tanımla.
6. Adapter: sadece vendor çağrısı + isim çevirisi + vendor hatalarını **bizim** exception'a çevirme. İş mantığı yok.
   Adapter ve fake, Protocol'ü **açıkça miras alır** (`class X(Port):`).
7. Kontrol katmanı sadece **bizim** exception tiplerimizi ve `OSError`'ı yakalar; `except Exception` sadece adapter'da.
8. Toplu işte bir öğenin hatası **kaydedilir** (`Outcome.FAILED` + neden) ve döngü **devam eder**.
9. Dosya yerinde güncellenecekse `write_atomically` (geçici dosya + `os.replace`). İşlem idempotent olmalı.
10. Prod-only kütüphaneyi (`vendor_lib`) import eden kod **yalnızca `app.py`'de**. Başka modül import etmez.
    `pyproject.toml`'da `[[tool.mypy.overrides]] ignore_missing_imports = true`; vendor değerini tipli değişkene atayıp döndür.

## Fake kuralları (README §6)
11. Fake'ler **elle yazılır**, `tests/fakes.py`'de durur ve **girdiye göre cevap verir**:
    varsayılan olarak gerçeğin basit çalışan kuralı + belirli girdiler için `answers={girdi: sonuç | Exception}`.
    Örnek: XML parser fake'i, verilen XML girdisi için ona karşılık gelen sonucu döner.
12. **gMock tarzı test başına beklenti yazma** (`MagicMock` + `return_value` + `assert_called_*`).
    Testler sonuca ve duruma bakar (rapor, diskteki dosya içeriği).
13. `unittest.mock` **sadece** 3rd party sınırında, adapter başına **bir** test için ve **her zaman**
    `create_autospec(VendorSınıfı, instance=True)` ile.

## Test türleri ve yerleri (README §7)
14. Saf fonksiyonlar → `tests/unit/test_*_core.py`, double yok, `parametrize` ile sınır değerler + hatalı girdi.
    Değişmez kural varsa Hypothesis.
15. Tek öğe işleme (ör. `process_input_file`) → `tests/unit/`, fake ile, dosya yok.
16. Her port için **contract testleri** → `tests/contract/`. Fixture:
    `params=["fake", pytest.param("vendor", marks=pytest.mark.prod)]`; vendor tarafında önce
    `pytest.importorskip("vendor_lib", reason="vendor_lib sadece prod'da kurulu")`, sonra `from app import ...`.
    Fake'e yeni davranış eklerken **önce** contract testini yaz.
17. Entegrasyon → `tests/integration/`, modülde `pytestmark = pytest.mark.integration`, gerçek dosyalar `tmp_path`'te,
    doğrulayıcı fake. Mutlaka: döngü ortasında hata (sonraki öğeler işlenmeli), sadece değişen dosyaların yazıldığı
    (diğerleri bayt bayt aynı), ikinci koşunun hiçbir şey değiştirmediği. Az sayıda tut.
    Gerçek kütüphaneyle uçtan uca test `prod` marker'ı alır.
18. Sistem seviyesi test **yazma**: Robot Framework ile ayrıca yapılıyor.
19. Yeni marker gerekirse `pyproject.toml` → `[tool.pytest] markers`'a ekle (`strict = true` kayıtsız marker'ı reddeder).
20. Ortak test verisi `tests/xml_samples.py` gibi yardımcı modüllerde durur (`pythonpath` içinde `tests` var).

## Yeni özellik eklerken sıra (README §9)
1. Veri (frozen dataclass) → 2. saf fonksiyon + unit test →
3. yeni dış bağımlılık varsa: Protocol + kendi exception → adapter (prod-only ise `app.py`) → fake → contract → tek autospec testi →
4. kontrol katmanına constructor injection + fake ile unit test → 5. `app.create_job()` →
6. dosya/döngü davranışı değiştiyse entegrasyon testi → 7. doğrula (hepsi geçmeden bitmiş sayma):
   ```bash
   uv run pytest            # coverage %100 (branch) zorunlu, prod testleri dev'de SKIPPED
   uv run mypy              # strict
   uv run ruff check && uv run ruff format --check
   PYTHONPATH=prod_sim uv run pytest -m prod --no-cov   # prod yolu (simülasyon)
   ```

## Yapma
- `@patch`'i birinci yöntem olarak kullanma; `prod_sim/`'e üretim kodu koyma (sadece simülasyon);
  testleri geçirmek için test atlama, coverage eşiğini düşürme ya da `# pragma: no cover` ekleme.
