"""Dökümden toplantı notu: Claude Code CLI (aboneliğinle) ya da Anthropic API ile.

Not kayıt klasörüne `not.md` olarak, ayarlıysa Obsidian klasörüne de frontmatter'lı yazılır.
Görevler ayrıca `gorevler.json`'a çıkarılır.
"""
from __future__ import annotations

import base64
import datetime as dt
import os
import re
import shutil
import subprocess

from .ayar import Ayar, oku_json, yaz_json

YONERGE = """Sen titiz bir toplantı tutanakçısısın. Aşağıda bir toplantının otomatik, konuşmacı ayrımlı
dökümü var. Döküm makine çıktısıdır: kelime hataları, yanlış konuşmacı ataması olabilir.

Etiketler: "{ben}" = kaydı alan kişi (mikrofon). K0, K1… = adı bilinmeyen konuşmacılar; hitaplardan
("Ayşe, sen…"), bağlamdan ve ekran karelerinden kim olduklarını çıkar. Emin değilsen `K1 (muhtemelen Ayşe)` yaz.
`(?)` ile biten satırların döküm güveni düşük. ⭐ satırları kullanıcının toplantı sırasında işaretlediği anlar.
🖼 satırları ekran görüntüsü; slayt, paylaşılan ekran ya da kod içeriyor olabilir.

Markdown not yaz, şu bölümlerle (boş kalan bölümü "—" ile geç, uydurma):

## Katılanlar
## Özet
3–6 madde; toplantının sonucunu ilk okuyan anlasın.
## Kararlar
## Görevler
Her biri `- [ ] Kim: ne yapılacak` biçiminde; dökümde tarih geçiyorsa sonuna ` 📅 YYYY-AA-GG` ekle
(toplantı tarihi: {tarih}, göreli tarihleri buna göre çevir).
## Açık sorular
## İşaretlenen anlar
⭐ satırlarının her biri için o anda ne konuşulduğu, tek cümle.
## Ayrıntı
Konu konu başlıklar; önemli yerlerde `[SS:DD]` zaman damgası: dökümdeki satırın İLK süresi
(kayıt içi süre; oynatıcıda o ana atlanır), saat değil.
## Ekrandan notlar
Karelerdeki önemli içerik (slayt başlıkları, sayılar, kod, tablo); hangi kareden olduğu.

Kurallar: Dökümde olmayanı ekleme. Doğrudan söylenenle senin çıkarımını ayır ("(çıkarım)").
Anlamı belirsiz yerlere "(dökümde belirsiz)" yaz. Türkçe yaz, kısa ve net. Yalnız notu döndür; giriş/kapanış cümlesi yok.
{ek}"""


def _baglam(klasor: str, ayar: Ayar) -> tuple[str, dict]:
    bilgi = oku_json(os.path.join(klasor, "kayit.json"))
    dokum = open(os.path.join(klasor, "dokum.md"), encoding="utf-8").read()
    tarih = dt.datetime.fromtimestamp(bilgi["baslangic"]).strftime("%Y-%m-%d")
    ek = []
    if bilgi.get("katilimcilar"):
        ek.append("Kullanıcının bildirdiği katılımcılar: " + ", ".join(bilgi["katilimcilar"]) + ".")
    if bilgi.get("ad"):
        ek.append("Toplantının adı/konusu: " + bilgi["ad"] + ".")
    yonerge = YONERGE.format(ben=ayar.ben_adi, tarih=tarih, ek="\n".join(ek))
    return yonerge + "\n\n---\n\n" + dokum, bilgi


def _secili_kareler(klasor: str, azami: int = 12) -> list[str]:
    """API'ye gidecek kareler: işaretlere en yakın olanlar + kalanlar zamana eşit yayılmış."""
    from .isle import isaretler, kareler
    kr = kareler(klasor)
    if len(kr) <= azami:
        return [f for _, f in kr]
    secim = []
    for t, _ in isaretler(klasor):
        once = [k for k in kr if k[0] <= t]
        if once and once[-1][1] not in secim:
            secim.append(once[-1][1])
    kalan = azami - len(secim)
    if kalan > 0:
        adim = len(kr) / kalan
        for i in range(kalan):
            f = kr[int(i * adim)][1]
            if f not in secim:
                secim.append(f)
    return sorted(secim[:azami])


