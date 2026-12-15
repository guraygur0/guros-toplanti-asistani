"""Whisper çıktısını temizler: bilinen halüsinasyonlar ve kendini tekrar eden cümleler.

Saf fonksiyonlar; ağır bağımlılık yok (test edilebilir).
"""
from __future__ import annotations

import re
import unicodedata

# Sessizlikte / müzikte Whisper'ın uydurduğu, eğitim verisindeki altyazılardan gelen kalıplar.
HALUSINASYON = [
    r"altyaz[ıi]\s*m\.?\s*k\.?",
    r"altyaz[ıi]lar?\s+.*taraf[ıi]ndan",
    r"izledi[ğg]iniz\s+i[çc]in\s+te[şs]ekk[üu]r(ler|\s+ederim|\s+ederiz)?",
    r"abone\s+olmay[ıi]\s+unutmay[ıi]n",
    r"kanal[ıi]ma\s+abone\s+ol",
    r"bir\s+sonraki\s+videoda\s+g[öo]r[üu][şs]mek\s+[üu]zere",
    r"thanks?\s+for\s+watching",
    r"please\s+subscribe",
    r"subtitles?\s+by",
    r"amara\.org",
    r"^\s*\.{2,}\s*$",
    r"^\s*(m[üu]zik|music|alk[ıi][şs]|applause)\s*$",
]
_HAL = [re.compile(p, re.IGNORECASE) for p in HALUSINASYON]


def normal(metin: str) -> str:
    """Karşılaştırma için: küçük harf, noktalama yok, tek boşluk."""
    m = unicodedata.normalize("NFKC", metin).replace("İ", "i").replace("I", "ı").lower()
    m = re.sub(r"[^\w\s]", " ", m)
    return re.sub(r"\s+", " ", m).strip()


def halusinasyon_mu(metin: str) -> bool:
    t = metin.strip()
    if not t:
        return True
    return any(p.search(t) for p in _HAL)


def tekrarlari_sik(metin: str) -> str:
    """'Tamam. Tamam. Tamam.' ya da 'de olur, de olur, de olur' gibi döngüleri tek kopyaya indirir.

    Ardışık aynı cümleler tek cümleye, art arda 3+ kez tekrarlanan kelime grupları tek gruba iner.
    """
    t = metin.strip()
    if not t:
        return t
    # 1) cümle düzeyi: ardışık eşit cümleleri at
    cumleler = re.split(r"(?<=[.!?…])\s+", t)
    cikti: list[str] = []
    for c in cumleler:
        if cikti and normal(c) and normal(c) == normal(cikti[-1]):
            continue
        cikti.append(c)
    t = " ".join(cikti)
    # 2) kelime grubu düzeyi: n=1..6 kelimelik grup 3+ kez art arda
    kelimeler = t.split()
    degisti = True
    while degisti:
        degisti = False
        for n in range(1, 7):
            i = 0
            while i + 3 * n <= len(kelimeler):
                grup = [normal(k) for k in kelimeler[i:i + n]]
                j = i + n
                tekrar = 1
                while j + n <= len(kelimeler) and [normal(k) for k in kelimeler[j:j + n]] == grup:
                    tekrar += 1
                    j += n
                if tekrar >= 3 and any(grup):
                    kelimeler = kelimeler[:i + n] + kelimeler[j:]
                    degisti = True
                i += 1
    return " ".join(kelimeler)


def segment_supheli_mi(no_speech_prob: float, avg_logprob: float, compression_ratio: float) -> bool:
    """Whisper'ın kendi güven ölçülerine göre muhtemel uydurma."""
    if compression_ratio > 2.6:  # aşırı tekrarlı metin
        return True
    if no_speech_prob > 0.6 and avg_logprob < -1.0:
        return True
    return False


def temizle(metin: str) -> str:
    """Tek ifade için tam temizlik; boş dönerse ifade atılmalı."""
    t = tekrarlari_sik(metin)
    if not t.strip():
        return ""
    if halusinasyon_mu(t):
        # Kısa ifade bütünüyle uydurmadır; uzun ifadede yalnız kalıbın kendisi çıkar.
        if len(t.split()) <= 12:
            return ""
        for p in _HAL:
            t = p.sub("", t)
        t = re.sub(r"\s+", " ", t).strip(" ,")
    return t
