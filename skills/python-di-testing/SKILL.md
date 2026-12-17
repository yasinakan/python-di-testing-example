---
name: python-di-testing
description: Bu depoda yeni özellik, yeni 3rd party çağrısı veya test eklerken kullan. Frozen dataclass + saf fonksiyon + Protocol/adapter + girdiye göre cevap veren fake, item/batch hata politikası, unit/contract/entegrasyon testleri ve prod-only kütüphane için importorskip kurallarını uygular.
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

## Sınırlar (README §5, §8)
5. **Değiştirilebilir** (dev'de fake, prod'da gerçek) ya da **uygulamanın davranışını etkileyen** dış sistem sınırı için
   `typing.Protocol` tanımla. Küçük, deterministik bir yardımcı kütüphaneyi doğrudan çağır; sırf kural için soyutlama yazma.
6. Adapter: sadece vendor çağrısı + isim çevirisi + **bilinen** vendor exception'larının uygulama exception'larına çevirisi.
   İş mantığı yok. Adapter ve fake, Protocol'ü **açıkça miras alır** (`class X(Port):`).
7. Prod-only kütüphaneyi (`vendor_lib`) import eden kod **yalnızca `app.py`'de**. Başka modül import etmez.
   `pyproject.toml`'da `[[tool.mypy.overrides]] ignore_missing_imports = true`; vendor değerini tipli değişkene atayıp döndür.
   Test edilmesi gereken CLI mantığı (`run_cli`) dev'de yüklenen modülde durur; `app.main` sadece argv + gerçek job verir.

## Hata politikası (README §5.1)
8. **`except Exception` yazma** (adapter dahil): programlama hatalarını (`TypeError`, `AttributeError`) gizler.
   Sadece bilinen exception'ları yakala. Tüm vendor hatalarını normalize etmek gerçekten gerekiyorsa, nedenini yazarak bilinçli yap.
9. Her hata iki sınıftan birine girer; yeni hata eklerken önce README §5.1 tablosuna yaz:
   - **Item** (kurtarılabilir, tek öğeyi etkiler: bozuk XML, vendor o değeri reddetti, tek dosya okunamadı) →
     `Outcome.FAILED` + neden kaydet, döngü **devam eder**.
   - **Batch** (`BatchError` alt sınıfı; devam etmek anlamsız: input klasörü/konfigürasyon yok, vendor servisine ulaşılamıyor) →
     döngü **durur**, `BatchAbortedError` tamamlanan sonuçları taşır, CLI kısmi raporu basar ve `3` ile çıkar.
10. Kontrol katmanı item hatalarını ve tek dosya `OSError`'ını yakalar, `BatchError`'ı sarar, başka hiçbir şeyi yakalamaz.

## Dosya yazma (README §5.2)
11. Yerinde güncellemede `write_atomically`: geçici dosya **hedefle aynı klasörde**, hata olursa geçici dosya silinir,
    **içerik aynıysa dosyaya dokunulmaz**, `fsync` isteğe bağlı (varsayılan kapalı, yavaş).
12. Atomik yazma idempotency sağlamaz. Idempotency iş mantığında sağlanır (zaten doğru olan değişmez) ve
    **ayrı test edilir** (ikinci koşu hiçbir şeyi değiştirmez).

## Fake ve mock (README §6)
13. Fake'ler **elle yazılır**, `tests/fakes.py`'de durur ve **girdiye göre cevap verir**:
    varsayılan olarak gerçeğin basit çalışan kuralı + belirli girdiler için `answers={girdi: sonuç | Exception}`.
    Örnek: XML parser fake'i, verilen XML girdisi için ona karşılık gelen sonucu döner.
14. **Varsayılan: fake + sonuç/durum testi.** Testler sonuca bakar (rapor, diskteki dosya içeriği).
    gMock tarzı her testte beklenti kurma.
