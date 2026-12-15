"""Saf modüllerin testleri: ağır bağımlılık (whisper, sherpa, ses cihazı) gerekmez.

    python -m unittest discover -s tests
"""
import os
import struct
import sys
import tempfile
import unittest
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tutanak import birlestir as B  # noqa: E402
from tutanak import cikti, gorsel, kisiler, temizle, wavfix  # noqa: E402


def kel(bas, son, metin, p=0.9):
    return B.Kelime(bas, son, metin, p)


class Temizlik(unittest.TestCase):
    def test_halusinasyon_kisa_ifade_atilir(self):
        for t in ["Altyazı M.K.", "İzlediğiniz için teşekkürler.", "Abone olmayı unutmayın!", "...", "Müzik"]:
            self.assertEqual(temizle.temizle(t), "", t)

    def test_uzun_ifadede_yalniz_kalip_cikar(self):
        t = ("Bu hafta demoyu bitirip cumaya kadar sunumu hazırlayacağız ve sonra "
             "izlediğiniz için teşekkürler diyeceğiz herkese")
        sonuc = temizle.temizle(t)
        self.assertIn("demoyu bitirip", sonuc)
        self.assertNotIn("izlediğiniz", sonuc.lower())

    def test_normal_cumle_korunur(self):
        t = "Demoyu cumaya yetiştirebiliriz, arayüzü ben alırım."
        self.assertEqual(temizle.temizle(t), t)

    def test_ardisik_ayni_cumle(self):
        self.assertEqual(temizle.tekrarlari_sik("Tamam. Tamam. Tamam. Başlayalım."), "Tamam. Başlayalım.")

    def test_kelime_grubu_dongusu(self):
        t = "bu da olur de olur de olur de olur de olur bence"
        self.assertEqual(temizle.tekrarlari_sik(t), "bu da olur de olur bence")

    def test_iki_tekrar_dokunulmaz(self):
        t = "evet evet katılıyorum"
        self.assertEqual(temizle.tekrarlari_sik(t), t)

    def test_turkce_normal(self):
        self.assertEqual(temizle.normal("İSTANBUL, Iğdır!"), "istanbul ığdır")

    def test_supheli_segment(self):
        self.assertTrue(temizle.segment_supheli_mi(0.1, -0.3, 3.0))
        self.assertTrue(temizle.segment_supheli_mi(0.8, -1.2, 1.2))
        self.assertFalse(temizle.segment_supheli_mi(0.1, -0.3, 1.4))


class Atama(unittest.TestCase):
    def test_ortusme_ile_atama(self):
        k = [kel(0.0, 0.4, " Merhaba"), kel(0.5, 0.9, " ekip."), kel(2.0, 2.4, " Selam")]
        p = [B.Parca(0.0, 1.0, 0), B.Parca(1.9, 3.0, 1)]
        self.assertEqual(B.kelimelere_konusmaci(k, p), [0, 0, 1])

    def test_en_cok_ortusen_kazanir(self):
        k = [kel(1.0, 2.0, " uzun")]
        p = [B.Parca(0.0, 1.2, 0), B.Parca(1.2, 3.0, 1)]
        self.assertEqual(B.kelimelere_konusmaci(k, p), [1])

    def test_bosluk_komsudan_dolar(self):
        k = [kel(0.0, 0.5, " a"), kel(10.0, 10.5, " b"), kel(10.6, 11.0, " c")]
        p = [B.Parca(0.0, 1.0, 0), B.Parca(10.5, 12.0, 1)]
        # 'b' 10.5'te biten bir parçaya değil başlayan parçaya yakın → 1
        self.assertEqual(B.kelimelere_konusmaci(k, p), [0, 1, 1])

    def test_parca_yoksa_none_kalmaz_mi(self):
        k = [kel(0.0, 0.5, " a")]
        self.assertEqual(B.kelimelere_konusmaci(k, []), [None])

    def test_ifadelere_bol(self):
        k = [kel(0.0, 0.4, " Merhaba"), kel(0.5, 0.9, " ekip."), kel(1.0, 1.3, " Evet"),
             kel(5.0, 5.4, " Sonra"), kel(5.5, 5.8, " görüşürüz.")]
        e = ["K0", "K0", "K1", "K1", "K1"]
        ifs = B.ifadelere_bol(k, e, "diger")
        self.assertEqual([(i.kim, i.metin) for i in ifs],
                         [("K0", "Merhaba ekip."), ("K1", "Evet"), ("K1", "Sonra görüşürüz.")])
        self.assertEqual(ifs[0].ham, "K0")

    def test_uzun_ifade_cumle_sonunda_bolunur(self):
        k = [kel(i * 2.0, i * 2.0 + 1.5, f" k{i}" + ("." if i == 16 else "")) for i in range(25)]
        ifs = B.ifadelere_bol(k, ["K0"] * 25, "diger", azami_sure=30)
        self.assertEqual(len(ifs), 2)
        self.assertTrue(ifs[0].metin.endswith("k16."))


