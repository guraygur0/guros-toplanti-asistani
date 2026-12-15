"""Arka plan kaydedici. `tutanak baslat` bunu ayrı (pencere açmayan) bir süreç olarak çalıştırır.

    python -m tutanak.kaydedici <klasör>

Klasöre yazdıkları:
  ses/diger-000.wav …  sistem sesi (WASAPI loopback): karşı taraf
  ses/ben-000.wav …    varsayılan mikrofon: kaydı alan kişi
  parcalar.jsonl       her ses parçasının zaman çizgisindeki yeri, cihazı, örnekleme hızı
  kareler/             ekran anlamlı değiştikçe JPEG (aynı slayda dönüş tekrar kaydedilmez)
  durum.json           2 sn'de bir: ses seviyeleri, son duyulan ses, kare sayısı
  kayit.log            olaylar

Cengiz'in tek dosyalı kaydedicisine göre farklar:
  * Ses `parca_dakika`da bir yeni dosyaya geçer: süreç çökerse en fazla son parça başlıksız kalır
    (işleme sırasında wavfix onarır), kayıt kaybolmaz.
  * Varsayılan ses cihazı değişirse (kulaklık takıldı/çıktı) yeni cihaza geçer; zaman çizgisi korunur.
  * Duraklat/devam: duraklatılan süre sessizlikle doldurulur, işaretlenir.
  * Unutulan kayıt `en_fazla_dakika` sonunda kendini durdurur; disk dolmak üzereyse kareleri bırakır.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import time
import wave

import numpy as np

from .ayar import yukle, oku_json, yaz_json
from .gorsel import DegisimAlgilayici

KANALLAR = ("diger", "ben")


class Kayit:
    def __init__(self, klasor: str):
        self.klasor = klasor
        self.ayar = yukle()
        os.makedirs(os.path.join(klasor, "ses"), exist_ok=True)
        os.makedirs(os.path.join(klasor, "kareler"), exist_ok=True)
        self._log = open(os.path.join(klasor, "kayit.log"), "a", encoding="utf-8")
        self._log_kilit = threading.Lock()
        self.t0 = time.time()
        self.dur = threading.Event()
        self.kare_sayisi = 0
        self.izler: dict[str, Iz] = {}
        self.pa_ornekleri = []

    # ---- yardımcılar ----
    def yaz(self, m: str) -> None:
        with self._log_kilit:
            self._log.write(time.strftime("%H:%M:%S ") + m + "\n")
            self._log.flush()

    def sn(self) -> float:
        return time.time() - self.t0

    def duraklatildi(self) -> bool:
        return os.path.exists(os.path.join(self.klasor, "DURAKLAT"))

    def jsonl(self, ad: str, kayit: dict) -> None:
        with open(os.path.join(self.klasor, ad), "a", encoding="utf-8") as f:
            f.write(json.dumps(kayit, ensure_ascii=False) + "\n")

    # ---- ses ----
    def _cihaz_bul(self, pa_mod, ornek, kanal: str) -> dict:
        if kanal == "diger":
            return ornek.get_default_wasapi_loopback()
        return ornek.get_default_input_device_info()

    def ses_ac(self, kanal: str) -> None:
        import pyaudiowpatch as pa
        ornek = pa.PyAudio()
        self.pa_ornekleri.append(ornek)
        try:
            cihaz = self._cihaz_bul(pa, ornek, kanal)
        except Exception as e:
            self.yaz(f"{kanal}: cihaz bulunamadı: {e}")
            return
        eski = self.izler.get(kanal)
        sira = eski.sira + 1 if eski else 0
        if eski:
            eski.kapat()
        iz = Iz(self, kanal, cihaz, sira)
        try:
            iz.ac(ornek)
        except Exception as e:
            self.yaz(f"{kanal}: açılamadı ({cihaz.get('name')}): {e}")
            iz.kapat()
            return
        self.izler[kanal] = iz
        self.yaz(f"{kanal}: {cihaz['name']} · {iz.oran} Hz · {iz.kanal_sayisi} kanal · parça {sira:03d}")

    def cihaz_izleyici(self) -> None:
        """Varsayılan cihaz değişince yeni cihaza geç; parça süresi dolunca yeni dosyaya geç."""
        import pyaudiowpatch as pa
        while not self.dur.wait(3.0):
            try:
                ornek = pa.PyAudio()
                try:
                    for kanal in KANALLAR:
                        try:
                            ad = self._cihaz_bul(pa, ornek, kanal)["name"]
                        except Exception:
                            continue
                        iz = self.izler.get(kanal)
                        if iz is None or iz.cihaz["name"] != ad:
                            self.yaz(f"{kanal}: varsayılan cihaz değişti → {ad}")
                            self.ses_ac(kanal)
                        elif iz.sure() >= self.ayar.parca_dakika * 60:
                            self.ses_ac(kanal)
                        elif iz.olu():
                            self.yaz(f"{kanal}: akış durdu, yeniden açılıyor")
                            self.ses_ac(kanal)
                finally:
                    ornek.terminate()
            except Exception as e:
                self.yaz(f"cihaz izleyici hatası: {e}")

    # ---- ekran ----
    def ekran_dongusu(self) -> None:
        from PIL import Image, ImageGrab
        alg = DegisimAlgilayici()
        tum = self.ayar.ekran == "tum"
        while not self.dur.is_set():
            if not self.duraklatildi() and shutil.disk_usage(self.klasor).free > 1_000_000_000:
                try:
                    g = ImageGrab.grab(all_screens=tum)
                    onz = np.asarray(g.convert("L").resize((160, 90), Image.BOX), dtype=np.float32)
                    kaydet, _ = alg.bak(onz)
                    if kaydet:
                        sn = int(self.sn())
                        en = min(g.width, 2560)
                        if g.width > en:
                            g = g.resize((en, int(g.height * en / g.width)), Image.LANCZOS)
                        g.convert("RGB").save(os.path.join(self.klasor, "kareler", f"kare-{sn:05d}.jpg"),
                                              quality=82, optimize=True)
                        self.kare_sayisi += 1
                except Exception as e:  # kilit ekranı, UAC masaüstü vb.
                    self.yaz(f"ekran: {e}")
            self.dur.wait(self.ayar.ekran_araligi)

    # ---- durum ----
    def durum_yaz(self) -> None:
        d = {"t": round(self.sn(), 1), "kare": self.kare_sayisi, "duraklatildi": self.duraklatildi(),
             "kanallar": {k: iz.durum() for k, iz in self.izler.items()}}
        gecici = os.path.join(self.klasor, "durum.json.tmp")
        with open(gecici, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(gecici, os.path.join(self.klasor, "durum.json"))

    # ---- ana döngü ----
    def calistir(self) -> None:
        bilgi_yolu = os.path.join(self.klasor, "kayit.json")
        bilgi = oku_json(bilgi_yolu) if os.path.exists(bilgi_yolu) else {}
        bilgi.update({"baslangic": self.t0, "pid": os.getpid(), "surum": 2,
                      "ekran_araligi": self.ayar.ekran_araligi})
        for kanal in KANALLAR:
            self.ses_ac(kanal)
        yaz_json(bilgi_yolu, bilgi, ensure_ascii=False)
        threading.Thread(target=self.ekran_dongusu, daemon=True).start()
        threading.Thread(target=self.cihaz_izleyici, daemon=True).start()
        self.yaz("kayıt başladı")

        dur_dosyasi = os.path.join(self.klasor, "DUR")
        duraklama_bas = None
        sinir = self.ayar.en_fazla_dakika * 60
        while not os.path.exists(dur_dosyasi):
            d = self.duraklatildi()
            if d and duraklama_bas is None:
                duraklama_bas = self.sn(); self.yaz("duraklatıldı")
            elif not d and duraklama_bas is not None:
                self.jsonl("duraklamalar.jsonl", {"bas": duraklama_bas, "son": self.sn()})
                duraklama_bas = None; self.yaz("devam")
            if self.sn() > sinir:
                self.yaz(f"en fazla süre ({self.ayar.en_fazla_dakika:.0f} dk) doldu, kendiliğinden duruyor")
                break
            try:
                self.durum_yaz()
            except Exception as e:
                self.yaz(f"durum: {e}")
            time.sleep(1.0)

        if duraklama_bas is not None:
            self.jsonl("duraklamalar.jsonl", {"bas": duraklama_bas, "son": self.sn()})
        self.dur.set()
        for iz in list(self.izler.values()):
            iz.kapat()
        for o in self.pa_ornekleri:
            try:
                o.terminate()
            except Exception:
                pass
        for f in ("DUR", "DURAKLAT"):
            try:
                os.remove(os.path.join(self.klasor, f))
            except FileNotFoundError:
                pass
        self.durum_yaz()
        self.yaz(f"kayıt bitti, süre {self.sn():.0f} sn, {self.kare_sayisi} kare")
        open(os.path.join(self.klasor, "BITTI"), "w").close()


class Iz:
    """Bir giriş akışını parça WAV'a yazar; kesintileri duvar saatine göre sessizlikle doldurur."""

    def __init__(self, kayit: Kayit, kanal: str, cihaz: dict, sira: int):
        self.k = kayit
        self.kanal = kanal
        self.cihaz = cihaz
        self.sira = sira
        self.oran = int(cihaz["defaultSampleRate"])
        self.kanal_sayisi = max(1, min(2, int(cihaz["maxInputChannels"])))
        self.bas = kayit.sn()  # parçanın zaman çizgisindeki başlangıcı
        self.yazilan = 0
        self.kilit = threading.Lock()
        self.dosya = f"ses/{kanal}-{sira:03d}.wav"
        self.w = wave.open(os.path.join(kayit.klasor, self.dosya), "wb")
        self.w.setnchannels(self.kanal_sayisi)
        self.w.setsampwidth(2)
        self.w.setframerate(self.oran)
        self.s = None
        self.kapali = False
        self.son_veri = time.time()
        self.seviye = -90.0
        self.son_ses = None  # konuşma eşiğini geçen son an (sn)
        kayit.jsonl("parcalar.jsonl", {"kanal": kanal, "dosya": self.dosya, "bas": round(self.bas, 3),
                                       "oran": self.oran, "kanal_sayisi": self.kanal_sayisi,
                                       "cihaz": cihaz.get("name", "")})

    def sure(self) -> float:
        return self.k.sn() - self.bas

    def olu(self) -> bool:
        # Loopback sessizlikte veri göndermez; bu yüzden yalnız mikrofonun susması arıza sayılır.
        return self.kanal == "ben" and time.time() - self.son_veri > 10

    def _doldur(self, gelecek: int = 0) -> None:
        beklenen = int((self.k.sn() - self.bas) * self.oran) - gelecek
        eksik = beklenen - self.yazilan
        if eksik > self.oran // 5:  # 200 ms'den büyük boşluk
            self.w.writeframes(b"\x00" * (eksik * self.kanal_sayisi * 2))
            self.yazilan += eksik

    def cb(self, veri, n, zaman, durum):
        import pyaudiowpatch as pa
        self.son_veri = time.time()
        if self.k.duraklatildi():
            return (None, pa.paContinue)
        with self.kilit:
            if self.kapali:
                return (None, pa.paComplete)
            self._doldur(n)
            self.w.writeframes(veri)
            self.yazilan += n
        x = np.frombuffer(veri, dtype=np.int16).astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(x * x))) if x.size else 0.0
        self.seviye = 20 * np.log10(max(rms, 1e-5))
        if self.seviye > -45:
            self.son_ses = self.k.sn()
        return (None, pa.paContinue)

    def ac(self, ornek) -> None:
        import pyaudiowpatch as pa
        self.s = ornek.open(format=pa.paInt16, channels=self.kanal_sayisi, rate=self.oran, input=True,
                            input_device_index=self.cihaz["index"], frames_per_buffer=2048,
                            stream_callback=self.cb)
        self.s.start_stream()

    def kapat(self) -> None:
        if self.kapali:
            return
        if self.s is not None:
            try:
                self.s.stop_stream(); self.s.close()
            except Exception:
                pass
        with self.kilit:
            if not self.k.duraklatildi():
                self._doldur()
            self.w.close()
            self.kapali = True

    def durum(self) -> dict:
        return {"cihaz": self.cihaz.get("name", ""), "seviye_db": round(self.seviye, 1),
                "son_ses": None if self.son_ses is None else round(self.son_ses, 1), "parca": self.sira}


if __name__ == "__main__":
    k = Kayit(sys.argv[1])
    try:
        k.calistir()
    except Exception as e:  # sessiz ölmesin: sebebi log'a
        import traceback
        k.yaz("ÖLÜMCÜL: " + "".join(traceback.format_exception(e)))
        open(os.path.join(sys.argv[1], "BITTI"), "w").close()
        raise
