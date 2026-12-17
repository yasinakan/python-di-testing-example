# input_file_job: XML input file toplu işleme ve test mimarisi

Bu depo, **kontrolünüzde olmayan** ve **sadece prod'da kurulu** bir 3rd party kütüphaneyi kullanan
bir Python script'inin nasıl test edilebilir kurulacağını ve hangi testin neden yazıldığını gösteren
**referans yapıdır**. Yeni özellikler (insan ya da yapay zekâ tarafından) bu dosyadaki kurallara göre eklenmelidir.
Kuralların kısa, uygulanabilir hâli (yapay zekâ araçları için skill dosyası):
[`skills/python-di-testing/SKILL.md`](skills/python-di-testing/SKILL.md).
Claude Code otomatik yüklesin isterseniz bu klasörü `.claude/skills/python-di-testing/` altına kopyalayın.

C++ OOP geçmişinden gelenler için: *interface + dependency injection + factory* aynen var;
fark şu ki **gMock tarzı test başına beklenti yazılmaz, elle yazılmış fake kullanılır** (§6) ve
**algoritmalar sınıf değil saf fonksiyondur** (§4). Kavram kavram C++ → Python sözlüğü (dil, test, araçlar,
tuzaklar, ne zaman hangi komut): [`CPP_TO_PYTHON.md`](CPP_TO_PYTHON.md).

---

## 1. Ne yapıyor, kapsam ne

Script bir klasördeki **çok sayıda XML input file'ı döngüde** işler. Her input file için:

1. XML dosyasını oku, gerekli değerleri çıkar (`temperature`, `pressure`, `status`).
2. Bu değerlerle **3rd party kütüphanenin** fonksiyonunu çağır → `True` / `False`.
3. Sonuca göre XML'deki bir değeri değiştir (`True` ve henüz onaylı değilse `<status>approved</status>`).
4. Değiştiyse dosyayı **yerinde** (atomik olarak) geri yaz.
5. Input file'ın sonucunu **kaydet**: hangi dosya, `CHANGED` / `UNCHANGED` / `FAILED`, neden.
6. **Item seviyesi** hata (bozuk XML, UTF-8 olmayan ya da DTD içeren dosya, kütüphanenin o değerleri reddetmesi,
   okunamayan dosya) → kaydet ve sonraki
   input file ile devam et. **Batch seviyesi** hata (input klasörü yok, kütüphanenin servisine hiç ulaşılamıyor) →
   **dur**, o ana kadarki sonuçları raporla (§5.1).

Sonunda bir **özet rapor** basılır (stdout): her input file için bir satır + `TOTAL changed=… unchanged=… failed=…`.
CLI çıkış kodu: `0` hata yok, `1` en az bir `FAILED`, `2` kullanım hatası, `3` iş durduruldu (batch hatası).
Rapor ve çıkış kodu Robot Framework testlerinin dayandığı **sözleşmedir** (§7.1). Ayrıca her input file için
bir log satırı stderr'e yazılır (§5.4); log biçimi sözleşme değildir.

- Gerçek kütüphane (`vendor_lib`) **sadece prod ortamında kurulu**; dev makinesinde yoktur.
  Bu yüzden dev'deki testler onun yerine **DI ile verilen fake'i** kullanır.
- **Sistem seviyesi testler bu deponun kapsamı dışındadır**; ayrıca Robot Framework ile yapılır (sınır: §7.1).
- Örnekteki alan adları (`temperature`, `pressure`, `status`) ve kural temsilîdir; gerçek input file'ınıza göre değiştirin.

## 2. Hızlı başlangıç

```bash
uv sync                                  # .venv + dev araçları, sürümler uv.lock'tan

uv run pytest                            # dev: tüm testler, prod testleri SKIPPED, coverage %100 zorunlu
uv run pytest -m "not integration"       # sadece unit + contract (en hızlı geri bildirim)
uv run pytest -m integration --no-cov    # sadece entegrasyon testleri
uv run pytest -m perf --no-cov -s        # cProfile darboğaz tablosu + tracemalloc bellek kontrolü (§7.2)
uv run pytest -m benchmark --no-cov      # pytest-benchmark: dosya başına süre, baseline karşılaştırma (§7.4)
uv run --with mutmut mutmut run          # mutation testing, tek seferlik; Windows'ta WSL (§10.2)
uv run mypy                              # strict tip kontrolü
uv run ruff check && uv run ruff format  # lint + format

# PROD'da (vendor_lib kurulu)
REQUIRE_VENDOR=1 pytest -m prod --no-cov # gerçek kütüphaneyle testler; vendor yoksa SKIP değil HATA (§8)
python app.py INPUT_KLASÖRÜ             # tüm *.xml dosyalarını işler, raporu stdout'a, logları stderr'e basar
```

Prod'u dev makinesinde **simüle etmek** için `prod_sim/vendor_lib.py` kullanılır:

```bash
PYTHONPATH=prod_sim uv run pytest -m prod --no-cov          # Linux/macOS
$env:PYTHONPATH="prod_sim"; uv run pytest -m prod --no-cov  # Windows PowerShell
```

`uv` yoksa: `pip install --group dev` (pip 25.1+), sonra komutlar `uv run` olmadan.

## 3. Dosya yapısı

```
input_file_job.py                 # data + saf fonksiyonlar + port + kontrol katmanı (döngü, dosya I/O)
                              #   vendor_lib'i İMPORT ETMEZ → dev'de her zaman yüklenir
app.py                        # composition root: prod-only adapter + create_job() + CLI
                              #   en üstte `import vendor_lib` → sadece prod'da import edilir
prod_sim/vendor_lib.py        # SİMÜLASYON: gerçek projede olmaz, prod yolunu dev'de denemek için
tests/
  fakes.py                    # elle yazılmış, girdiye göre cevap veren fake (ortak)
  conftest.py                 # REQUIRE_VENDOR=1 kontrolü (tests/vendor_requirement.py)
  xml_samples.py              # örnek input file XML üreticisi (ortak, küçük varyasyonlar için)
  perf/test_profile_job.py    # cProfile (ilk 25 fonksiyon + .prof) ve tracemalloc sızıntı kontrolü (§7.2)
  perf/test_benchmark_job.py  # pytest-benchmark: dosya başına süre, gerileme kilidi (§7.4)
  data/input_files/           # golden XML'ler: BOM, CRLF, Latin-1, DTD; X.xml → X.expected.xml (§5.3)
  unit/test_input_file_core.py    # saf fonksiyonlar: double yok, dosya yok
  unit/test_input_file_job.py     # tek input file işleme: fake ile, dosya yok
  contract/                   # aynı testler: fake'e VE gerçek kütüphaneye karşı
  integration/                # InputFileJob + run_cli + gerçek XML dosyaları (tmp_path): item/batch hataları,
                              #   Robot sözleşmesi (test_contract_*), atomik yazma (test_atomic_write.py),
                              #   golden dosyalar (test_input_file_golden.py), log (test_input_file_logging.py)
pyproject.toml                # bağımlılıklar + pytest/coverage/mypy/ruff ayarları
uv.lock                       # sabitlenmiş sürümler (git'e eklenir)
tools/line_profile.py         # line_profiler ile satır satır süre, tek seferlik araç (§7.3)
CPP_TO_PYTHON.md              # C++ → Python sözlüğü: dil, test, araçlar, tuzaklar, kontrol listesi
.gitattributes                # tests/data/** -text: git golden dosyaların satır sonlarını değiştirmesin
skills/python-di-testing/SKILL.md   # bu README'nin yapay zekâ için kural özeti
  references/rules.md         # kuralların tam metni (SKILL.md kısa hâlidir)
  references/xml-rules.md     # XML: parser, encoding, ne korunur, golden dosyalar
  references/new-boundary-template.md  # yeni dış sınır: port, adapter, fake, tüm testler
  references/done-checklist.md         # "bitti" tanımı: hangi komutlar geçmeli
  references/diagnostics.md            # teşhis araçları: py-spy, line_profiler, tracemalloc/memray, pdb, benchmark, mutmut
  references/cpp-to-python.md          # yönlendirme: tek kopya kökteki CPP_TO_PYTHON.md
  archive/                    # skill'in eski sürümleri (kural kaynağı değil)
```

