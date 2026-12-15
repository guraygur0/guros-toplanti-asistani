"""Bütün senaryoları üret → işle → puanla; tabloyu yazdır.

    set PIPER_EXE=...  PIPER_MODEL=...tr_TR-dfki-medium.onnx  ESPEAK_EXE=...espeak-ng.exe
    python degerlendirme/kosu.py [çalışma_klasörü] [--yalniz S1,S3] [--isle-arg "--kisi 3"]

Ses profili dosyası bozulmasın diye geçici bir ayar ile koşar.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from puanla import puanla  # noqa: E402
from uret import uret  # noqa: E402

CUMLELER = [
    "Merhaba arkadaşlar, bugünkü toplantıda sprint planlamasını konuşacağız.",
    "Geçen haftanın durumunu kısaca özetleyeyim, giriş ekranı bitti ve testleri yazdık.",
    "Peki demo için ne zaman hazır oluruz?",
    "Bence cuma gününe yetiştirebiliriz ama veritabanı göçünü önce bitirmemiz lazım.",
    "Veritabanı göçünü ben alırım, çarşambaya kadar biter.",
    "O zaman sunumu ben hazırlarım, bütçe tablosunu da eklerim.",
    "Müşteri tarafından onay gelecek mi, bunu bilen var mı?",
    "Henüz bilmiyorum, yarın öğrenip haber veririm.",
    "Sunucu dün gece iki kez çöktü, kayıtlarda bellek taşması görünüyor.",
    "Bunu kim inceleyebilir, acil bir durum mu?",
    "Ben bakarım, öğleden sonra kısa bir rapor yazarım.",
    "Yeni tasarım dosyaları geldi, renkler biraz koyu olmuş.",
    "Bence kullanıcı testinden önce renkleri değiştirmeyelim.",
    "Mobil uygulamada bildirimler gecikmeli geliyor, bunu da not alalım.",
    "Bildirim servisinin kuyruk ayarlarına bakmak gerekiyor.",
    "Hackathon başvurusu için son tarih on beş ocak.",
    "Başvuru formunu ben dolduruyorum, ekip bilgilerini bana gönderin.",
    "Sunum videosu en fazla üç dakika olmalı.",
    "Videoyu çekmek için cumartesi uygun mu?",
    "Cumartesi olmaz, pazar öğleden sonra olabilir.",
    "Tamam, pazar saat ikide kütüphanede buluşalım.",
    "Yapay zeka modelini telefonda çalıştırmak için küçültmemiz gerekecek.",
    "Dört bit nicemleme ile boyut yarı yarıya düşüyor.",
    "Doğruluk ne kadar düşüyor peki?",
    "İlk denemede yüzde iki civarında bir kayıp gördük.",
    "Bu kabul edilebilir, devam edelim.",
    "Raporun giriş bölümünü kim yazacak?",
    "Giriş bölümü bende, kaynakçayı da düzenlerim.",
    "Bütçe konusunu da konuşmamız lazım, donanım kartı pahalı.",
    "Okuldan destek isteyebiliriz, dilekçe yazalım.",
]
KISA = ["Evet.", "Aynen öyle.", "Tamam.", "Katılıyorum.", "Hı hı, anladım."]


def sesler(n_piper: int = 3, n_espeak: int = 3) -> dict:
    tum = {
        "A": {"motor": "piper", "perde": 1.0, "tempo": 1.0},
        "B": {"motor": "piper", "perde": 0.80, "tempo": 1.12},
        "C": {"motor": "piper", "perde": 1.20, "tempo": 0.92},
        "D": {"motor": "espeak", "ses": "tr+Andy", "hiz": 160},
        "E": {"motor": "espeak", "ses": "tr+belinda", "hiz": 170},
        "F": {"motor": "espeak", "ses": "tr+croak", "hiz": 150},
    }
    return tum


def senaryolar() -> dict:
    import random
    r = random.Random(7)

    def akis(kisiler, n, kisa_orani=0.0, mik=None):
        satir, onceki = [], None
        cum = CUMLELER * 3
        r.shuffle(cum)
        for i in range(n):
            kim = r.choice([k for k in kisiler if k != onceki])
            metin = r.choice(KISA) if r.random() < kisa_orani else cum[i % len(cum)]
            satir.append([kim, metin])
            onceki = kim
        return satir

    s = {}
    s["S1-temel"] = {"ad": "temel", "sesler": sesler(), "mikrofon": "C", "bosluk": [0.4, 1.2],
                     "satirlar": akis(["A", "B", "C"], 14)}
    s["S2-bes-kisi"] = {"ad": "beş kişi", "sesler": sesler(), "mikrofon": "C", "bosluk": [0.3, 1.0],
                        "satirlar": akis(["A", "B", "C", "D", "E"], 26, kisa_orani=0.2)}
    s["S3-zor"] = {"ad": "zor", "sesler": sesler(), "mikrofon": "C", "bosluk": [0.2, 0.8], "ortusme": 0.25,
                   "gurultu_snr": 15, "sizinti": 0.3, "parca_sn": 45,
                   "satirlar": akis(["A", "B", "C", "D"], 24, kisa_orani=0.15)}
    s["S4-uzun"] = {"ad": "uzun", "sesler": sesler(), "mikrofon": "C", "bosluk": [0.3, 1.5], "gurultu_snr": 30,
                    "parca_sn": 120, "satirlar": akis(["A", "B", "C", "D", "E"], 90, kisa_orani=0.1)}
    s["S5-sessizlik"] = {"ad": "uzun sessizlikler", "sesler": sesler(), "mikrofon": "C", "bosluk": [6.0, 25.0],
                         "gurultu_snr": 30, "satirlar": akis(["A", "B", "C"], 10, kisa_orani=0.3)}
    return s


def calistir(calisma: str, sadece: set | None, isle_arg: list[str]) -> list[dict]:
    os.makedirs(calisma, exist_ok=True)
    ev = tempfile.mkdtemp(prefix="tutanak-ev-")
    ayar = os.path.join(ev, "ayar.toml")
    gercek = os.environ.get("TUTANAK_AYAR", os.path.join(os.path.expanduser("~"), ".tutanak", "ayar.toml"))
    satirlar = []
    if os.path.exists(gercek):
        satirlar = [s for s in open(gercek, encoding="utf-8") if s.split("=")[0].strip() in
                    ("modeller", "whisper_model", "dil")]
    open(ayar, "w", encoding="utf-8").write("".join(satirlar) + 'ben_adi = "Ben"\nnot_motoru = "yok"\n')
    hf = os.environ.get("HF_HOME", os.path.join(os.path.expanduser("~"), ".cache", "huggingface"))
    ortam = dict(os.environ, TUTANAK_AYAR=ayar, TUTANAK_KAYITLAR=calisma, USERPROFILE=ev, HOME=ev,
                 HF_HOME=hf, PYTHONIOENCODING="utf-8")
    sonuc = []
    for ad, sen in senaryolar().items():
        if sadece and ad.split("-")[0] not in sadece:
            continue
        k = os.path.join(calisma, ad)
        shutil.rmtree(k, ignore_errors=True)
        bilgi = uret(sen, k)
        t = time.time()
        p = subprocess.run([sys.executable, "-m", "tutanak", "isle", k] + isle_arg, cwd=KOK, env=ortam,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        sure = time.time() - t
        if p.returncode != 0:
            print(ad, "İŞLEME HATASI\n", p.stdout[-1500:], p.stderr[-1500:])
            continue
        s = puanla(k)
        s.update({"senaryo": ad, "ses_sn": round(bilgi["sure"]), "isleme_sn": round(sure, 1),
                  "hiz": round(bilgi["sure"] / sure, 1)})
        sonuc.append(s)
        print(f"{ad:<12} ses {s['ses_sn']:>4} sn · işleme {s['isleme_sn']:>5} sn ({s['hiz']}×) · "
              f"konuşmacı %{s['konusmaci_dogrulugu']:>5} · WER %{s['wer']:>5} · küme {s['kume']}/{s['gercek']} · "
              f"yankı {s['yanki_kelime']} · sahipsiz {s['sahipsiz_kelime']}", flush=True)
    shutil.rmtree(ev, ignore_errors=True)
    return sonuc


if __name__ == "__main__":
    arg = [a for a in sys.argv[1:]]
    sadece = None
    isle_arg: list[str] = []
    if "--yalniz" in arg:
        i = arg.index("--yalniz"); sadece = set(arg[i + 1].split(",")); del arg[i:i + 2]
    if "--isle-arg" in arg:
        i = arg.index("--isle-arg"); isle_arg = arg[i + 1].split(); del arg[i:i + 2]
    calisma = arg[0] if arg else os.path.join(tempfile.gettempdir(), "tutanak-degerlendirme")
    s = calistir(calisma, sadece, isle_arg)
    json.dump(s, open(os.path.join(calisma, "sonuc.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
