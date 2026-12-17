<!-- ARŞİV: 2026-12-17 yeniden düzenleme öncesi SKILL.md'nin birebir kopyası. Kural kaynağı DEĞİLDİR; güncel kurallar ../SKILL.md ve ../references/rules.md. -->
---
name: python-di-testing
description: Bu depoda Python özellikleri, dış bağımlılıklar ve testler geliştirilirken kullan. Functional Core / Imperative Shell, ölçülü DI, Protocol/adapter, davranış odaklı fake, unit/contract/integration testleri ve gerçek vendor sınırlarının doğrulanması kurallarını uygular.
---

# Python DI + test yapısı (bu depo için kurallar)

Bu dosya, depodaki mimari ve test kararlarının AI coding agent tarafından tutarlı uygulanması için hazırlanmıştır. Kurallar varsayılan olarak zorunludur. Bir gereksinimle çelişiyorsa sessizce farklı bir mimari kurma; çelişkiyi ve etkisini açıklayıp kullanıcıya sor.

Kuralların proje özelindeki gerekçeleri `README.md` içinde açıklanır. Bu dosyaya yeni bir mimari karar eklendiğinde ilgili README açıklaması da güncel tutulmalıdır.

## Tasarım ve sorumluluklar (README §4)

1. **Veri** → `@dataclass(frozen=True)` veya `Enum`; mümkün olduğunca davranışsız veri taşıyıcıları kullan. Değiştirmek yerine yeni nesne üret.
2. **Algoritma / iş kuralı** → modül seviyesinde saf, durumsuz fonksiyon. I/O, global durum veya gizli side effect içermez. Fonksiyon kendi içinde oluşturduğu yerel değişkenleri değiştirebilir; parametre olarak aldığı nesneleri değiştirme.
3. **Sınıf kullanımı** → esas olarak anlamlı sınırlar için `Protocol`, adapter ve fake; ayrıca bağımlılıklarını constructor'dan alan ince kontrol/orchestration sınıfları (ör. `InputFileJob`). Sırf algoritmayı barındırmak için class veya class hierarchy oluşturma.
4. **Right-sized architecture (KISS / YAGNI)** → gereksinimi karşılayan en basit tasarımı seç. Somut bir problem çözmüyorsa yeni katman, interface, factory, registry, design pattern veya abstraction ekleme. Abstraction ancak gerçek bir sınırı koruyor, değişebilir bir bağımlılığı ayırıyor veya tasarımı belirgin biçimde sadeleştiriyorsa eklenir. Pattern seçimini probleme göre yap: gerçekten değiştirilebilir algoritmalar varsa Strategy, ardışık veri dönüşümleri varsa Pipeline, konfigürasyona göre dinamik implementasyon seçimi gerekiyorsa Registry değerlendirilebilir. Bu örnekler zorunlu pattern listesi değildir; basit `if` veya fonksiyon çağrıları yeterliyse pattern oluşturma.
5. **Bağımlılık yönü** → iç iş kuralları dış sistemlere bağımlı olmaz. Domain/core kodu vendor kütüphanesini, filesystem implementasyonunu veya framework'ü doğrudan bilmez. Dış sistem veri tipleri sınırda bizim veri tiplerimize dönüştürülür.
6. **Immutability** → `frozen=True` yalnızca shallow immutability sağlar. İçinde `list`, `dict` veya `set` gibi mutable alanlar varsa nesne derinlemesine immutable değildir. Mümkün olduğunda `tuple`, `frozenset` ve immutable value'lar kullan; mutable veriyi sınırda kopyala veya kontrollü biçimde sar. `frozen=True` ifadesini tek başına deep immutability garantisi olarak kabul etme.
7. **Composition root** → gerçek implementasyonlar yalnızca `app.create_job()` içinde bağlanır. Bağımlılıklar constructor üzerinden verilir. Module seviyesinde gizli runtime dependency veya global service locator kullanma. DI container kullanma.

## Sınırlar, hatalar ve kaynak yönetimi (README §5, §8)

