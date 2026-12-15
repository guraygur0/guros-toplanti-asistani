# Değişiklik günlüğü

## 1.1.0 — 2026-12-15

Ölçerek iyileştirme: `degerlendirme/` (sentetik toplantı üretici + kelime düzeyinde puanlayıcı, 5 senaryo).

- Bölünmüş konuşmacı kümelerini birleştirme (uzun kayıtta %88,4 → %99,3)
- Cümle düzeyinde gömmeyle konuşmacı düzeltmesi (zor senaryoda %86 → %93)
- İkinci geçiş: kaçırılan kısa onaylar ve atlanan cümleler, enerji kapısıyla (uydurmasız)
- Ayrım ayrı süreçte (GIL çekişmesi giderildi): 1,5–2× hız
- Ses düzeyine dayalı yankı ayıklama
- Çöken kaydedicinin algılanması ve kaydın kurtarılması; yolların normalleştirilmesi
- Dökümde kayıt içi süre + saat; notlarda oynatıcıyla uyumlu zaman damgaları
- izle.html'e gömülü veride `<` kaçışı
- 41 birim testi

## 1.0.0 — 2026-12-15

İlk sürüm. Cengiz Onur İzci'nin `toplanti-asistani` aracı temel alınarak yeniden yazıldı:
paket yapısı, parçalı ve cihaz değişimine dayanıklı kaydedici, paralel GPU döküm + CPU ayrım,
kelime düzeyinde konuşmacı ataması, yankı ayıklama, ses profilleri, uydurma temizliği,
duraklat/işaret, izle.html oynatıcı, tam metin arama, toplantı nöbetçisi, Claude ile not,
Obsidian çıktısı, saklama/temizlik, doktor, birim testleri ve CI.
