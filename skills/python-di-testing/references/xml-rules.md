# XML kuralları (input file'lar)

SKILL.md kural 35'in tam metni. Kod: `input_file_job.py` (`decode_input_file`, `_parse_root`,
`set_status`). Testler: `tests/unit/test_input_file_core.py`, `tests/integration/test_input_file_golden.py`.

## 1. Parser seçimi

| Seçenek | Ne zaman | Bu depoda |
|---|---|---|
| `xml.etree.ElementTree` (stdlib) | Basit okuma/yazma, ek bağımlılık istemiyorsan | **Evet**, `_reject_dtd` ön kontrolüyle |
| `defusedxml` | Güvenilmeyen XML için yaygın seçim | **Hayır** (kullanıcı kararı): prod'a yeni runtime bağımlılığı getirirdi. Aynı DTD yasağı stdlib ile |
| `lxml` | XPath 1.0 tamamı, XSD/RelaxNG doğrulama, büyük dosyada hız, biçimi daha iyi koruma | Hayır. Gerçek bir ihtiyaç çıkarsa önce sor; prod'a yeni C eklentisi demektir |
| `minidom` / regex | — | **Kullanma.** Regex ile XML değeri okuma/değiştirme yasak |

- Input file'lar başka araçlardan gelir. DOCTYPE/entity tanımı içeren dosya (billion laughs, XXE) **reddedilir**
  → `InputFileError` (item hatası, dosyaya dokunulmaz). Input file'ların DTD'ye ihtiyacı yok.
- Nasıl (`_reject_dtd`, sadece stdlib): metinde `<!DOCTYPE` geçmiyorsa hiçbir şey yapmaz (gerçek bir DOCTYPE bu
  metni mutlaka içerir). Geçiyorsa ayrı bir `xml.parsers.expat` parser'ı `StartDoctypeDeclHandler` ile DOCTYPE'ı
  gördüğü anda, entity'ler açılmadan önce durdurur. Entity tanımı sadece DOCTYPE içinde yapılabildiği için bu
  entity'leri de kapatır. Yorumdaki `<!DOCTYPE` metni reddedilmez (testli).
- ElementTree'nin C parser'ı expat handler'larına erişim vermez (`XMLParser.parser` yok); bu yüzden ön kontrol ayrı.
- Güncel Python'da (expat ≥ 2.6) stdlib parser bu saldırıların çoğuna zaten dayanıklıdır; ön kontrol savunmayı
  açık ve test edilebilir yapar (`entity_bomb_rejected.xml`).

## 2. Encoding

- Input file'lar **sadece UTF-8**. BOM'lu veya BOM'suz kabul edilir.
- Bayt → metin çevirisi tek yerde: `decode_input_file(data: bytes) -> str`.
  - UTF-8 olmayan bayt → `InputFileError("not UTF-8 ...")` (item hatası; önceki hâlde `UnicodeDecodeError`
    yakalanmıyordu ve **tüm batch'i çökertiyordu**).
  - Bildirim başka bir encoding diyorsa (`encoding="ISO-8859-1"`) → `InputFileError("unsupported encoding")`.
    Sessizce UTF-8 diye yazmak dosyanın bildirimiyle içeriğini çelişkili yapar.
- `Path.read_text()` **kullanma**: satır sonlarını sessizce `\n`'e çevirir (CRLF dosya LF olarak geri yazılırdı).
  `path.read_bytes()` + `decode_input_file`.
- Yazma: `write_atomically` metni UTF-8 olarak yazar; BOM metnin içinde (`\ufeff`) olduğu için korunur.

## 3. Ne korunur, ne korunmaz

`set_status` sadece `<status>` metnini değiştirir. Garanti edilenler (testli):

| Korunur | Nasıl |
|---|---|
| BOM, XML bildirimi (tek/çift tırnak, büyük/küçük harf aynen) | Kökten önceki metin (prolog) aynen kopyalanır |
| Kökten önceki ve sonraki yorumlar, işlem talimatları | prolog/epilog aynen kopyalanır |
| Satır sonu stili (CRLF / LF) | Parser `\n` yapar; dosya CRLF ise gövde geri `\r\n`'e çevrilir |
| Kökün içindeki yorumlar, diğer elemanların metinleri, girinti | `TreeBuilder(insert_comments=True)` |

ElementTree'nin **normalize edebildiği** (garanti yok): attribute tırnak stili ve sırası, `<a></a>` → `<a />`,
entity/karakter referansları (`&#233;` → `é`), namespace önekleri (`ns0:`). Bunlar önemliyse önce sor;
çözüm `lxml` veya hedefli metin değişikliğidir, regex değil.

Namespace'li input file (`xmlns="..."`) şu an desteklenmez (`find("status")` bulamaz → `missing <status>`).
Gerekirse açık namespace sözlüğüyle eklenir ve golden test yazılır.

## 4. Test verisi: `tests/data/`

- **Baytları önemli** örnekler (encoding, BOM, CRLF, bildirim biçimi, kök dışı yorumlar) `tests/data/input_files/`
  altında **golden dosya** olarak durur: `X.xml` girdi, `X.expected.xml` beklenen çıktı; `*_rejected.xml` → FAILED ve
  dosya bayt bayt aynı kalmalı. Ayrıntı: `tests/data/README.md`.
- Golden test dosyayı `tmp_path`'e kopyalar; depodaki örnek asla değişmez.
- Kökteki `.gitattributes`: `tests/data/** -text`. Windows'ta `core.autocrlf` CRLF/LF örneklerini bozmasın diye.
  Bu dosyaları editörde kaydetme; editör BOM'u ve satır sonlarını değiştirebilir. Script ile üret.
- Küçük değer varyasyonları (sıcaklık, basınç, status) için dosya ekleme: `tests/xml_samples.input_file_xml(...)`.
- Yeni bir XML biçimi (namespace, yeni alan, farklı encoding) desteklenirse: önce golden dosya + beklenen çıktı,
  sonra kod.
