# GurOS Toplantı Asistanı

**Türkçe** · [English](#english)

Görüntülü toplantıları (Meet, Zoom, Teams, Discord…) **kendi bilgisayarında** kaydeden; konuşmacı ayrımlı
Türkçe döküm, tıklanabilir oynatıcı, ses profilleriyle **adıyla tanınan konuşmacılar**, bütün toplantılarda
arama ve Claude ile toplantı notu çıkaran bir araç. Komut adı: `tutanak`.

Ses ve ekran bilgisayardan çıkmaz. Döküm, konuşmacı ayrımı ve tanıma tamamen yereldir; ağ yalnız
(isteğe bağlı) not yazımında kullanılır.

> Cengiz Onur İzci'nin [toplanti-asistani](https://github.com/Cengiz-onur-izci/toplanti-asistani) aracından
> doğdu ve onun üzerine yeniden yazıldı. Fikir ve ilk tasarım onun; teşekkürler Cengiz.

```
- `14:03:12` **Cengiz**: Demoyu cumaya yetiştirebiliriz. Ama veritabanı göçünü önce bitirmemiz lazım.
- `14:03:18` **Mert**: Veritabanı göçünü ben alırım, çarşambaya kadar biter.
- `14:03:21` 🖼 kareler/kare-00193.jpg
- `14:03:25` ⭐ **İŞARET**: karar: demo cuma
- `14:03:26` **Güray**: O zaman sunumu ben hazırlarım.
```

## Ne yapar

| | |
|---|---|
| **Kayıt** | Sistem sesi (karşı taraf, WASAPI loopback) + mikrofon (sen) + ekran anlamlı değiştikçe kare. Arka planda, pencere açmadan. |
| **Döküm** | Whisper large-v3-turbo (GPU varsa GPU) kelime düzeyinde zaman damgasıyla; konuşmacı ayrımı (pyannote 3.0 + WeSpeaker) aynı anda CPU'da. |
| **Kim konuştu** | Ses profilleri: bir kez `adlandir K0=Cengiz --ogret`, sonraki toplantılarda Cengiz adıyla gelir. |
| **Not** | Claude (Claude Code aboneliğinle ya da API) kareleri de okuyup Katılanlar · Özet · Kararlar · Görevler (📅 tarihli, Obsidian Tasks biçimi) · Açık sorular · İşaretlenen anlar · Ayrıntı yazar. |
| **Oynatıcı** | `izle.html`: ses + eşzamanlı döküm; satıra tıkla o ana atla, konuşmacı süzgeci, arama, kareler, konuşma süresi payları. |
| **Arama** | `tutanak ara bütçe --kim Cengiz` — bütün toplantılarda (SQLite FTS5, Türkçe aksansız da bulur). |
| **Nöbet** | `tutanak nobet`: Zoom/Teams/tarayıcı mikrofonu açınca bildirim; `--otomatik` ile kayıt kendiliğinden başlar/biter. |

## Cengiz'in aracına göre neler değişti

| Konu | toplanti-asistani | Tutanak |
|---|---|---|
| Konuşmacı ayrımı hızı | `os.cpu_count()` iş parçacığı | Ölçülmüş üst sınır (6). 20 çekirdekte **19× hızlı** (364 sn → 19 sn, 106 sn ses) |
| İşleme düzeni | Ayrım → her parçayı ayrı Whisper | Whisper (GPU) ve ayrım (CPU) **paralel**; kanal tek seferde dökülür. Örnek toplantı: 128 sn → **10 sn** |
| Konuşmacı ataması | Parça başına döküm; üst üste binen parçalarda aynı cümle iki kişiye | **Kelime düzeyi** atama, noktalamaya göre sınır düzeltme, cümle düzeyinde gömmeyle yeniden atama, bölünmüş kümelerin birleştirilmesi |
| Kulaklıksız kayıt | Döküm çift satır | Mikrofona sızan karşı taraf sesi **kelime + ifade düzeyinde** (bulanık eşleşme) ayıklanır |
| Konuşmacı adları | Her toplantıda K0, K1… | **Ses profilleri** ile otomatik ad; `adlandir` ile yeniden işlemeden düzeltme |
| Whisper uydurmaları | Tekrar uyarısı | "Altyazı M.K.", "İzlediğiniz için teşekkürler" vb. ayıklanır; tekrar döngüleri sıkıştırılır; şüpheli segment (sıkıştırma oranı, sessizlik olasılığı) atılır; ad/terim sözlüğü Whisper'a ipucu |
| Çökme güvenliği | Tek WAV; süreç ölürse başlık bozuk | Ses 10 dk'lık parçalara bölünür; bozuk WAV başlığı onarılır |
| Kulaklık takıp çıkarma | Kayıt eski cihazda kalır | Varsayılan cihaz değişince 3 sn içinde **yeni cihaza geçer**, zaman çizgisi korunur |
| Ekran kareleri | Her değişimde kare | Aynı slayda geri dönüş **dHash** ile tanınır, tekrar kaydedilmez; çoklu monitör |
| Kayıt sırasında | Süre, kare sayısı | Ses seviyeleri, "mikrofon 2 dk'dır sessiz" uyarısı, **duraklat/devam**, **⭐ işaret**, unutulan kayda süre sınırı |
| Çıktı | `dokum.md` | `dokum.md/json/srt/vtt`, `izle.html`, konuşma süresi tablosu, `not.md`, `gorevler.json` |
| Eski kayıtlar | — | Cengiz'in biçimindeki kayıtlar (`diger.wav`/`ben.wav`) da işlenir |
| Test | — | 41 birim testi (CI: Windows + Ubuntu) + puanlayan değerlendirme düzeneği |

## Gereksinimler

- **Windows 10/11** (kayıt WASAPI loopback'e bağlı; işleme her işletim sisteminde çalışır)
- **Python 3.11+**, **ffmpeg** PATH'te (`winget install Gyan.FFmpeg`)
- Disk: Whisper turbo ~1,6 GB (Hugging Face önbelleğine), ayrım modelleri ~32 MB
- İsteğe bağlı: NVIDIA GPU (yoksa CPU'da, daha yavaş) · not için [Claude Code](https://claude.com/claude-code) ya da Anthropic API anahtarı

## Kurulum

```powershell
git clone https://github.com/guraygur0/guros-toplanti-asistani.git
cd guros-toplanti-asistani
pip install -e .            # NVIDIA GPU ve torch yoksa: pip install -e .[gpu]
tutanak modeller            # ayrım modelleri + Whisper (önbellekte varsa inmez)
tutanak skill               # Claude Code skill'i: "toplantıyı kaydet" de yeter
tutanak doktor              # her parçayı dener
```

Ayarlar `~/.tutanak/ayar.toml` (`tutanak ayar --olustur` örnek yazar): kayıt ve model klasörü, Whisper modeli,
dil, adın, **sözlük** (özel adlar/terimler), Obsidian klasörü, not motoru.

## Kullanım

**Claude Code ile:** "toplantıyı kaydet" → toplantı → "bitti, notları çıkar".

**Elle:**

```powershell
tutanak baslat --ad "sprint planlama" --kisiler "Cengiz,Mert"
tutanak durum                     # süre, ses seviyeleri, uyarılar
tutanak isaret karar burada       # o ana ⭐
tutanak duraklat ; tutanak devam
tutanak durdur --not              # dök + not yaz
tutanak goster                    # oynatıcı
tutanak adlandir K0=Cengiz K1=Mert --ogret
tutanak ara veritabanı --kim Mert
```

Kayıtlar `kayitlar/YYYY-AA-GG-SSDD-<ad>/` altına gider:

```
ses/diger-000.wav …   ham ses parçaları (işlenince 16 kHz FLAC'a arşivlenip silinir)
diger-16k.flac, ben-16k.flac, kayit.m4a
kareler/kare-00193.jpg
dokum.md  dokum.json  dokum.srt  dokum.vtt  izle.html
not.md  gorevler.json  konusmacilar.json
```

## Nasıl çalışır

```
kaydedici ─┬─ loopback  → parça WAV'lar ─┐
           ├─ mikrofon  → parça WAV'lar ─┤→ zaman çizgisi (16 kHz) ─┬─ Whisper (GPU) → kelimeler ─┐
           └─ ekran     → kareler        │                         └─ ayrım (CPU, paralel) ─────┤
                                         │      kelime → konuşmacı · sınır düzeltme · yankı ayıklama
                                         │      · uydurma temizliği · ses profiliyle ad ─────────┤
                                         └──────────────→ dokum.md/json/srt/vtt · izle.html · arama dizini
                                                                     └→ Claude → not.md (+ Obsidian)
```

## Ölçülen kalite

[`degerlendirme/`](degerlendirme/) bilinen konuşmacılı sentetik toplantılar üretip hattı kelime düzeyinde
puanlar. RTX 3070 Laptop, 20 mantıksal çekirdek, sürüm 1.1:

| Senaryo | Ses | İşleme | Konuşmacı doğruluğu | WER* | Küme | Yankı / uydurma |
|---|---|---|---|---|---|---|
| S1 · 3 kişi, temiz | 61 sn | 8 sn | %100 | %4,9 | 2/2 | 0 / 0 |
| S2 · 5 kişi, kısa onaylar | 100 sn | 17 sn | %100 | %17,0 | 4/4 | 0 / 0 |
| S3 · üst üste konuşma, 15 dB gürültü, kulaklıksız, cihaz değişimi | 84 sn | 14 sn | %93,2 | %18,4 | 3/3 | 3 / 0 |
| S4 · 6 dk, 5 kişi | 363 sn | 82 sn | %99,3 | %9,2 | 4/4 | 0 / 0 |
| S5 · uzun sessizlikler | 189 sn | 8 sn | %100 | %11,3 | 2/2 | 0 / 0 |

\* WER'in çoğu TTS telaffuzundan ("hackathon" → "hacı katon", eSpeak'in robotik sesi). Gerçek toplantıda
mikrofon, oda ve üst üste konuşma sonucu değiştirir. 1 saatlik kayıt ≈ 12–15 dk işleme (darboğaz CPU'daki ayrım).

1.0 → 1.1'de ölçümle bulunup düzeltilenler:

- Uzun kayıtta bir kişi birden çok kümeye bölünüyordu (6 dk, 4 kişi → 6 küme). Merkezleri 0,75'ten çok benzeyen
  kümeler birleştiriliyor (aynı kişi 0,84–0,87, farklı kişiler en çok 0,64): **%88,4 → %99,3**.
- Ayrım iki kişinin art arda cümlelerini tek bölgeye koyabiliyordu. Cümle düzeyinde gömme ile yeniden atama:
  temel senaryoda **%95 → %100**, zor senaryoda **%86 → %93**.
- Whisper'ın VAD'ı kısa onayları ("Tamam.") kesiyordu. Ayrımın bulduğu ama dökümde karşılığı olmayan, içinde
  konuşma düzeyinde enerji bulunan boşluklar ikinci geçişte ayrı dökülüyor (enerji kapısı olmadan Whisper
  sessiz boşluklarda "için teşekkür ederim" uyduruyordu).
- Ayrım iş parçacığında çalışınca Python kilidini tutup Whisper'ı aç bırakıyordu (mikrofon dökümü 2 sn → 63 sn).
  Ayrı süreçte: bütün senaryolar **1,5–2× hızlı**.
- Kulaklıksız kayıtta sızıntı ayrıca ses düzeyinden ayıklanıyor (kendi ses −11…−24 dB, sızıntı −23…−35 dB).
- Kaydedici çökerse kayıt "sürüyor" görünüp yeni kaydı engelliyordu; artık algılanıp kurtarılıyor.

## Gizlilik ve hukuk

- **Kaydetmeden önce katılımcılara haber ver ve onay al** (Türkiye'de KVKK, başka yerlerde yerel mevzuat).
  Bu aracın kullanımından kullanıcı sorumludur.
- Ses profilleri (`~/.tutanak/sesler.json`) sesten türetilmiş gömmelerdir; kişisel veridir, yalnız bu
  bilgisayarda kalır. Kişinin isteği üzerine `tutanak kisiler --sil Ad`.
- Not motoru `claude-cli` ya da `api` ise döküm ve seçili kareler Anthropic'e gider; tamamen yerel kalmak
  için `not_motoru = "yok"`.
- `tutanak temizle` yalnız listeler; `--uygula` ile sesler Geri Dönüşüm Kutusu'na gider (geri alınabilir).

## Lisans ve modeller

Kod: [MIT](LICENSE) (Güray Gür, Cengiz Onur İzci). İndirilen modellerin kendi lisansları geçerlidir:

| Model | Kaynak | Lisans |
|---|---|---|
| Whisper large-v3-turbo / small (CTranslate2) | [mobiuslabsgmbh](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo), [Systran](https://huggingface.co/Systran/faster-whisper-small) | MIT |
| pyannote segmentation 3.0 (ONNX) | [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-segmentation-models) | MIT |
| WeSpeaker ResNet34-LM, VoxCeleb (ONNX) | [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-recongition-models) | Apache-2.0 |

---

<a id="english"></a>

# GurOS Meeting Assistant (English)

The command is `tutanak` — Turkish for "minutes" (of a meeting). A local-first tool that records video meetings on your own
Windows machine and produces a **speaker-separated transcript**, a click-to-seek player, **speakers recognised
by name** through voice profiles, search across every meeting, and meeting notes written by Claude.

Audio and screen never leave your machine: transcription, diarization and recognition run locally; the network
is used only for the optional note-writing step.

> Grew out of — and was rewritten from — Cengiz Onur İzci's
> [toplanti-asistani](https://github.com/Cengiz-onur-izci/toplanti-asistani). The idea and first design are his.

**Highlights:** Whisper large-v3-turbo with word timestamps on GPU running *in parallel* with CPU diarization ·
word-level speaker assignment with punctuation-aware boundary repair · echo removal for meetings recorded
without headphones · voice profiles (`adlandir K0=Name --ogret`) · hallucination and repetition cleanup ·
crash-safe chunked recording that follows default-device changes · pause/resume and ⭐ markers · duplicate-slide
detection (dHash) · `izle.html` player · SQLite FTS5 search · meeting watcher that notices when Zoom/Teams/a
browser opens the microphone · notes via Claude Code or the Anthropic API, with Obsidian front matter and
dated tasks.

Commands and output are in Turkish and transcription defaults to Turkish; set `dil = ""` in
`~/.tutanak/ayar.toml` for auto-detection or another language code.

```powershell
pip install -e .
tutanak modeller        # download models
tutanak baslat --ad "sprint planning" --kisiler "Alice,Bob"   # start
tutanak durdur --not    # stop, transcribe, write notes
tutanak goster          # open the player
tutanak ara budget      # search all meetings
```

**Get consent before recording.** You are responsible for how you use this tool. License: MIT.