class Sinir(unittest.TestCase):
    def test_kuyruk_sonrakine_tasinir(self):
        k = [kel(0, 0.5, " Saat"), kel(0.5, 1.0, " üçte"), kel(1.0, 1.5, " yapılacak."), kel(1.6, 1.8, " Bir"),
             kel(2.0, 2.4, " sorum"), kel(2.4, 2.8, " var.")]
        ifs = B.ifadelere_bol(k, ["K0", "K0", "K0", "K0", "K1", "K1"], "diger")
        self.assertEqual(B.sinirlari_duzelt(ifs), 1)
        self.assertEqual([i.metin for i in ifs], ["Saat üçte yapılacak.", "Bir sorum var."])
        self.assertEqual(ifs[1].bas, 1.6)

    def test_buyuk_harfle_baslayan_dokunulmaz(self):
        k = [kel(0, 0.5, " Tamam."), kel(0.6, 0.9, " Peki"), kel(1.0, 1.4, " Evet.")]
        ifs = B.ifadelere_bol(k, ["K0", "K0", "K1"], "diger")
        self.assertEqual(B.sinirlari_duzelt(ifs), 0)


class Yanki(unittest.TestCase):
    def test_benzer_ve_es_zamanli_atilir(self):
        ben = [B.Ifade(10, 13, "Ben", "Demoyu cumaya yetiştiririz bence", "ben"),
               B.Ifade(20, 22, "Ben", "Ben arayüzü alırım", "ben")]
        diger = [B.Ifade(10.2, 13.1, "K0", "Demoyu cumaya yetiştiririz bence.", "diger")]
        kalan, atilan = B.yankiyi_ayikla(ben, diger)
        self.assertEqual(atilan, 1)
        self.assertEqual([i.metin for i in kalan], ["Ben arayüzü alırım"])

    def test_uzak_zaman_atilmaz(self):
        ben = [B.Ifade(100, 103, "Ben", "Demoyu cumaya yetiştiririz bence", "ben")]
        diger = [B.Ifade(10, 13, "K0", "Demoyu cumaya yetiştiririz bence", "diger")]
        self.assertEqual(B.yankiyi_ayikla(ben, diger)[1], 0)

    def test_kisa_parca_uzunun_icindeyse(self):
        ben = [B.Ifade(11, 12, "Ben", "cumaya yetiştiririz", "ben")]
        diger = [B.Ifade(10, 14, "K0", "Bence demoyu cumaya yetiştiririz, sorun yok.", "diger")]
        self.assertEqual(B.yankiyi_ayikla(ben, diger)[1], 1)


class YankiBulanik(unittest.TestCase):
    def test_kisik_sizinti_farkli_yazilsa_da_atilir(self):
        ben = [B.Ifade(12, 14, "Ben", "veritaban göçün önce bitirmemiz laz", "ben"),
               B.Ifade(12.5, 13, "Ben", "dur bir saniye bakıyorum", "ben")]
        diger = [B.Ifade(10, 15, "K0", "Ama veritabanı göçünü önce bitirmemiz lazım.", "diger")]
        kalan, n = B.yankiyi_ayikla(ben, diger)
        self.assertEqual(n, 1)
        self.assertEqual(kalan[0].metin, "dur bir saniye bakıyorum")


class YankiKelime(unittest.TestCase):
    def test_dizi_atilir_tek_kelime_kalir(self):
        diger = [kel(10 + i * 0.4, 10.3 + i * 0.4, w) for i, w in enumerate(" Ama veritabanı göçünü önce bitirmeliyiz".split(" "))]
        ben = [kel(5.0, 5.3, " Evet,"), kel(5.4, 5.8, " cuma"), kel(5.9, 6.2, " olur.")]
        ben += [kel(10.05 + i * 0.4, 10.35 + i * 0.4, " " + w) for i, w in enumerate("Ama veritabanı göçünü önce".split())]
        ben += [kel(20.0, 20.4, " tamam")]
        kalan, n = B.yanki_kelimelerini_at(ben, diger)
        self.assertEqual(n, 4)
        self.assertEqual([k.metin.strip() for k in kalan], ["Evet,", "cuma", "olur.", "tamam"])

    def test_tek_ortak_kelime_korunur(self):
        diger = [kel(1.0, 1.3, " tamam")]
        ben = [kel(1.1, 1.4, " tamam"), kel(1.5, 1.8, " başlayalım")]
        self.assertEqual(B.yanki_kelimelerini_at(ben, diger)[1], 0)


