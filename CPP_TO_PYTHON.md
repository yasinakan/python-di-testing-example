# C++ → Python sözlüğü (bu proje için)

C++ (OOP, GoogleTest/gMock, DCI) geçmişinden gelen biri için kısa harita. "Bu depoda" sütunu kuraldır;
genel Python'da başka seçenekler de vardır. Gerekçeler: [`README.md`](README.md). Kurallar:
[`skills/python-di-testing/SKILL.md`](skills/python-di-testing/SKILL.md).

## 1. Dil kavramları

| C++ | Python | Bu depoda | Not |
|---|---|---|---|
| Abstract class / pure virtual interface | `typing.Protocol` | `InputFileValidator` | Yapısal tip: miras zorunlu değil, ama adapter ve fake açıkça miras alır ki mypy imzayı doğrulasın |
| Concrete implementation (`: public IFoo`) | Protocol'ü miras alan sınıf | `VendorInputFileValidator`, `FakeInputFileValidator` | |
| `std::function<R(A)>` | `Callable[[A], R]` | Sadece küçük, durumsuz yardımcılar (`clock`) | Fake + contract test olan port her zaman Protocol |
| Constructor injection | `__init__(self, dep: Port)` | `InputFileJob(validator)` | DI container yok |
| Factory / composition root | Modül fonksiyonu | `app.create_job()` | |
| `struct` / POD / value object | `@dataclass(frozen=True)` | `InputFileValues`, `InputFileResult` | `==` ve `repr` hazır gelir |
| `const` nesne | `frozen=True` | | `frozen` **sığdır** (shallow): alanlarda `tuple` kullan, `list` değil |
| `enum class` | `enum.Enum` | `Outcome` | Karşılaştırma `is` ile |
| Serbest fonksiyon / namespace içi fonksiyon | Modül seviyesinde fonksiyon | `parse_input_file`, `decide_status` | DCI "interaction": algoritma sınıf değil saf fonksiyon |
| Header (`.h`) / forward declaration | Yok; modül + tip ipuçları + `from __future__ import annotations` | | |
| `#ifdef PROD` ile derleme dışı kod | Sadece prod'da import edilen modül | `app.py` (`import vendor_lib`) | Dev'de import edilmez, testler `importorskip` ile korur |
| RAII | `with` / context manager | `os.fdopen(...)` bloğu | Destructor'a (`__del__`) güvenme |
| `noexcept`, hata kodu | Exception sınıf hiyerarşisi | `InputFileError` (item), `BatchError` (batch) | `except Exception` yasak, bilinen tipleri yakala |
| `catch (...)` | `except BaseException` | Sadece temizlik + `raise` (`write_atomically`) | Yutmak yasak |
| `std::optional<T>` | `T \| None` | `decide_status -> str \| None` | |
| `std::vector` / `std::array` (salt okunur) | `list` / `tuple` | Veri nesnelerinde `tuple` | |
| `std::map` / `std::unordered_map` | `dict` | `answers` sözlüğü (fake) | Ekleme sırası korunur |
| `static_assert`, derleyicinin tip kontrolü | `mypy --strict` | `uv run mypy` | Çalışma zamanında tip kontrolü yok |
| CMake + vcpkg/conan | `uv` + `pyproject.toml` + `uv.lock` | | `dependency-groups` = dev bağımlılıkları |

## 2. Test kavramları

