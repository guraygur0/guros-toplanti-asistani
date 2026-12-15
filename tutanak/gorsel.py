"""Ekran karesi değişim algısı: küçük gri önizleme farkı + dHash ile tekrar ayıklama.

Aynı slayda geri dönülünce (ya da sekme arasında gidip gelince) kare yeniden kaydedilmez.
"""
from __future__ import annotations

import numpy as np


def onizleme(gri: np.ndarray, en: int = 160, boy: int = 90) -> np.ndarray:
    """Herhangi boyuttaki gri diziyi blok ortalamasıyla en×boy'a indirir (PIL'siz)."""
    h, w = gri.shape
    ys = (np.arange(boy + 1) * h // boy)
    xs = (np.arange(en + 1) * w // en)
    cikti = np.empty((boy, en), dtype=np.float32)
    for i in range(boy):
        satir = gri[ys[i]:max(ys[i + 1], ys[i] + 1)]
        for j in range(en):
            cikti[i, j] = satir[:, xs[j]:max(xs[j + 1], xs[j] + 1)].mean()
    return cikti


def dhash(onz: np.ndarray, boyut: int = 16) -> int:
    """Fark karması: komşu pikselden parlak mı? boyut×boyut bit."""
    h, w = onz.shape
    ys = np.linspace(0, h - 1, boyut).astype(int)
    xs = np.linspace(0, w - 1, boyut + 1).astype(int)
    kucuk = onz[np.ix_(ys, xs)]
    bitler = (kucuk[:, 1:] > kucuk[:, :-1]).flatten()
    deger = 0
    for b in bitler:
        deger = (deger << 1) | int(b)
    return deger


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


class DegisimAlgilayici:
    """Ekran 'anlamlı' değişti mi? Son kareden fark + son N karenin karmasıyla tekrar kontrolü."""

    def __init__(self, fark_esigi: float = 3.0, hash_esigi: int = 10, hafiza: int = 40):
        self.fark_esigi = fark_esigi
        self.hash_esigi = hash_esigi
        self.hafiza = hafiza
        self.onceki: np.ndarray | None = None
        self.karmalar: list[int] = []

    def bak(self, onz: np.ndarray) -> tuple[bool, str]:
        """(kaydet_mi, sebep)"""
        if self.onceki is not None and float(np.abs(onz - self.onceki).mean()) <= self.fark_esigi:
            return False, "aynı"
        self.onceki = onz
        h = dhash(onz)
        if any(hamming(h, k) <= self.hash_esigi for k in self.karmalar):
            return False, "daha önce görüldü"
        self.karmalar.append(h)
        self.karmalar = self.karmalar[-self.hafiza:]
        return True, "yeni"
