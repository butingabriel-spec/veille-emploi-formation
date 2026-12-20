"""Collecte : Google News (mots-clés et sites), RSS directs, HAL, OpenAlex, Légifrance.

Chaque collecteur renvoie une liste d'articles bruts au même format :
  {titre, url, source, date (ISO), extrait, type_source, origine}
Les erreurs d'une source n'arrêtent jamais la collecte : elles sont
consignées dans le rapport de santé affiché sur le site.
"""
from __future__ import annotations

import calendar
import datetime as dt
import html
import logging
import os
import re
import time
import urllib.parse

import feedparser
import requests

from .common import iso, maintenant

log = logging.getLogger("veille.collecte")
UA = {"User-Agent": "Mozilla/5.0 (compatible; VeilleEmploiFormation/1.0)"}
TIMEOUT = 25


class Sante:
    """Compte, pour chaque source, le nombre d'articles et les erreurs."""

    def __init__(self):
        self.lignes: dict[str, dict] = {}

    def ok(self, nom: str, n: int):
        self.lignes[nom] = {"source": nom, "articles": n, "erreur": None}

    def ko(self, nom: str, err: Exception | str):
        log.warning("Source en erreur %s : %s", nom, err)
        self.lignes[nom] = {"source": nom, "articles": 0, "erreur": str(err)[:300]}


def _nettoyer(texte: str) -> str:
    texte = re.sub(r"<[^>]+>", " ", texte or "")
    return re.sub(r"\s+", " ", html.unescape(texte)).strip()


def _date_entree(e) -> dt.datetime | None:
    for champ in ("published_parsed", "updated_parsed"):
        t = getattr(e, champ, None) or e.get(champ)
        if t:
            return dt.datetime.fromtimestamp(calendar.timegm(t), dt.timezone.utc)
    return None


def _lire_flux(url: str) -> feedparser.FeedParserDict:
    for tentative in range(4):
        r = requests.get(url, headers=UA, timeout=TIMEOUT)
        if r.status_code == 429 and tentative < 3:
            time.sleep(20 * (tentative + 1))  # Google limite le débit : on patiente puis on réessaie
            continue
        r.raise_for_status()
        return feedparser.parse(r.content)


# ---------------------------------------------------------------- Google News
def _gnews_url(requete: str, langue: str = "fr") -> str:
    pays = "FR" if langue == "fr" else "US"
    q = urllib.parse.quote(requete)
    return f"https://news.google.com/rss/search?q={q}&hl={langue}&gl={pays}&ceid={pays}:{langue}"


def _depuis_flux(flux, type_source: str, origine: str, source_defaut: str = "") -> list[dict]:
    articles = []
    for e in flux.entries:
        titre = _nettoyer(e.get("title", ""))
        source = source_defaut
        src = e.get("source")
        if src and getattr(src, "title", None):
            source = src.title
        elif " - " in titre and not source:
            source = titre.rsplit(" - ", 1)[1]
        if source and titre.endswith(" - " + source):
            titre = titre[: -len(" - " + source)]
        d = _date_entree(e)
        articles.append({
            "titre": titre,
            "url": e.get("link", ""),
            "source": source or "Source inconnue",
            "date": iso(d) if d else iso(maintenant()),
            "extrait": _nettoyer(e.get("summary", ""))[:1200],
            "type_source": type_source,
            "origine": origine,
        })
    return articles