8. **Protocol yalnızca anlamlı sınır için** → uygulamanın davranışını etkileyen, değiştirilebilir veya fake/vendor implementasyonları olan her dış port için küçük ve ihtiyaca yönelik bir `typing.Protocol` tanımla. Her import veya küçük yardımcı fonksiyon için otomatik Protocol üretme. **Fake'i, vendor implementasyonu ve contract testleri olan port her zaman `Protocol` olarak kalır** (tek metodu olsa bile, ör. `InputFileValidator`); bunları `Callable`'a çevirme, çünkü açık miras ve contract testleri bu yapıya dayanır. `Callable` yalnızca küçük, durumsuz, tek fonksiyonluk yardımcılar için kullanılabilir (vendor sınırı olmayan, fake/contract gerektirmeyen; ör. `clock: Callable[[], datetime]`). Adapter ve fake, proje standardı gereği Protocol'ü açıkça miras alır (`class X(Port):`).
9. **Exception tipleri** → caller'ın farklı davranması, hatayı sınıflandırması veya vendor hatasını uygulama seviyesinde anlamlı hale getirmesi gerekiyorsa porta/adapter'a ait kendi exception tipini tanımla. Sırf her kütüphaneye bir exception sınıfı eklemiş olmak için gereksiz exception hiyerarşisi oluşturma.
10. **Adapter sorumluluğu** → adapter yalnızca vendor çağrısı, isim/veri tipi dönüşümü ve vendor hatalarının bizim tanımlı port exception'larına çevrilmesinden sorumludur. İş kuralı veya workflow orchestration içermez.
11. **Exception yakalama** → öncelikle vendor'ın belgelenmiş exception tiplerini yakala. `except Exception` ile beklenmeyen programlama hatalarını otomatik olarak vendor hatasına dönüştürme. Vendor API gerçekten yalnızca genel bir exception sözleşmesi sunuyorsa geniş yakalamayı adapter'da, yalnızca dar vendor çağrısını çevreleyen blokta ve gerekçesi belgelenmiş şekilde kullan. Kontrol katmanı yalnızca yönetebildiği uygulama/port exception'larını ve uygun olduğunda `OSError`'ı yakalar. Üst seviye process sınırında beklenmeyen hata loglanıp uygulama sonlandırılabilir; hata sessizce başarıya veya sıradan item hatasına çevrilmez.
12. **Recoverable / fatal hata ayrımı** → toplu işte yalnızca item seviyesinde kurtarılabilir hatalar kaydedilir (`Outcome.FAILED` + yeterli neden/context) ve döngü devam eder. Bozuk global configuration, kritik kaynak yokluğu, bozulmuş invariant veya tüm batch'i etkileyen bağlantı/servis hatası gibi fatal hatalar işlemi durdurur. Hata sınıflandırması açık ve test edilmiş olmalıdır; her exception için otomatik devam etme. Yeni bir hata türü eklemeden önce README §5.1 tablosunda item mı batch mı olduğunu sınıflandır. Batch hataları `BatchError` alt sınıfıdır; kontrol katmanı bunları tamamlanan sonuçlarla birlikte `BatchAbortedError` içinde yukarı taşır, CLI kısmi raporu basar ve çıkış kodu `3` olur.
13. **Atomic write ve idempotency ayrı garantilerdir** → dosya yerinde güncellenecekse `write_atomically` kullan: geçici dosyayı hedefle aynı directory/filesystem içinde oluştur, tamamlandıktan sonra `os.replace` ile değiştir ve hata durumunda geçici dosyayı temizle. Gerekli dayanıklılık seviyesine göre `flush`/`fsync` uygula. İçerik aynıysa yeniden yazmayı atla. Atomik replace tek başına idempotency veya güç kesintisine karşı kalıcılık garantisi vermez.
14. **Kaynak yaşam döngüsü** → dosya, stream, bağlantı ve benzeri kaynakları mümkün olduğunda `with`/context manager ile yönet. Hata ve erken çıkış durumlarında kaynakların kapatılması/temizlenmesi garanti edilmeli. Mevcut standart kütüphane çözümü yeterliyse özel resource-management abstraction oluşturma.
15. **Retry** → yalnızca geçici (transient) hatalarda, sınırlı deneme sayısı ve/veya deadline ile retry yap. Kalıcı input hatalarını tekrar deneme. Yan etkili bir işlemi retry etmeden önce idempotency veya idempotency key gereksinimini çöz. Retry, backoff ve son deneme davranışlarını deterministik test et; testte gerçek bekleme kullanma.
16. **Prod-only kütüphane** (`vendor_lib`) import eden kod yalnızca `app.py`'de bulunur; başka modül doğrudan import etmez. `pyproject.toml` mypy override'ında gerçek vendor modül adını açıkça belirt:
    ```toml
    [[tool.mypy.overrides]]
    module = ["vendor_lib", "vendor_lib.*"]
    ignore_missing_imports = true
    ```
    `vendor_lib` yerine gerçek import modül adını yaz. `ignore_missing_imports` ayarını tüm projeye yayma. Vendor sonucunu uygulamanın beklediği somut/tipli değişkene ata ve adapter sınırında tipli değer döndür.
    CLI mantığı (`run_cli`: rapor ve çıkış kodları `0` başarılı / `1` item hatası var / `2` kullanım hatası / `3` batch durdu) dev'de import edilebilen `input_file_job.py`'de durur ve orada test edilir; `app.main` yalnızca argv'yi kontrol edip `create_job()` ile gerçek job'ı bağlar. Böylece CLI davranışı vendor olmadan da test edilir.

