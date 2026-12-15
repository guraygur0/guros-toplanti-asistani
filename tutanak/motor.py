"""Ağır modeller: Whisper (faster-whisper), konuşmacı ayrımı ve ses gömmesi (sherpa-onnx).

İçe aktarmalar fonksiyon içinde: saf modüller ve testler bu paketleri gerektirmez.
"""
from __future__ import annotations

import importlib.util
import os
import sys

import numpy as np

from .birlestir import Kelime, Parca
from .temizle import segment_supheli_mi

SR = 16000
SEG_KLASOR = "sherpa-onnx-pyannote-segmentation-3-0"
GOMME_DOSYA = "gomme.onnx"
ESKI_GOMME = "emb.onnx"  # Cengiz'in kur.py'sinin indirdiği ad


def _log(m: str) -> None:
    print(m, flush=True)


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


def dok(model, ses: np.ndarray, dil: str | None, istem: tuple[str | None, str | None] = (None, None)) -> list[Kelime]:
    """Kanalı tek seferde döker; kelime zaman damgalarıyla. Şüpheli segmentler atılır."""
    segs, bilgi = model.transcribe(
        ses, language=dil or None, beam_size=5, word_timestamps=True,
        vad_filter=True, vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 200},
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


if __name__ == "__main__":  # hızlı GPU denemesi: python -m tutanak.motor
    from .ayar import yukle
    a = yukle()
    whisper_yukle(a.whisper_model, a.modeller)
    sys.exit(0)
