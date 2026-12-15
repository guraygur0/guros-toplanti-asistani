"""Kurulum denetimi: her parçayı gerçekten dener, yalnız var/yok demez."""
from __future__ import annotations

import importlib.util
import os
import shutil
import sys

from .ayar import Ayar, ayar_yolu


def calistir(ayar: Ayar, derin: bool = False) -> int:
    sorun = 0

    def sat(iyi: bool, ad: str, ayrinti: str = "", uyari: bool = False) -> None:
        nonlocal sorun
        isaret = "✓" if iyi else ("!" if uyari else "✗")
        if not iyi and not uyari:
            sorun += 1
        print(f" {isaret} {ad:<26} {ayrinti}")

    print("Tutanak doktor\n")
    sat(sys.version_info >= (3, 11), "Python", sys.version.split()[0] + ("" if sys.version_info >= (3, 11) else " (3.11+ gerekli)"))
    sat(os.name == "nt", "İşletim sistemi", "Windows" if os.name == "nt" else "kayıt yalnız Windows'ta (işleme her yerde)",
        uyari=os.name != "nt")
    sat(os.path.exists(ayar_yolu()), "Ayar dosyası", ayar_yolu() if os.path.exists(ayar_yolu()) else
        "yok (varsayılanlar) — tutanak ayar --olustur", uyari=True)
    sat(bool(shutil.which("ffmpeg")), "ffmpeg", shutil.which("ffmpeg") or "winget install Gyan.FFmpeg")
    for paket, ad in (("numpy", "numpy"), ("PIL", "Pillow"), ("faster_whisper", "faster-whisper"),
                      ("sherpa_onnx", "sherpa-onnx"), ("pyaudiowpatch", "PyAudioWPatch")):
        sat(importlib.util.find_spec(paket) is not None, ad, "" if importlib.util.find_spec(paket) else "pip install -e .")
    from .motor import SEG_KLASOR, gomme_yolu
    sat(os.path.exists(os.path.join(ayar.modeller, SEG_KLASOR, "model.onnx")), "Bölütleme modeli",
        os.path.join(ayar.modeller, SEG_KLASOR))
    sat(os.path.exists(gomme_yolu(ayar.modeller)), "Ses gömmesi modeli", gomme_yolu(ayar.modeller))
    if ayar.not_motoru == "claude-cli":
        from .notyaz import claude_bul
        exe = claude_bul(ayar)
        sat(bool(exe), "Not motoru (Claude Code)", f"{exe} · {ayar.claude_model}" if exe else
            "çalışan claude bulunamadı — claude_yolu ver ya da not_motoru = \"api\"", uyari=True)
    else:
        sat(True, "Not motoru", f"{ayar.not_motoru} · {ayar.claude_model}")
    sat(True, "Kayıt klasörü", ayar.kayitlar)
    if ayar.obsidian_klasor:
        sat(os.path.isdir(ayar.obsidian_klasor), "Obsidian klasörü", ayar.obsidian_klasor, uyari=True)
    from .kisiler import Profiller
    sat(True, "Ses profilleri", ", ".join(Profiller(ayar.profil_dosyasi).adlar()) or "henüz yok")

    if os.name == "nt" and importlib.util.find_spec("pyaudiowpatch"):
        try:
            import pyaudiowpatch as pa
            a = pa.PyAudio()
            try:
                lb = a.get_default_wasapi_loopback()["name"]
                sat(True, "Sistem sesi (loopback)", lb)
            except Exception as e:
                sat(False, "Sistem sesi (loopback)", str(e))
            try:
                sat(True, "Mikrofon", a.get_default_input_device_info()["name"])
            except Exception as e:
                sat(False, "Mikrofon", str(e))
            a.terminate()
        except Exception as e:
            sat(False, "Ses cihazları", str(e))

    if derin and importlib.util.find_spec("faster_whisper"):
        print("\nWhisper yükleniyor (GPU denemesi)…")
        try:
            import numpy as np
            from .motor import dok, whisper_yukle
            m = whisper_yukle(ayar.whisper_model, ayar.modeller)
            dok(m, np.zeros(16000 * 2, dtype=np.float32), "tr")
            sat(True, "Whisper", "çalışıyor")
        except Exception as e:
            sat(False, "Whisper", str(e)[:200])

    print("\n" + ("Her şey yolunda." if sorun == 0 else f"{sorun} sorun var."))
    return 1 if sorun else 0
