"""Fonctions partagées : configuration, normalisation du texte, stockage."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parent.parent
CONFIG = RACINE / "config" / "veille.yaml"
DATA = RACINE / "data"
ARCHIVE = DATA / "articles.json"
SEMAINES = DATA / "semaines"
SANTE = DATA / "sante_sources.json"
SITE = RACINE / "site"


def charger_config() -> dict:
    with open(CONFIG, encoding="utf-8") as f:
        return yaml.safe_load(f)


def sans_accents(texte: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def normaliser(texte: str) -> str:
    """Minuscules, sans accents, apostrophes unifiées, espaces réduits."""
    t = sans_accents(texte or "").lower()
    t = t.replace("’", "'").replace("‘", "'")
    t = re.sub(r"[^a-z0-9' -]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def cle_titre(titre: str) -> str:
    """Clé de dédoublonnage : titre normalisé sans le suffixe « - Source »."""
    t = re.sub(r"\s[-–|]\s[^-–|]{2,60}$", "", titre or "")
    t = re.sub(r"[^a-z0-9]+", "", normaliser(t))
    return hashlib.sha1(t.encode()).hexdigest()[:16]


def maintenant() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def iso(d: dt.datetime) -> str:
    return d.astimezone(dt.timezone.utc).isoformat(timespec="seconds")


def lire_json(chemin: Path, defaut):
    if chemin.exists():
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    return defaut


def ecrire_json(chemin: Path, donnees) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=1)
    tmp.replace(chemin)


def semaine_iso(d: dt.datetime) -> str:
    an, sem, _ = d.isocalendar()
    return f"{an}-S{sem:02d}"
