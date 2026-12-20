"""Point d'entrée : python -m veille [--semaine] [--sans-collecte] [--demo]

Étapes : collecte -> tri -> enrichissement IA -> archive -> synthèse hebdo -> site -> alertes.
"""
from __future__ import annotations

import argparse
import datetime as dt
import logging
import os

from . import alertes, collecte, filtrage, ia, site
from .common import (ARCHIVE, SANTE, SEMAINES, charger_config, ecrire_json, lire_json,
                     maintenant, semaine_iso)

NIV = {"faible": 0, "modere": 1, "important": 2, "critique": 3}
log = logging.getLogger("veille")


def produire_semaine(articles: list[dict], cfg: dict, debut: dt.date) -> dict:
    fin = debut + dt.timedelta(days=6)
    dans = [a for a in articles
            if debut <= dt.date.fromisoformat(a["date"][:10]) <= fin and a.get("pertinent", True)]
    dans.sort(key=lambda a: (NIV.get(a.get("niveau"), 1), a.get("score", 0)), reverse=True)
    libelle = semaine_iso(dt.datetime.combine(debut, dt.time(), dt.timezone.utc))
    sem = {
        "libelle": libelle, "du": debut.isoformat(), "au": fin.isoformat(),
        "nb_articles": len(dans), "selection": [a["id"] for a in dans[:80]],
        "themes": {t["id"]: t["label"] for t in cfg["themes"]},
        "synthese_ia": ia.synthese_hebdo(dans, cfg["parametres"]["modele_synthese"]),
    }
    ecrire_json(SEMAINES / f"{libelle}.json", sem)
    log.info("Note hebdomadaire %s : %d articles, IA=%s", libelle, len(dans), bool(sem["synthese_ia"]))
    return sem


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--semaine", action="store_true", help="forcer la note de la semaine écoulée")
    ap.add_argument("--sans-collecte", action="store_true", help="reconstruire le site sans collecter")
    args = ap.parse_args()

    cfg = charger_config()
    archive: list[dict] = lire_json(ARCHIVE, [])
    # Applique les exclusions actuelles à l'archive (utile après un ajustement de la config).
    corr = filtrage.Correspondance(cfg)
    archive = [a for a in archive if not corr.source_exclue(a.get("source", ""))
               and corr.analyser(a["titre"], a.get("extrait", "")) is not None or a.get("type_source") == "jo"]
    vus = {a["id"] for a in archive}
    sante = lire_json(SANTE, [])

    nouveaux = []
    if not args.sans_collecte:
        bruts, rapport = collecte.tout_collecter(cfg)
        log.info("%d articles bruts collectés", len(bruts))
        nouveaux = filtrage.trier(bruts, cfg, vus)
        log.info("%d nouveaux articles pertinents", len(nouveaux))
        ia.enrichir_articles(nouveaux, cfg["parametres"]["modele_articles"])
        archive = nouveaux + archive
        sante = list(rapport.lignes.values())
        ecrire_json(ARCHIVE, archive)
        ecrire_json(SANTE, sante)

    # Note hebdomadaire de la semaine écoulée, le jour prévu (ou à la demande).
    aujourd_hui = maintenant().date()
    # Semaine écoulée = la dernière semaine lundi-dimanche terminée (ou se terminant aujourd'hui).
    dernier_dimanche = aujourd_hui - dt.timedelta(days=(aujourd_hui.weekday() + 1) % 7)
    lundi_ecoule = dernier_dimanche - dt.timedelta(days=6)
    cible = SEMAINES / f"{semaine_iso(dt.datetime.combine(lundi_ecoule, dt.time(), dt.timezone.utc))}.json"
    if args.semaine or (aujourd_hui.weekday() == int(cfg["parametres"].get("jour_synthese", 0)) and not cible.exists()):
        produire_semaine(archive, cfg, lundi_ecoule)

    site.construire(archive, sante, cfg)
    n = alertes.envoyer_teams(nouveaux, os.environ.get("SITE_URL", ""))
    log.info("Site construit. Alertes Teams envoyées : %d", n)


if __name__ == "__main__":
    main()