## 4. Fonksiyon mu, sınıf mı? (DCI'dan esinlenen ayrım)

C++'ta her şey sınıf olur; Python'da **davranışı türüne göre** yerleştiriyoruz.
DCI'daki (Data, Context, Interaction) ayrımın sade bir Python karşılığı:

| Ne | Python'da nasıl | Bu depoda | Neden |
|---|---|---|---|
| **Data** (veri) | `@dataclass(frozen=True)`, davranışsız | `InputFileValues`, `InputFileResult`, `Summary`, `Outcome` (Enum) | Değişmez veri paylaşılabilir, karşılaştırılabilir (`==`), testte tek satırda kurulur; yanlışlıkla değiştirilemez. |
| **Algoritma** (interaction) | Modül seviyesinde **saf, durumsuz fonksiyon** | `parse_input_file`, `decide_status`, `set_status`, `summarize`, `render_report` | Girdi → çıktı; durum yok, mock yok. En kolay test edilen ve yeniden kullanılan kod. Sınıfa koymak sadece `self` ekler. |
| **Sınır** (dış dünya) | `typing.Protocol` + adapter **sınıfı** + fake **sınıfı** | `InputFileValidator`, `VendorInputFileValidator`, `FakeInputFileValidator` | Değiştirilebilir bağımlılık için interface gerekir; C++'taki abstract class + implementasyonun karşılığı. |
| **Kontrol** (context / shell) | Bağımlılıkları **constructor'dan** alan ince sınıf | `InputFileJob` (+ `process_input_file`, `write_atomically`) | Döngü, dosya I/O ve hata yakalama burada; karar vermez, kararı saf fonksiyonlara bırakır. |
| **Bağlama** (factory) | Tek fonksiyon | `app.create_job()` | Gerçek nesneler tek yerde bağlanır; DI container gerekmez. |

**Kurallar:**
- Sınıf **sadece** şunlar için yazılır: frozen veri, Protocol/adapter/fake (sınırlar), bağımlılık tutan kontrol katmanı.
- İş kuralı ve hesaplama **hiçbir zaman** adapter'da veya kontrol katmanında olmaz; saf fonksiyona gider.
- Kalıtım hiyerarşisi kurulmaz; tek istisna Protocol'ü açıkça miras almak (mypy doğrulasın diye) ve
  testte bir fake'i senaryo için türetmek.
- Veri nesneleri değiştirilmez; yeni değer gerekiyorsa yeni nesne/yeni metin üretilir (`set_status` yeni XML metni döner).

## 5. Mimari

```
 parse_input_file / decide_status / set_status / summarize / render_report      ALGORİTMA (saf)
                          ▲
 InputFileJob.run (döngü) → _run_one (bayt oku + decode / yaz) → process_input_file KONTROL (shell)
                                                              │
                                               InputFileValidator (Protocol)   SINIR: SİZİN arayüzünüz
                                                ▲                   ▲
                                 VendorInputFileValidator      FakeInputFileValidator
                                   (app.py, prod-only)        (tests/fakes.py)
                                                │
                                 vendor_lib.InputFileChecker.check()           değiştiremezsiniz

 run_cli (rapor + çıkış kodu, dev'de test edilir) ← app.main() + app.create_job()   BAĞLAMA (sadece prod)
```

Önemli tasarım kararları ve nedenleri:
- **Protocol sadece gerçek sınırlar için:** Değiştirilebilir olan (dev'de fake, prod'da gerçek) ya da uygulamanın
  davranışını etkileyen dış sistemler için Protocol yazılır. Küçük, deterministik bir yardımcı kütüphane (ör. bir
  string/tarih yardımcısı) doğrudan çağrılabilir; sırf kural için soyutlama yazmak gereksiz koddur.
  Bu projedeki doğrulayıcı hem prod-only hem davranışı belirlediği için Protocol arkasındadır.
- **Protocol mü `Callable` mı:** fake'i, vendor implementasyonu ve contract testleri olan port **her zaman Protocol**'dür,
  tek metodu olsa bile (`InputFileValidator`): açık miras mypy ile imza uyumunu, contract testler davranış uyumunu garanti eder.
  `Callable` sadece küçük, durumsuz, tek fonksiyonluk yardımcılar içindir (ör. test için enjekte edilen `clock: Callable[[], datetime]`).
- **XML'i koru:** sadece `<status>` metni değişir; yorumlar, diğer değerler, BOM, bildirim ve satır sonu stili korunur (§5.3).
- **Deterministik sıra:** `find_input_files` dosyaları sıralı döner; rapor her koşuda aynı sırada.

### 5.1 Hata politikası: ne yakalanır, ne durdurur

