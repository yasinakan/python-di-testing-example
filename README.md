# backup_job: Python'da test edilebilir kod ve unit test örneği

Kontrolünüzde **olmayan** (3rd party) ve sadece `bool` döndüren bir dış bağımlılığı
kullanan kodun nasıl test edilebilir kurulacağını gösteren tek dosyalık örnek.
C++'taki *interface + dependency injection + factory + gmock* yapısının güncel Python karşılığıdır.

Kullanılan yaklaşımlar:

- Functional Core / Imperative Shell
- Kendi Protocol'ünüz (port) ve 3rd party için adapter
- Mock yerine **doğrulanmış fake** (contract test)
- Sadece 3rd party sınırında autospec'li mock
- `mypy --strict` ile statik doğrulama

## Çalıştırma

```bash
pip install pytest mypy

python backup_job.py              # gerçek çalıştırma → STARTED veya SKIPPED
pytest -q backup_job.py           # 10 test
mypy --strict backup_job.py       # tip kontrolü (CI'da da çalıştırın)
```

## Yapı

```
                 ┌─────────────────────────────┐
                 │ decide(has_space) -> str    │  1. Functional core
                 │ saf, I/O yok, double yok    │
                 └──────────────▲──────────────┘
                                │
 BackupJob.run(target) ─────────┘                    4. Imperative shell
        │ kullanır                                      (I/O + çekirdeğe devir, if yok)
        ▼
 SpaceChecker (Protocol)                             2. Port: SİZİN arayüzünüz
        ▲                    ▲
        │ implements         │ implements
 VendorSpaceChecker     FakeSpaceChecker             3. Adapter  /  test fake'i
        │
        ▼
 3rd party DiskChecker.check()                       değiştiremezsiniz

 create_job()                                        5. Factory: gerçek nesneleri bağlar
```

| Parça | Görevi | C++ karşılığı |
|---|---|---|
| `decide()` | Saf iş kuralı | Saf fonksiyon / value logic |
| `SpaceChecker` | Sizin arayüzünüz (`typing.Protocol`) | Abstract interface |
| `VendorSpaceChecker` | 3rd party'yi saran ince adapter | Adapter / wrapper |
| `BackupJob` | I/O yapıp kararı çekirdeğe bırakan kabuk | Constructor injection alan sınıf |
| `create_job()` | Gerçek nesneleri bağlar | Factory method |
| `FakeSpaceChecker` | Çalışan basit in-memory implementasyon | Elle yazılmış fake |
| `create_autospec(...)` | Arayüze bağlı mock | gmock `MOCK_METHOD` |

> Örnek tek dosyada çalışsın diye `DiskChecker` dosyanın başında taklit edildi.
> Gerçek projede o bölümü silip `from vendor_lib import DiskChecker` kullanın.

## Test katmanları

| | Ne test edilir | Araç | Neden |
|---|---|---|---|
| **A. Çekirdek** | `decide()` | Hiçbiri, sadece girdi → çıktı | Saf fonksiyon, double gerekmez |
| **B. Kabuk** | `BackupJob` | `FakeSpaceChecker` | Sonuca bakar, refactor'a dayanıklı |
| **C. Contract** | Fake **ve** gerçek adapter | Aynı testler iki implementasyonda | Fake gerçeğinden uzaklaşamaz |
| **D. Adapter sınırı** | `VendorSpaceChecker` | `create_autospec(DiskChecker)` | Kütüphane API'si değişirse kırılır |

### A. Functional Core / Imperative Shell

Kararlar saf fonksiyonlarda, I/O dış kabukta. Mantık büyüdükçe `decide()` gibi
fonksiyonlara eklenir ve hiç mock gerektirmeden kapsamlı test edilir.
Kabuk (`BackupJob`) içinde `if` olmadığı için birkaç testle yetinilir.

### B + C. Mock yerine doğrulanmış fake

`FakeSpaceChecker` gerçekten çalışan basit bir implementasyon. Testler "hangi metod
çağrıldı?" yerine "sonuç ne?" sorusuna bakar, bu yüzden refactor'da kırılmaz.

Fake'in riski, zamanla gerçek davranıştan uzaklaşmasıdır. Bunu **contract testler**
önler: `checker_and_path` fixture'ı aynı testleri hem fake'e hem gerçek adapter'a
(gerçek kütüphane + `tmp_path`) karşı çalıştırır. Yeni bir davranış kuralı
eklediğinizde onu contract teste yazın; iki implementasyon da geçmek zorunda.

### D. 3rd party sınırında autospec

*"Don't mock what you don't own"*: 3rd party iş mantığında doğrudan mock'lanmaz.
Sadece adapter'ın ona doğru argümanlarla delege ettiği autospec'li mock ile kontrol edilir.
Autospec gerçek sınıftan üretildiği için kütüphanenin API'si değişirse test kırılır.

## Statik doğrulama: `mypy --strict`

Adapter ve fake, `SpaceChecker`'ı **açıkça miras alır**. Böylece mypy, imzaların
Protocol ile uyumlu olduğunu doğrulamak zorunda kalır. Örneğin fake yanlışlıkla
`str` döndürürse:

```
error: Incompatible return value type (got "str", expected "bool")
```

Bu, C++ derleyicisinin interface uyumsuzluğunu yakalamasının Python'daki karşılığıdır.
`mypy --strict`'i CI'a ekleyin.

## Ne zaman mock, ne zaman fake?

- **Saf mantık** → double yok, doğrudan test.
- **Durum tutan veya davranışı olan bağımlılık** (dosya, DB, kuyruk, servis) → fake + contract test.
- **"Bu çağrı tam olarak bu argümanlarla yapıldı mı?" önemliyse** → `create_autospec` ile mock.
- **Saat, rastgelelik** → enjekte edin (ör. `clock: Callable[[], datetime]`).
- **Değiştiremediğiniz kod** → son çare `@patch(..., autospec=True)`, kullanıldığı modüle uygulanır.

## gmock → unittest.mock hızlı eşleme

| gmock | Python |
|---|---|
| `EXPECT_CALL(m, f(x)).WillOnce(Return(v))` | `m.f.return_value = v` |
| Ardışık `WillOnce(...)` | `m.f.side_effect = [v1, v2]` |
| `WillOnce(Throw(e))` | `m.f.side_effect = e` |
| `.Times(1)` + argüman kontrolü | `m.f.assert_called_once_with(x)` |
| `.Times(0)` | `m.f.assert_not_called()` |
| `InSequence` | `assert m.f.call_args_list == [call(...), call(...)]` |

## Bilerek kullanılmayanlar

- **DI container** (dishka, dependency-injector vb.): büyük uygulamalar için.
  Script ölçeğinde elle yazılmış `create_job()` daha basit ve okunur.
- **`@patch` birinci yöntem olarak**: string yola ve iç implementasyona bağlı,
  refactor'da kırılır. Sadece değiştiremediğiniz kod için.
