# input_file_job: XML input file toplu işleme ve test mimarisi

Bu depo, **kontrolünüzde olmayan** ve **sadece prod'da kurulu** bir 3rd party kütüphaneyi kullanan
bir Python script'inin nasıl test edilebilir kurulacağını ve hangi testin neden yazıldığını gösteren
**referans yapıdır**. Yeni özellikler (insan ya da yapay zekâ tarafından) bu dosyadaki kurallara göre eklenmelidir.
Kuralların kısa, uygulanabilir hâli (yapay zekâ araçları için skill dosyası):
[`skills/python-di-testing/SKILL.md`](skills/python-di-testing/SKILL.md).
Claude Code otomatik yüklesin isterseniz bu klasörü `.claude/skills/python-di-testing/` altına kopyalayın.

C++ OOP geçmişinden gelenler için: *interface + dependency injection + factory* aynen var;
fark şu ki **gMock tarzı test başına beklenti yazılmaz, elle yazılmış fake kullanılır** (§6) ve
**algoritmalar sınıf değil saf fonksiyondur** (§4).

---

## 1. Ne yapıyor, kapsam ne

Script bir klasördeki **çok sayıda XML input file'ı döngüde** işler. Her input file için:

1. XML dosyasını oku, gerekli değerleri çıkar (`temperature`, `pressure`, `status`).
2. Bu değerlerle **3rd party kütüphanenin** fonksiyonunu çağır → `True` / `False`.
3. Sonuca göre XML'deki bir değeri değiştir (`True` ve henüz onaylı değilse `<status>approved</status>`).
4. Değiştiyse dosyayı **yerinde** (atomik olarak) geri yaz.
5. Input file'ın sonucunu **kaydet**: hangi dosya, `CHANGED` / `UNCHANGED` / `FAILED`, neden.
6. **Item seviyesi** hata (bozuk XML, kütüphanenin o değerleri reddetmesi, okunamayan dosya) → kaydet ve sonraki
   input file ile devam et. **Batch seviyesi** hata (input klasörü yok, kütüphanenin servisine hiç ulaşılamıyor) →
   **dur**, o ana kadarki sonuçları raporla (§5.1).

Sonunda bir **özet rapor** basılır: her input file için bir satır + `TOTAL changed=… unchanged=… failed=…`.
CLI çıkış kodu: `0` hata yok, `1` en az bir `FAILED`, `2` kullanım hatası, `3` iş durduruldu (batch hatası).

- Gerçek kütüphane (`vendor_lib`) **sadece prod ortamında kurulu**; dev makinesinde yoktur.
  Bu yüzden dev'deki testler onun yerine **DI ile verilen fake'i** kullanır.
- **Sistem seviyesi testler bu deponun kapsamı dışındadır**; ayrıca Robot Framework ile yapılır.
- Örnekteki alan adları (`temperature`, `pressure`, `status`) ve kural temsilîdir; gerçek input file'ınıza göre değiştirin.

## 2. Hızlı başlangıç