def google_news(cfg: dict, jours: int, sante: Sante) -> list[dict]:
    src = cfg["sources"]
    fenetre = f" when:{min(jours, 30)}d"
    taches = []
    for q in src.get("google_news_requetes", []):
        taches.append((f"GNews · {q}", q + fenetre, "fr", "presse"))
    for categorie, domaines in (src.get("google_news_sites") or {}).items():
        for d in domaines:
            taches.append((f"Site · {d}", f"site:{d}{fenetre}", "fr", categorie))
    for q in src.get("google_news_international", []):
        taches.append((f"International · {q}", q + fenetre, "en", "international"))

    articles = []
    for nom, requete, langue, type_source in taches:
        try:
            flux = _lire_flux(_gnews_url(requete, langue))
            lot = _depuis_flux(flux, type_source, nom)
            sante.ok(nom, len(lot))
            articles += lot
        except Exception as err:  # noqa: BLE001
            sante.ko(nom, err)
        time.sleep(3.0)  # politesse envers le service (évite les refus 429)
    return articles


# ---------------------------------------------------------------- RSS directs
def rss_directs(cfg: dict, sante: Sante) -> list[dict]:
    articles = []
    for nom, url in (cfg["sources"].get("rss") or {}).items():
        try:
            lot = _depuis_flux(_lire_flux(url), "rss", f"RSS · {nom}", source_defaut=nom)
            sante.ok(f"RSS · {nom}", len(lot))
            articles += lot
        except Exception as err:  # noqa: BLE001
            sante.ko(f"RSS · {nom}", err)
    return articles


# ---------------------------------------------------------------- Académique
def hal(cfg: dict, jours: int, sante: Sante) -> list[dict]:
    articles = []
    for q in cfg["sources"].get("academique_requetes", []):
        nom = f"HAL · {q}"
        try:
            r = requests.get(
                "https://api.archives-ouvertes.fr/search/",
                params={
                    "q": f'"{q}"',
                    "fq": f"producedDate_tdate:[NOW-{max(jours, 30)}DAYS TO NOW]",
                    "fl": "title_s,uri_s,producedDate_s,abstract_s,journalTitle_s,authFullName_s",
                    "sort": "producedDate_tdate desc",
                    "rows": 15,
                    "wt": "json",
                },
                headers=UA, timeout=TIMEOUT,
            )
            r.raise_for_status()
            docs = r.json().get("response", {}).get("docs", [])
            for d in docs:
                date = (d.get("producedDate_s") or "")[:10]
                articles.append({
                    "titre": (d.get("title_s") or [""])[0],
                    "url": d.get("uri_s", ""),
                    "source": "HAL" + (f" · {d['journalTitle_s']}" if d.get("journalTitle_s") else ""),
                    "date": f"{date}T00:00:00+00:00" if len(date) == 10 else iso(maintenant()),
                    "extrait": _nettoyer((d.get("abstract_s") or [""])[0])[:1200],
                    "type_source": "academique",
                    "origine": nom,
                })
            sante.ok(nom, len(docs))
        except Exception as err:  # noqa: BLE001
            sante.ko(nom, err)
    return articles


def _openalex_resume(inv: dict | None) -> str:
    if not inv:
        return ""
    mots = sorted((pos, mot) for mot, positions in inv.items() for pos in positions)
    return " ".join(m for _, m in mots)


def openalex(cfg: dict, jours: int, sante: Sante) -> list[dict]:
    depuis = (maintenant() - dt.timedelta(days=max(jours, 30))).date().isoformat()
    articles = []
    for q in cfg["sources"].get("academique_requetes", []):
        nom = f"OpenAlex · {q}"
        try:
            r = requests.get(
                "https://api.openalex.org/works",
                params={
                    "search": q,
                    "filter": f"from_publication_date:{depuis},language:fr",
                    "sort": "publication_date:desc",
                    "per-page": 15,
                    "mailto": os.environ.get("CONTACT_EMAIL", "veille@example.org"),
                },
                headers=UA, timeout=TIMEOUT,
            )
            r.raise_for_status()
            res = r.json().get("results", [])
            for w in res:
                loc = (w.get("primary_location") or {}).get("source") or {}
                articles.append({
                    "titre": w.get("display_name") or "",
                    "url": w.get("doi") or w.get("id", ""),
                    "source": loc.get("display_name") or "OpenAlex",
                    "date": f"{w.get('publication_date')}T00:00:00+00:00",
                    "extrait": _openalex_resume(w.get("abstract_inverted_index"))[:1200],
                    "type_source": "academique",
                    "origine": nom,
                })
            sante.ok(nom, len(res))
        except Exception as err:  # noqa: BLE001
            sante.ko(nom, err)
    return articles