def _calisiyor_mu(exe: str) -> bool:
    try:
        p = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30,
                           encoding="utf-8", errors="replace",
                           creationflags=0x08000000 if os.name == "nt" else 0)
        return p.returncode == 0 and "Claude Code" in p.stdout
    except Exception:
        return False


def claude_bul(ayar: Ayar | None = None) -> str | None:
    """Çalışan bir Claude Code CLI: ayar → PATH → bilinen kurulum yerleri (en yeni sürüm).

    PATH'teki `claude` bazen npm'in boş saplamasıdır ("native binary not installed"); bu yüzden
    her aday `--version` ile denenir.
    """
    import glob
    adaylar = []
    if ayar and getattr(ayar, "claude_yolu", ""):
        adaylar.append(ayar.claude_yolu)
    if shutil.which("claude"):
        adaylar.append(shutil.which("claude"))
    ev = os.path.expanduser("~")
    yerel = os.environ.get("LOCALAPPDATA", os.path.join(ev, "AppData", "Local"))
    adaylar.append(os.path.join(ev, ".local", "bin", "claude.exe" if os.name == "nt" else "claude"))
    for desen in (os.path.join(yerel, "Claude-Data", "*", "claude-code", "*", "*", "claude.exe"),
                  os.path.join(yerel, "Claude-3p", "claude-code", "*", "claude.exe"),
                  os.path.join(yerel, "AnthropicClaude", "app-*", "resources", "**", "claude.exe")):
        adaylar += sorted(glob.glob(desen, recursive=True), key=os.path.getmtime, reverse=True)
    for exe in dict.fromkeys(adaylar):
        if exe and os.path.exists(exe) and _calisiyor_mu(exe):
            return exe
    return None


def claude_cli(istem: str, klasor: str, model: str, ayar: Ayar | None = None) -> str:
    exe = claude_bul(ayar)
    if not exe:
        raise RuntimeError("Çalışan bir `claude` (Claude Code CLI) bulunamadı. Ayarda claude_yolu ver "
                           "ya da not_motoru = \"api\" kullan.")
    ek = ("\n\nKare dosyaları bu klasörde: " + klasor.replace("\\", "/") +
          "/kareler/ — gerekenleri Read aracıyla aç (hepsini değil; slayt/ekran paylaşımı geçen yerler).")
    p = subprocess.run([exe, "-p", "--model", model, "--allowedTools", "Read", "--add-dir", klasor,
                        "--output-format", "text"], input=istem + ek, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=1800, cwd=klasor,
                       creationflags=0x08000000 if os.name == "nt" else 0)
    if p.returncode != 0 or not p.stdout.strip():
        raise RuntimeError(f"claude CLI başarısız (kod {p.returncode}): {(p.stderr or p.stdout)[-600:]}")
    return p.stdout.strip()


def api(istem: str, klasor: str, model: str) -> str:
    import anthropic
    icerik = []
    for f in _secili_kareler(klasor):
        veri = base64.standard_b64encode(open(os.path.join(klasor, f), "rb").read()).decode()
        icerik.append({"type": "text", "text": f"Ekran karesi: {f}"})
        icerik.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": veri}})
    icerik.append({"type": "text", "text": istem})
    client = anthropic.Anthropic()
    with client.beta.messages.stream(
        model=model,
        max_tokens=32000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # güvenlik sınıflandırıcısı reddederse sunucu uygun modelde yeniden dener
        output_config={"effort": "medium"},
        messages=[{"role": "user", "content": icerik}],
    ) as stream:
        mesaj = stream.get_final_message()
    if mesaj.stop_reason == "refusal":
        raise RuntimeError("Model notu yazmayı reddetti" +
                           (f" ({mesaj.stop_details.category})" if getattr(mesaj, "stop_details", None) else ""))
    metin = "".join(b.text for b in mesaj.content if b.type == "text").strip()
    if mesaj.stop_reason == "max_tokens":
        metin += "\n\n> ⚠ Not, uzunluk sınırında kesildi."
    return metin


