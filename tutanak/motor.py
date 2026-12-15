"""Ağır modeller: Whisper (faster-whisper), konuşmacı ayrımı ve ses gömmesi (sherpa-onnx).

İçe aktarmalar fonksiyon içinde: saf modüller ve testler bu paketleri gerektirmez.
"""
from __future__ import annotations

import importlib.util
import os
import sys

import numpy as np

from .birlestir import Kelime, Parca
from .ayar import log
from .temizle import segment_supheli_mi

SR = 16000
SEG_KLASOR = "sherpa-onnx-pyannote-segmentation-3-0"
GOMME_DOSYA = "gomme.onnx"
ESKI_GOMME = "emb.onnx"  # Cengiz'in kur.py'sinin indirdiği ad


def _log(m: str) -> None:
    log(m)


def is_parcacigi() -> int:
    """sherpa-onnx için iş parçacığı sayısı. Ölçüm (20 mantıksal çekirdek, 106 sn ses):
    2 → 30 sn, 4 → 23 sn, 6 → 19 sn, 8 → 20 sn, 20 → 364 sn. Bütün çekirdekler felaket."""
    return min(6, max(2, (os.cpu_count() or 4) // 3))


# ---------------- CUDA ----------------

def cuda_dll() -> None:
    """CTranslate2 cuBLAS 12 + cuDNN 9 ister: pip'teki nvidia-* paketleri ya da torch/lib."""
    if os.name != "nt":
        return
    import site
    adaylar = []
    for sp in site.getsitepackages() + [site.getusersitepackages()]:
        for alt in ("nvidia/cublas/bin", "nvidia/cudnn/bin", "nvidia/cuda_nvrtc/bin"):
            adaylar.append(os.path.join(sp, alt))
    t = importlib.util.find_spec("torch")
    if t and t.origin:
        adaylar.append(os.path.join(os.path.dirname(t.origin), "lib"))
    for d in adaylar:
        if os.path.isdir(d):
            try:
                os.add_dll_directory(d)
            except OSError:
                pass
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")


# ---------------- Whisper ----------------

def whisper_yukle(ad: str, modeller: str, cihaz: str = "auto"):
    """ad: klasör yolu | modeller/whisper-<ad> | faster-whisper adı ya da HF repo (önbellekten)."""
    from faster_whisper import WhisperModel
    yol = ad
    if not os.path.isdir(yol):
        yerel = os.path.join(modeller, "whisper-" + ad)
        yol = yerel if os.path.exists(os.path.join(yerel, "model.bin")) else ad
    hata = None
    if cihaz in ("auto", "cuda"):
        cuda_dll()
        for tur in ("float16", "int8_float16"):  # 4 GB VRAM'e sığmazsa int8
            try:
                m = WhisperModel(yol, device="cuda", compute_type=tur)
                _log(f"whisper: {os.path.basename(str(yol))} · GPU {tur}")
                return m
            except Exception as e:
                hata = e
        if cihaz == "cuda":
            raise RuntimeError(f"GPU açılamadı: {hata}")
    _log(f"whisper: {os.path.basename(str(yol))} · CPU" + (f" (GPU olmadı: {str(hata)[:120]})" if hata else ""))
    return WhisperModel(yol, device="cpu", compute_type="int8", cpu_threads=min(8, max(4, (os.cpu_count() or 4) // 2)))


def ipucu(sozluk: list[str], kisiler: list[str]) -> tuple[str | None, str | None]:
    """Whisper'a bağlam: özel adlar ve terimler doğru yazılsın. (ilk_istem, sicak_kelimeler)"""
    ogeler = list(dict.fromkeys(s.strip() for s in list(kisiler) + list(sozluk) if s and s.strip()))
    if not ogeler:
        return None, None
    return "Toplantı notu. Geçen adlar ve terimler: " + ", ".join(ogeler) + ".", ", ".join(ogeler)


VAD = {"min_silence_duration_ms": 500, "speech_pad_ms": 200}


def _vad() -> tuple[bool, dict]:
    """TUTANAK_VAD: "yok" ya da JSON parametreler (değerlendirme için); yoksa VAD sabiti."""
    import json
    o = os.environ.get("TUTANAK_VAD")
    if o == "yok":
        return False, {}
    return True, (json.loads(o) if o else VAD)


def dok(model, ses: np.ndarray, dil: str | None, istem: tuple[str | None, str | None] = (None, None)) -> list[Kelime]:
    """Kanalı tek seferde döker; kelime zaman damgalarıyla. Şüpheli segmentler atılır."""
    vad_acik, vad_ayar = _vad()
    segs, bilgi = model.transcribe(
        ses, language=dil or None, beam_size=5, word_timestamps=True,
        vad_filter=vad_acik, vad_parameters=vad_ayar or None,
        condition_on_previous_text=False,  # tekrar döngülerini büyük ölçüde keser
        initial_prompt=istem[0], hotwords=istem[1],
    )
    kelimeler: list[Kelime] = []
    atilan = 0
    for s in segs:
        if segment_supheli_mi(s.no_speech_prob, s.avg_logprob, s.compression_ratio):
            atilan += 1
            continue
        for w in s.words or []:
            if w.word.strip():
                kelimeler.append(Kelime(float(w.start), float(w.end), w.word, float(w.probability)))
    if not dil:
        _log(f"  dil: {bilgi.language} ({bilgi.language_probability:.2f})")
    if atilan:
        _log(f"  {atilan} şüpheli segment atıldı (sessizlik uydurması / tekrar)")
    return kelimeler


def bosluklari_doldur(model, ses: np.ndarray, bolgeler: list[tuple[float, float]], kelimeler: list[Kelime],
                      dil: str | None, istem=(None, None), en_kisa: float = 0.35, pay: float = 0.25,
                      azami: int = 400) -> tuple[list[Kelime], int]:
    """İkinci geçiş: konuşma olduğu bilinen ama dökümde karşılığı olmayan bölgeleri tek tek döker.

    Uzun kayıtta Whisper'ın VAD'ı kısa onayları ("Tamam.") keser, gürültüde bazen bütün cümleyi atlar.
    `bolgeler` döküme bağımsız bir kaynaktan gelir (konuşmacı ayrımı ya da ses etkinliği). Bölgelerin
    hiçbir kelimeye düşmeyen, en az `en_kisa` sn'lik alt aralıkları iki yanına `pay` eklenip VAD'sız dökülür; yalnız yeni zaman
    aralığına düşen ve Whisper'ın güvendiği kelimeler eklenir. (birleşik_kelimeler, eklenen) döner.
    """
    if not bolgeler:
        return kelimeler, 0
    sirali = sorted(kelimeler, key=lambda k: k.bas)
    baslar = [k.bas for k in sirali]
    import bisect

    def kapsam(a: float, b: float) -> float:
        i = bisect.bisect_left(baslar, a - 5)
        ort = 0.0
        while i < len(sirali) and sirali[i].bas < b:
            ort += max(0.0, min(b, sirali[i].son) - max(a, sirali[i].bas))
            i += 1
        return ort / max(b - a, 1e-6)

    def bosluklar(a: float, b: float, dolgu: float = 0.15) -> list[tuple[float, float]]:
        """Bölgenin hiçbir kelimeye düşmeyen alt aralıkları."""
        i = bisect.bisect_left(baslar, a - 5)
        imlec, sonuc = a, []
        while i < len(sirali) and sirali[i].bas - dolgu < b:
            kb, ks = sirali[i].bas - dolgu, sirali[i].son + dolgu
            if ks > imlec:
                if kb > imlec:
                    sonuc.append((imlec, min(kb, b)))
                imlec = max(imlec, ks)
            i += 1
        if imlec < b:
            sonuc.append((imlec, b))
        return [(x, y) for x, y in sonuc if y - x >= en_kisa]

    # Enerji kapısı: cümle sonundaki sessiz boşluklar Whisper'a verilirse "teşekkür ederim" gibi uydurur.
    # Yalnız içinde konuşma düzeyinde (kelimelerin medyan düzeyinden en çok 12 dB kısık) en az
    # 0,25 sn ses olan boşluk dökülür.
    kare = SR // 50
    def db(a: float, b: float) -> np.ndarray:
        x = ses[int(a * SR):int(b * SR)]
        n = len(x) // kare
        if n == 0:
            return np.zeros(0)
        return 20 * np.log10(np.sqrt(np.mean(x[:n * kare].reshape(n, kare) ** 2, axis=1)) + 1e-7)

    ornek = sirali[:: max(1, len(sirali) // 300)]
    duzeyler = [float(np.median(d)) for k in ornek if (d := db(k.bas, k.son)).size]
    referans = float(np.median(duzeyler)) if duzeyler else -30.0
    eksik = [(x, y) for a, b in bolgeler for x, y in bosluklar(a, b)
             if (db(x, y) >= referans - 12).sum() * 0.02 >= 0.25][:azami]
    yeni: list[Kelime] = []
    for a, b in eksik:
        a0, b0 = max(0.0, a - pay), min(len(ses) / SR, b + pay)
        parca = ses[int(a0 * SR):int(b0 * SR)]
        if parca.size < SR // 4:
            continue
        segs, _ = model.transcribe(parca, language=dil or None, beam_size=5, word_timestamps=True,
                                   vad_filter=False, condition_on_previous_text=False,
                                   initial_prompt=istem[0], hotwords=istem[1])
        for s in segs:
            if s.no_speech_prob > 0.5 or s.avg_logprob < -1.0 or segment_supheli_mi(
                    s.no_speech_prob, s.avg_logprob, s.compression_ratio):
                continue
            for w in s.words or []:
                wb, ws = a0 + float(w.start), a0 + float(w.end)
                if w.word.strip() and ws > a - 0.1 and wb < b + 0.1 and kapsam(wb, ws) < 0.5:
                    yeni.append(Kelime(wb, ws, w.word, float(w.probability)))
    if yeni:
        _log(f"  ikinci geçiş: {len(eksik)} boş bölgeden {len(yeni)} kelime kurtarıldı")
    return sorted(sirali + yeni, key=lambda k: k.bas), len(yeni)


def etkin_bolgeler(etkin, kare_sn: float, en_kisa: float = 0.3) -> list[tuple[float, float]]:
    """Etkinlik dizisinden (bool kareler) sürekli konuşma bölgeleri."""
    bolgeler, bas = [], None
    for i, v in enumerate(list(etkin) + [False]):
        if v and bas is None:
            bas = i
        elif not v and bas is not None:
            if (i - bas) * kare_sn >= en_kisa:
                bolgeler.append((bas * kare_sn, i * kare_sn))
            bas = None
    return bolgeler


# ---------------- konuşmacı ayrımı ----------------

def gomme_yolu(modeller: str) -> str:
    yeni = os.path.join(modeller, GOMME_DOSYA)
    return yeni if os.path.exists(yeni) else os.path.join(modeller, ESKI_GOMME)


def ayir(ses: np.ndarray, modeller: str, kisi: int | None, esik: float = 0.6) -> list[Parca]:
    import sherpa_onnx
    T = is_parcacigi()
    kume = (sherpa_onnx.FastClusteringConfig(num_clusters=kisi) if kisi
            else sherpa_onnx.FastClusteringConfig(threshold=esik))
    cfg = sherpa_onnx.OfflineSpeakerDiarizationConfig(
        segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(
                model=os.path.join(modeller, SEG_KLASOR, "model.onnx")),
            num_threads=T),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=gomme_yolu(modeller), num_threads=T),
        clustering=kume, min_duration_on=0.3, min_duration_off=0.5)
    if not cfg.validate():
        raise RuntimeError("Konuşmacı ayrımı modelleri eksik ya da bozuk. Çalıştır: tutanak modeller")
    d = sherpa_onnx.OfflineSpeakerDiarization(cfg)
    sonuc = d.process(ses).sort_by_start_time()
    return [Parca(float(p.start), float(p.end), int(p.speaker)) for p in sonuc]


class Gommeci:
    def __init__(self, modeller: str):
        import sherpa_onnx
        self.ex = sherpa_onnx.SpeakerEmbeddingExtractor(sherpa_onnx.SpeakerEmbeddingExtractorConfig(
            model=gomme_yolu(modeller), num_threads=is_parcacigi()))

    def gomme(self, ses: np.ndarray) -> np.ndarray:
        s = self.ex.create_stream()
        s.accept_waveform(sample_rate=SR, waveform=ses)
        s.input_finished()
        return np.asarray(self.ex.compute(s), dtype=np.float32)

    def kume_merkezleri(self, ses: np.ndarray, parcalar: list[Parca], azami_sn: float = 40.0) -> dict[str, list]:
        """Her konuşmacı için en uzun parçalarından (≥1,5 sn) ortalama gömme."""
        merkez = {}
        for k in sorted({p.konusmaci for p in parcalar}):
            uygun = sorted((p for p in parcalar if p.konusmaci == k and p.son - p.bas >= 1.5),
                           key=lambda p: p.bas - p.son)  # uzundan kısaya
            toplam, vektorler = 0.0, []
            for p in uygun:
                if toplam >= azami_sn:
                    break
                v = self.gomme(ses[int(p.bas * SR):int(p.son * SR)])
                n = float(np.linalg.norm(v))
                if n > 0:
                    vektorler.append(v / n * (p.son - p.bas))
                    toplam += p.son - p.bas
            if vektorler:
                m = np.sum(vektorler, axis=0)
                merkez[f"K{k}"] = (m / np.linalg.norm(m)).tolist()
        return merkez


def yeniden_ata(kelimeler: list[Kelime], etiketler: list[str], gommeci: "Gommeci", ses: np.ndarray,
                merkezler: dict[str, list], en_kisa: float = 1.0, pay: float = 0.08) -> list[str]:
    """Cümle düzeyinde konuşmacı düzeltmesi.

    Ayrım bazen iki kişinin art arda cümlelerini aynı bölgeye koyar ya da gürültüde bütün bir cümleyi
    yanlış kümeye verir. Kelimeler cümle sonunda, etiket değişiminde ya da 1 sn'den uzun boşlukta
    bölünür; `en_kisa` sn'den uzun her cümlenin kendi gömmesi kümelerin merkezleriyle karşılaştırılır,
    başka bir merkeze `pay` kadar daha yakınsa cümlenin bütün kelimeleri o kümeye geçer.
    Güncel etiket listesini döner.
    """
    if len(merkezler) < 2 or not kelimeler:
        return etiketler
    adlar = list(merkezler)
    M = np.asarray([merkezler[a] for a in adlar], dtype=np.float32)
    M /= np.linalg.norm(M, axis=1, keepdims=True)
    yeni = list(etiketler)
    cumleler, akim = [], [0]
    for i in range(1, len(kelimeler)):
        o, k = kelimeler[i - 1], kelimeler[i]
        if (o.metin.rstrip().endswith((".", "?", "!", "…")) or etiketler[i] != etiketler[i - 1]
                or k.bas - o.son > 1.0):
            cumleler.append(akim)
            akim = []
        akim.append(i)
    cumleler.append(akim)
    degisen = 0
    for c in cumleler:
        bas, son = kelimeler[c[0]].bas, kelimeler[c[-1]].son
        simdi = etiketler[c[0]]
        if son - bas < en_kisa or simdi not in merkezler:
            continue
        v = gommeci.gomme(ses[int(bas * SR):int(son * SR)])
        n = float(np.linalg.norm(v))
        if n == 0:
            continue
        skor = M @ (v / n)
        en_iyi = int(np.argmax(skor))
        if adlar[en_iyi] != simdi and skor[en_iyi] - skor[adlar.index(simdi)] >= pay:
            for j in c:
                yeni[j] = adlar[en_iyi]
            degisen += 1
    if degisen:
        _log(f"  cümle düzeyinde düzeltme: {degisen} cümle başka konuşmacıya taşındı")
    return yeni


if __name__ == "__main__":  # hızlı GPU denemesi: python -m tutanak.motor
    from .ayar import yukle
    a = yukle()
    whisper_yukle(a.whisper_model, a.modeller)
    sys.exit(0)
