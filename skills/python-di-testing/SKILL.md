---
name: python-di-testing
description: Bu depoda Python özellikleri, dış bağımlılıklar ve testler geliştirilirken kullan. Functional Core / Imperative Shell, ölçülü DI, Protocol/adapter, davranış odaklı fake, unit/contract/integration testleri ve gerçek vendor sınırlarının doğrulanması kurallarını uygular. Sistem seviyesi testler (Robot Framework) ve bu yapıyı kullanmayan, depo dışı script'ler için kullanma.
---

# Python DI + test yapısı (bu depo için kurallar)

Bu dosya, depodaki mimari ve test kararlarının AI coding agent tarafından tutarlı uygulanması için hazırlanmıştır. Kurallar varsayılan olarak zorunludur. Bir gereksinimle çelişiyorsa sessizce farklı bir mimari kurma; çelişkiyi ve etkisini açıklayıp kullanıcıya sor.

- Her kuralın **tam metni ve ayrıntısı**: [`references/rules.md`](references/rules.md) (aynı numaralar). Bir kuralı uygularken emin değilsen oradan oku.
- Ayrıntılı ek dosyalar: [`references/xml-rules.md`](references/xml-rules.md), [`references/new-boundary-template.md`](references/new-boundary-template.md), [`references/done-checklist.md`](references/done-checklist.md), [`references/diagnostics.md`](references/diagnostics.md). C++ geçmişi için depo kökündeki [`CPP_TO_PYTHON.md`](../../CPP_TO_PYTHON.md) (dil, test, araçlar, tuzaklar, ne zaman hangi komut; `references/cpp-to-python.md` sadece ona yönlendirir).
- Proje özelindeki **gerekçeler**: `README.md`. Yeni bir mimari karar eklendiğinde README, bu dosya ve `references/rules.md` birlikte güncellenir.

## Tasarım ve sorumluluklar (README §4)

1. **Veri** → `@dataclass(frozen=True)` / `Enum`, davranışsız. Değiştirme, yeni nesne üret.
2. **Algoritma** → modül seviyesinde saf, durumsuz fonksiyon; I/O, global durum, gizli side effect yok; parametre nesnelerini değiştirme.
3. **Sınıf** → sadece anlamlı sınırlar (`Protocol`, adapter, fake) ve constructor'dan bağımlılık alan ince kontrol sınıfları (`InputFileJob`). Algoritma için class/hiyerarşi kurma.
4. **KISS / YAGNI** → en basit tasarım. Somut problem çözmeyen katman, interface, factory, registry, pattern ekleme; basit `if`/fonksiyon yetiyorsa pattern kurma.
5. **Bağımlılık yönü** → core; vendor'ı, filesystem'i, framework'ü bilmez. Dış veri tipleri sınırda bizim tiplerimize çevrilir.
6. **Immutability** → `frozen=True` shallow'dur; `tuple`/`frozenset` tercih et, mutable veriyi sınırda kopyala.
7. **Composition root** → gerçek nesneler sadece `app.create_job()`'da bağlanır; constructor injection; global service locator ve DI container yok.

## Sınırlar ve hatalar (README §5, §8)

