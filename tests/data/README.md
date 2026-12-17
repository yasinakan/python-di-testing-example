# tests/data

Gerçek input file'lara benzeyen, BAYTLARI önemli örnek XML'ler (golden dosyalar).

- `X.xml`: işlenecek girdi. `X.expected.xml`: iş bittikten sonra dosyanın OLMASI GEREKEN hâli.
- `*_rejected.xml`: FAILED olmalı ve dosyaya hiç dokunulmamalı (beklenen = girdinin kendisi).
- BOM, CRLF ve Latin-1 baytları bilerek var. Kökteki `.gitattributes` bu klasörde satır sonu
  dönüştürmesini kapatır (`-text`). Bu dosyaları editörde kaydetme; editör BOM'u veya satır
  sonlarını sessizce değiştirebilir.
- Testi: `tests/integration/test_input_file_golden.py`.

Küçük varyasyonlar için dosya değil `tests/xml_samples.py` (`input_file_xml(...)`) kullanılır.
Buraya sadece baytları (encoding, BOM, satır sonu, yorum ve bildirim biçimi) önemli olanlar girer.
