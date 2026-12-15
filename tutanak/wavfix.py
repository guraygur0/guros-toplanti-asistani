"""Yarım kalmış WAV onarımı: süreç çökerse başlık (RIFF/data boyu) 0 kalır.

Dosya boyundan doğru boyları hesaplayıp başlığı yerinde düzeltir. Standart 44 baytlık
PCM başlığı (Python `wave` modülünün yazdığı) varsayılır; değilse dokunmaz.
"""
from __future__ import annotations

import os
import struct


def onar(yol: str) -> bool:
    """Gerekirse başlığı düzeltir. Düzeltme yapıldıysa True."""
    boy = os.path.getsize(yol)
    if boy < 44:
        return False
    with open(yol, "r+b") as f:
        bas = f.read(44)
        if bas[0:4] != b"RIFF" or bas[8:12] != b"WAVE" or bas[36:40] != b"data":
            return False
        riff = struct.unpack("<I", bas[4:8])[0]
        data = struct.unpack("<I", bas[40:44])[0]
        blok = struct.unpack("<H", bas[32:34])[0] or 1
        dogru_data = (boy - 44) // blok * blok
        if riff == boy - 8 and data == dogru_data:
            return False
        f.seek(4)
        f.write(struct.pack("<I", 36 + dogru_data))
        f.seek(40)
        f.write(struct.pack("<I", dogru_data))
    return True