def gorevleri_cikar(not_md: str) -> list[dict]:
    gorevler = []
    for satir in not_md.splitlines():
        m = re.match(r"\s*- \[ \]\s*(.+)", satir)
        if not m:
            continue
        metin = m.group(1).strip()
        tarih = re.search(r"📅\s*(\d{4}-\d{2}-\d{2})", metin)
        kim, _, ne = metin.partition(":")
        gorevler.append({"kim": kim.strip() if ne else "", "ne": re.sub(r"\s*📅.*$", "", ne or metin).strip(),
                         "tarih": tarih.group(1) if tarih else None})
    return gorevler


def guvenli_ad(ad: str) -> str:
    """Android/Syncthing'in silebileceği karakterler olmadan dosya adı."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", ad).strip(" .")[:120]


def yaz(klasor: str, ayar: Ayar, motor: str | None = None, model: str | None = None,
        obsidian: bool = True) -> dict:
    if not os.path.exists(os.path.join(klasor, "dokum.md")):
        raise SystemExit("Önce işle: tutanak isle")
    motor = motor or ayar.not_motoru
    model = model or ayar.claude_model
    istem, bilgi = _baglam(klasor, ayar)
    print(f"not yazılıyor: {motor} · {model} …", flush=True)
    if motor == "claude-cli":
        govde = claude_cli(istem, klasor, model, ayar)
    elif motor == "api":
        govde = api(istem, klasor, model)
    else:
        raise SystemExit(f"Bilinmeyen not motoru: {motor} (claude-cli | api)")

    bas = dt.datetime.fromtimestamp(bilgi["baslangic"])
    ad = bilgi.get("ad") or os.path.basename(klasor)
    gorevler = gorevleri_cikar(govde)
    on = ["---", f"title: \"Toplantı {bas:%d.%m.%Y} - {ad}\"", f"created: {bas:%Y-%m-%d}",
          f"modified: {dt.date.today():%Y-%m-%d}", "type: toplanti", "status: 🟢",
          "tags: [toplanti, tutanak]", f"kayit: \"{klasor.replace(chr(92), '/')}\""]
    if bilgi.get("katilimcilar"):
        on.append("katilimcilar: [" + ", ".join(f'"{k}"' for k in bilgi["katilimcilar"]) + "]")
    on.append("---")
    metin = "\n".join(on) + f"\n\n# Toplantı {bas:%d.%m.%Y %H:%M} · {ad}\n\n" + govde.strip() + \
        f"\n\n---\n*Tutanak ile yazıldı · döküm: [[{os.path.basename(klasor)}/dokum.md]] · " \
        f"oynatıcı: `izle.html`*\n"
    yollar = {"not": os.path.join(klasor, "not.md")}
    with open(yollar["not"], "w", encoding="utf-8", newline="\n") as f:
        f.write(metin)
    yaz_json(os.path.join(klasor, "gorevler.json"), gorevler,
              ensure_ascii=False, indent=1)
    if obsidian and ayar.obsidian_klasor:
        os.makedirs(ayar.obsidian_klasor, exist_ok=True)
        hedef = os.path.join(ayar.obsidian_klasor, guvenli_ad(f"Toplantı {bas:%Y-%m-%d} - {ad}") + ".md")
        n = 2
        while os.path.exists(hedef):  # var olan notun üstüne asla yazma
            hedef = os.path.join(ayar.obsidian_klasor, guvenli_ad(f"Toplantı {bas:%Y-%m-%d} - {ad} ({n})") + ".md")
            n += 1
        with open(hedef, "w", encoding="utf-8", newline="\n") as f:
            f.write(metin.replace(f"[[{os.path.basename(klasor)}/dokum.md]]", "`dokum.md`"))
        yollar["obsidian"] = hedef
    print(f"not: {yollar['not']}" + (f"\nobsidian: {yollar['obsidian']}" if "obsidian" in yollar else ""))
    if gorevler:
        print(f"{len(gorevler)} görev:")
        for g in gorevler:
            print(f"  - [ ] {g['kim'] + ': ' if g['kim'] else ''}{g['ne']}" + (f" 📅 {g['tarih']}" if g["tarih"] else ""))
    return yollar
