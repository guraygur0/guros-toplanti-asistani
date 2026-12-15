"""Döküm çıktıları: dokum.md, dokum.json, altyazı (srt/vtt). Saf Python."""
from __future__ import annotations

import datetime as dt
import json
import os

from .birlestir import Ifade, konusma_istatistigi
from .ayar import oku_json


def sure_yaz(sn: float, ayirici: str = ",") -> str:
    """SRT/VTT zaman damgası: 01:02:03,456"""
    ms = int(round(max(0.0, sn) * 1000))
    s, ms = divmod(ms, 1000)
    d, s = divmod(s, 60)
    sa, d = divmod(d, 60)
    return f"{sa:02d}:{d:02d}:{s:02d}{ayirici}{ms:03d}"


def kisa_sure(sn: float) -> str:
    """Kayıt içi göreli süre: 1:02:03 ya da 12:05"""
    s = int(max(0, sn))
    sa, s = divmod(s, 3600)
    d, s = divmod(s, 60)
    return f"{sa}:{d:02d}:{s:02d}" if sa else f"{d:02d}:{s:02d}"


def zaman_cizgisi(ifadeler: list[Ifade], kareler: list[tuple[float, str]],
                  isaretler: list[tuple[float, str]]) -> list[dict]:
    olaylar = [{"t": i.bas, "tur": "soz", **i.sozluk()} for i in ifadeler]
    olaylar += [{"t": t, "tur": "kare", "dosya": f} for t, f in kareler]
    olaylar += [{"t": t, "tur": "isaret", "metin": m} for t, m in isaretler]
    sira = {"isaret": 0, "kare": 1, "soz": 2}
    olaylar.sort(key=lambda o: (o["t"], sira[o["tur"]]))
    return olaylar


def markdown(olaylar: list[dict], baslangic: float, baslik: str,
             istatistik: list[dict], notlar: list[str] | None = None) -> str:
    bas = dt.datetime.fromtimestamp(baslangic)
    saat = lambda sn: (bas + dt.timedelta(seconds=sn)).strftime("%H:%M:%S")
    satir = [f"# Döküm · {baslik} · {bas:%d.%m.%Y %H:%M}", ""]
    satir.append(f"Kayıt başlangıcı {bas:%H:%M:%S}. Her satırda önce kayıt içi süre (oynatıcıdaki), sonra saat.")
    sure = max((o.get("son", o["t"]) for o in olaylar), default=0)
    satir.append(f"Süre: {kisa_sure(sure)} · Etiketler: K0, K1… = tanınmamış konuşmacı · "
                 "🖼 = ekran değişti · ⭐ = işaret · güveni düşük satırlar `(?)` ile işaretli")
    satir.append("")
    if istatistik:
        satir.append("| Konuşmacı | Süre | Pay | Söz alma |")
        satir.append("|---|---|---|---|")
        for t in istatistik:
            satir.append(f"| {t['kim']} | {kisa_sure(t['sure'])} | %{t['pay']} | {t['soz']} |")
        satir.append("")
    for n in notlar or []:
        satir.append(f"> {n}")
    if notlar:
        satir.append("")
    for o in olaylar:
        z = f"`{kisa_sure(o['t'])} · {saat(o['t'])}`"
        if o["tur"] == "soz":
            sup = " (?)" if o.get("guven", 1) < 0.55 else ""
            satir.append(f"- {z} **{o['kim']}**: {o['metin']}{sup}")
        elif o["tur"] == "kare":
            satir.append(f"- {z} 🖼 {o['dosya']}")
        else:
            satir.append(f"- {z} ⭐ **İŞARET**: {o['metin']}")
    return "\n".join(satir) + "\n"


def altyazi(ifadeler: list[Ifade], bicim: str = "srt") -> str:
    ayirici = "," if bicim == "srt" else "."
    parcalar = [] if bicim == "srt" else ["WEBVTT", ""]
    for n, i in enumerate(sorted(ifadeler, key=lambda x: x.bas), 1):
        son = max(i.son, i.bas + 0.5)
        if bicim == "srt":
            parcalar.append(str(n))
        parcalar.append(f"{sure_yaz(i.bas, ayirici)} --> {sure_yaz(son, ayirici)}")
        parcalar.append(f"{i.kim}: {i.metin}" if bicim == "srt" else f"<v {i.kim}>{i.metin}")
        parcalar.append("")
    return "\n".join(parcalar)


def hepsini_yaz(klasor: str, ifadeler: list[Ifade], kareler, isaretler, bilgi: dict,
                notlar: list[str] | None = None) -> dict:
    """dokum.md, dokum.json, dokum.srt, dokum.vtt yazar; yolları döndürür."""
    ist = konusma_istatistigi(ifadeler)
    olaylar = zaman_cizgisi(ifadeler, kareler, isaretler)
    baslik = bilgi.get("ad", os.path.basename(klasor))
    yollar = {}
    md = markdown(olaylar, bilgi["baslangic"], baslik, ist, notlar)
    yollar["md"] = _yaz(os.path.join(klasor, "dokum.md"), md)
    veri = {
        "surum": 2,
        "ad": baslik,
        "baslangic": bilgi["baslangic"],
        "konusmacilar": ist,
        "olaylar": olaylar,
        "kelimeler": {f"{i.kanal}:{i.bas:.2f}": [[k.bas, k.son, k.metin, k.olasilik] for k in i.kelimeler]
                      for i in ifadeler},
    }
    yollar["json"] = _yaz(os.path.join(klasor, "dokum.json"), json.dumps(veri, ensure_ascii=False, indent=1))
    yollar["srt"] = _yaz(os.path.join(klasor, "dokum.srt"), altyazi(ifadeler, "srt"))
    yollar["vtt"] = _yaz(os.path.join(klasor, "dokum.vtt"), altyazi(ifadeler, "vtt"))
    return yollar


def json_oku(klasor: str) -> tuple[dict, list[Ifade]]:
    """dokum.json'dan ifadeleri geri kurar (yeniden etiketleme için)."""
    from .birlestir import Kelime
    veri = oku_json(os.path.join(klasor, "dokum.json"))
    kel = veri.get("kelimeler", {})
    ifadeler = []
    for o in veri["olaylar"]:
        if o["tur"] != "soz":
            continue
        ks = [Kelime(*k) for k in kel.get(f"{o['kanal']}:{o['bas']:.2f}", [])]
        ifadeler.append(Ifade(o["bas"], o["son"], o["kim"], o["metin"], o["kanal"], o.get("guven", 1.0), ks,
                                o.get("ham", o["kim"])))
    return veri, ifadeler


def _yaz(yol: str, metin: str) -> str:
    gecici = yol + ".tmp"
    with open(gecici, "w", encoding="utf-8", newline="\n") as f:
        f.write(metin)
    os.replace(gecici, yol)
    return yol