15. **Mock, etkileşimin kendisi önemliyse** kullanılır: vendor'a giden parametreler, hata eşlemesi, retry sayısı, çağrı sırası,
    hata durumunda hangi API'nin çağrıldığı. Mümkünse `create_autospec(VendorSınıfı, instance=True)` / `create_autospec(fonksiyon)`;
    sınıf olmayan API'lerde `Mock(spec=...)` ya da küçük elle yazılmış stub. Sonuçla doğrulanabilecek şeyi etkileşimle doğrulama.

## Test türleri ve yerleri (README §7)
16. Saf fonksiyonlar → `tests/unit/test_*_core.py`, double yok, `parametrize` ile sınır değerler + hatalı girdi.
    Değişmez kural varsa Hypothesis.
17. Tek öğe işleme (ör. `process_input_file`) → `tests/unit/`, fake ile, dosya yok.
    Batch ve programlama hatalarının **yutulmadığını** da test et.
18. Her port için **contract testleri** → `tests/contract/`. Fixture:
    `params=["fake", pytest.param("vendor", marks=pytest.mark.prod)]`; vendor tarafında önce
    `pytest.importorskip("vendor_lib", reason="vendor_lib sadece prod'da kurulu")`, sonra `from app import ...`.
    Fake'e yeni davranış eklerken **önce** contract testini yaz.
19. Entegrasyon → `tests/integration/`, modülde `pytestmark = pytest.mark.integration`, gerçek dosyalar `tmp_path`'te,
    doğrulayıcı fake. Mutlaka: döngü ortasında item hatası (sonraki öğeler işlenmeli), döngü ortasında batch hatası
    (durmalı, sonraki dosyalara dokunulmamalı), sadece değişen dosyaların yazıldığı (diğerleri bayt bayt aynı),
    ikinci koşunun hiçbir şey değiştirmediği, CLI çıkış kodları. Az sayıda tut.
    Gerçek kütüphaneyle uçtan uca test `prod` marker'ı alır.
20. Sistem seviyesi test **yazma**: Robot Framework ile ayrıca yapılıyor.
21. Yeni marker gerekirse `pyproject.toml` → `[tool.pytest] markers`'a ekle (`strict = true` kayıtsız marker'ı reddeder).
22. Ortak test verisi `tests/xml_samples.py` gibi yardımcı modüllerde durur (`pythonpath` içinde `tests` var).

## Yeni özellik eklerken sıra (README §9)
1. Veri (frozen dataclass) → 2. saf fonksiyon + unit test →
3. değiştirilebilir/davranışı etkileyen yeni sınır varsa: Protocol + hata eşlemesi (§5.1 tablosu: item mı batch mı) → adapter
   (prod-only ise `app.py`) → fake → contract → adapter için autospec etkileşim testleri (argüman, hata çevirisi, bilinmeyen hata çevrilmez) →
4. kontrol katmanına constructor injection + fake ile unit test → 5. `app.create_job()` →
6. dosya/döngü davranışı değiştiyse entegrasyon testi → 7. doğrula (hepsi geçmeden bitmiş sayma):
   ```bash
   uv run pytest            # coverage %100 (branch) zorunlu, prod testleri dev'de SKIPPED
   uv run mypy              # strict
   uv run ruff check && uv run ruff format --check
   PYTHONPATH=prod_sim uv run pytest -m prod --no-cov   # prod yolu (simülasyon)
   ```

## Coverage (README §10.1)
- Hedef %100 branch coverage, ama amaç **anlamlı davranışı** test etmek; sadece coverage için anlamsız test yazma.
- Test maliyeti kazancından büyükse (savunma kodu, platforma özgü kod, pratikte oluşturulamayan hata yolu)
  `# pragma: no cover  # <neden>` kullanılabilir. **Nedensiz pragma yasak.**

## Yapma
- `except Exception` yazma; `@patch`'i birinci yöntem olarak kullanma; `prod_sim/`'e üretim kodu koyma (sadece simülasyon);
  testleri geçirmek için test atlama ya da coverage eşiğini düşürme.
