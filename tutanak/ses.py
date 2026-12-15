"""Ses parçalarını tek zaman çizgisine dizer (16 kHz mono float32) ve arşivler.

Cengiz'in araç biçimindeki eski kayıtları da (kök klasörde diger.wav / ben.wav) okur.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess

import numpy as np

from . import wavfix

SR = 16000
FFMPEG = os.environ.get("TUTANAK_FFMPEG", "ffmpeg")
_PENCERESIZ = 0x08000000 if os.name == "nt" else 0


def ffmpeg_var() -> bool:
    return shutil.which(FFMPEG) is not None or os.path.exists(FFMPEG)


def oku_16k(yol: str) -> np.ndarray:
    """Her biçimden 16 kHz mono float32."""
    if yol.lower().endswith(".wav"):
        wavfix.onar(yol)
    p = subprocess.run([FFMPEG, "-v", "error", "-nostdin", "-i", yol, "-ac", "1", "-ar", str(SR),
                        "-f", "f32le", "-"], capture_output=True, creationflags=_PENCERESIZ)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg okuyamadı: {yol}: {p.stderr.decode('utf-8', 'replace')[-400:]}")
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def parcalar(klasor: str) -> dict[str, list[dict]]:
    """{kanal: [{dosya, bas}]} — yeni biçim parcalar.jsonl'dan, eski biçim kök WAV/FLAC'tan."""
    sonuc: dict[str, list[dict]] = {"diger": [], "ben": []}
    pj = os.path.join(klasor, "parcalar.jsonl")
    if os.path.exists(pj):
        for satir in open(pj, encoding="utf-8"):
            if satir.strip():
                p = json.loads(satir)
                if os.path.exists(os.path.join(klasor, p["dosya"])):
                    sonuc[p["kanal"]].append(p)
    for kanal in sonuc:
        if sonuc[kanal]:
            continue
        for ad in (f"{kanal}-16k.flac", f"{kanal}.wav"):  # arşiv ya da Cengiz biçimi
            if os.path.exists(os.path.join(klasor, ad)):
                sonuc[kanal].append({"kanal": kanal, "dosya": ad, "bas": 0.0})
                break
    return sonuc


def zaman_cizgisi(klasor: str, kanal: str, liste: list[dict]) -> np.ndarray | None:
    """Kanalın bütün parçalarını yerlerine koyar. Arşiv FLAC'ı varsa onu kullanır."""
    arsiv = os.path.join(klasor, f"{kanal}-16k.flac")
    if os.path.exists(arsiv) and os.path.getsize(arsiv) > 1000:
        return oku_16k(arsiv)
    if not liste:
        return None
    dizi = []
    for p in liste:
        x = oku_16k(os.path.join(klasor, p["dosya"]))
        dizi.append((int(round(float(p["bas"]) * SR)), x))
    boy = max(b + len(x) for b, x in dizi)
    tam = np.zeros(boy, dtype=np.float32)
    for b, x in dizi:
        tam[b:b + len(x)] = x
    return tam


def arsivle(klasor: str, kanal: str, ses: np.ndarray, liste: list[dict], ham_sil: bool) -> str:
    """16 kHz mono FLAC yazar; doğrulanınca (ve istenirse) ham WAV parçalarını siler."""
    hedef = os.path.join(klasor, f"{kanal}-16k.flac")
    if not os.path.exists(hedef):
        p = subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1",
                            "-i", "-", "-c:a", "flac", hedef], input=ses.tobytes(),
                           capture_output=True, creationflags=_PENCERESIZ)
        if p.returncode != 0:
            raise RuntimeError("FLAC yazılamadı: " + p.stderr.decode("utf-8", "replace")[-400:])
    if ham_sil and os.path.getsize(hedef) > 1000:
        geri = oku_16k(hedef)
        if abs(len(geri) - len(ses)) <= SR // 10:  # FLAC tam: ham parçalar gidebilir
            for p in liste:
                yol = os.path.join(klasor, p["dosya"])
                if yol.lower().endswith(".wav") and os.path.exists(yol):
                    os.remove(yol)
            try:
                os.rmdir(os.path.join(klasor, "ses"))  # yalnız boşsa
            except OSError:
                pass
    return hedef


def karisim(klasor: str) -> str | None:
    """İzleyici (HTML) için iki kanalın karışımı: kayit.m4a (AAC, küçük)."""
    girdiler = [os.path.join(klasor, f"{k}-16k.flac") for k in ("diger", "ben")]
    girdiler = [g for g in girdiler if os.path.exists(g)]
    if not girdiler:
        return None
    hedef = os.path.join(klasor, "kayit.m4a")
    if os.path.exists(hedef):
        return hedef
    komut = [FFMPEG, "-v", "error", "-y"]
    for g in girdiler:
        komut += ["-i", g]
    if len(girdiler) == 2:
        komut += ["-filter_complex", "amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95"]
    komut += ["-c:a", "aac", "-b:a", "48k", hedef]
    p = subprocess.run(komut, capture_output=True, creationflags=_PENCERESIZ)
    return hedef if p.returncode == 0 else None


def sessiz_mi(ses: np.ndarray | None) -> bool:
    if ses is None or ses.size == 0:
        return True
    # Uzun kayıtta ortalama RMS yanıltır: konuşulan bölümlerin en gürültülü %5'ine bak.
    pencere = SR // 2
    n = ses.size // pencere
    if n == 0:
        return float(np.sqrt(np.mean(ses ** 2))) < 0.003
    rms = np.sqrt(np.mean(ses[:n * pencere].reshape(n, pencere) ** 2, axis=1))
    return float(np.percentile(rms, 95)) < 0.003