class EnerjiYankisi(unittest.TestCase):
    def _ses(self):
        sr = 16000
        x = np.zeros(sr * 20, dtype=np.float32)
        rng = np.random.default_rng(0)
        x[sr * 1:sr * 5] = rng.normal(0, 0.2, sr * 4)     # kullanıcı: yüksek
        x[sr * 8:sr * 12] = rng.normal(0, 0.015, sr * 4)  # sızıntı: ~−22 dB kısık
        x[sr * 15:sr * 17] = rng.normal(0, 0.18, sr * 2)  # kullanıcı araya giriyor (karşı taraf konuşurken)
        return x

    def test_kisik_sizinti_atilir_araya_girme_kalir(self):
        x = self._ses()
        ben = [kel(1 + i * 0.4, 1.3 + i * 0.4, f" a{i}") for i in range(10)]
        ben += [kel(8 + i * 0.4, 8.3 + i * 0.4, f" s{i}") for i in range(10)]
        ben += [kel(15 + i * 0.4, 15.3 + i * 0.4, f" g{i}") for i in range(5)]
        diger = np.zeros(16000 * 20, dtype=np.float32)
        diger[16000 * 7:16000 * 18] = np.random.default_rng(1).normal(0, 0.2, 16000 * 11)
        etkin, kare = B.etkinlik(diger)
        kalan, n = B.enerji_yankisi(ben, B.kelime_seviyeleri(ben, x), etkin, kare)
        self.assertEqual(n, 10)
        self.assertEqual({k.metin[1] for k in kalan}, {"a", "g"})

    def test_az_kelimede_dokunmaz(self):
        x = self._ses()
        ben = [kel(8 + i * 0.4, 8.3 + i * 0.4, " s") for i in range(5)]
        etkin, kare = B.etkinlik(x)
        self.assertEqual(B.enerji_yankisi(ben, B.kelime_seviyeleri(ben, x), etkin, kare)[1], 0)

    def test_etkinlik(self):
        x = self._ses()
        etkin, kare = B.etkinlik(x, genislet_sn=0)
        self.assertTrue(etkin[int(2 / kare)])
        self.assertFalse(etkin[int(6.5 / kare)])


class YenidenAta(unittest.TestCase):
    def test_yanlis_kumedeki_cumle_tasinir(self):
        from tutanak import motor

        class SahteGommeci:
            # Ses örneğinin değeri kimin konuştuğunu kodlar: 1 → A yönü, 2 → B yönü
            def gomme(self, x):
                return np.array([1.0, 0.0]) if float(np.median(x)) < 1.5 else np.array([0.0, 1.0])

        ses = np.ones(16000 * 10, dtype=np.float32)
        ses[16000 * 5:] = 2.0  # 5. saniyeden sonra B konuşuyor
        k = [kel(0.5, 1.5, " Bir"), kel(1.5, 2.5, " iki."), kel(5.5, 6.5, " Üç"), kel(6.5, 7.5, " dört.")]
        etiket = ["K0", "K0", "K0", "K0"]  # ayrım hepsini K0 sanmış
        yeni = motor.yeniden_ata(k, etiket, SahteGommeci(), ses, {"K0": [1.0, 0.0], "K1": [0.0, 1.0]})
        self.assertEqual(yeni, ["K0", "K0", "K1", "K1"])


class Etiket(unittest.TestCase):
    def test_ham_etikete_gore_yeniden_adlandirma(self):
        i = B.Ifade(0, 1, "K0", "x", "diger", ham="K0")
        B.etiketleri_uygula([i], {"K0": "Cengiz"})
        self.assertEqual(i.kim, "Cengiz")
        B.etiketleri_uygula([i], {"K0": "Mert"})  # ikinci düzeltme de ham etikete uyar
        self.assertEqual(i.kim, "Mert")

    def test_istatistik(self):
        ifs = [B.Ifade(0, 30, "A", "bir iki üç"), B.Ifade(30, 40, "B", "dört"), B.Ifade(40, 50, "A", "beş")]
        ist = B.konusma_istatistigi(ifs)
        self.assertEqual(ist[0]["kim"], "A")
        self.assertEqual(ist[0]["pay"], 80.0)
        self.assertEqual(ist[0]["soz"], 2)


