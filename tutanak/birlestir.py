"""Zaman çizgisi mantığı: kelimeleri konuşmacılara atama, ifadelere bölme, yankı ayıklama.

Saf Python; numpy bile gerektirmez. Bütün süreler kaydın başından itibaren saniyedir.
"""
from __future__ import annotations

import difflib
from dataclasses import asdict, dataclass, field

from .temizle import normal, temizle


@dataclass
class Kelime:
    bas: float
    son: float
    metin: str
    olasilik: float = 1.0


@dataclass
class Parca:
    """Konuşmacı ayrımının ürettiği aralık."""
    bas: float
    son: float
    konusmaci: int


@dataclass
class Ifade:
    bas: float
    son: float
    kim: str
    metin: str
    kanal: str = "diger"  # "ben" | "diger"
    guven: float = 1.0
    kelimeler: list = field(default_factory=list, repr=False)
    ham: str = ""  # ayrımın verdiği ilk etiket (K0…); yeniden adlandırmada anahtar

    def sozluk(self, kelimeler: bool = False) -> dict:
        d = asdict(self)
        if not kelimeler:
            d.pop("kelimeler", None)
        return d


def _ortusme(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def kelimelere_konusmaci(kelimeler: list[Kelime], parcalar: list[Parca],
                         azami_uzaklik: float = 1.0) -> list[int | None]:
    """Her kelimeye en çok örtüşen parçanın konuşmacısını verir.

    Örtüşme yoksa `azami_uzaklik` saniye içindeki en yakın parça; o da yoksa None
    (sonradan komşu kelimenin konuşmacısı ile doldurulur).
    """
    sirali = sorted(parcalar, key=lambda p: p.bas)
    sonuc: list[int | None] = []
    j0 = 0
    for k in kelimeler:
        while j0 < len(sirali) and sirali[j0].son < k.bas - azami_uzaklik:
            j0 += 1
        en_iyi, en_iyi_d = None, 0.0
        yakin, yakin_d = None, azami_uzaklik + 1
        orta = (k.bas + k.son) / 2
        j = j0
        while j < len(sirali) and sirali[j].bas <= k.son + azami_uzaklik:
            p = sirali[j]
            d = _ortusme(k.bas, max(k.son, k.bas + 0.01), p.bas, p.son)
            if d > en_iyi_d:
                en_iyi, en_iyi_d = p.konusmaci, d
            uz = 0.0 if p.bas <= orta <= p.son else min(abs(orta - p.bas), abs(orta - p.son))
            if uz < yakin_d:
                yakin, yakin_d = p.konusmaci, uz
            j += 1
        if en_iyi is not None:
            sonuc.append(en_iyi)
        elif yakin is not None and yakin_d <= azami_uzaklik:
            sonuc.append(yakin)
        else:
            sonuc.append(None)
    # boşlukları komşularla doldur (önce soldan, sonra sağdan)
    son = None
    for i, s in enumerate(sonuc):
        if s is None:
            sonuc[i] = son
        else:
            son = s
    son = None
    for i in range(len(sonuc) - 1, -1, -1):
        if sonuc[i] is None:
            sonuc[i] = son
        else:
            son = sonuc[i]
    return sonuc


def _cumle_sonu(metin: str) -> bool:
    return metin.rstrip().endswith((".", "?", "!", "…"))


def ifadelere_bol(kelimeler: list[Kelime], etiketler: list, kanal: str,
                  bosluk: float = 1.5, azami_sure: float = 30.0) -> list[Ifade]:
    """Aynı konuşmacının ardışık kelimelerini ifadelere toplar.

    Yeni ifade: konuşmacı değişince, `bosluk` saniyeden uzun sessizlikte, ya da ifade
    `azami_sure`'yi aşıp cümle bitince.
    """
    ifadeler: list[Ifade] = []
    akim: list[Kelime] = []
    akim_kim = None

    def kapat():
        if not akim:
            return
        metin = "".join(k.metin for k in akim).strip()
        metin = " ".join(metin.split())
        guven = sum(k.olasilik for k in akim) / len(akim)
        ifadeler.append(Ifade(akim[0].bas, akim[-1].son, str(akim_kim), metin, kanal,
                              round(guven, 3), list(akim), str(akim_kim)))

    for k, kim in zip(kelimeler, etiketler):
        if akim:
            onceki = akim[-1]
            yeni = (kim != akim_kim or k.bas - onceki.son > bosluk
                    or (k.son - akim[0].bas > azami_sure and _cumle_sonu(onceki.metin)))
            if yeni:
                kapat()
                akim = []
        if not akim:
            akim_kim = kim
        akim.append(k)
    kapat()
    return ifadeler


def sinirlari_duzelt(ifadeler: list[Ifade], azami_bosluk: float = 1.0, azami_kelime: int = 3) -> int:
    """Konuşmacı sınırında kayan kelimeleri doğru tarafa taşır.

    "…yapılacak. Bir" + "sorum var…" → "…yapılacak." + "Bir sorum var…": önceki ifade cümle
    bittikten sonra en çok `azami_kelime` kelimeyle sürüyor, sonraki ifade küçük harfle (cümle
    ortasından) başlıyorsa, kuyruk sonrakine aittir. Taşınan kelime sayısını döner.
    """
    tasinan = 0
    for a, b in zip(ifadeler, ifadeler[1:]):
        if a.kim == b.kim or a.kanal != b.kanal or b.bas - a.son > azami_bosluk:
            continue
        if not a.kelimeler or not b.kelimeler or not b.metin[:1].islower():
            continue
        son = max((i for i, k in enumerate(a.kelimeler) if _cumle_sonu(k.metin)), default=None)
        if son is None:
            continue
        kuyruk = a.kelimeler[son + 1:]
        if not 0 < len(kuyruk) <= azami_kelime:
            continue
        a.kelimeler = a.kelimeler[:son + 1]
        b.kelimeler = kuyruk + b.kelimeler
        for x in (a, b):
            x.metin = " ".join("".join(k.metin for k in x.kelimeler).split())
        a.son, b.bas = a.kelimeler[-1].son, b.kelimeler[0].bas
        tasinan += len(kuyruk)
    return tasinan


def temizle_ifadeler(ifadeler: list[Ifade]) -> list[Ifade]:
    cikti = []
    for i in ifadeler:
        t = temizle(i.metin)
        if t:
            i.metin = t
            cikti.append(i)
    return cikti


def yanki_kelimelerini_at(ben: list[Kelime], diger: list[Kelime], pencere: float = 1.2,
                          en_az_dizi: int = 3) -> tuple[list[Kelime], int]:
    """Kulaklıksız kayıtta mikrofona sızan karşı taraf sesini kelime düzeyinde ayıklar.

    Mikrofon kelimesi, ±`pencere` sn içinde karşı tarafta da aynı (normalleştirilmiş) kelime
    olarak geçiyorsa 'yankı adayı'dır. Art arda en az `en_az_dizi` aday kelime yankı sayılıp atılır;
    tek tük ortak kelime ("evet", "tamam") korunur. (kalan, atılan_kelime_sayısı) döner.
    """
    if not ben or not diger:
        return list(ben), 0
    dn = sorted(((k.bas, k.son, normal(k.metin)) for k in diger), key=lambda x: x[0])
    baslar = [d[0] for d in dn]
    import bisect
    aday = []
    for k in ben:
        n = normal(k.metin)
        i = bisect.bisect_left(baslar, k.bas - pencere - 5)
        es = False
        while n and i < len(dn) and dn[i][0] <= k.son + pencere:
            if dn[i][1] >= k.bas - pencere and dn[i][2] == n:
                es = True
                break
            i += 1
        aday.append(es)
    at = [False] * len(ben)
    i = 0
    while i < len(ben):
        if aday[i]:
            j = i
            while j < len(ben) and aday[j]:
                j += 1
            if j - i >= en_az_dizi:
                for x in range(i, j):
                    at[x] = True
            i = j
        else:
            i += 1
    return [k for k, a in zip(ben, at) if not a], sum(at)


def _benzer_kelime(a: str, b: str) -> bool:
    if a == b:
        return True
    if min(len(a), len(b)) < 4:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.75


def kelime_seviyeleri(kelimeler: list[Kelime], ses, sr: int = 16000) -> list[float]:
    """Her kelimenin kendi aralığındaki RMS düzeyi (dB)."""
    import math
    sonuc = []
    for k in kelimeler:
        a, b = int(k.bas * sr), max(int(k.son * sr), int(k.bas * sr) + 1)
        parca = ses[a:b]
        rms = math.sqrt(float((parca * parca).mean())) if len(parca) else 0.0
        sonuc.append(20 * math.log10(max(rms, 1e-6)))
    return sonuc


def etkinlik(ses, sr: int = 16000, kare_sn: float = 0.02, ustu_db: float = 10.0, genislet_sn: float = 0.3):
    """Kanalda konuşma (ses) var mı: 20 ms karelerde, gürültü tabanının `ustu_db` üstü.

    Döküme değil doğrudan sese bakar: döküm gürültüde kelime kaçırsa da etkinlik kaçmaz.
    Dönüş: kare başına bool dizisi ve kare süresi.
    """
    import numpy as np
    n = int(sr * kare_sn)
    k = len(ses) // n
    if k == 0:
        return np.zeros(0, dtype=bool), kare_sn
    rms = np.sqrt(np.mean(ses[:k * n].reshape(k, n) ** 2, axis=1)) + 1e-7
    db = 20 * np.log10(rms)
    taban = float(np.percentile(db, 20))
    aktif = db > taban + ustu_db
    g = int(genislet_sn / kare_sn)
    if g:
        aktif = np.convolve(aktif.astype(np.int32), np.ones(2 * g + 1, dtype=np.int32), "same") > 0
    return aktif, kare_sn


def enerji_yankisi(ben: list[Kelime], seviyeler: list[float], diger_etkin, kare_sn: float = 0.02,
                   fark_db: float = 8.0, pencere: int = 5) -> tuple[list[Kelime], int]:
    """Kısık sızıntıyı ses düzeyinden ayıklar (metin eşleşmesi gerekmez).

    Kullanıcı mikrofona doğrudan konuşur; hoparlörden sızan karşı taraf sesi belirgin kısıktır
    (ölçüm: kendi ses −11…−24 dB, sızıntı −23…−35 dB). Referans = mikrofondaki en yüksek %10'luk
    kelime düzeyi (kullanıcının kendi sesi). Her kelimenin düzeyi, `pencere` kelimelik kayan medyanla
    yumuşatılır (cümle sonundaki doğal kısılma tek kelimeyi attırmasın). Atılır: karşı taraf kanalı o an
    etkinken söylenmiş ve yumuşatılmış düzeyi referanstan `fark_db` daha kısık kelime.
    En az 8 kelime yoksa hiçbir şey yapılmaz.
    """
    if len(ben) < 8 or diger_etkin is None or len(diger_etkin) == 0:
        return list(ben), 0
    sirali = sorted(seviyeler)
    referans = sirali[min(len(sirali) - 1, int(len(sirali) * 0.9))]
    y = pencere // 2
    kalan = []
    for i, k in enumerate(ben):
        komsu = sorted(seviyeler[max(0, i - y):i + y + 1])
        duzey = komsu[len(komsu) // 2]
        a, b = int(k.bas / kare_sn), max(int(k.son / kare_sn), int(k.bas / kare_sn) + 1)
        parca = diger_etkin[a:b]
        etkin = len(parca) > 0 and float(parca.mean()) > 0.5
        if not (etkin and duzey < referans - fark_db):
            kalan.append(k)
    return kalan, len(ben) - len(kalan)


def yankiyi_ayikla(ben: list[Ifade], diger: list[Ifade], esik: float = 0.6,
                   pencere: float = 3.0, kelime_payi: float = 0.5) -> tuple[list[Ifade], int]:
    """Kulaklıksız kayıtta mikrofona sızan karşı taraf ifadelerini atar.

    Yankı sayılır: aynı anda (±pencere) karşı tarafta konuşma varken
      * metinler bütünüyle benzerse (oran ≥ esik), ya da kısa ifade uzun olanın içinde geçiyorsa, ya da
      * mikrofon kelimelerinin en az `kelime_payi` kadarı karşı taraf kelimelerine (bulanık) uyuyorsa
        — kısık sızıntıyı Whisper farklı yazar ("lazım" → "laz"), bu yüzden kelime kelime bakılır.
    Gerçek araya girme (kullanıcı karşı taraf konuşurken başka şey söyler) kelime örtüşmesi düşük kalır, korunur.
    (kalan, atılan_sayısı) döner.
    """
    kalan, atilan = [], 0
    for b in ben:
        nb = normal(b.metin)
        yanki = False
        if nb:
            yakin = [d for d in diger if not (d.son < b.bas - pencere or d.bas > b.son + pencere)]
            for d in yakin:
                nd = normal(d.metin)
                if nd and (difflib.SequenceMatcher(None, nb, nd).ratio() >= esik or (len(nb) >= 12 and nb in nd)):
                    yanki = True
                    break
            if not yanki and yakin:
                havuz = [w for d in yakin for w in normal(d.metin).split()]
                bk = nb.split()
                uyan = sum(1 for w in bk if any(_benzer_kelime(w, h) for h in havuz))
                yanki = uyan / len(bk) >= kelime_payi
        if yanki:
            atilan += 1
        else:
            kalan.append(b)
    return kalan, atilan


def etiketleri_uygula(ifadeler: list[Ifade], eslesme: dict[str, str]) -> None:
    """eslesme: {"K0": "Cengiz"}; anahtar ilk etikete (ham) ya da güncel ada uyar."""
    for i in ifadeler:
        if i.ham in eslesme:
            i.kim = eslesme[i.ham]
        elif i.kim in eslesme:
            i.kim = eslesme[i.kim]


def konusma_istatistigi(ifadeler: list[Ifade]) -> list[dict]:
    """Konuşmacı başına süre, pay, kelime ve söz alma sayısı (süreye göre azalan)."""
    tablo: dict[str, dict] = {}
    for i in ifadeler:
        t = tablo.setdefault(i.kim, {"kim": i.kim, "sure": 0.0, "kelime": 0, "soz": 0})
        t["sure"] += max(0.0, i.son - i.bas)
        t["kelime"] += len(i.metin.split())
        t["soz"] += 1
    toplam = sum(t["sure"] for t in tablo.values()) or 1.0
    for t in tablo.values():
        t["pay"] = round(100 * t["sure"] / toplam, 1)
        t["sure"] = round(t["sure"], 1)
    return sorted(tablo.values(), key=lambda t: -t["sure"])
