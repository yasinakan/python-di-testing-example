# Teşhis araçları: hangi soru, hangi araç, hangi komut

SKILL.md kural 41'in tam metni. Hiçbiri runtime bağımlılığı değildir. `pytest-benchmark` dev grubunda;
diğerleri **tek seferlik** çalıştırılır (`uv run --with ARAÇ ...`): projeye eklenmez, `uv.lock` değişmez.
Prod'u dev'de denemek için komutların başına `PYTHONPATH=prod_sim` eklenir (PowerShell: `$env:PYTHONPATH="prod_sim";`).
Komutlar input file'ları **gerçekten işler** (status değişir): klasörün kopyası üzerinde çalıştırın.

| Soru | Araç | C++ karşılığı |
|---|---|---|
| Zaman nereye gidiyor (fonksiyon bazında)? | `cProfile` + `pstats` (stdlib) | gprof, `perf record` + `perf report` |
| Çalışan prod süreci neden yavaş? (kod değiştirmeden) | **py-spy** | `perf top`, `perf record -p PID` + FlameGraph, `gdb -p` + `bt` |
| Bulunan fonksiyonun hangi SATIRI yavaş? | **line_profiler** | VTune / `perf annotate` satır görünümü |
| Bellek nereye gidiyor, sızıntı var mı? | **tracemalloc** (stdlib), **memray** | Valgrind massif / memcheck, heaptrack, ASan LeakSanitizer |
| Adım adım hata ayıklama | **pdb** (stdlib), **debugpy** (VS Code) | gdb, lldb, Visual Studio debugger |
| Dünden yavaş mı? (gerileme) | **pytest-benchmark** | Google Benchmark + `compare.py` |
| Testler gerçekten hatayı yakalıyor mu? | **mutmut** | Mull, dextool mutate |
| Rastgele girdiyle kural bozuluyor mu? | **Hypothesis** | RapidCheck, libFuzzer (kısmen) |
| Statik hatalar, stil | **ruff**, **mypy --strict** | clang-tidy + clang-format, `-Wall -Wextra -Werror` |

Sıra: önce **ölç** (cProfile / py-spy), sonra **daralt** (line_profiler), sonra değiştir, sonra **gerilemeyi
kilitle** (pytest-benchmark). Bellek şüphesinde tracemalloc → gerekirse memray.

## cProfile (stdlib): fonksiyon bazında süre

```bash
uv run pytest -m perf --no-cov -s -k test_profile_batch        # dev, fake, 500 üretilmiş dosya, ilk 25
python -m cProfile -o run.prof app.py KLASÖR                  # prod, gerçek vendor, kod değişikliği yok
python -m pstats run.prof                                     # sort cumulative / stats 25
```
Ayrıntı ve bilinen bulgu (çift parse, yazmadan önce okuma; bilerek bırakıldı): README §7.2.

## py-spy: çalışan süreci durdurmadan örnekle

Ne zaman: müşteride/prod'da "yavaş" şikayeti; kod değiştiremiyor, yeniden başlatamıyorsunuz. Örnekleme yapar,
süreci yavaşlatmaz. Windows, Linux, macOS'ta çalışır (Linux'ta başka sürece bağlanmak `sudo` isteyebilir).
```bash
uv run --with py-spy py-spy record -o profile.svg -- python app.py KLASÖR   # baştan sona, flame graph
uv run --with py-spy py-spy top --pid PID                                    # canlı "top" görünümü
uv run --with py-spy py-spy dump --pid PID                                   # o anki çağrı yığını (takıldı mı?)
```
`profile.svg` tarayıcıda açılır: genişlik = zaman. En geniş **bizim** fonksiyonumuzdan başlayın.

## line_profiler: satır satır süre

Ne zaman: cProfile veya py-spy pahalı fonksiyonu gösterdi, içinde hangi satır olduğunu görmek istiyorsunuz.
Kod değişikliği (`@profile`) gerekmez; `tools/line_profile.py` fonksiyonları isimle sarar:
```bash
uv run --with line_profiler python tools/line_profile.py KOPYA_KLASÖR                       # varsayılan: process_input_file, set_status, write_atomically
uv run --with line_profiler python tools/line_profile.py KOPYA_KLASÖR set_status            # tek fonksiyon
PYTHONPATH=prod_sim uv run --with line_profiler python tools/line_profile.py --prod KOPYA_KLASÖR   # gerçek vendor
```
Örnek okuma: `set_status` içinde zamanın ~%70'i `ET.tostring`, ~%25'i ikinci `_parse_root`.

## tracemalloc (stdlib) ve memray: bellek

- **tracemalloc**: Python nesnelerinin bellek ayırmalarını satır bazında izler. Her platformda çalışır, kurulum yok.
  Otomatik kontrol: `tests/perf/test_profile_job.py::test_memory_does_not_grow_per_file`. Isınmadan sonra iki
  batch arasındaki kalıcı büyüme 256 KiB'tan az olmalı (gerçek bir 1 KiB/dosya sızıntısı ~500 KiB yapar ve yakalanır;
  bu, kasıtlı sızıntıyla denendi). Eşik bilerek geniş; pytest'in log yakalaması hesaba katılmaz.
  ```bash
  uv run pytest -m perf --no-cov -s -k memory                  # tepe bellek + en çok büyüyen 5 satır
  python -X tracemalloc=25 app.py KLASÖR                        # prod: tracemalloc açık başlat (kendi kodunda snapshot al)
  ```