class Cikti(unittest.TestCase):
    def test_sure(self):
        self.assertEqual(cikti.sure_yaz(3725.5), "01:02:05,500")
        self.assertEqual(cikti.sure_yaz(1.0, "."), "00:00:01.000")
        self.assertEqual(cikti.kisa_sure(65), "01:05")
        self.assertEqual(cikti.kisa_sure(3725), "1:02:05")

    def test_srt_vtt(self):
        ifs = [B.Ifade(1.0, 2.5, "Ben", "Merhaba")]
        self.assertIn("1\n00:00:01,000 --> 00:00:02,500\nBen: Merhaba", cikti.altyazi(ifs, "srt"))
        self.assertTrue(cikti.altyazi(ifs, "vtt").startswith("WEBVTT"))
        self.assertIn("<v Ben>Merhaba", cikti.altyazi(ifs, "vtt"))

    def test_yaz_ve_geri_oku(self):
        with tempfile.TemporaryDirectory() as d:
            ifs = [B.Ifade(1.0, 2.0, "K0", "Selam.", "diger", 0.9, [kel(1.0, 2.0, " Selam.")], "K0"),
                   B.Ifade(3.0, 4.0, "Ben", "Hoş geldin.", "ben", 0.4, [kel(3.0, 4.0, " Hoş geldin.")], "Ben")]
            y = cikti.hepsini_yaz(d, ifs, [(2.0, "kareler/kare-00002.jpg")], [(3.5, "karar")],
                                  {"baslangic": 1_700_000_000, "ad": "deneme"}, ["not"])
            md = open(y["md"], encoding="utf-8").read()
            self.assertIn("**K0**: Selam.", md)
            self.assertIn("🖼 kareler/kare-00002.jpg", md)
            self.assertIn("⭐ **İŞARET**: karar", md)
            self.assertIn("Hoş geldin. (?)", md)  # düşük güven işareti
            veri, geri = cikti.json_oku(d)
            self.assertEqual([(i.kim, i.metin, i.ham) for i in geri],
                             [("K0", "Selam.", "K0"), ("Ben", "Hoş geldin.", "Ben")])
            self.assertEqual(geri[0].kelimeler[0].metin, " Selam.")


class Gorsel(unittest.TestCase):
    def test_ayni_kare_tekrar_kaydedilmez(self):
        rng = np.random.default_rng(0)
        a = rng.uniform(0, 255, (90, 160)).astype(np.float32)
        b = rng.uniform(0, 255, (90, 160)).astype(np.float32)
        alg = gorsel.DegisimAlgilayici()
        self.assertTrue(alg.bak(a)[0])
        self.assertFalse(alg.bak(a + 1)[0])  # gürültü düzeyinde fark
        self.assertTrue(alg.bak(b)[0])
        self.assertEqual(alg.bak(a), (False, "daha önce görüldü"))  # slayda geri dönüş

    def test_onizleme_boyut(self):
        x = np.arange(1080 * 1920, dtype=np.float32).reshape(1080, 1920)
        self.assertEqual(gorsel.onizleme(x).shape, (90, 160))


class Profil(unittest.TestCase):
    def test_esle_bire_bir_ve_esik(self):
        rng = np.random.default_rng(1)
        cengiz, mert = rng.normal(size=192), rng.normal(size=192)
        pr = {"Cengiz": {"gomme": cengiz.tolist(), "ornek": 1}, "Mert": {"gomme": mert.tolist(), "ornek": 1}}
        kum = {"K0": (mert + rng.normal(scale=0.3, size=192)).tolist(),
               "K1": (cengiz + rng.normal(scale=0.3, size=192)).tolist(),
               "K2": rng.normal(size=192).tolist()}
        e = kisiler.esle(kum, pr, 0.6)
        self.assertEqual({k: v[0] for k, v in e.items()}, {"K0": "Mert", "K1": "Cengiz"})

    def test_kume_birlestir(self):
        rng = np.random.default_rng(3)
        a, b = rng.normal(size=64), rng.normal(size=64)
        m = {"K0": a.tolist(), "K1": b.tolist(), "K2": (a + rng.normal(scale=0.2, size=64)).tolist()}
        eslem, yeni = kisiler.kumeleri_birlestir(m, 0.75, {"K0": 10, "K1": 5, "K2": 30})
        self.assertEqual(eslem, {"K0": "K2", "K1": "K1", "K2": "K2"})  # en çok konuşanın adı kalır
        self.assertEqual(sorted(yeni), ["K1", "K2"])
        self.assertEqual(kisiler.kumeleri_birlestir(m, 1.01)[0], {"K0": "K0", "K1": "K1", "K2": "K2"})

    def test_ogret_ortalama(self):
        with tempfile.TemporaryDirectory() as d:
            pr = kisiler.Profiller(os.path.join(d, "s.json"))
            self.assertEqual(pr.ogret("A", [1, 0]), 1)
            self.assertEqual(pr.ogret("A", [0, 1]), 2)
            g = np.asarray(pr.veri["A"]["gomme"])
            self.assertAlmostEqual(float(g[0]), float(g[1]), places=5)
            pr.kaydet()
            self.assertEqual(kisiler.Profiller(pr.yol).adlar(), ["A"])


