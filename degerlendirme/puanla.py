"""İşlenmiş sentetik kaydı gerçek doğruyla (dogru.json) karşılaştırır.

    python degerlendirme/puanla.py <kayıt_klasörü> [--json]

Ölçüler
  konusmaci_dogrulugu  Doğru kişiye atanan kelime oranı (kümeler kişilere bire bir, en iyi eşleşmeyle).
  wer                  Kelime hata oranı (yer değiştirme + silme + ekleme) / doğru kelime sayısı.
  kume / gercek        Bulunan ve gerçek konuşmacı sayısı.
  yanki_kelime         Mikrofon kanalına yazılmış ama karşı tarafın söylediği kelimeler (kulaklıksız sızıntı).
  sahipsiz_kelime      Hiçbir gerçek satıra düşmeyen kelimeler (uydurma).
"""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tutanak.cikti import json_oku  # noqa: E402
from tutanak.temizle import normal  # noqa: E402


def duzenleme_uzakligi(a: list[str], b: list[str]) -> int:
    onceki = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        simdi = [i] + [0] * len(b)
        for j, y in enumerate(b, 1):
            simdi[j] = min(onceki[j] + 1, simdi[j - 1] + 1, onceki[j - 1] + (x != y))
        onceki = simdi
    return onceki[-1]


def _sayi_normal(t: str) -> str:
    """'3'te' ile 'üçte' farkını WER'e saymamak için sayıları sözcüğe çevirir (0–99)."""
    birler = ["sıfır", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
    onlar = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]
    t = t.replace("%", " yüzde ")
    sonuc = []
    for w in t.split():
        rak = "".join(c for c in w if c.isdigit())
        if rak and len(rak) <= 2 and w.startswith(rak):
            n = int(rak)
            soz = birler[n] if n < 10 else onlar[n // 10] + (birler[n % 10] if n % 10 else "")
            w = soz + w[len(rak):]
        sonuc.append(w)
    return " ".join(sonuc)


def puanla(klasor: str) -> dict:
    dogru = json.load(open(os.path.join(klasor, "dogru.json"), encoding="utf-8"))["satirlar"]
    _, ifadeler = json_oku(klasor)
    kelimeler = [(i.kanal, i.kim, k) for i in ifadeler for k in i.kelimeler]

    def satir_bul(kanal, orta):
        aday = [d for d in dogru if d["kanal"] == kanal and d["bas"] - 0.25 <= orta <= d["son"] + 0.25]
        if not aday:
            return None
        return min(aday, key=lambda d: abs((d["bas"] + d["son"]) / 2 - orta))

    karisiklik = defaultdict(lambda: defaultdict(int))  # tahmin → gerçek → kelime
    sahipsiz = yanki = 0
    for kanal, kim, k in kelimeler:
        orta = (k.bas + k.son) / 2
        d = satir_bul(kanal, orta)
        if d is None:
            if kanal == "ben" and satir_bul("diger", orta):
                yanki += 1
            else:
                sahipsiz += 1
            continue
        karisiklik[kim][d["kim"]] += 1

    # bire bir en iyi eşleme (açgözlü, büyükten küçüğe)
    ciftler = sorted(((n, t, g) for t, gs in karisiklik.items() for g, n in gs.items()), reverse=True)
    eslesme, alinan = {}, set()
    for n, t, g in ciftler:
        if t not in eslesme and g not in alinan:
            eslesme[t] = g
            alinan.add(g)
    toplam = sum(n for gs in karisiklik.values() for n in gs.values()) or 1
    dogru_atanan = sum(karisiklik[t][g] for t, g in eslesme.items())

    hata = kelime = 0
    kisi_hata = defaultdict(lambda: [0, 0])
    ayrinti = []
    ters = {g: t for t, g in eslesme.items()}
    for d in dogru:
        ref = _sayi_normal(normal(d["metin"].replace("%", " yüzde "))).split()
        ks = [(kim, k) for kanal, kim, k in kelimeler if kanal == d["kanal"]
              and d["bas"] - 0.3 <= (k.bas + k.son) / 2 <= d["son"] + 0.3]
        hip = _sayi_normal(normal(" ".join(k.metin for _, k in ks).replace("%", " yüzde "))).split()
        e = duzenleme_uzakligi(ref, hip)
        hata += e
        kelime += len(ref)
        kisi_hata[d["kim"]][0] += e
        kisi_hata[d["kim"]][1] += len(ref)
        yanlis_kisi = sum(1 for kim, _ in ks if kim != ters.get(d["kim"]))
        ayrinti.append({"kim": d["kim"], "bas": d["bas"], "ref": " ".join(ref), "hip": " ".join(hip),
                        "hata": e, "yanlis_kisi": yanlis_kisi, "etiketler": sorted({kim for kim, _ in ks})})

    gercek = {d["kim"] for d in dogru if d["kanal"] == "diger"}
    kume = {i.kim for i in ifadeler if i.kanal == "diger"}
    return {
        "konusmaci_dogrulugu": round(100 * dogru_atanan / toplam, 1),
        "wer": round(100 * hata / max(kelime, 1), 1),
        "kume": len(kume), "gercek": len(gercek),
        "yanki_kelime": yanki, "sahipsiz_kelime": sahipsiz,
        "eslesme": eslesme,
        "kisi_wer": {k: round(100 * e / max(n, 1), 1) for k, (e, n) in sorted(kisi_hata.items())},
        "ayrinti": ayrinti,
    }


if __name__ == "__main__":
    s = puanla(sys.argv[1])
    if "--json" in sys.argv:
        print(json.dumps(s, ensure_ascii=False))
    else:
        print(f"konuşmacı doğruluğu %{s['konusmaci_dogrulugu']} · WER %{s['wer']} · küme {s['kume']}/{s['gercek']}"
              f" · yankı {s['yanki_kelime']} · sahipsiz {s['sahipsiz_kelime']}")
        print("kişi başına WER:", s["kisi_wer"], "· eşleme:", s["eslesme"])
        if "-v" in sys.argv:
            for a in s["ayrinti"]:
                if a["hata"] or a["yanlis_kisi"]:
                    print(f"\n[{a['bas']:.1f}] {a['kim']} → {','.join(a['etiketler'])}  hata {a['hata']}"
                          f" yanlış-kişi {a['yanlis_kisi']}\n  ref: {a['ref']}\n  hip: {a['hip']}")