## Fake ve mock kuralları (README §6)

17. **Fake'ler elle yazılır**, `tests/fakes.py`'de tutulur ve girdiye göre cevap verir. Fake, uygulamanın ihtiyaç duyduğu gerçek davranışın küçük ve deterministik modelini sunar; vendor kütüphanesinin tamamını yeniden implemente etmeye çalışma. Varsayılan basit davranış + belirli girdiler için `answers={girdi: sonuç | Exception}` kullanılabilir. Örnek: XML parser fake'i, kendisine verilen XML girdisine göre sonuç döndürür.
18. **Varsayılan test yaklaşımı fake ve sonuç/durum kontrolüdür.** Her testte `MagicMock` + `return_value` + `assert_called_*` ile beklenti kurma. Testler öncelikle dönen sonucu, raporu, dosya içeriğini veya gözlemlenebilir durumu doğrular.
19. **Mock yalnızca interaction davranışı sözleşmenin parçasıysa kullanılır.** Örneğin retry sayısı, çağrının hiç yapılmaması, tam bir kez yapılması veya çağrı sırası gerçekten gereksinimse interaction assertion uygundur. Mock, sonucu önceden belirleyip aynı sonucu geri aldığını doğrulayan “mock echo” testine dönüşmemeli: adapter testinde sadece etkileşimi (metot, argümanlar, çağrı sayısı, hata çevirisi) doğrula; dönüş değerinin doğruluğunu contract testlere bırak. Değerin değiştirilmeden geçtiğini göstermek gerçekten gerekiyorsa `True`/`False` gibi sıradan değer değil, ayırt edici bir sentinel (`object()`) kullan. Vendor class mock'lanıyorsa mümkün olduğunda `create_autospec(VendorSınıfı, instance=True)` kullan; introspection desteklenmiyorsa nedenini belirt ve en dar test double'ı seç. Adapter testleri üç parçadır: (1) doğru vendor metodu ve argümanlar, (2) bilinen her vendor hatasının doğru uygulama hatasına çevrilmesi, (3) bilinmeyen hatanın (ör. `TypeError`) çevrilmeden yukarı çıkması.

## Test tasarımı ve organizasyonu (README §7)