```bash
uv sync                                  # .venv + dev araçları, sürümler uv.lock'tan

uv run pytest                            # dev: tüm testler, prod testleri SKIPPED, coverage %100 zorunlu
uv run pytest -m "not integration"       # sadece unit + contract (en hızlı geri bildirim)
uv run pytest -m integration --no-cov    # sadece entegrasyon testleri
uv run mypy                              # strict tip kontrolü
uv run ruff check && uv run ruff format  # lint + format

# PROD'da (vendor_lib kurulu)
pytest -m prod --no-cov                  # gerçek kütüphaneyle contract + uçtan uca testler
python app.py INPUT_KLASÖRÜ             # tüm *.xml dosyalarını işler, raporu basar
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
  xml_samples.py              # örnek input file XML üreticisi (ortak)
  unit/test_input_file_core.py    # saf fonksiyonlar: double yok, dosya yok
  unit/test_input_file_job.py     # tek input file işleme: fake ile, dosya yok
  contract/                   # aynı testler: fake'e VE gerçek kütüphaneye karşı
  integration/                # InputFileJob + run_cli + gerçek XML dosyaları (tmp_path): item/batch hataları,
                              #   atomik yazma (test_atomic_write.py)
pyproject.toml                # bağımlılıklar + pytest/coverage/mypy/ruff ayarları
uv.lock                       # sabitlenmiş sürümler (git'e eklenir)
skills/python-di-testing/SKILL.md   # bu README'nin yapay zekâ için kural özeti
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
 InputFileJob.run (döngü) → _run_one (oku / yaz, OSError) → process_input_file     KONTROL (shell)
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
- **XML'i koru:** sadece `<status>` metni değişir; yorumlar ve diğer değerler korunur (kök elemanın dışındaki yorumlar hariç).
- **Deterministik sıra:** `find_input_files` dosyaları sıralı döner; rapor her koşuda aynı sırada.

### 5.1 Hata politikası: ne yakalanır, ne durdurur

| Hata | Örnek | Tür | Davranış | Neden |
|---|---|---|---|---|
| `InputFileError` | Bozuk XML, eksik/sayısal olmayan alan | item | `FAILED` kaydet, devam et | Sadece o dosyayı etkiler |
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
| **Prod** | `prod` marker'ı + `pytest.importorskip("vendor_lib")` | Gerçek kütüphaneyle contract + uçtan uca CLI | Yok | Dev'de otomatik SKIPPED, prod'da çalışır |
| **Sistem** | *bu depoda yok* | Tüm sistem | – | Robot Framework ile ayrıca yapılır |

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
- Contract'ta: "geçerli her girdi için `bool` döner ve aynı girdi aynı cevabı verir" (fake ve gerçek için).
Hypothesis yüzlerce girdi (sınır değerler dahil) üretir; bozan girdiyi en küçük hâline indirir.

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
4. **Kontrol katmanını güncelle:** yeni port constructor'dan enjekte edilir. Item hataları kaydedilir, `BatchError`
   yukarı çıkar, başka hiçbir şey yakalanmaz (§5.1). → `tests/unit/test_input_file_job.py`'de fake ile, **sonuca** bakan
   testler + batch/programlama hatasının yutulmadığını gösteren testler.
5. **Factory'yi güncelle** (`app.create_job()`): gerçek adapter'ı bağla.
6. **Entegrasyon:** dosya okuma/yazma veya döngü davranışı değiştiyse `tests/integration/`'a gerçek dosyalarla
   bir mutlu yol + item hatası (devam) + batch hatası (dur) senaryosu ekle.
7. **Doğrula:** `uv run pytest` (coverage %100), `uv run mypy`, `uv run ruff check`, `uv run ruff format`.
   Prod'da veya simülasyonda `pytest -m prod --no-cov`.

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
| **Hypothesis** | Property-based test | Elle düşünülmeyen sınır girdilerini bulur |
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

## 11. Bilerek kullanılmayanlar

- **Varsayılan olarak mock** (her yerde `MagicMock` + `assert_called_*`): uygulama detayına bağlar. Mock sadece etkileşimin kendisi önemliyken (§6).
- **Algoritmalar için sınıf hiyerarşisi** (strategy/visitor vb.): saf fonksiyonlar daha az kodla aynı işi yapar (§4).
- **DI container** (dishka, dependency-injector vb.): script ölçeğinde elle yazılmış `create_job()` daha basit.
- **`@patch` birinci yöntem olarak**: string yola ve iç implementasyona bağlı, refactor'da kırılır.
- **`except Exception`** (adapter dahil): programlama hatalarını vendor/item hatası gibi gösterip gizler (§5.1).
- **Çok sayıda entegrasyon testi**: yavaş ve kırılgan; sistem seviyesi zaten Robot Framework'te.
- **lxml / defusedxml**: kendi input file'larımız için standart `xml.etree` yeterli. XML güvenilmeyen bir kaynaktan
  geliyorsa `defusedxml` kullanın.

## 12. gmock → unittest.mock eşlemesi (etkileşim testleri için)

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