| C++ (GoogleTest / gMock) | Python (pytest) | Bu depoda |
|---|---|---|
| `TEST(Suite, Name)` | `def test_name() -> None:` | |
| `TEST_F` + fixture sınıfı | `@pytest.fixture` fonksiyonu (function scope) | `input_files(tmp_path)` |
| `SetUp`/`TearDown` | `yield` fixture | |
| `TEST_P` / `INSTANTIATE_TEST_SUITE_P` | `@pytest.mark.parametrize(..., ids=[...])` | |
| Aynı testi iki implementasyona koşmak (typed tests) | Parametreli fixture: `params=["fake", pytest.param("vendor", marks=pytest.mark.prod)]` | Contract testler |
| `EXPECT_EQ(a, b)` / `ASSERT_EQ` | `assert a == b` (pytest ayrıntılı fark gösterir) | |
| `EXPECT_THROW(stmt, E)` | `with pytest.raises(E, match=...):` | |
| `GTEST_SKIP()` | `pytest.importorskip(...)` / `pytest.skip(...)` | Sadece prod-only vendor için |
| `--gtest_filter` | `-m integration`, `-k isim` | Marker'lar `pyproject.toml`'da |
| `--gtest_shuffle` | `pytest-randomly` (varsayılan açık) | |
| gMock `MOCK_METHOD` + `EXPECT_CALL` | **Elle yazılmış fake** (varsayılan); etkileşim önemliyse `create_autospec(..., spec_set=True)` | README §6, §12 |
| `NiceMock` / `StrictMock` | `Mock(spec=...)` / `create_autospec(..., spec_set=True)` | Olmayan attribute'a erişim hata verir |
| Test için global'i değiştirme / link seam | `monkeypatch` | Sadece tek dar sınırda (kural 34) |
| Golden file testi | `tests/data/input_files/*.xml` + `*.expected.xml` | README §5.3 |

gMock ifadelerinin satır satır karşılığı: README §12.

## 3. Araçlar

