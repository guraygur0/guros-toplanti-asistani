"""Kayıt denetimi: başlat, durum, durdur, duraklat/devam, işaret."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import unicodedata

from .ayar import Ayar, oku_json, yaz_json
from .cikti import kisa_sure


def aktif_yolu(ayar: Ayar) -> str:
    return os.path.join(ayar.ev, "aktif.json")


def aktif(ayar: Ayar) -> dict | None:
    yol = aktif_yolu(ayar)
    if not os.path.exists(yol):
        return None
    a = oku_json(yol)
    if os.path.exists(os.path.join(a["klasor"], "BITTI")):  # kaydedici kendi durmuş (süre sınırı, hata)
        os.remove(yol)
        return None
    return a


def slug(ad: str) -> str:
    t = unicodedata.normalize("NFKD", ad.strip().lower())
    t = "".join(c for c in t if not unicodedata.combining(c)).replace("ı", "i")
    t = re.sub(r"[^a-z0-9_-]+", "-", t).strip("-")
    return t[:60] or "toplanti"


def baslat(ayar: Ayar, ad: str, kisiler: list[str], kisi: int | None) -> str:
    a = aktif(ayar)
    if a:
        raise SystemExit(f"Süren kayıt var: {a['klasor']}\nÖnce: tutanak durdur")
    klasor = os.path.join(ayar.kayitlar, time.strftime("%Y-%m-%d-%H%M-") + slug(ad))
    os.makedirs(klasor, exist_ok=True)
    os.makedirs(ayar.ev, exist_ok=True)
    yaz_json(os.path.join(klasor, "kayit.json"), {"ad": ad, "katilimcilar": kisiler, "kisi": kisi}, ensure_ascii=False)
    py = sys.executable
    pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
    if os.name == "nt" and os.path.exists(pyw):
        py = pyw
    bayrak = (0x00000008 | 0x00000200 | 0x08000000) if os.name == "nt" else 0  # DETACHED|NEW_GROUP|NO_WINDOW
    kok = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ortam = dict(os.environ, PYTHONPATH=kok + os.pathsep + os.environ.get("PYTHONPATH", ""))
    p = subprocess.Popen([py, "-m", "tutanak.kaydedici", klasor], creationflags=bayrak, cwd=kok, env=ortam,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        if os.path.exists(os.path.join(klasor, "durum.json")):
            break
        if os.path.exists(os.path.join(klasor, "BITTI")):
            raise SystemExit("Kaydedici başlarken öldü:\n" + _log(klasor))
        time.sleep(0.5)
    else:
        raise SystemExit("Kaydedici 20 sn'de başlamadı; kayit.log: " + klasor)
    yaz_json(aktif_yolu(ayar), {"klasor": klasor, "pid": p.pid}, ensure_ascii=False)
    print("Kayıt başladı:", klasor)
    print(_log(klasor).strip())
    print("\nHatırlatma: katılımcılara kayıt alındığını söyle (KVKK). Kulaklık takılı değilse mikrofon"
          " karşı tarafı da duyar.")
    return klasor


def _log(klasor: str) -> str:
    yol = os.path.join(klasor, "kayit.log")
    return open(yol, encoding="utf-8").read() if os.path.exists(yol) else ""


def durum(ayar: Ayar) -> None:
    a = aktif(ayar)
    if not a:
        print("Süren kayıt yok.")
        return
    k = a["klasor"]
    d = oku_json(os.path.join(k, "durum.json"))
    print(f"Kayıt sürüyor: {os.path.basename(k)}")
    print(f"Süre: {kisa_sure(d['t'])} · kare: {d['kare']}" + (" · ⏸ DURAKLATILDI" if d.get("duraklatildi") else ""))
    for kanal, ad in (("diger", "karşı taraf"), ("ben", "mikrofon")):
        c = d["kanallar"].get(kanal)
        if not c:
            print(f"  {ad:<12} ⚠ AÇIK DEĞİL")
            continue
        son = c.get("son_ses")
        sessiz = d["t"] - son if son is not None else d["t"]
        uyari = f"  ⚠ {kisa_sure(sessiz)}'dir ses yok" if sessiz > 120 else ""
        cubuk = "█" * max(0, min(20, int((c["seviye_db"] + 60) / 3)))
        print(f"  {ad:<12} {c['cihaz'][:40]:<40} {c['seviye_db']:6.1f} dB {cubuk}{uyari}")


def durdur(ayar: Ayar) -> str:
    a = aktif(ayar)
    if not a:
        raise SystemExit("Süren kayıt yok.")
    k = a["klasor"]
    open(os.path.join(k, "DUR"), "w").close()
    for _ in range(80):
        if os.path.exists(os.path.join(k, "BITTI")):
            break
        time.sleep(0.5)
    else:
        raise SystemExit("Kaydedici 40 sn içinde durmadı; kayit.log: " + k)
    try:
        os.remove(aktif_yolu(ayar))
    except FileNotFoundError:
        pass
    print("Kayıt bitti:", k)
    print("\n".join(_log(k).strip().splitlines()[-4:]))
    return k


def duraklat(ayar: Ayar, devam: bool) -> None:
    a = aktif(ayar)
    if not a:
        raise SystemExit("Süren kayıt yok.")
    yol = os.path.join(a["klasor"], "DURAKLAT")
    if devam:
        if os.path.exists(yol):
            os.remove(yol)
        print("Kayıt devam ediyor.")
    else:
        open(yol, "w").close()
        print("Kayıt duraklatıldı (ses ve ekran alınmıyor). Sürdürmek için: tutanak devam")


def isaret(ayar: Ayar, metin: str) -> None:
    a = aktif(ayar)
    if not a:
        raise SystemExit("Süren kayıt yok.")
    k = a["klasor"]
    t0 = oku_json(os.path.join(k, "kayit.json"))["baslangic"]
    t = time.time() - t0
    with open(os.path.join(k, "isaretler.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": round(t, 1), "metin": metin or "önemli"}, ensure_ascii=False) + "\n")
    print(f"⭐ işaret {kisa_sure(t)}: {metin or 'önemli'}")


def kayitlar(ayar: Ayar) -> list[str]:
    if not os.path.isdir(ayar.kayitlar):
        return []
    return sorted((os.path.join(ayar.kayitlar, d) for d in os.listdir(ayar.kayitlar)
                   if os.path.exists(os.path.join(ayar.kayitlar, d, "kayit.json"))), reverse=True)


def sec(ayar: Ayar, klasor: str | None) -> str:
    """Klasör verilmezse en yeni kayıt; kısmi ad verilirse eşleşen en yeni kayıt."""
    if klasor and os.path.isdir(klasor):
        return os.path.abspath(klasor)
    hepsi = kayitlar(ayar)
    if klasor:
        hepsi = [k for k in hepsi if klasor.lower() in os.path.basename(k).lower()]
    if not hepsi:
        raise SystemExit("Kayıt bulunamadı" + (f": {klasor}" if klasor else f" ({ayar.kayitlar})"))
    return hepsi[0]