8. **Protocol sadece anlamlı sınır için.** Fake'i, vendor implementasyonu ve contract testleri olan port **her zaman Protocol** (tek metotlu olsa bile, ör. `InputFileValidator`); `Callable` sadece küçük, durumsuz yardımcılar için (ör. `clock`). Adapter ve fake Protocol'ü açıkça miras alır (`class X(Port):`).
9. **Exception tipleri** → caller farklı davranacaksa veya vendor hatası uygulamada anlam kazanacaksa kendi tipini tanımla; gereksiz hiyerarşi kurma.
10. **Adapter** → sadece vendor çağrısı, isim/tip dönüşümü, vendor hatasını port hatasına çevirme. İş kuralı/orchestration yok.
11. **Exception yakalama** → sadece belgelenmiş vendor hatalarını yakala; `except Exception` ile programlama hatasını vendor hatasına çevirme (zorunlu istisna: dar blok + yazılı gerekçe). Kontrol katmanı sadece yönetebildiği port hatalarını ve uygunsa `OSError`'ı yakalar.
12. **Item / batch hata ayrımı** → item hatası: `Outcome.FAILED` + neden, döngü devam. Batch hatası (config/kaynak yok, servis erişilemez, invariant bozuk): `BatchError` alt sınıfı, döngü durur, `BatchAbortedError` tamamlanan sonuçları taşır, CLI kısmi raporu basar, çıkış kodu `3`. Yeni hatayı önce README §5.1 tablosunda sınıflandır.
13. **Atomik yazma ≠ idempotency** → `write_atomically`: geçici dosya hedefle aynı klasörde, `os.replace`, hata olursa temizle, içerik aynıysa yazma, `fsync` isteğe bağlı. Idempotency ayrıca sağlanır ve test edilir.
14. **Kaynaklar** → `with`/context manager; özel resource abstraction kurma. (Ayrıntı: references)
15. **Retry** → sadece geçici hatada, sınırlı deneme/deadline, deterministik test, gerçek bekleme yok. (Ayrıntı: references)
16. **Prod-only kütüphane** (`vendor_lib`) sadece `app.py`'de import edilir; mypy override sadece o modül için (`module = ["vendor_lib", "vendor_lib.*"]`, `ignore_missing_imports = true`); vendor sonucu tipli değişkene atanır. CLI mantığı (`run_cli`, çıkış kodları 0/1/2/3) dev'de import edilen `input_file_job.py`'de durur ve orada test edilir; `app.main` sadece argv + `create_job()`.

## Fake ve mock (README §6)

17. **Fake** → elle yazılır, `tests/fakes.py`, girdiye göre cevap verir (varsayılan basit kural + `answers={girdi: sonuç | Exception}`); vendor'ın tamamını yeniden yazma.
18. **Varsayılan: fake + sonuç/durum kontrolü.** Her testte `MagicMock` + `return_value` + `assert_called_*` kurma.
19. **Mock sadece etkileşim sözleşmenin parçasıysa** (retry sayısı, çağrı sırası, argümanlar, hata çevirisi). **Mock echo yasak**: adapter testinde dönüş değerini değil etkileşimi doğrula; değerin aynen geçmesi önemliyse sentinel (`object()`) kullan. `create_autospec(VendorSınıfı, instance=True, spec_set=True)`. Adapter testleri üç parça: doğru metot + argüman, bilinen hatanın çevrilmesi, bilinmeyen hatanın (`TypeError`) **çevrilmeden** yukarı çıkması.

## Testler (README §7)

