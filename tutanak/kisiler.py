"""Ses profilleri: konuşmacıyı bir kez tanıt, sonraki toplantılarda adıyla gelsin.

Profil = ses gömmelerinin (embedding) ortalaması, ~/.tutanak/sesler.json içinde.
Gömme sesten geri çevrilemez, ama yine de kişisel veridir: dosya yalnız bu bilgisayarda kalır.
"""
from __future__ import annotations

import json
import os

import numpy as np
from .ayar import oku_json


def _birim(v) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32)
    n = float(np.linalg.norm(v))
    return v / n if n > 0 else v


def kosinus(a, b) -> float:
    return float(np.dot(_birim(a), _birim(b)))


class Profiller:
    def __init__(self, yol: str):
        self.yol = yol
        self.veri: dict[str, dict] = {}
        if os.path.exists(yol):
            self.veri = oku_json(yol)

    def kaydet(self) -> None:
        os.makedirs(os.path.dirname(self.yol), exist_ok=True)
        gecici = self.yol + ".tmp"
        with open(gecici, "w", encoding="utf-8") as f:
            json.dump(self.veri, f, ensure_ascii=False)
        os.replace(gecici, self.yol)

    def ogret(self, ad: str, gomme, agirlik: float = 1.0) -> int:
        """Yeni örneği koşan ortalamaya ekler; toplam örnek sayısını döner."""
        g = _birim(gomme)
        p = self.veri.get(ad)
        if p is None or len(p["gomme"]) != len(g):
            self.veri[ad] = {"gomme": g.tolist(), "ornek": agirlik}
        else:
            n = p["ornek"]
            yeni = _birim((np.asarray(p["gomme"], dtype=np.float32) * n + g * agirlik) / (n + agirlik))
            self.veri[ad] = {"gomme": yeni.tolist(), "ornek": n + agirlik}
        return int(round(self.veri[ad]["ornek"]))

    def sil(self, ad: str) -> bool:
        return self.veri.pop(ad, None) is not None

    def adlar(self) -> list[str]:
        return sorted(self.veri)


def esle(kumeler: dict[str, list[float]], profiller: dict[str, dict], esik: float) -> dict[str, tuple[str, float]]:
    """Kümeleri (K0, K1…) profillere bire bir eşler: en yüksek benzerlikten başlayarak açgözlü.

    Aynı kişi iki kümeye verilmez; eşik altı eşleşme yapılmaz.
    Dönüş: {"K0": ("Cengiz", 0.81)}
    """
    adaylar = []
    for k, g in kumeler.items():
        for ad, p in profiller.items():
            if len(p["gomme"]) != len(g):
                continue
            adaylar.append((kosinus(g, p["gomme"]), k, ad))
    adaylar.sort(reverse=True)
    sonuc, alinan_ad = {}, set()
    for skor, k, ad in adaylar:
        if skor < esik:
            break
        if k in sonuc or ad in alinan_ad:
            continue
        sonuc[k] = (ad, round(skor, 3))
        alinan_ad.add(ad)
    return sonuc


def kumeleri_birlestir(merkezler: dict[str, list], esik: float = 0.75,
                       agirlik: dict[str, float] | None = None) -> tuple[dict[str, str], dict[str, list]]:
    """Aynı kişiye ait olduğu hâlde ayrı düşmüş kümeleri birleştirir (tek bağlantılı, eşik üstü).

    Ayrım uzun kayıtta bir kişiyi birden çok kümeye bölebilir. Ölçüm (sentetik, WeSpeaker):
    aynı kişinin kümeleri arası 0,84–0,87, farklı kişiler arası en çok 0,64 → eşik 0,75.
    Dönüş: ({eski: yeni}, {yeni: merkez}); yeni ad, gruptaki en çok konuşanın adıdır.
    """
    adlar = list(merkezler)
    agirlik = agirlik or {a: 1.0 for a in adlar}
    ebeveyn = {a: a for a in adlar}

    def kok(a):
        while ebeveyn[a] != a:
            ebeveyn[a] = ebeveyn[ebeveyn[a]]
            a = ebeveyn[a]
        return a

    for i, a in enumerate(adlar):
        for b in adlar[i + 1:]:
            if kosinus(merkezler[a], merkezler[b]) >= esik:
                ebeveyn[kok(a)] = kok(b)
    gruplar: dict[str, list[str]] = {}
    for a in adlar:
        gruplar.setdefault(kok(a), []).append(a)
    eslem, yeni = {}, {}
    for uyeler in gruplar.values():
        bas = max(uyeler, key=lambda a: (agirlik.get(a, 0), a))
        m = sum(_birim(merkezler[a]) * agirlik.get(a, 1.0) for a in uyeler)
        yeni[bas] = _birim(m).tolist()
        for a in uyeler:
            eslem[a] = bas
    return eslem, yeni
