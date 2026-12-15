"""Model indirme (bir kez). Var olan atlanır; yarım indirme .part olarak kalır, bitince yerine konur.

Konuşmacı ayrımı modelleri `modeller/` klasörüne; Whisper Hugging Face önbelleğine
(HF_HOME / HF_HUB_CACHE ile yönlendirilebilir — başka araçlarla paylaşılır, iki kez inmez).
"""
from __future__ import annotations

import os
import tarfile
import urllib.request

SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
SEG = f"{SHERPA}/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2"
GOMMELER = {
    # VoxCeleb (çok dilli ünlü konuşmaları) ile eğitilmiş; Türkçe toplantıda varsayılan
    "wespeaker": f"{SHERPA}/speaker-recongition-models/wespeaker_en_voxceleb_resnet34_LM.onnx",
    # Cengiz'in aracının kullandığı (Çince 3D-Speaker veri kümesi)
    "3dspeaker": f"{SHERPA}/speaker-recongition-models/3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx",
}


def indir(url: str, hedef: str) -> None:
    gecici = hedef + ".part"
    print("indiriliyor:", url, flush=True)
    istek = urllib.request.Request(url, headers={"User-Agent": "tutanak"})
    with urllib.request.urlopen(istek, timeout=60) as r, open(gecici, "wb") as f:
        toplam = int(r.headers.get("Content-Length") or 0)
        alinan = 0
        while True:
            parca = r.read(1 << 20)
            if not parca:
                break
            f.write(parca)
            alinan += len(parca)
            if toplam:
                print(f"\r  %{100 * alinan // toplam:3d}  {alinan >> 20}/{toplam >> 20} MB", end="", flush=True)
    print()
    os.replace(gecici, hedef)


def hepsi(modeller: str, whisper: list[str], gomme: str = "wespeaker") -> None:
    from .motor import GOMME_DOSYA, SEG_KLASOR
    os.makedirs(modeller, exist_ok=True)
    seg = os.path.join(modeller, SEG_KLASOR)
    if not os.path.exists(os.path.join(seg, "model.onnx")):
        arsiv = os.path.join(modeller, "seg.tar.bz2")
        indir(SEG, arsiv)
        with tarfile.open(arsiv) as t:
            t.extractall(modeller, filter="data")
        os.remove(arsiv)
    else:
        print("var: konuşmacı bölütleme (pyannote 3.0)")
    g = os.path.join(modeller, GOMME_DOSYA)
    if not os.path.exists(g):
        indir(GOMMELER[gomme], g)
    else:
        print("var: ses gömmesi")
    from faster_whisper.utils import download_model
    for ad in whisper:
        if os.path.isdir(ad):
            continue
        print("whisper:", ad, "(önbellekte varsa inmez)", flush=True)
        download_model(ad)
    print("Modeller hazır:", modeller)
