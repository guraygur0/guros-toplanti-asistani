"""Toplantı nöbetçisi: bir toplantı uygulaması mikrofonu açınca haber verir (istenirse kaydı başlatır).

Windows, mikrofonu o an kullanan uygulamaları kayıt defterinde tutar:
HKCU\\...\\CapabilityAccessManager\\ConsentStore\\microphone — LastUsedTimeStop == 0 ise kullanımda.
Ağ, kanca ya da sürücü yok; yalnız okuma.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

from .ayar import Ayar

ANAHTAR = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"


def mikrofonu_kullananlar() -> list[str]:
    """Şu an mikrofonu açık tutan uygulamalar (yol ya da paket adı, küçük harf)."""
    import winreg
    sonuc = []

    def tara(yol: str, onek: str = "") -> None:
        try:
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, yol)
        except OSError:
            return
        with k:
            i = 0
            while True:
                try:
                    ad = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                if ad == "NonPackaged":
                    continue
                try:
                    with winreg.OpenKey(k, ad) as alt:
                        dur, _ = winreg.QueryValueEx(alt, "LastUsedTimeStop")
                        bas, _ = winreg.QueryValueEx(alt, "LastUsedTimeStart")
                        if dur == 0 and bas:
                            sonuc.append((onek + ad).replace("#", "\\").lower())
                except OSError:
                    continue

    tara(ANAHTAR)
    tara(ANAHTAR + r"\NonPackaged")
    return sonuc


def toplanti_uygulamasi(kullananlar: list[str], liste: list[str]) -> str | None:
    """Tutanak'ın kendi kaydedicisi (python) hariç, listedeki ilk eşleşen uygulama."""
    for k in kullananlar:
        if "python" in os.path.basename(k):
            continue
        for u in liste:
            if u.lower() in k:
                return os.path.basename(k) or k
    return None


def bildir(baslik: str, metin: str) -> None:
    """Windows bildirimi (bağımlılıksız, PowerShell ile); olmazsa konsola."""
    print(f"[{time.strftime('%H:%M:%S')}] {baslik}: {metin}", flush=True)
    if os.name != "nt":
        return
    xml = (f"<toast><visual><binding template='ToastGeneric'><text>{_xml(baslik)}</text>"
           f"<text>{_xml(metin)}</text></binding></visual></toast>")
    ps = ("[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime]"
          " > $null; [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime]"
          " > $null; $x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml($env:TUTANAK_TOAST);"
          " $t = [Windows.UI.Notifications.ToastNotification]::new($x);"
          " [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
          "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show($t)")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=15,
                       env=dict(os.environ, TUTANAK_TOAST=xml), capture_output=True, creationflags=0x08000000)
    except Exception:
        pass


def _xml(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "&apos;")


def calistir(ayar: Ayar, otomatik: bool, otomatik_isle: bool, aralik: float = 5.0) -> None:
    from . import kontrol
    print("Nöbet başladı. Toplantı uygulaması mikrofonu açınca " +
          ("kayıt OTOMATİK başlar/biter." if otomatik else "bildirim gelir.") + " Çıkmak için Ctrl+C.", flush=True)
    onceki = None
    biz_baslattik = False
    sessiz_sayac = 0
    while True:
        try:
            uyg = toplanti_uygulamasi(mikrofonu_kullananlar(), ayar.toplanti_uygulamalari)
        except Exception as e:
            print("nöbet: okunamadı:", e, flush=True)
            uyg = None
        suren = kontrol.aktif(ayar)
        if uyg and not onceki:
            if suren:
                pass
            elif otomatik:
                ad = os.path.splitext(uyg)[0]
                kontrol.baslat(ayar, f"{ad}-toplantisi", [], None)
                biz_baslattik = True
                bildir("Tutanak: kayıt başladı", f"{uyg} mikrofonu açtı. Katılımcılara kayıt alındığını söyle.")
            else:
                bildir("Toplantı algılandı", f"{uyg} mikrofonu kullanıyor. Kaydetmek için: tutanak baslat")
        if uyg:
            sessiz_sayac = 0
        elif onceki:
            sessiz_sayac += 1
        # Mikrofon 30 sn kapalı kalırsa toplantı bitti say (kısa sessize alma kaydı bölmesin)
        if biz_baslattik and suren and not uyg and sessiz_sayac * aralik >= 30:
            klasor = kontrol.durdur(ayar)
            biz_baslattik = False
            bildir("Tutanak: kayıt bitti", os.path.basename(klasor))
            if otomatik_isle:
                subprocess.Popen([sys.executable, "-m", "tutanak", "isle", klasor, "--not"],
                                 cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                 creationflags=0x08000000 if os.name == "nt" else 0)
        if uyg or sessiz_sayac * aralik >= 30:
            onceki = uyg
        time.sleep(aralik)
