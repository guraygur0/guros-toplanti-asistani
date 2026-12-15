---
name: tutanak
description: Kullanıcının bilgisayarından katıldığı toplantıyı (Meet, Zoom, Teams, Discord, herhangi bir görüntülü görüşme) yerelde kaydeder, konuşmacı ayrımlı Türkçe döküm ve toplantı notu çıkarır, eski toplantılarda arar. "toplantıyı kaydet", "toplantıya giriyorum", "not al", "işaret koy", "toplantı bitti, notları çıkar", "geçen toplantıda X ne demişti" denince ya da /tutanak ile kullan.
---

# Tutanak

Komut: `"{{PY}}" -m tutanak <komut>` (kaynak: `{{KOK}}`). Aşağıda `tutanak` diye kısaltıldı.
Her şey yerelde: ses ve ekran bilgisayardan çıkmaz; not yazımı dışında ağ yok.

## 1. Başlat

Toplantının konusunu ve (biliniyorsa) katılımcıları öğren; bilinmiyorsa bir kez sor, yoksa geç.

```
tutanak baslat --ad "<kısa konu>" --kisiler "Ad1,Ad2" [--kisi N]
```

- `--kisiler` Whisper'a ad ipucu olur ve nota bağlam verir. `--kisi N` = karşı taraftaki konuşmacı sayısı.
- Çıktıdaki iki cihaz satırını kontrol et: `diger` doğru çıkışta (kulaklık), `ben` mikrofonda olmalı. "açılamadı" varsa söyle.
- Kullanıcıya tek satır hatırlat: katılımcılara kayıt alındığını söylemeli (KVKK). Kulaklık yoksa yankı olur
  (araç ayıklar, ama kulaklık daha iyi).

Toplantı sürerken bekleme döngüsü kurma. İstenirse:
- `tutanak durum` → süre, iki kanalın ses seviyesi; bir kanal 2 dk'dır sessizse ⚠ uyarısı (mikrofon kapalı?).
- `tutanak isaret "<metin>"` → o ana ⭐ işaret ("bunu not al", "burası önemli" denince).
- `tutanak duraklat` / `tutanak devam` → gizli kısım kaydedilmesin.

## 2. Durdur ve işle

"Bitti" denince:

```
tutanak durdur --isle
```

İşleme uzun sürebilir (GPU'da 1 saatlik toplantı ≈ birkaç dakika); arka planda çalıştır. Çıktı:
`dokum.md` (zamanlı, konuşmacılı), `dokum.json`, `dokum.srt/vtt`, `izle.html` (ses + eşzamanlı döküm + kareler).

Ses profili kayıtlı kişiler adıyla gelir; diğerleri `K0`, `K1`…

## 3. Notu yaz

Tercihen kendin yaz (Claude Code içindeysen ek bir çağrı gerekmez):

1. `dokum.md`'yi baştan sona oku. Başındaki konuşma süresi tablosuna ve `>` uyarılarına bak.
2. Kareleri seç ve aç: slayt/ekran paylaşımı geçen yerler, ⭐ işaretlerin yakını. Hepsini açma.
3. `K0/K1…` etiketlerini hitaplardan ("Ayşe, sen…"), karelerden ve kullanıcının söylediğinden eşleştir.
   Emin değilsen `K1 (muhtemelen Ayşe)`. `(?)` ile biten satırların döküm güveni düşük.
4. Bölümler: Katılanlar · Özet (3–6 madde) · Kararlar · Görevler (`- [ ] Kim: ne 📅 YYYY-AA-GG`) ·
   Açık sorular · İşaretlenen anlar · Ayrıntı (`[SS:DD]` damgalı) · Ekrandan notlar.
   Söyleneni çıkarımdan ayır; belirsize "(dökümde belirsiz)" yaz. Uydurma.
5. Nereye yazacağını sor (not klasörü / Obsidian vault'u; yoksa kayıt klasörüne `not.md`).
   Ad: `Toplantı YYYY-AA-GG - <konu>.md`. Var olan notun üstüne yazma.

Kullanıcı ayrı bir süreçte istiyorsa: `tutanak not` (Claude Code CLI ya da API ile `not.md` + ayarlıysa Obsidian).

## 4. Konuşmacıları öğret

Kullanıcı "K0 Cengiz'di" derse ya da sen emin olduysan **ona sorarak**:

```
tutanak adlandir K0=Cengiz K1=Mert --ogret [--klasor <kayıt>]
```

Döküm yeniden yazılır; `--ogret` ile ses profili kaydedilir, sonraki toplantılarda otomatik tanınır.
Profil = ses gömmesi, yalnız bu bilgisayarda (`~/.tutanak/sesler.json`). Kişi silmek: `tutanak kisiler --sil Ad`.

## 5. Geçmişte ara

"Geçen toplantıda bütçe hakkında ne denmişti?":

```
tutanak ara bütçe [--kim Cengiz]
```

Sonuç: toplantı + zaman + konuşmacı + cümle. Bağlam için ilgili `dokum.md`'yi aç.

## Diğer

- `tutanak liste` kayıtlar · `tutanak goster` oynatıcıyı aç · `tutanak doktor` kurulum denetimi
- `tutanak nobet` toplantı uygulaması mikrofonu açınca bildirim (`--otomatik` ile kayıt kendiliğinden)
- `tutanak temizle --gun 60` eski seslerin listesi; `--uygula` ile Geri Dönüşüm Kutusu'na (döküm/not kalır)
- Ses/kare dosyalarını kendi başına silme; yalnız yerini söyle.

## Bilinen sorunlar

- Kayıt sırasında kulaklık takılıp çıkarılırsa araç yeni cihaza 3 sn içinde geçer; o arada kısa boşluk olabilir.
- Model yoksa: `tutanak modeller`. ffmpeg PATH'te olmalı (`winget install Gyan.FFmpeg`).
