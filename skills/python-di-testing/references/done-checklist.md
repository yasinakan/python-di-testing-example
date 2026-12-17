# "Bitti" kontrol listesi

SKILL.md kural 39'un tam metni. Bir değişiklik ancak aşağıdakilerin **hepsi** geçince bitmiş sayılır.
Biri atlandıysa ya da çalıştırılamadıysa sonucu "bitti" diye değil, **neyin doğrulanmadığını** yazarak bildir.

## 1. Komutlar (proje kökünde)

```bash
uv run ruff check                    # lint (PT dahil): "All checks passed!"
uv run ruff format --check           # biçim: "... files already formatted"
uv run mypy                          # strict: "Success: no issues found"
uv run pytest                        # tüm dev testleri; branch coverage %100 (input_file_job.py)
PYTHONPATH=prod_sim REQUIRE_VENDOR=1 uv run pytest -m prod --no-cov   # prod yolu, SİMÜLASYON
```

Windows PowerShell: `$env:PYTHONPATH="prod_sim"; $env:REQUIRE_VENDOR="1"; uv run pytest -m prod --no-cov`

- Dev koşusunda `prod` testlerinin **SKIPPED** olması normaldir. `REQUIRE_VENDOR=1` koşusunda SKIP olmamalı;
  vendor yoksa pytest çıkış kodu **4** ile durur, bu bir hatadır.
- `perf` (`-m perf`) ve `benchmark` (`-m benchmark`) testleri "bitti" şartı değildir; performans değişikliği
  yapıldıysa önce/sonra profili karşılaştırılır (README §7.2) ve benchmark baseline'ı ile kıyaslanır (§7.4).
- mutmut (README §10.2) "bitti" şartı değildir; kritik bir karar noktası değiştiyse koşulması önerilir.
- Simülasyonla geçen prod koşusu gerçek vendor doğrulaması **değildir**. Gerçek doğrulama:
  vendor'ın kurulu olduğu prod CI'da `REQUIRE_VENDOR=1 pytest -m prod --no-cov`.

## 2. Kod ve test kontrolü

- [ ] Yeni davranış için önce başarısız test yazıldı (bug fix'te regression test).
- [ ] Yeni hata türü README §5.1 tablosunda item/batch olarak sınıflandırıldı.
- [ ] Yeni sınır varsa şablonun hepsi var: `references/new-boundary-template.md`.
- [ ] XML davranışı değiştiyse golden dosya eklendi/güncellendi (`references/xml-rules.md`).
- [ ] Rapor biçimi veya çıkış kodu değiştiyse: bu bir **Robot sözleşmesi** değişikliği (README §7.1); kullanıcıya
      söylendi, sözleşme testleri ve README güncellendi.
- [ ] `skip`/`xfail` eklenmedi, coverage eşiği düşürülmedi, `# pragma: no cover` yok.
- [ ] Mimari kural değiştiyse README, `SKILL.md` ve `references/rules.md` birlikte güncellendi.

## 3. Bildirim

Sonucu kısa yaz: hangi komutlar koştu, kaç test geçti/atlandı, coverage, neyin doğrulanmadığı
(ör. "gerçek vendor ile koşulmadı, sadece prod_sim").