20. **Test-first** → önce başarısız test (RED → GREEN → REFACTOR); bug fix'te önce bug'ı üreten regression test.
21. **Test bütünlüğü** → tautoloji, mock echo, beklenen sonucu test edilen algoritmayla hesaplama yasak; yüzeysel `is not None` yetmez; test adı davranışı anlatır.
22. **Saf fonksiyonlar** → `tests/unit/test_*_core.py`, double yok, `parametrize` ile sınır + hatalı girdi, anlam açık değilse `ids=[...]`; genellenebilir invariant varsa Hypothesis (XML'de: round trip birebir aynı, `set_status` sadece `<status>`'u değiştirir; `input_file_docs` stratejisi).
23. **Tek öğe işleme** (`process_input_file`) → `tests/unit/`, fake ile, gerçek dosya yok.
24. **Contract** → her anlamlı port için `tests/contract/`, fixture `params=["fake", pytest.param("vendor", marks=pytest.mark.prod)]`; vendor tarafında önce `pytest.importorskip("vendor_lib", reason=...)`, sonra `from app import ...`. Fake'e yeni davranış → önce contract testi.
25. **Integration** → `tests/integration/`, `pytestmark = pytest.mark.integration`, gerçek dosyalar `tmp_path`'te, doğrulayıcı fake. Mutlaka: döngü ortasında item hatası sonrası devam, değişmeyen dosyalar bayt bayt aynı, ikinci koşu bir şey değiştirmez, batch hatası durdurur. Az ve anlamlı.
26. **Fixture izolasyonu** → function scope, paylaşılan mutable durum yok, `tmp_path`, en dar `conftest.py`, gereksiz `autouse` yok. (Ayrıntı: references)
27. **Deterministik testler** → `sleep` yok; zaman/rastgelelik gerektiğinde sınırda enjekte edilir. (Ayrıntı: references)
28. **Production fidelity** → `prod_sim` gerçek vendor doğrulaması değildir. Prod job'ı **`REQUIRE_VENDOR=1 pytest -m prod --no-cov`** ile koşar; vendor yoksa `tests/conftest.py` → `vendor_requirement.require_vendor` pytest'i çıkış kodu 4 ile durdurur. Bu kontrolü kaldırma, flag'i atlama.
29. **Mutation testing** → kritik karar noktalarında hedefli, skor hedefi yok, zorunlu değil. `uv run --with mutmut mutmut run` (WSL; bağımlılık değil); sağ kalan her mutantı "eksik test / eşdeğer / bilinçli" diye sınıflandır, eksikse test ekle. (Ayrıntı: references, README §10.2)
30. **Coverage** → %100 branch coverage kapısı korunur; ama kalite kanıtı değildir, oran için anlamsız test yazma.
31. **Marker / sistem testleri** → yeni marker `pyproject.toml` → `[tool.pytest] markers` (pytest 9+, `strict = true` açık). Sistem testi yazma (Robot Framework).
32. **Ortak test verisi** → `tests/xml_samples.py` gibi modüllerde; daha anlaşılırsa test dosyasında kalsın.
33. **Önce mevcut testler** → yeni test eklemeden önce mevcut testleri/vakaları incele; aynı korumayı sağlıyorsa genişlet, kopyalama.
34. **monkeypatch** → sadece tek, dar sınırda (env, enjekte edilemeyen attribute); DI'ın yerine geçmez, "monkeypatch spray" yok; env okuyan kod `Mapping` parametre alsın.

## XML, logging, sınırlar, bitti tanımı, profiling ve teşhis (README §5.3, §5.4, §7.1–§7.4)

