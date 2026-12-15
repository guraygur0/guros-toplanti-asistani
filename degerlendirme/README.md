# Değerlendirme

Tutanak'ın kalitesini **ölçerek** iyileştirmek için: bilinen konuşmacılar ve bilinen zamanlarla sentetik
toplantı üretir, gerçek işleme hattından geçirir, sonucu kelime düzeyinde puanlar.

```powershell
$env:PIPER_EXE   = "...\piper.exe"                  # Piper TTS
$env:PIPER_MODEL = "...\tr_TR-dfki-medium.onnx"
$env:ESPEAK_EXE  = "...\espeak-ng.exe"              # eSpeak NG
python degerlendirme/kosu.py D:\tutanak-deg            # bütün senaryolar
python degerlendirme/kosu.py D:\tutanak-deg --yalniz S3 --isle-arg "--kisi 3"
python degerlendirme/puanla.py D:\tutanak-deg\S3-zor -v   # satır satır hatalar
```

| Ölçü | Anlamı |
|---|---|
| konuşmacı doğruluğu | Doğru kişiye atanan kelime oranı (kümeler kişilere bire bir en iyi eşlemeyle) |
| WER | Kelime hata oranı; sayı/yazı farkı ("3" / "üç") ve `%` / "yüzde" hata sayılmaz |
| küme | Bulunan / gerçek karşı taraf konuşmacı sayısı |
| yankı | Mikrofon kanalına yazılmış ama karşı tarafın söylediği kelimeler |
| sahipsiz | Hiçbir gerçek satıra düşmeyen kelimeler (uydurma) |

Senaryolar (`kosu.py`): **S1** 3 kişi temiz · **S2** 5 kişi, kısa onaylar · **S3** 4 kişi, %25 üst üste konuşma,
15 dB gürültü, kulaklıksız sızıntı, 45 sn'de bir cihaz/örnekleme hızı değişimi · **S4** 6 dk, 5 kişi ·
**S5** 6–25 sn'lik sessizlikler (uydurma testi).

Sınırlar: sesler TTS (Piper tek Türkçe ses + perde kaydırma, eSpeak). WER'in büyük kısmı TTS telaffuzundan
gelir ("hackathon" → "hacı katon"); gerçek insan sesi, oda ve mikrofon sonuçları değiştirir. Ölçü,
değişikliklerin yönünü görmek içindir, mutlak doğruluk iddiası değildir.
