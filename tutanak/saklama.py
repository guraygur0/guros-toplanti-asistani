"""Eski kayıtların ağır seslerini Geri Dönüşüm Kutusu'na gönderir; döküm, not ve kareler kalır.

Varsayılan kuru çalıştırmadır: ne gideceğini gösterir. --uygula olmadan hiçbir şey silinmez.
"""
from __future__ import annotations

import os
import subprocess
import time

AGIR = (".wav", ".flac", ".m4a")


def adaylar(kayitlar: list[str], gun: int, kareler: bool) -> list[str]:
    sinir = time.time() - gun * 86400
    sonuc = []
    for k in kayitlar:
        if not os.path.exists(os.path.join(k, "dokum.md")):
            continue  # işlenmemiş kayda dokunma
        if os.path.getmtime(os.path.join(k, "kayit.json")) > sinir:
            continue
        for kok, _, dosyalar in os.walk(k):
            if not kareler and os.path.basename(kok) == "kareler":
                continue
            for f in dosyalar:
                if f.lower().endswith(AGIR) or (kareler and f.lower().endswith(".jpg")):
                    sonuc.append(os.path.join(kok, f))
    return sonuc


def cope(yollar: list[str]) -> None:
    """Windows Geri Dönüşüm Kutusu (geri alınabilir)."""
    if os.name != "nt":
        raise SystemExit("Çöp kutusu desteği yalnız Windows'ta.")
    ps = ("Add-Type -AssemblyName Microsoft.VisualBasic; $env:TUTANAK_SIL -split \"`n\" | Where-Object { $_ } | "
          "ForEach-Object { [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($_, 'OnlyErrorDialogs', 'SendToRecycleBin') }")
    for i in range(0, len(yollar), 200):
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], check=True,
                       env=dict(os.environ, TUTANAK_SIL="\n".join(yollar[i:i + 200])), creationflags=0x08000000)