# ---------------------------------------------------------------- Légifrance
PISTE_TOKEN = "https://oauth.piste.gouv.fr/api/oauth/token"
PISTE_SEARCH = "https://api.piste.gouv.fr/dila/legifrance/lf-engine-app/search"


def legifrance(cfg: dict, jours: int, sante: Sante) -> list[dict]:
    cid, secret = os.environ.get("PISTE_CLIENT_ID"), os.environ.get("PISTE_CLIENT_SECRET")
    if not (cid and secret):
        sante.ok("Légifrance (JO) · non configuré", 0)
        return []
    try:
        tok = requests.post(PISTE_TOKEN, data={
            "grant_type": "client_credentials", "client_id": cid,
            "client_secret": secret, "scope": "openid",
        }, timeout=TIMEOUT)
        tok.raise_for_status()
        entetes = {"Authorization": f"Bearer {tok.json()['access_token']}", "Content-Type": "application/json"}
    except Exception as err:  # noqa: BLE001
        sante.ko("Légifrance (JO) · authentification", err)
        return []

    debut = (maintenant() - dt.timedelta(days=jours)).date().isoformat()
    fin = maintenant().date().isoformat()
    articles = []
    for q in cfg["sources"].get("legifrance_requetes", []):
        nom = f"JO · {q}"
        corps = {
            "fond": "JORF",
            "recherche": {
                "champs": [{
                    "typeChamp": "ALL",
                    "criteres": [{"typeRecherche": "EXACTE", "valeur": q, "operateur": "ET"}],
                    "operateur": "ET",
                }],
                "filtres": [{"facette": "DATE_PUBLICATION", "dates": {"start": debut, "end": fin}}],
                "pageNumber": 1, "pageSize": 20, "operateur": "ET",
                "sort": "PUBLICATION_DATE_DESC", "typePagination": "DEFAUT",
            },
        }
        try:
            r = requests.post(PISTE_SEARCH, json=corps, headers=entetes, timeout=TIMEOUT)
            r.raise_for_status()
            res = r.json().get("results", []) or []
            for x in res:
                t = (x.get("titles") or [{}])[0]
                ident = t.get("cid") or t.get("id") or ""
                date = (x.get("datePublication") or x.get("dateSignature") or fin)
                if isinstance(date, (int, float)):
                    date = dt.datetime.fromtimestamp(date / 1000, dt.timezone.utc).date().isoformat()
                articles.append({
                    "titre": _nettoyer(t.get("title") or x.get("title") or ""),
                    "url": f"https://www.legifrance.gouv.fr/jorf/id/{ident}" if ident else "https://www.legifrance.gouv.fr",
                    "source": "Journal officiel",
                    "date": f"{str(date)[:10]}T00:00:00+00:00",
                    "extrait": _nettoyer(" ".join(x.get("text", []) if isinstance(x.get("text"), list) else [x.get("text") or ""]))[:1200],
                    "type_source": "jo",
                    "origine": nom,
                })
            sante.ok(nom, len(res))
        except Exception as err:  # noqa: BLE001
            sante.ko(nom, err)
    return articles


def tout_collecter(cfg: dict) -> tuple[list[dict], Sante]:
    jours = int(cfg["parametres"].get("fenetre_jours", 14))
    sante = Sante()
    articles = []
    articles += google_news(cfg, jours, sante)
    articles += rss_directs(cfg, sante)
    articles += hal(cfg, jours, sante)
    articles += openalex(cfg, jours, sante)
    articles += legifrance(cfg, jours, sante)
    return articles, sante