20. **Test-first / regression-first** → yeni davranışta önce davranışı tanımlayan test yaz, sonra implement et (RED → GREEN → REFACTOR). Bug fix'te önce bug'ı yeniden üreten ve düzeltme öncesinde başarısız olan regression test yaz; sonra düzelt.
21. **Test integrity** → her test anlamlı bir davranışı veya invariant'ı doğrulamalı. Tautological assertion (`assert result == result`), yalnızca mock'un önceden ayarlanmış değerini geri döndürdüğünü doğrulayan mock-echo testleri ve test edilen fonksiyonla aynı algoritmayı kullanarak beklenen sonucu hesaplama yasaktır. `assert result is not None` gibi yüzeysel bir assertion, önemli alanlar/durumlar varsa tek başına yeterli değildir. Test adı beklenen davranışı açıklamalı.
22. **Saf fonksiyonlar** → `tests/unit/test_*_core.py`; double kullanma. Sınır değerleri ve hatalı girdileri `parametrize` ile kapsa. Genellenebilir invariant varsa Hypothesis kullan; yalnızca test sayısını artırmak için property-based test ekleme.
23. **Tek öğe işleme** (ör. `process_input_file`) → `tests/unit/`, fake ile. Mevcut proje kuralına göre bu testlerde gerçek dosya sistemi kullanma; dosya I/O davranışını integration testlerinde doğrula.
24. **Contract testleri** → her anlamlı port için `tests/contract/` altında ortak contract testleri yaz. Fixture örneği:
    ```python
    @pytest.fixture(params=[
        "fake",
        pytest.param("vendor", marks=pytest.mark.prod),
    ])
    ```
    Vendor yolu için önce `pytest.importorskip("vendor_lib", reason="vendor_lib sadece prod'da kurulu")`, ardından `from app import ...` kullan. Fake'e yeni davranış eklerken önce bu davranışı tanımlayan contract testini yaz. Contract aynı gözlemlenebilir sözleşmeyi fake ve gerçek implementasyon için doğrulamalı.
25. **Integration testleri** → `tests/integration/`; modülde `pytestmark = pytest.mark.integration`; gerçek dosyalar `tmp_path` altında, dış doğrulayıcı fake ile. İlgili akış için mutlaka şu davranışları doğrula: kurtarılabilir hata döngünün ortasında oluştuğunda sonraki öğelerin işlenmesi; değişmeyen dosyaların byte-for-byte aynı kalması ve gereksiz yere yeniden yazılmaması; ikinci çalıştırmanın gözlemlenebilir dosya durumunu değiştirmemesi. Fatal hata davranışı varsa onun da akışı durdurduğunu test et. Integration testlerini az ve anlamlı tut.
26. **Fixture isolation** → fixture scope varsayılan olarak function olsun. Mutable fixture durumunu testler arasında paylaşma. `tmp_path` ile test başına izole filesystem kullan. `conftest.py` fixture'larını ihtiyaç duyulan en dar dizinde tut; gereksiz `autouse` fixture kullanma. Kaynak cleanup için context manager veya `yield` fixture kullan. Testler birbirlerinin sırasına veya önceki testlerin bıraktığı duruma bağımlı olmamalı.
27. **Deterministik testler** → keyfi `time.sleep()` ve sabit bekleme kullanma. Asenkron/eşzamanlı davranışta koşul/event beklemesini deadline/timeout ile kullan. Zaman, rastgelelik veya çevresel değişkenler davranışı etkiliyorsa bunları ancak gerçekten gerekli oldukları sınırda kontrol edilebilir hale getir (ör. clock/sleeper dependency); basit kodu sırf test edilebilir olsun diye gereksiz soyutlama.
28. **Production fidelity** → `prod_sim` ile yapılan testler yalnızca simüle edilmiş production wiring/yolunu doğrular; gerçek vendor kütüphanesinin davranışını doğruladığı iddia edilmez. Gerçek vendor'a özgü davranışlar için vendor'ın kurulu olduğu production-benzeri CI/job ortamında contract ve gerekli integration testlerini çalıştır. Developer ortamında `importorskip` kabul edilebilir; gerçek vendor doğrulama job'ında vendor yokluğu sessizce skip olarak kabul edilmemeli, job başarısız olmalı. Bu, prod job'ında `REQUIRE_VENDOR=1` ile sağlanır: `tests/conftest.py` → `tests/vendor_requirement.py::require_vendor` vendor'ı import edemezse pytest hiçbir test koşmadan hata verir (çıkış kodu 4). Prod job komutu: `REQUIRE_VENDOR=1 pytest -m prod --no-cov`. Bu kontrolü kaldırma veya prod job'ında flag'i atlama.
29. **Mutation testing** → kritik algoritma veya riskli karar noktalarında gerektiğinde hedefli mutation testing kullan. Amaç sabit bir mutation score tutturmak değil, koşul/karşılaştırma/sonuç değiştiğinde testlerin gerçekten başarısız olduğunu görmek. Her değişiklik için mutation testing zorunlu değildir.
30. **Coverage** → proje kapısı olarak %100 branch coverage zorunluluğunu koru. Ancak coverage tek başına test kalitesinin kanıtı değildir; oranı yükseltmek için anlamsız assertion/test ekleme. Testlerin davranışı gerçekten doğruladığından emin ol.
31. **Marker ve system testleri** → yeni marker gerekirse `pyproject.toml` içinde pytest sürümüne uygun konfigürasyonda kaydet ve strict marker kontrolünü açık tut. Pytest 9+ native TOML formatında `[tool.pytest]`; eski/uyumluluk formatında `[tool.pytest.ini_options]` kullanılır. `strict = true` native strict mode için pytest 9+ gerektirir; daha eski sürümlerde `addopts = "--strict-markers"` veya `strict_markers = true` kullan. Sistem seviyesi test yazma; Robot Framework ile ayrıca yapılıyor.
32. **Ortak test verisi** → `tests/xml_samples.py` gibi yardımcı modüllerde tut (`pythonpath` içinde `tests` var). Test verisini ilgili test dosyasında tutmak daha anlaşılırsa gereksiz ortak fixture/data abstraction oluşturma.