| Hata | Örnek | Tür | Davranış | Neden |
|---|---|---|---|---|
| `InputFileError` | Bozuk XML, eksik/sayısal olmayan alan, UTF-8 olmayan dosya, DTD/entity içeren XML | item | `FAILED` kaydet, devam et | Sadece o dosyayı etkiler |
| `ValidatorError` | Kütüphane o değerleri reddetti (`vendor_lib.CheckError`) | item | `FAILED` kaydet, devam et | Sadece o dosyayı etkiler |
| `OSError` (tek dosya) | Dosya okunamadı / yazılamadı | item (**politika**) | `FAILED` kaydet, devam et | Bu projede bilinçli seçim; disk tamamen gittiyse sonraki dosyalar da hata verir ve raporda görünür |
| `InputDirectoryError` | Input klasörü yok (eksik konfigürasyon gibi) | batch | İşe hiç başlama, çıkış kodu `3` | Devam etmek anlamsız |
| `ValidatorUnavailableError` | Kütüphanenin servisine/lisansına ulaşılamıyor (`vendor_lib.ServiceUnavailable`) | batch | **Dur**, tamamlananları raporla (`BatchAbortedError`), çıkış kodu `3` | Kalan her dosya aynı hatayı alır; "hepsi FAILED" raporu gerçeği gizler |
| Diğer her şey | `TypeError`, `AttributeError`, `KeyError` … | programlama hatası | **Yakalanmaz**, yukarı çıkar | Bug'ı vendor/item hatası gibi göstermek onu gizler |

**Kurallar:**
- Adapter **sadece bilinen** vendor exception'larını yakalar ve uygulamanın tiplerine çevirir (`CheckError` → `ValidatorError`,
  `ServiceUnavailable` → `ValidatorUnavailableError`). `except Exception` **yazılmaz**: beklenmedik bir `TypeError`
  "vendor hatası" gibi görünür ve bug gizlenir. Tüm vendor hatalarını normalize etmek gerçekten gerekiyorsa bu,
  nedeni yazılarak bilinçli bir karar olarak eklenir.
- Item hataları `ValueError`/`RuntimeError` alt sınıfı, batch hataları `BatchError` alt sınıfıdır. Kontrol katmanı
  item hatalarını kaydeder; `BatchError`'ı `BatchAbortedError`'a sarıp (tamamlanan sonuçlarla) yukarı fırlatır.
- Yeni bir hata türü eklerken önce bu tabloya hangi satıra girdiğini yazın, sonra kodu.

### 5.2 Atomik yazma ve idempotency ayrı kavramlardır

**Atomik yazma** (`write_atomically`) "dosya ya eski ya yeni hâlinde olur, asla yarım değil" demektir:
- Geçici dosya **hedefle aynı klasörde** oluşturulur (`tempfile.mkstemp(dir=hedefin_klasörü)`).
  `os.replace` sadece aynı dosya sisteminde atomiktir; geçici dosya başka bir diskte olursa başarısız olabilir.
- Hata olursa geçici dosya **silinir** ve hata yukarı çıkar.
- **İçerik zaten aynıysa** hedef dosyaya dokunulmaz (değişiklik zamanı korunur, gereksiz yazma yok); fonksiyon `False` döner.
- `fsync=True` verisi diske zorlar (elektrik kesintisine karşı). Her dosyayı yavaşlattığı için **isteğe bağlı**; varsayılan kapalı.

**Idempotency** "aynı işi ikinci kez çalıştırmak hiçbir şeyi değiştirmez" demektir ve **iş mantığının** özelliğidir:
`decide_status` zaten `approved` olan dosya için değişiklik üretmez. Atomik yazma bunu kendiliğinden sağlamaz;
bu yüzden ayrı test edilir (`test_second_run_changes_nothing`).

### 5.3 XML: parser, encoding, ne korunur

Tam kurallar: [`references/xml-rules.md`](skills/python-di-testing/references/xml-rules.md). Özet:

- **Parser:** sadece stdlib `xml.etree.ElementTree`; **ek bağımlılık yok** (`defusedxml` bilerek eklenmedi).
  Input file'lar başka araçlardan gelir; DOCTYPE/entity içeren dosya (billion laughs, XXE) reddedilir → `FAILED`.
  Bunu `_reject_dtd` yapar: metinde `<!DOCTYPE` yoksa maliyeti sıfırdır; varsa ayrı bir `xml.parsers.expat` parser'ı
  DOCTYPE'ı gördüğü anda, entity'ler açılmadan önce durdurur (ElementTree'nin C parser'ı bu handler'lara erişim vermez).
  `lxml` kullanılmaz (XPath/XSD/biçim koruma gerçekten gerekirse ayrıca karar verilir). Regex ile XML işlenmez.
- **Encoding:** sadece UTF-8, BOM'lu ya da BOM'suz. Baytlar tek yerde metne çevrilir: `decode_input_file`.
  UTF-8 olmayan dosya veya başka encoding bildirimi → `InputFileError` (item). *Önceden* `UnicodeDecodeError`
  yakalanmıyordu ve tek bir Latin-1 dosya **tüm işi çökertiyordu**; bu düzeltildi ve testlendi.
- **`read_text()` yok:** satır sonlarını sessizce `\n`'e çevirir; CRLF (Windows) dosya LF olarak geri yazılırdı.
  `read_bytes()` + `decode_input_file` kullanılır.
- **Ne korunur:** kökten önceki ve sonraki her şey aynen (BOM, XML bildirimi, yorumlar), satır sonu stili (CRLF/LF),
  kökün içindeki yorumlar ve diğer metinler. ElementTree'nin normalize edebildikleri (tırnak stili, `<a></a>` → `<a />`,
  karakter referansları) belgelenmiştir, garanti edilmez.
- **Test verisi:** baytları önemli örnekler `tests/data/input_files/` altında **golden dosya** olarak durur
  (`X.xml` → beklenen `X.expected.xml`; `*_rejected.xml` → `FAILED` ve dosya aynı kalır). `.gitattributes` git'in
  bu dosyaların satır sonlarını değiştirmesini engeller. Küçük değer varyasyonları için `tests/xml_samples.py`.

### 5.4 Logging: teşhis ≠ çıktı

- `input_file_job.py` sadece `logger = logging.getLogger(__name__)` kullanır; **yapılandırmaz**. `basicConfig`
  (seviye, format, stderr) sadece `app.py`'nin `if __name__ == "__main__":` bloğundadır. Böylece testler ve başka
  bir program bu modülü kullandığında log ayarları ezilmez.
- Her input file için **tek** yapılandırılmış kayıt: `input_file outcome=CHANGED path=... detail=...`,
  `extra={"input_file": yol, "outcome": "CHANGED"}`. `FAILED` → `WARNING`, diğerleri `INFO`. Batch durması → `ERROR`.
  `extra` alanları ileride JSON formatter/log toplayıcıda filtrelemek içindir.
- **Rapor ve çıkış kodu log değildir:** programın çıktısıdır ve Robot'un sözleşmesidir (§7.1). Bu yüzden `run_cli`
  raporu bilerek `print` ile stdout'a basar. Teşhis için `print` kullanılmaz.
- Testler (`tests/integration/test_input_file_logging.py`) `caplog` ile **kayıt alanlarına** bakar
  (`levelname`, `outcome`, `input_file`), mesaj metnine değil; mesaj biçimi değişebilir, alanlar değişmemeli.

