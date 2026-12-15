"""Bütün toplantılarda tam metin arama (SQLite FTS5, Türkçe büyük/küçük harf duyarsız)."""
from __future__ import annotations

import datetime as dt
import os
import sqlite3

from .temizle import normal
from .ayar import oku_json


class Dizin:
    def __init__(self, kayitlar: str):
        os.makedirs(kayitlar, exist_ok=True)
        self.db = sqlite3.connect(os.path.join(kayitlar, "dizin.sqlite"))
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS kayit(klasor TEXT PRIMARY KEY, ad TEXT, baslangic REAL, degisim REAL);
            CREATE VIRTUAL TABLE IF NOT EXISTS soz USING fts5(
                arama, metin UNINDEXED, kim UNINDEXED, t UNINDEXED, klasor UNINDEXED,
                tokenize='unicode61 remove_diacritics 2');
        """)

    def guncelle(self, klasor: str) -> int:
        yol = os.path.join(klasor, "dokum.json")
        if not os.path.exists(yol):
            return 0
        degisim = os.path.getmtime(yol)
        eski = self.db.execute("SELECT degisim FROM kayit WHERE klasor=?", (klasor,)).fetchone()
        if eski and eski[0] == degisim:
            return 0
        veri = oku_json(yol)
        with self.db:
            self.db.execute("DELETE FROM soz WHERE klasor=?", (klasor,))
            satirlar = []
            for o in veri["olaylar"]:
                if o["tur"] not in ("soz", "isaret"):
                    continue
                kim = o.get("kim", "⭐")
                satirlar.append((normal(o["metin"]) + " " + normal(kim), o["metin"], kim, o["t"], klasor))
            self.db.executemany("INSERT INTO soz VALUES (?,?,?,?,?)", satirlar)
            self.db.execute("INSERT OR REPLACE INTO kayit VALUES (?,?,?,?)",
                            (klasor, veri.get("ad", ""), veri.get("baslangic", 0), degisim))
        return len(satirlar)

    def hepsini_guncelle(self, kayitlar: list[str]) -> int:
        n = sum(self.guncelle(k) for k in kayitlar)
        canli = set(kayitlar)
        for (k,) in self.db.execute("SELECT klasor FROM kayit").fetchall():
            if k not in canli:
                with self.db:
                    self.db.execute("DELETE FROM soz WHERE klasor=?", (k,))
                    self.db.execute("DELETE FROM kayit WHERE klasor=?", (k,))
        return n

    def ara(self, sorgu: str, kim: str | None = None, sinir: int = 30) -> list[dict]:
        terimler = [t for t in normal(sorgu).split() if t]
        if not terimler:
            return []
        fts = " ".join(f'"{t}"*' for t in terimler)
        sql = ("SELECT s.metin, s.kim, s.t, s.klasor, k.ad, k.baslangic FROM soz s JOIN kayit k ON k.klasor=s.klasor "
               "WHERE soz MATCH ?")
        param: list = [fts]
        if kim:
            sql += " AND lower(s.kim) LIKE ?"
            param.append(f"%{kim.lower()}%")
        sql += " ORDER BY k.baslangic DESC, s.t LIMIT ?"
        param.append(sinir)
        return [{"metin": m, "kim": w, "t": t, "klasor": k, "ad": a,
                 "tarih": dt.datetime.fromtimestamp(b + t).strftime("%d.%m.%Y %H:%M")}
                for m, w, t, k, a, b in self.db.execute(sql, param)]