## Yeni özellik eklerken sıra (README §9)

1. Gereksinimi ve gözlemlenebilir davranışı belirle; hangi hataların recoverable/fatal olduğunu netleştir.
2. Veri modelini oluştur (`frozen dataclass` / `Enum`); immutability sınırlarını kontrol et.
3. Saf fonksiyon + önce unit test yaz.
4. Yeni ve anlamlı bir dış bağımlılık varsa: küçük Protocol (fake/vendor/contract'ı olan port her zaman Protocol; `Callable` sadece küçük durumsuz yardımcılar için) + gerekiyorsa port exception → ince adapter → davranış odaklı fake → contract test → gerekli interaction/adapter testi.
5. Kontrol katmanına constructor injection uygula ve fake ile unit test yaz.
6. Gerçek nesneleri `app.create_job()` içinde bağla.
7. Dosya/döngü davranışı değiştiyse integration test ekle; gerekli production/vendor testini ayrıca belirle.
8. Doğrula (hepsi geçmeden bitmiş sayma):
   ```bash
   uv run pytest            # coverage %100 (branch) zorunlu; dev ortamında prod testleri SKIPPED olabilir
   uv run mypy              # strict
   uv run ruff check && uv run ruff format --check
   PYTHONPATH=prod_sim uv run pytest -m prod --no-cov   # simüle edilmiş production yolu; gerçek vendor testi değildir
   ```
9. Gerçek vendor kütüphanesi gerektiren doğrulamaların vendor'ın kurulu olduğu CI/job ortamında `REQUIRE_VENDOR=1` ile gerçekten çalıştığını kontrol et. Bu ortam mevcut değilse sonucu “doğrulanmadı” olarak açıkça belirt; simülasyon sonucunu gerçek vendor doğrulaması gibi sunma.

## Yapma

- Gereksinim olmadan class, katman, Protocol, factory, registry veya design pattern ekleme.
- `@patch`/mock'u varsayılan test tekniği yapma; `prod_sim/` içine üretim kodu koyma (yalnızca simülasyon).
- Testleri yeşil göstermek için test atlama, gerekçesiz `skip`/`xfail`, coverage eşiğini düşürme veya `# pragma: no cover` ekleme.
- Hataları sessizce yutma, her item hatasında koşulsuz devam etme veya geniş exception yakalamayla programlama hatalarını gizleme.
- Sabit `sleep`, test sırası bağımlılığı, testler arasında paylaşılan mutable state veya gerçek dış servis bağımlılığı oluşturma.
- Sadece coverage yüzdesi için anlamsız test/assertion üretme.