## 6. Fake kuralları (gMock tarzı beklenti YOK)

**Kural:** Bağımlılıklar için **elle yazılmış, girdiye göre cevap veren fake** kullanılır.
Fake, gerçeğin basit ama **çalışan** bir kopyasıdır.

`FakeInputFileValidator` iki şekilde cevap verir:
1. **Varsayılan:** kütüphanenin kuralının basit hâli (sıcaklık 100–250 ve basınç ≤ 10 → `True`; negatif basınç → hata).
   Bu varsayımın gerçekle aynı olduğunu **contract testler** kanıtlar (§7).
2. **`answers` sözlüğü:** belirli bir girdi için belirli cevap veya exception.
   `FakeInputFileValidator(answers={(150.0, 7.0): ValidatorError("license expired")})` → sadece o input file'da hata.
   Böylece "döngünün ortasında hata" senaryosu tek satırla kurulur.
3. **`online=False`:** gerçek kütüphanenin servisine ulaşılamaması gibi her çağrıda `ValidatorUnavailableError` (batch hatası).
   Gerçek tarafta karşılığı `vendor_lib.ServiceUnavailable`; aynı olduğunu yine contract testler kanıtlar.

Başka bir kütüphane için aynı fikir: bir **XML parser** fake'i, kendisine verilen XML girdisi için o girdiye karşılık
gelen değeri döner (`{xml_metni: sonuç}` sözlüğü veya basit, çalışan mantık).
Test, "fonksiyon şu argümanla bir kez çağrıldı mı?" diye değil, "**bu girdi için sonuç doğru mu?**" diye sorar.

**Neden:**
- gMock tarzı beklentiler (her testte `return_value`, `assert_called_once_with`) testi **uygulama detayına** bağlar;
  davranış değişmese de refactor'da kırılır ve testin neyi kanıtladığını gizler.
- Fake ile testler **sonuca ve duruma** bakar (rapor satırları, diskteki dosyanın içeriği), bu yüzden refactor'a dayanıklıdır.
- Fake'in riski gerçekten uzaklaşmasıdır; bunu **contract testler** önler.

**Mock ne zaman kullanılır:**
Varsayılan **fake + sonuç/durum testidir**. Mock (`unittest.mock`) **etkileşimin kendisi önemli olduğunda** kullanılır:
- Vendor fonksiyonuna **doğru parametrelerin** gitmesi (adapter testi: `assert_called_once_with(180.0, 5.0)`).
- Hangi vendor hatasının hangi uygulama hatasına çevrildiği (`side_effect = vendor_lib.CheckError(...)`).
- Retry mekanizması (kaç kez denendi), çağrı **sırası**, hata durumunda **hangi** API'nin çağrıldığı.

Mock kullanırken:
- Mümkünse `create_autospec(VendorSınıfı, instance=True)` (veya fonksiyon için `create_autospec(fonksiyon)`):
  vendor API'si değişirse mock da kırılır. Her vendor API'si klasik bir sınıf değildir (modül fonksiyonları, dinamik
  nesneler); autospec yapılamıyorsa `Mock(spec=...)` ya da küçük elle yazılmış bir stub kullanın.
- Sonuç üzerinden doğrulanabilecek şeyi etkileşimle doğrulamayın.
- **"Mock echo" yasak:** mock'a `return_value = True` verip fonksiyondan `True` geldiğini kontrol etmek hiçbir şey kanıtlamaz
  (adapter sonucu yok sayıp sabit `True` dönse de geçer). Adapter testinde sadece etkileşim doğrulanır; dönüş davranışını
  contract testler gerçek vendor ve fake üzerinde doğrular. Değerin aynen geçtiği gerçekten önemliyse ayırt edici bir
  sentinel (`object()`) kullanılır.
- Bir senaryo için farklı davranış gerekiyorsa önce `answers` ya da fake'i **alt sınıfla türetmeyi** deneyin.
- `@patch` birinci yöntem değildir; sadece değiştiremediğiniz ve enjekte edemediğiniz kod için, `autospec=True` ile.

## 7. Test türleri: ne, nerede, neden

| Tür | Klasör / marker | Neyi test eder | Double | Neden var |
|---|---|---|---|---|
| **Unit: algoritma** | `tests/unit/test_input_file_core.py` | `parse_input_file`, `decide_status`, `set_status`, rapor | Yok | İş kurallarının tamamı burada; en hızlı ve en ayrıntılı geri bildirim |
| **Unit: tek input file** | `tests/unit/test_input_file_job.py` | `process_input_file`: değişti / değişmedi / item hatası kaydedildi; batch ve programlama hataları **yutulmadı** | Fake | Karar + hata politikası, dosya olmadan |
| **Contract** | `tests/contract/` | **Aynı** kurallar fake'te **ve** gerçek kütüphanede | Fake + gerçek | Fake'in varsayımlarının gerçekle aynı olduğunu kanıtlar ("verified fake") |
| **Adapter sınırı** | `tests/contract/` + `prod` | Doğru vendor metodu + argüman; bilinen hatalar çevriliyor; bilinmeyen hata (`TypeError`) **çevrilmiyor** | `create_autospec` (etkileşim testi) | Vendor API'si değişirse ya da hata eşlemesi bozulursa burada kırılır |
| **Entegrasyon** | `tests/integration/`, `integration` marker'ı | `InputFileJob` + `run_cli` + **gerçek XML dosyaları** (`tmp_path`): döngü ortasında item hatası (devam), batch hatası (dur), olmayan klasör, ikinci koşu, çıkış kodları; `write_atomically` (temizlik, aynı içerik, fsync) | Dev: fake. Prod: gerçek | Döngü + dosya okuma/yazma + hata politikası birlikte doğru mu |
| **Golden dosya** | `tests/integration/test_input_file_golden.py` + `tests/data/input_files/` | Gerçek baytlar: BOM, CRLF, bildirim biçimi, kök dışı yorumlar korunuyor; Latin-1 ve DTD'li dosya `FAILED` ve dokunulmamış | Fake | Encoding ve biçim sadece gerçek baytlarla güvenilir test edilir (§5.3) |
| **Log** | `tests/integration/test_input_file_logging.py` | Dosya başına tek kayıt, doğru seviye ve alanlar; batch durması `ERROR` | Fake + `caplog` | Teşhis bilgisinin eksiksiz olduğunu garanti eder (§5.4) |
| **Robot sözleşmesi** | `test_contract_*` (`tests/integration/test_input_file_integration.py`) | Çıkış kodu değerleri ve stdout rapor satırlarının biçimi | Fake | Robot testlerinin dayandığı arayüz yanlışlıkla değişmesin (§7.1) |
| **Prod** | `prod` marker'ı + `pytest.importorskip("vendor_lib")` | Gerçek kütüphaneyle contract + uçtan uca CLI | Yok | Dev'de otomatik SKIPPED, prod'da çalışır |
| **Sistem** | *bu depoda yok* | Tüm sistem | – | Robot Framework ile ayrıca yapılır (§7.1) |