| C++ | Python | Bu depoda komut |
|---|---|---|
| clang-format | `ruff format` | `uv run ruff format` |
| clang-tidy | `ruff check` | `uv run ruff check` |
| `-Wall -Wextra -Werror` + tip sistemi | `mypy --strict` | `uv run mypy` |
| gdb / lldb / VS debugger | `pdb`, `debugpy` (VS Code) | `python -m pdb app.py KLASÖR`, `uv run pytest --pdb` |
| gprof, `perf record/report` | `cProfile` + `pstats` | `uv run pytest -m perf --no-cov -s -k test_profile_batch` |
| `perf top`, `perf record -p PID` + FlameGraph | **py-spy** | `uv run --with py-spy py-spy record -o profile.svg -- python app.py KLASÖR` |
| VTune / `perf annotate` (satır) | **line_profiler** | `uv run --with line_profiler python tools/line_profile.py KOPYA_KLASÖR` |
| Valgrind memcheck / massif, heaptrack | **tracemalloc** (stdlib), **memray** (Linux/macOS) | `uv run pytest -m perf --no-cov -s -k memory` |
| Google Benchmark + `compare.py` | **pytest-benchmark** | `uv run pytest -m benchmark --no-cov --benchmark-compare` |
| gcov / lcov | `pytest-cov` (`branch = true`) | `uv run pytest` (%100 zorunlu) |
| Mull, dextool mutate | **mutmut** (Windows'ta WSL; alternatif: cosmic-ray) | `uv run --with mutmut mutmut run` |
| RapidCheck, libFuzzer | **Hypothesis** | Normal `uv run pytest` içinde |
| ASan / UBSan | Yok (bellek güvenli dil); yerine sınır testleri + Hypothesis | |

Ayrıntılı "ne zaman hangisi" ve tüm komutlar:
[`skills/python-di-testing/references/diagnostics.md`](skills/python-di-testing/references/diagnostics.md).

## 4. C++'tan gelenin düştüğü tuzaklar

- **Değiştirilebilir varsayılan argüman:** `def f(x=[])` listeyi **bir kez** oluşturur, çağrılar arasında paylaşılır.
  `x: list[int] | None = None` yazıp içeride oluşturun.
- **Her şey referanstır:** `b = a` kopya değil, aynı nesne. `frozen` dataclass bile içindeki `list`'i korumaz (sığ).
- **Derleyici yok:** yanlış isim, yanlış tip, `None` erişimi ancak o satır çalışınca patlar. `mypy` ve `ruff`
  koşulmazsa C++'taki derleme hatalarının yerini hiçbir şey tutmaz.
- **`is` ≠ `==`:** `is` kimlik (aynı nesne mi), `==` değer. `is` sadece `None`, `Enum` üyeleri için.
- **Destructor'a güvenme:** `__del__` ne zaman çağrılacağı belli değil. Kaynaklar `with` ile kapanır (RAII yerine).
- **`except Exception` / çıplak `except`:** `catch(...)` gibi her şeyi yutar, programlama hatalarını gizler. Yasak.
- **Sınıf her şey değildir:** algoritma için sınıf hiyerarşisi kurmayın; modül fonksiyonu yeterli (README §4).
- **Getter/setter yazmayın:** alanlar doğrudan; gerekirse `@property`. Değişmezlik için `frozen`.
- **Tam sayı taşmaz, `float` ise C++ `double`'ı:** `0.1 + 0.2 != 0.3`; karşılaştırmada `math.isclose`.
- **Tamsayı bölmesi:** `7 / 2 == 3.5`, tamsayı için `7 // 2`.
- **Mock'u gMock gibi kullanmayın:** her testte `EXPECT_CALL` muadili kurmak yerine fake + sonuç kontrolü (README §6).
- **`import` yan etkidir:** modül en üst seviyesindeki kod import anında çalışır; `vendor_lib` importu bu yüzden
  sadece `app.py`'de.
- **GIL:** CPU-yoğun işte thread paralellik getirmez; gerekirse `multiprocessing`. Bu proje tek thread.
- **Global durum ve test sırası:** pytest-randomly test sırasını karıştırır; testler arası paylaşılan durum hemen patlar.
- **Satır sonu ve encoding:** Windows'ta `read_text()`/`write_text()` satır sonlarını çevirir; input file'lar için
  `read_bytes()` + `decode_input_file` (README §5.3).

## 5. Pratik kontrol listesi: ne zaman ne koşulur

| Ne zaman | Komut | Neden |
|---|---|---|
| Her değişiklikten sonra (saniyeler) | `uv run pytest -m "not integration"` | Unit + contract: en hızlı geri bildirim |
| Commit'ten önce ("bitti") | `uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest` | Lint, tip, tüm dev testleri, %100 coverage |
| Prod yolu değiştiyse | `PYTHONPATH=prod_sim REQUIRE_VENDOR=1 uv run pytest -m prod --no-cov` | Simülasyonla prod wiring (gerçek vendor değil) |
| Prod CI'da | `REQUIRE_VENDOR=1 pytest -m prod --no-cov` | Gerçek vendor; yoksa çıkış kodu 4 |
| "Yavaş" şikayeti, dev'de | `uv run pytest -m perf --no-cov -s -k test_profile_batch` | Hangi fonksiyon? |
| "Yavaş" şikayeti, prod'da | `py-spy record -o profile.svg -- python app.py KLASÖR` veya `python -m cProfile -o run.prof app.py KLASÖR` | Gerçek vendor dahil, kod değişikliği yok |
| Pahalı fonksiyon bulundu | `uv run --with line_profiler python tools/line_profile.py KOPYA_KLASÖR FONKSİYON` | Hangi satır? |
| Performans düzeltmesinden sonra | `uv run pytest -m benchmark --no-cov --benchmark-autosave`, sonra her değişiklikte `--benchmark-compare --benchmark-compare-fail=median:25%` | Gerilemeyi kilitle |
| Bellek büyüyor şüphesi | `uv run pytest -m perf --no-cov -s -k memory`; Linux/macOS'ta `memray` | Sızıntı mı? |
| Test hata veriyor, neden anlamadım | `uv run pytest --pdb -k TEST` | Hata anında debugger |
| Testlerin gücünden şüphe (ara sıra) | `uv run --with mutmut mutmut run` (WSL) | %100 coverage anlamlı mı? |

Windows PowerShell'de ortam değişkeni: `$env:PYTHONPATH="prod_sim"; $env:REQUIRE_VENDOR="1"; uv run pytest ...`.