35. **XML** → sadece stdlib ElementTree, ek bağımlılık yok (`defusedxml` yok); DOCTYPE/entity içeren dosya `_reject_dtd` ile reddedilir; regex/`minidom` yok, `lxml` sormadan yok. Sadece UTF-8 (BOM olabilir); `read_bytes()` + `decode_input_file`, `read_text()` yok. Yazarken kök dışı her şey (BOM, bildirim, yorumlar) ve CRLF/LF korunur. Baytları önemli örnekler `tests/data/input_files/` golden dosyaları. (Ayrıntı: `references/xml-rules.md`)
36. **Logging** → `logging.getLogger(__name__)`; yapılandırma sadece giriş noktasında. Her input file için tek kayıt (`extra` alanları `input_file`, `outcome`; FAILED → WARNING), batch durması → ERROR. Rapor + çıkış kodu çıktıdır (`print`, stdout), log değil. `caplog` ile kayıt alanlarını test et, mesaj metnini değil.
37. **pytest ↔ Robot sınırı** → pytest kodu, Robot kurulu programı uçtan uca test eder. Sözleşme: çıkış kodları 0/1/2/3 + stdout rapor biçimi (`test_contract_*` testleri sabitler). Log/stderr sözleşme değil. Sözleşme değişecekse kullanıcıya sor, README §7.1'i güncelle.
38. **Yeni dış sınır** → `references/new-boundary-template.md` şablonunun hepsi: port + hatalar → adapter → fake → contract → adapter etkileşim (3 parça) → unit → integration → `create_job()` + README tabloları.
39. **Bitti** → `references/done-checklist.md`: ruff check, ruff format --check, mypy, pytest (%100), `PYTHONPATH=prod_sim REQUIRE_VENDOR=1 ... -m prod --no-cov`. Koşulamayan adımı "doğrulanmadı" diye bildir.
40. **Profiling** → `uv run pytest -m perf --no-cov -s` (cProfile, fake, üretilmiş XML'ler, ilk 25 + `.prof`); prod'da `python -m cProfile -o run.prof app.py KLASÖR`. Süre assert'i yok; ölçmeden optimizasyon yok. **Bilinen bulgu, bilerek bırakıldı:** değişen dosya iki kez parse edilir (`parse_input_file` + `set_status`) ve `write_atomically` yazmadan önce hedefi tekrar okur; bunlar profil okuma örneğidir, kullanıcı istemeden "düzeltme". Bellek: aynı dosyada tracemalloc sızıntı testi (`-k memory`), geniş eşik. (README §7.2)
41. **Teşhis araçları** → soruya göre seç: cProfile (hangi fonksiyon), py-spy (çalışan prod süreci, kod değişikliği yok), line_profiler (`tools/line_profile.py`, hangi satır), tracemalloc/memray (bellek; memray sadece Linux/macOS), pdb/debugpy (hata ayıklama), ruff/mypy (statik). Hiçbiri runtime bağımlılığı değil; `uv run --with ARAÇ` ile tek seferlik, sormadan projeye ekleme. Komutlar ve C++ karşılıkları: `references/diagnostics.md`.
42. **Performans gerilemesi** → `tests/perf/test_benchmark_job.py` (`benchmark` marker'ı, normal koşuda hariç, pytest-benchmark dev grubunda). Test kodunda sabit süre eşiği yok; `--benchmark-autosave` ile baseline, `--benchmark-compare --benchmark-compare-fail=median:25%` ile aynı makinede karşılaştır. Performans düzeltmesinden sonra baseline kaydet. (README §7.4)

## Yeni özellik eklerken sıra (README §9)

1. Gözlemlenebilir davranışı ve hangi hataların item/batch olduğunu belirle.
2. Veri modeli (`frozen dataclass` / `Enum`), immutability sınırları.
3. Mevcut testlere bak (33), sonra saf fonksiyon + önce unit test.
4. Anlamlı yeni dış bağımlılık varsa: Protocol (8) + gerekiyorsa port exception → ince adapter → girdiye göre cevap veren fake → contract test → adapter etkileşim testleri (19). Şablon: `references/new-boundary-template.md` (38).
5. Kontrol katmanına constructor injection + fake ile unit test.
6. `app.create_job()`'da bağla.
7. Dosya/döngü davranışı değiştiyse integration test; gereken prod/vendor testini belirle.
8. Doğrula (hepsi geçmeden bitmiş sayma; tam liste: `references/done-checklist.md`, 39):
   ```bash
   uv run pytest            # coverage %100 (branch); dev'de prod testleri SKIPPED olabilir
   uv run mypy              # strict
   uv run ruff check && uv run ruff format --check
   PYTHONPATH=prod_sim REQUIRE_VENDOR=1 uv run pytest -m prod --no-cov   # simülasyon; gerçek vendor testi değildir
   ```
9. Gerçek vendor doğrulaması `REQUIRE_VENDOR=1` ile vendor'ın kurulu olduğu CI/job'da çalışmalı. Bu ortam yoksa sonucu "doğrulanmadı" diye belirt; simülasyonu gerçek doğrulama gibi sunma.

## Yapma

- Gereksinim olmadan class, katman, Protocol, factory, registry veya design pattern ekleme.
- `@patch`/mock'u varsayılan test tekniği yapma; `prod_sim/` içine üretim kodu koyma (yalnızca simülasyon).
- Testleri yeşil göstermek için test atlama, gerekçesiz `skip`/`xfail`, coverage eşiğini düşürme veya `# pragma: no cover` ekleme.
- Hataları sessizce yutma, her item hatasında koşulsuz devam etme veya geniş exception yakalamayla programlama hatalarını gizleme.
- Sabit `sleep`, test sırası bağımlılığı, testler arasında paylaşılan mutable state veya gerçek dış servis bağımlılığı oluşturma.
- Sadece coverage yüzdesi için anlamsız test/assertion üretme.
- XML'i regex ile okuma/değiştirme; input file'ı `Path.read_text()` ile okuma; DTD'li XML'i kabul etme.
- Kütüphane kodunda logging yapılandırma veya teşhis için `print` kullanma.
- Rapor biçimini veya çıkış kodlarını (Robot sözleşmesi) kullanıcıya sormadan değiştirme.