class WavOnar(unittest.TestCase):
    def test_yarim_baslik_onarilir(self):
        with tempfile.TemporaryDirectory() as d:
            yol = os.path.join(d, "a.wav")
            with wave.open(yol, "wb") as w:
                w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000)
                w.writeframes(b"\x01\x00" * 2 * 4800)
            with open(yol, "r+b") as f:  # çökmüş süreç: boylar sıfır
                f.seek(4); f.write(struct.pack("<I", 0)); f.seek(40); f.write(struct.pack("<I", 0))
            self.assertTrue(wavfix.onar(yol))
            with wave.open(yol) as w:
                self.assertEqual(w.getnframes(), 4800)
            self.assertFalse(wavfix.onar(yol))


class Arama(unittest.TestCase):
    def test_turkce_arama(self):
        from tutanak.arama import Dizin
        with tempfile.TemporaryDirectory() as d:
            k = os.path.join(d, "2026-01-01-1000-a")
            os.makedirs(k)
            ifs = [B.Ifade(5, 6, "Cengiz", "Bütçeyi İstanbul ekibi onaylayacak.", "diger"),
                   B.Ifade(8, 9, "Ben", "Tamam.", "ben")]
            cikti.hepsini_yaz(k, ifs, [], [], {"baslangic": 1_700_000_000, "ad": "planlama"})
            dz = Dizin(d)
            self.assertEqual(dz.guncelle(k), 2)
            self.assertEqual(dz.guncelle(k), 0)  # değişmediyse yeniden dizinleme yok
            self.assertEqual(len(dz.ara("butce")), 1)  # aksansız yazım da bulur
            self.assertEqual(len(dz.ara("istanbul")), 1)
            self.assertEqual(len(dz.ara("onay")), 1)  # önek araması
            self.assertEqual(len(dz.ara("tamam", kim="cengiz")), 0)
            dz.db.close()


class Notlar(unittest.TestCase):
    def test_gorev_cikarma(self):
        from tutanak.notyaz import gorevleri_cikar, guvenli_ad
        md = "## Görevler\n- [ ] Cengiz: arayüzü bitir 📅 2026-12-19\n- [ ] sunumu hazırla\n- [x] bitti"
        g = gorevleri_cikar(md)
        self.assertEqual(g[0], {"kim": "Cengiz", "ne": "arayüzü bitir", "tarih": "2026-12-19"})
        self.assertEqual(g[1]["ne"], "sunumu hazırla")
        self.assertEqual(len(g), 2)
        self.assertEqual(guvenli_ad('Toplantı 2026-01-01 - a: b/c?'), "Toplantı 2026-01-01 - a- b-c-")


class Ayarlar(unittest.TestCase):
    def test_toml_ve_ortam(self):
        from tutanak import ayar
        with tempfile.TemporaryDirectory() as d:
            yol = os.path.join(d, "ayar.toml")
            open(yol, "w", encoding="utf-8").write('dil = "en"\nsozluk = ["HSD"]\n')
            os.environ["TUTANAK_WHISPER"] = "small"
            try:
                a = ayar.yukle(yol)
            finally:
                del os.environ["TUTANAK_WHISPER"]
            self.assertEqual((a.dil, a.sozluk, a.whisper_model), ("en", ["HSD"], "small"))

    def test_slug(self):
        from tutanak.kontrol import slug
        self.assertEqual(slug("Sprint Planlama: Ürün/Çıktı"), "sprint-planlama-urun-cikti")


if __name__ == "__main__":
    unittest.main()