**Contract testlerin rolü (en önemli kural):**
Contract testler fixture parametresiyle **aynı test gövdesini** iki implementasyona karşı koşturur:
`params=["fake", pytest.param("vendor", marks=pytest.mark.prod)]`.
Dev'de sadece fake tarafı çalışır; prod'da gerçek kütüphane tarafı da çalışır.
**Kütüphane davranışı değişirse prod'daki contract testi kırılır → fake güncellenir → dev testleri yeniden güvenilir olur.**
Fake'e yeni bir davranış eklediğinizde onu **önce contract teste** yazın.

**Entegrasyon testleri neden ayrı klasör + marker:**
Dosya sistemine dokunurlar ve daha yavaştırlar. Ayrı tutmak `pytest -m "not integration"` ile hızlı geri bildirimi,
`pytest -m integration` ile seçici koşuyu mümkün kılar. **Az sayıda** tutulur: kritik akış başına bir mutlu yol
+ birkaç hata senaryosu. Ayrıntılı kural testleri unit katmanındadır.
Entegrasyon testinde **kontrol edilenler:** her input file'ın sonucu, **sadece `CHANGED` dosyaların** diskte değiştiği
(diğerleri bayt bayt aynı), item hatasından **sonraki** input file'ların da işlendiği, batch hatasında **durulduğu** ve sonraki
dosyalara dokunulmadığı, geride `.tmp` kalmadığı, ikinci koşunun hiçbir şey değiştirmediği.

**Hypothesis (property-based) nerede:**
- Algoritmada: "`set_status` sonrası status yeni değer olur, diğer değerler aynen kalır" (rastgele sıcaklık/basınç/status ile).
- XML'de (`input_file_docs` stratejisi: rastgele BOM, CRLF/LF, bildirim tırnağı, kök dışı yorumlar, Türkçe metin):
  "aynı status ile geri yazınca metin **birebir** aynı" (round trip) ve "`set_status` `<status>` dışında tek karakter
  değiştirmez".
- Contract'ta: "geçerli her girdi için `bool` döner ve aynı girdi aynı cevabı verir" (fake ve gerçek için).
Hypothesis yüzlerce girdi (sınır değerler dahil) üretir; bozan girdiyi en küçük hâline indirir.

### 7.1 pytest ile Robot Framework arasındaki sınır

| | pytest (bu depo) | Robot Framework (depo dışı) |
|---|---|---|
| Neyi test eder | Kodu: saf fonksiyonlar, port sözleşmeleri, tek dosya, döngü + dosya sistemi, CLI mantığı | Kurulu programı uçtan uca, gerçek ortamda (gerçek vendor, gerçek klasörler, gerçek çağırma biçimi) |
| Vendor | Dev'de fake, prod job'ında gerçek (`REQUIRE_VENDOR=1`) | Gerçek |
| Hız / sayı | Hızlı, çok sayıda, ayrıntılı | Yavaş, az sayıda, senaryo odaklı |
| Program çağrısı | `run_cli(...)` / `app.main([...])` süreç içinde | `python app.py KLASÖR` ayrı süreç |

**Sözleşme** (Robot sadece buna dayanmalı):
- Çıkış kodları: `0` hata yok, `1` en az bir `FAILED`, `2` kullanım hatası, `3` iş durduruldu.
- stdout raporu: her input file için `OUTCOME<TAB>yol<TAB>detay` (`OUTCOME` ∈ `CHANGED`/`UNCHANGED`/`FAILED`),
  son satır `TOTAL<TAB>changed=N<TAB>unchanged=N<TAB>failed=N`.
- İşlenen dosyanın diskteki son hâli (§5.3).

**Sözleşme değildir:** log satırlarının biçimi, stderr'deki `ABORTED: ...` metni, `detail` alanının tam metni.

Sözleşme pytest'te `test_contract_exit_code_values_are_fixed` ve `test_contract_report_format` ile sabitlenir.
Bu testler kırılıyorsa bir Robot testi de kırılacak demektir: rapor biçimini veya çıkış kodlarını değiştirmek
**bilinçli bir karardır**, kullanıcıya sorulur ve Robot testleriyle birlikte güncellenir.
pytest'te Robot'un işi taklit edilmez (gerçek vendor + gerçek ortamla uçtan uca senaryolar), Robot'ta da
pytest'in işi (her dal, her hata türü) tekrarlanmaz.

### 7.2 Profiling (cProfile): darboğaz nerede?

Amaç **hız ölçmek değil, zamanın nereye gittiğini görmek**. İki yol:

**1. Dev'de, fake ile: `perf` testi** (`tests/perf/test_profile_job.py`)
```bash
uv run pytest -m perf --no-cov -s                                  # 500 dosya, ilk 25 fonksiyon ekrana
PERF_FILES=5000 PERF_OUT=.perf uv run pytest -m perf --no-cov -s   # 5000 dosya, .perf/ altında kalır
```
- `tmp_path` altında gerçekçi bir karışım üretir (çoğu değişir, %10 geçersiz değer, %10 bozuk XML), işi `cProfile`
  altında koşar, `pstats` ile **kümülatif süreye göre ilk 25 fonksiyonu** basar, `input_file_job.prof` ve
  `input_file_job.prof.txt` dosyalarını yazar.
- `perf` ve `benchmark` marker'ları `pyproject.toml`'da `-m "not perf and not benchmark"` ile normal koşudan
  **hariçtir**; `-m perf` / `-m benchmark` bunu ezer.
- `--no-cov` şart: coverage izlemesi profili bozar. `-s`: tabloyu ekranda görmek için.
- **Süre assert'i yoktur**: süre makineye göre değişir, test kırılgan olur. Test sadece işin tamamlandığını ve
  profilin işi kapsadığını doğrular. Hız gerilemesini yakalamak istenirse ayrı karar verilir (ör. `pytest-benchmark`).
- Vendor fake olduğu için bu profil **bizim kodumuzu** gösterir (parse, yazma, log). Vendor'ın maliyetini görmez.
- Aynı dosyada **bellek kontrolü** (`test_memory_does_not_grow_per_file`, stdlib `tracemalloc`): ısınmadan sonra iki
  batch işlenir, aradaki kalıcı büyüme 256 KiB'tan az olmalı. Eşik bilerek geniş; kasıtlı 1 KiB/dosya sızıntıyla
  denendi ve yakalandı (~560 KiB). pytest'in log yakalaması (her kaydı saklar) hesaba katılmaz.
  `uv run pytest -m perf --no-cov -s -k memory` tepe belleği ve en çok büyüyen satırları basar.