- **memray**: C eklentileri dahil tüm ayırmaları kaydeder, flame graph üretir. **Sadece Linux/macOS**
  (Windows'ta WSL kullanın).
  ```bash
  uv run --with memray python -m memray run -o mem.bin app.py KLASÖR
  uv run --with memray python -m memray flamegraph mem.bin        # mem.html
  uv run --with memray python -m memray stats mem.bin             # tepe ve toplam
  ```
Python'da "sızıntı" genelde `free` unutmak değil, **referansı tutmaya devam etmek**tir (global liste, cache,
kapanmayan dosya, log handler'ın kayıtları).

## pdb ve debugpy: hata ayıklayıcı

```bash
python -m pdb app.py KLASÖR                   # gdb ./app gibi; c=continue, n=next, s=step, p x, bt=where
uv run pytest --pdb                            # test hata verince o noktada pdb aç (post-mortem)
uv run pytest --trace -k test_adi              # testin ilk satırında dur
```
Kodda geçici durak: `breakpoint()` (commit etmeyin; ruff `T100` bunu yakalar, istenirse açılabilir).
VS Code: Python uzantısı + "Python Debugger: Debug using launch.json" veya test gezgininden "Debug Test".
Uzak/prod benzeri süreç: `uv run --with debugpy python -m debugpy --listen 5678 --wait-for-client app.py KLASÖR`,
VS Code'da "Attach" (port 5678). Port'u sadece yerelde/tünelde açın.

## pytest-benchmark: gerileme kilidi

Dev grubunda. Normal koşuda hariç (`benchmark` marker'ı). `tests/perf/test_benchmark_job.py`: bellekte tek dosya
işleme ve diskte tek dosya uçtan uca.
```bash
uv run pytest -m benchmark --no-cov                                          # ölç
uv run pytest -m benchmark --no-cov --benchmark-autosave                     # baseline kaydet (.benchmarks/)
uv run pytest -m benchmark --no-cov --benchmark-compare --benchmark-compare-fail=median:25%   # %25 yavaşlarsa FAIL
uv run pytest-benchmark compare                                             # kayıtlı koşuları tablo olarak karşılaştır
```
Baseline makineye özeldir: farklı makinelerin sonuçlarını karşılaştırmayın. Test kodunda sabit süre eşiği yoktur.
Müşteri yavaşlık şikayeti düzeltildiyse: düzeltmeden sonra baseline kaydedin, CI'da `--benchmark-compare-fail` ile koşun.

## mutmut: testlerin gücü

`%100 coverage` "her satır çalıştı" der; mutmut "satır değişince bir test kırılıyor mu?" diye sorar. Kodda küçük
değişiklikler (mutant) yapar (`==` → `!=`, `True` → `False`, string → `"XX…XX"`), her biri için testleri koşar.
Ayarlar `pyproject.toml` → `[tool.mutmut]` (sadece `input_file_job.py`). **Windows'ta yerel çalışmaz: WSL kullanın.**
```bash
uv run --with mutmut mutmut run                  # ~20 sn; mutants/ klasörü oluşur (git'e girmez)
uv run --with mutmut mutmut results              # sağ kalanlar
uv run --with mutmut mutmut show MUTANT_ADI      # mutantın diff'i
```
- **killed** (öldürüldü): test yakaladı, iyi. **survived** (sağ kaldı): kod değişti, hiçbir test fark etmedi.
- Sağ kalan mutant şunlardan biridir: (1) **eksik test** → test ekle; (2) **eşdeğer mutant** (`"utf-8"` → `"UTF-8"`,
  davranış aynı) → yok say; (3) **bilinçli olarak test edilmeyen** detay (log mesaj metni) → yok say, gerekçe yaz.
- Skor hedefi yoktur (kural 29). Son koşu ve bulgular: README §10.2.

## Hypothesis: kuralı rastgele girdiyle zorla

Zaten dev grubunda. XML için property testleri: `tests/unit/test_input_file_core.py` → "aynı status ile geri yazınca
metin birebir aynı" ve "set_status sadece `<status>`'u değiştirir" (rastgele BOM, CRLF/LF, bildirim tırnağı, kök dışı
yorumlar, Türkçe karakterler). Bozan girdi bulunursa Hypothesis onu en küçük hâline indirip gösterir;
`.hypothesis/` klasöründe saklar ve sonraki koşularda önce onu dener.

## ruff ve mypy: derleyici uyarıları

```bash
uv run ruff check            # clang-tidy: hata kalıpları, import sırası, pytest stili (PT)
uv run ruff format           # clang-format
uv run mypy                  # -Wall -Werror + tip sistemi: Protocol uyumu, None kontrolü
```
Python derlenmediği için bu ikisi koşulmazsa tip ve isim hataları **çalışma anına** kalır.
