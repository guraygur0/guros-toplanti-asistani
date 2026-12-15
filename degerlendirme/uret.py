"""Sentetik toplantı üretir: bilinen konuşmacılar, bilinen zamanlar → puanlanabilir kayıt.

    python degerlendirme/uret.py <senaryo.json> <çıktı_klasörü>

Senaryo:
  {"ad": "...", "sesler": {"A": {"motor": "piper", "perde": 1.0, "tempo": 1.0}, "B": {"motor": "espeak", "ses": "tr+Andy"}},
   "mikrofon": "C",                 # bu konuşmacı mikrofon kanalında ("ben"), diğerleri sistem sesinde
   "bosluk": [0.3, 1.2],            # satırlar arası sessizlik aralığı (sn)
   "ortusme": 0.15,                 # satırların bu oranı bir öncekinin sonuna 0,3–0,8 sn biner
   "gurultu_snr": 25,               # dB; null = gürültü yok
   "sizinti": 0.0,                  # >0: karşı taraf sesi mikrofona bu kazançla sızar (kulaklıksız)
   "parca_sn": 300,                 # ham ses bu kadar saniyede yeni parçaya geçer (cihaz değişimi benzetimi)
   "tohum": 1,
   "satirlar": [["A", "Merhaba..."], ["B", "..."]]}

TTS motorları: PIPER_EXE + PIPER_MODEL ortam değişkenleri (Piper), ESPEAK_EXE (eSpeak NG).
Gerçek doğru: <çıktı>/dogru.json — her satır: konuşmacı, kanal, başlangıç, bitiş, metin.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import wave

import numpy as np

SR = 48000
ONBELLEK = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".onbellek")


def _oku(yol: str) -> np.ndarray:
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", yol, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def sentezle(ses: dict, metin: str) -> np.ndarray:
    """Önbellekli TTS → 48 kHz mono, başı/sonu sessizlikten kırpılmış."""
    anahtar = hashlib.sha1(json.dumps([ses, metin], sort_keys=True).encode()).hexdigest()[:16]
    os.makedirs(ONBELLEK, exist_ok=True)
    hedef = os.path.join(ONBELLEK, anahtar + ".wav")
    if not os.path.exists(hedef):
        ham = hedef + ".ham.wav"
        ortam = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        if ses["motor"] == "piper":
            subprocess.run([os.environ["PIPER_EXE"], "-m", os.environ["PIPER_MODEL"], "-f", ham],
                           input=metin.encode("utf-8"), check=True, capture_output=True, env=ortam)
        else:
            subprocess.run([os.environ["ESPEAK_EXE"], "-v", ses.get("ses", "tr"), "-s", str(ses.get("hiz", 165)),
                            "-w", ham, metin], check=True, capture_output=True)
        suz = [f"asetrate=22050*{ses.get('perde', 1.0)}", "aresample=48000"] if ses["motor"] == "piper" \
            else ["aresample=48000"]
        if ses.get("tempo", 1.0) != 1.0:
            suz.append(f"atempo={ses['tempo']}")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ham, "-af", ",".join(suz), "-ac", "1", "-ar", str(SR),
                        hedef], check=True)
        os.remove(ham)
    x = _oku(hedef)
    esik = 10 ** (-45 / 20)
    i = np.flatnonzero(np.abs(x) > esik)
    return x[i[0]:i[-1] + 1] if i.size else x


def uret(senaryo: dict, klasor: str) -> dict:
    rng = np.random.default_rng(senaryo.get("tohum", 1))
    mik = senaryo.get("mikrofon")
    yerlesim = []  # (bas_sn, konuşmacı, kanal, dalga, metin)
    t = 1.0
    onceki_son = 1.0
    for kim, metin in senaryo["satirlar"]:
        x = sentezle(senaryo["sesler"][kim], metin) * 0.6
        b0, b1 = senaryo.get("bosluk", [0.3, 1.2])
        bas = onceki_son + rng.uniform(b0, b1)
        if yerlesim and rng.random() < senaryo.get("ortusme", 0.0) and yerlesim[-1][1] != kim:
            bas = max(yerlesim[-1][0] + 0.5, onceki_son - rng.uniform(0.3, 0.8))
        kanal = "ben" if kim == mik else "diger"
        yerlesim.append((bas, kim, kanal, x, metin))
        onceki_son = bas + len(x) / SR
        t = max(t, onceki_son)
    toplam = t + 2.0
    n = int(toplam * SR)
    kanallar = {"ben": np.zeros(n, np.float32), "diger": np.zeros(n, np.float32)}
    for bas, kim, kanal, x, _ in yerlesim:
        a = int(bas * SR)
        kanallar[kanal][a:a + len(x)] += x
    if senaryo.get("sizinti"):
        kanallar["ben"] += kanallar["diger"] * float(senaryo["sizinti"])
    snr = senaryo.get("gurultu_snr")
    if snr is not None:
        for k, x in kanallar.items():
            g = float(np.sqrt(np.mean(x[x != 0] ** 2))) if np.any(x) else 0.05
            kanallar[k] = x + rng.normal(0, g / (10 ** (snr / 20)), n).astype(np.float32)

    os.makedirs(os.path.join(klasor, "ses"), exist_ok=True)
    os.makedirs(os.path.join(klasor, "kareler"), exist_ok=True)
    parca = float(senaryo.get("parca_sn", 1e9))
    oranlar = [48000, 44100]
    satir = []
    for kanal, x in kanallar.items():
        if kanal == "ben" and not np.any(np.abs(x) > 1e-3) and not mik:
            continue
        i, bas = 0, 0.0
        while bas < toplam:
            son = min(toplam, bas + parca)
            oran = oranlar[i % 2] if kanal == "diger" else 48000
            dilim = x[int(bas * SR):int(son * SR)]
            if oran != SR:
                idx = (np.arange(int(len(dilim) * oran / SR)) * SR / oran).astype(int)
                dilim = dilim[idx]
            ad = f"ses/{kanal}-{i:03d}.wav"
            with wave.open(os.path.join(klasor, ad), "wb") as w:
                w.setnchannels(2); w.setsampwidth(2); w.setframerate(oran)
                st = (np.clip(dilim, -1, 1) * 32767).astype(np.int16)
                w.writeframes(np.repeat(st[:, None], 2, axis=1).tobytes())
            satir.append({"kanal": kanal, "dosya": ad, "bas": round(bas, 3), "oran": oran, "kanal_sayisi": 2})
            i += 1
            bas = son
    with open(os.path.join(klasor, "parcalar.jsonl"), "w", encoding="utf-8") as f:
        for s in satir:
            f.write(json.dumps(s) + "\n")
    bilgi = {"ad": senaryo.get("ad", "deneme"), "katilimcilar": senaryo.get("katilimcilar", []),
             "kisi": senaryo.get("kisi"), "baslangic": time.time() - toplam, "pid": 0, "surum": 2}
    json.dump(bilgi, open(os.path.join(klasor, "kayit.json"), "w", encoding="utf-8"), ensure_ascii=False)
    open(os.path.join(klasor, "BITTI"), "w").close()
    dogru = [{"kim": k, "kanal": kn, "bas": round(b, 3), "son": round(b + len(x) / SR, 3), "metin": m}
             for b, k, kn, x, m in yerlesim]
    json.dump({"satirlar": dogru, "sure": toplam}, open(os.path.join(klasor, "dogru.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    return {"sure": toplam, "satir": len(dogru)}


if __name__ == "__main__":
    sen = json.load(open(sys.argv[1], encoding="utf-8"))
    print(uret(sen, sys.argv[2]))