**2. Prod'da, gerçek vendor ile: kod değişikliği gerekmez**
```bash
python -m cProfile -o run.prof app.py INPUT_KLASÖRÜ
python -c "import pstats; pstats.Stats('run.prof').strip_dirs().sort_stats('cumulative').print_stats(25)"
python -m pstats run.prof          # etkileşimli: sort cumulative / stats 25 / callers is_valid
```
Gerçek vendor çağrısının (`is_valid` → `vendor_lib`) payı burada görünür. Görsel inceleme için `snakeviz run.prof`
kullanılabilir; snakeviz projeye bağımlılık olarak **eklenmemiştir**, kurmak ayrı bir karardır.

**Okuma ipucu:** `cumtime` fonksiyonun ve çağırdıklarının toplamı, `tottime` sadece kendi içi. Önce `cumtime`'ı büyük
olan **bizim** fonksiyonumuza bakın, sonra onun içinde `tottime`'ı büyük olana. Optimizasyon **ölçmeden** yapılmaz;
yapılırsa önce/sonra profili karşılaştırılır ve davranış testleri yeşil kalır.

**Bilinen bulgu: BİLEREK optimize edilmedi (profil okuma örneği).** 500 dosyalık perf koşusunda (400'ü değişiyor):

| Ne | Profilde nasıl görünür | Nereden geliyor |
|---|---|---|
| **Çift parse** | `_parse_root` 900 çağrı (500 + 400) | Değişen her dosya iki kez parse edilir: `parse_input_file` değerleri okurken, `set_status` yeni XML'i üretirken. İki saf fonksiyon birbirinden bağımsız ve tek başına test edilebilir kalsın diye ağaç paylaşılmıyor |
| **Yazmadan önce okuma** | `read_bytes` 900 çağrı (500 + 400) | `_run_one` dosyayı bir kez okur; `write_atomically` hedefi tekrar okuyup içerik aynıysa yazmayı atlar (§5.2: gereksiz yazma yok, değişiklik zamanı korunur) |
| Geçici dosya + değiştirme | `mkstemp` ve `posix.replace` | Atomik yazmanın bedeli (§5.2) |

Bu maliyetler dosya başına milisaniyenin altında; asıl süre gerçek vendor çağrısından gelebilir (prod profiline bakın).
İkisi de **bilinçli olarak** yerinde bırakıldı: profil çıktısını okumayı öğretmek için tanıdık, açıklanmış bir örnek
olsunlar diye. Kaldırılırlarsa (ör. ağacı bir kez parse edip `set_status`'a vermek) bu tablo ve kural 40 güncellenir.
Not: metinde `<!DOCTYPE` geçen dosyalar için `_reject_dtd` üçüncü bir hızlı parse yapar; normal dosyalarda bu yoktur.

### 7.3 Teşhis araçları: hangi soru, hangi araç

Hiçbiri runtime bağımlılığı değildir; `pytest-benchmark` dev grubunda, diğerleri `uv run --with ARAÇ` ile tek seferlik.
Tüm komutlar ve ayrıntılar: [`references/diagnostics.md`](skills/python-di-testing/references/diagnostics.md).

| Soru | Araç | Komut (bu proje) | C++ karşılığı |
|---|---|---|---|
| Hangi fonksiyon yavaş? | `cProfile` (stdlib) | `uv run pytest -m perf --no-cov -s -k test_profile_batch` | gprof, `perf report` |
| Prod süreci neden yavaş? (kod değiştirmeden) | **py-spy** | `uv run --with py-spy py-spy record -o profile.svg -- python app.py KLASÖR` | `perf record -p` + FlameGraph |
| O fonksiyonun hangi satırı? | **line_profiler** | `uv run --with line_profiler python tools/line_profile.py KOPYA_KLASÖR` | VTune, `perf annotate` |
| Bellek / sızıntı | **tracemalloc**, **memray** (Linux/macOS) | `uv run pytest -m perf --no-cov -s -k memory` | Valgrind, heaptrack |
| Adım adım hata ayıklama | **pdb**, **debugpy** (VS Code) | `python -m pdb app.py KLASÖR`, `uv run pytest --pdb` | gdb, lldb |
| Dünden yavaş mı? | **pytest-benchmark** | `uv run pytest -m benchmark --no-cov --benchmark-compare` | Google Benchmark |
| Testler hatayı yakalıyor mu? | **mutmut** (WSL) | `uv run --with mutmut mutmut run` | Mull |
| Statik hatalar | **ruff**, **mypy** | `uv run ruff check`, `uv run mypy` | clang-tidy, `-Wall -Werror` |

Sıra: önce **ölç** (cProfile / py-spy), sonra **daralt** (line_profiler), sonra değiştir, sonra **kilitle**
(pytest-benchmark). `tools/line_profile.py` ve memray/py-spy komutları input file'ları gerçekten işler: kopyada çalıştırın.

### 7.4 Performans gerilemesi (pytest-benchmark)

`tests/perf/test_benchmark_job.py` iki ölçüm yapar: bellekte tek dosya işleme (`process_input_file`, en kararlı) ve
diskte tek dosya uçtan uca (her turdan önce dosya eski hâline döner). Test kodunda **sabit süre eşiği yoktur**; eşik
sadece karşılaştırma komutunda ve kayıtlı baseline'a göredir.

```bash
uv run pytest -m benchmark --no-cov --benchmark-autosave                                      # baseline kaydet
uv run pytest -m benchmark --no-cov --benchmark-compare --benchmark-compare-fail=median:25%   # %25 yavaşsa FAIL
uv run pytest-benchmark compare                                                               # kayıtları karşılaştır
```
- Baseline'lar `.benchmarks/` altındadır (git'e girmez) ve **makineye özeldir**: sadece aynı makinede/CI runner'da karşılaştırın.
- Müşteri "yavaş" dediyse: düzeltmeden sonra baseline kaydedin, CI'da `--benchmark-compare-fail` ile koşun; yavaşlık
  sessizce geri gelirse koşu kırılır.

## 8. Sadece prod'da olan kütüphane: kurallar

1. Prod-only kütüphaneyi import eden kod **tek bir modülde** toplanır (`app.py`: adapter + factory + CLI).
   `input_file_job.py`, fake'ler ve unit testler o modülü import etmez.
2. Bu modüle dokunan her test `@pytest.mark.prod` taşır ve **önce** `pytest.importorskip("vendor_lib")` çağırır,
   sonra `from app import ...` yapar (test fonksiyonunun içinde).
3. `mypy` için `[[tool.mypy.overrides]] module = ["vendor_lib"] ignore_missing_imports = true`.
   Vendor'dan gelen `Any` değer tipli bir değişkene atanarak döndürülür (`result: bool = self._checker.check(...)`).
4. Coverage eşiği (%100) **dev'de** `input_file_job.py` için uygulanır; `app.py` prod testleriyle doğrulanır (simülasyonla da %100).
   CLI mantığı (`run_cli`: rapor, çıkış kodları) bu yüzden `input_file_job.py`'dedir; `app.main` sadece argv + gerçek job verir.
5. `prod_sim/` sadece öğretim ve deneme içindir; gerçek projede kütüphane prod ortamında kuruludur.
6. **Prod job'ında `REQUIRE_VENDOR=1` zorunludur.** `importorskip` dev'de doğrudur, ama prod CI'da kütüphane
   kurulamamışsa prod testleri de sessizce SKIPPED olur ve job yeşil görünür; gerçek vendor hiç doğrulanmamış olur.
   `REQUIRE_VENDOR=1` verildiğinde `tests/conftest.py` vendor'ı import etmeyi dener; edilemezse pytest **hiçbir test
   koşmadan** hata verir (çıkış kodu `4`). Kontrol `tests/vendor_requirement.py`'de, testi `tests/unit/test_vendor_requirement.py`'de.
   ```bash
   REQUIRE_VENDOR=1 pytest -m prod --no-cov                 # prod CI (Linux)
   $env:REQUIRE_VENDOR="1"; pytest -m prod --no-cov          # Windows PowerShell
   ```
   `prod_sim` ile geçen bir koşu sadece simüle edilmiş prod yolunu doğrular, gerçek vendor davranışını değil.

## 9. İş akışı: yeni bir özellik / yeni bir 3rd party çağrısı eklerken

Adımları **sırayla** uygulayın:

1. **Veriyi tanımla:** yeni alanlar varsa frozen dataclass'a ekle.
2. **Algoritmayı saf fonksiyon olarak yaz** (`input_file_job.py` algoritma bölümü). I/O yok, durum yok.
   → `tests/unit/test_input_file_core.py`'ye parametrize testler (sınır değerler + hatalı girdi). Değişmez bir kural varsa Hypothesis.
3. **Yeni bir dış bağımlılık mı var?**
   1. Değiştirilebilir ya da davranışı etkileyen bir sınırsa (§5) kendi isimlerinle bir `Protocol` tanımla.
      Vendor hatalarını hangi uygulama hatalarına çevireceğine karar ver ve §5.1 tablosuna ekle (item mı, batch mı?).
      Küçük, deterministik bir yardımcıysa Protocol yazma, doğrudan kullan.
   2. Adapter yaz: sadece vendor çağrısı + isim çevirisi + **bilinen** vendor hatalarının çevirisi. İş mantığı ve
      `except Exception` yok. Protocol'ü açıkça miras alsın.
      Kütüphane sadece prod'daysa adapter `app.py`'ye gider (§8).
   3. `tests/fakes.py`'ye **girdiye göre cevap veren** fake ekle (basit çalışan mantık + `answers` sözlüğü).
   4. `tests/contract/` altına fixture parametreli contract testleri yaz (fake + gerçek; gerçek prod-only ise `prod` marker'ı).
   5. Adapter için `create_autospec` ile etkileşim testleri: doğru metoda doğru argüman, her bilinen vendor hatası doğru
      uygulama hatasına çevriliyor, bilinmeyen hata (`TypeError`) çevrilmeden yukarı çıkıyor.

   Bu alt adımların hepsinin kopyalanabilir iskeleti:
   [`references/new-boundary-template.md`](skills/python-di-testing/references/new-boundary-template.md).
4. **Kontrol katmanını güncelle:** yeni port constructor'dan enjekte edilir. Item hataları kaydedilir, `BatchError`
   yukarı çıkar, başka hiçbir şey yakalanmaz (§5.1). → `tests/unit/test_input_file_job.py`'de fake ile, **sonuca** bakan
   testler + batch/programlama hatasının yutulmadığını gösteren testler.
5. **Factory'yi güncelle** (`app.create_job()`): gerçek adapter'ı bağla.
6. **Entegrasyon:** dosya okuma/yazma veya döngü davranışı değiştiyse `tests/integration/`'a gerçek dosyalarla
   bir mutlu yol + item hatası (devam) + batch hatası (dur) senaryosu ekle.
7. **Doğrula:** `uv run pytest` (coverage %100), `uv run mypy`, `uv run ruff check`, `uv run ruff format`.
   Prod'da veya simülasyonda `pytest -m prod --no-cov`. Tam "bitti" listesi:
   [`references/done-checklist.md`](skills/python-di-testing/references/done-checklist.md).

## 10. Araçlar ve neden seçildi (pyproject.toml)

| Araç / ayar | Ne yapar | Neden |
|---|---|---|
| **pytest 9** `[tool.pytest]` | Ayarlar doğal TOML | pytest 9 ile gelen güncel format |
| `strict = true` | Yanlış yazılmış marker/ayar, beklenmedik geçen `xfail` hata olur | Sessiz hataları önler; `-m integratoin` gibi yazım hataları yakalanır |
| `--import-mode=importlib` | Test modüllerini `sys.path`'e dokunmadan yükler | Yeni projeler için pytest'in önerisi |
| `pythonpath = [".", "tests"]` | `input_file_job`, `fakes`, `xml_samples` import edilebilir | Fake'ler ve örnek veriler testlerde ortak |
| `markers` (`integration`, `prod`) | Test gruplarını seçmeye yarar | Hızlı/yavaş ve dev/prod ayrımı |
| **pytest-cov** + `branch = true`, `fail_under = 100` | Satır **ve** dal kapsamı; düşerse koşu başarısız | Test edilmemiş karar dalı kalmaz (ama bkz. §10.1) |
| **pytest-randomly** | Test sırasını her koşuda karıştırır (`--randomly-seed=last` ile tekrar) | Testler arası gizli bağımlılığı yakalar |
| **Hypothesis** | Property-based test | Elle düşünülmeyen sınır girdilerini bulur (XML round trip dahil, §7) |
| **pytest-benchmark** (dev) | Süre ölçümü + baseline karşılaştırma | Performans gerilemesini yakalar (§7.4); `benchmark` marker'ı normal koşuda hariç |
| **mutmut** (tek seferlik) + `[tool.mutmut]` | Mutation testing | %100 coverage'ın anlamlı olup olmadığını gösterir (§10.2); bağımlılık değil |
| **mypy 2** `strict` | Statik tip kontrolü | Protocol uyumunu derleme zamanındaki gibi doğrular |
| **ruff** (`PT` kuralları dahil) | Lint + format | Tek, hızlı araç; pytest stilini de denetler |
| **uv** + `[dependency-groups]` + `uv.lock` | Kurulum ve sürüm sabitleme | Tek komut, herkeste aynı sürümler (PEP 735) |

### 10.1 Coverage: hedef %100, amaç anlamlı davranış

%100 branch coverage hedefi korunur, çünkü bu küçük kod tabanında test edilmemiş her dal bir karardır.
Ancak %100 **kalite garantisi değildir**: amaç, satırları "çalıştırmak" değil **anlamlı davranışları** (karar, hata
politikası, dosyaya etkisi) doğrulamaktır. Sadece coverage için yazılmış, hiçbir şey kanıtlamayan test yazılmaz.

Test etmenin maliyeti kazancından büyükse (savunma amaçlı kod, platforma özgü kod, ince vendor wrapper'ları,
pratikte oluşturulamayan hata yolları) satır `# pragma: no cover` ile işaretlenebilir, **şartı**: aynı satıra nedenini yazmak.
`# pragma: no cover  # Windows'a özgü; CI'da Windows yok` gibi. Nedensiz `pragma` kabul edilmez.

### 10.2 Mutation testing (mutmut): %100 coverage gerçekten anlamlı mı?

Coverage "her satır çalıştı" der; mutmut "satır **değişince** bir test kırılıyor mu?" diye sorar. `input_file_job.py`'de
küçük değişiklikler (mutant) yapar (`==` → `!=`, `True` → `False`, `"metin"` → `"XXmetinXX"`, argümanı `None` yapmak) ve
her biri için testleri koşar. Ayarlar `pyproject.toml` → `[tool.mutmut]`. Bağımlılık değildir:

```bash
uv run --with mutmut mutmut run              # ~20 sn; mutants/ klasörü (git'e girmez, ruff hariç tutar)
uv run --with mutmut mutmut results          # sağ kalanların listesi
uv run --with mutmut mutmut show MUTANT_ADI  # mutantın diff'i
```
**Windows'ta yerel çalışmaz** (mutmut 3 `fork` kullanır): WSL içinde çalıştırın.

**Son koşu (17 Aralık 2026): 336 mutanttan 311'i öldürüldü, 25'i sağ kaldı → skor %92.6.**
İlk koşuda iki gerçek boşluk çıktı ve testlerle kapatıldı:
- `mkstemp(dir=None)` mutantı sağ kalıyordu: geçici dosyanın **hedefle aynı klasörde** oluşturulduğunu (§5.2) hiçbir test
  doğrulamıyordu → `test_temp_file_is_created_next_to_target`.
- Okunamayan dosyanın `FAILED` sonucunda `path=None` mutantı sağ kalıyordu → testte yol da kontrol ediliyor.

Kalan 25 mutantın türleri:
- **Eşdeğer** (davranış aynı, öldürülemez): `"utf-8"` → `"UTF-8"`, `Parse(xml, True)` → `Parse(xml)`, `missing_ok=True` →
  `missing_ok=None/False` gibi sadece hata yolunda fark eden temizlik detayları.
- **Bilerek test edilmeyen biçim detayı**: log mesajının metni (testler `extra` alanlarına bakar, §5.4), geçici dosyanın
  ön ek/son ek adı, hata mesajındaki metin.
- **Küçük, bilinçli açıklar** (örnek olarak bırakıldı): `name` attribute'u olmayan dosyada varsayılan değer,
  `encoding="utf_8"` yazımı, `rindex` → `index` (kökün kapanış etiketi bir kez geçtiğinde aynı sonuç).

Skor hedefi yoktur (kural 29): amaç sayıyı büyütmek değil, sağ kalan her mutantı **okuyup** "eksik test mi, eşdeğer mi,
bilinçli mi" diye sınıflandırmaktır. Eksik test ise test eklenir.

## 11. Bilerek kullanılmayanlar

- **Varsayılan olarak mock** (her yerde `MagicMock` + `assert_called_*`): uygulama detayına bağlar. Mock sadece etkileşimin kendisi önemliyken (§6).
- **Algoritmalar için sınıf hiyerarşisi** (strategy/visitor vb.): saf fonksiyonlar daha az kodla aynı işi yapar (§4).
- **DI container** (dishka, dependency-injector vb.): script ölçeğinde elle yazılmış `create_job()` daha basit.
- **`@patch` birinci yöntem olarak**: string yola ve iç implementasyona bağlı, refactor'da kırılır.
- **`except Exception`** (adapter dahil): programlama hatalarını vendor/item hatası gibi gösterip gizler (§5.1).
- **Çok sayıda entegrasyon testi**: yavaş ve kırılgan; sistem seviyesi zaten Robot Framework'te.
- **lxml**: standart `xml.etree` yeterli; XPath/XSD/biçim koruma gerçekten gerekirse ayrıca karar verilir (§5.3).
- **defusedxml**: prod'a yeni runtime bağımlılığı getirirdi. Aynı DTD/entity yasağı stdlib ile yapılır (§5.3).
- **Regex veya `minidom` ile XML**: yorum, CDATA, entity ve encoding durumlarında sessizce bozar.
- **Teşhis için `print`**: log seviyesi/filtre yok, rapor çıktısını kirletir (§5.4).

## 12. gmock → unittest.mock eşlemesi (etkileşim testleri için)

Genel C++ → Python sözlüğü (interface, RAII, `TEST_P`, gcov, araçlar, tuzaklar): [`CPP_TO_PYTHON.md`](CPP_TO_PYTHON.md).

| gmock | Python |
|---|---|
| `EXPECT_CALL(m, f(x)).WillOnce(Return(v))` | `m.f.return_value = v` |
| Ardışık `WillOnce(...)` | `m.f.side_effect = [v1, v2]` |
| `WillOnce(Throw(e))` | `m.f.side_effect = e` |
| `.Times(1)` + argüman kontrolü | `m.f.assert_called_once_with(x)` |
| `.Times(0)` | `m.f.assert_not_called()` |
| `InSequence` | `assert m.f.call_args_list == [call(...), call(...)]` |

## 13. Kaynaklar

- *Software Engineering at Google*, Bölüm 13 "Test Doubles": gerçek > fake > mock sırası, fake'lerin contract testle
  doğrulanması, durum testinin etkileşim testine tercihi: https://abseil.io/resources/swe-book/html/ch13.html
- pytest Good Integration Practices (importlib import modu, strict mod): https://docs.pytest.org/goodpractices.html
- Hypothesis: https://hypothesis.works/
- PEP 735, dependency groups: https://peps.python.org/pep-0735/
- Python `os.replace` (aynı dosya sisteminde atomik): https://docs.python.org/3/library/os.html#os.replace
- Python XML güvenlik açıkları (billion laughs, XXE): https://docs.python.org/3/library/xml.html#xml-vulnerabilities
- Kütüphanelerde logging yapılandırması: https://docs.python.org/3/howto/logging.html#configuring-logging-for-a-library
