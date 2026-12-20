"""Enrichissement par l'IA (facultatif) : résumés d'articles et synthèse hebdomadaire.

Sans la variable d'environnement ANTHROPIC_API_KEY, tout fonctionne quand même :
les articles gardent leur extrait d'origine et la synthèse hebdomadaire est une
sélection des articles les plus pertinents, sans texte rédigé.
"""
from __future__ import annotations

import json
import logging
import os
import re

log = logging.getLogger("veille.ia")

NIVEAUX = ["faible", "modere", "important", "critique"]

CONTEXTE = (
    "Tu es analyste de veille stratégique pour des agents de la DGEFP (Délégation générale "
    "à l'emploi et à la formation professionnelle). Domaines : formation professionnelle, "
    "personnes éloignées de l'emploi, insertion professionnelle des personnes étrangères. "
    "Exigences : distinguer strictement les faits de l'analyse ; ne rien inventer au-delà "
    "du texte fourni (si l'extrait est court, reste prudent et général) ; écrire en français, "
    "y compris pour les sources en anglais ; style sobre et précis d'administration centrale."
)


def disponible() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def _client():
    import anthropic
    return anthropic.Anthropic()


def _extraire_json(texte: str):
    m = re.search(r"```(?:json)?\s*(.*?)```", texte, re.S)
    if m:
        texte = m.group(1)
    debut = min([i for i in (texte.find("["), texte.find("{")) if i >= 0], default=0)
    return json.loads(texte[debut:])


def enrichir_articles(articles: list[dict], modele: str, lot: int = 10) -> None:
    """Ajoute à chaque article : resume, pourquoi, niveau, nature, pertinent, titre_fr."""
    if not disponible() or not articles:
        return
    client = _client()
    for i in range(0, len(articles), lot):
        paquet = articles[i:i + lot]
        entree = [{
            "id": a["id"], "titre": a["titre"], "source": a["source"], "date": a["date"][:10],
            "extrait": a.get("extrait", "")[:900], "themes_detectes": a.get("themes", []),
        } for a in paquet]
        consigne = (
            "Pour chaque article ci-dessous, renvoie UNIQUEMENT un tableau JSON d'objets :\n"
            '{"id": ..., "pertinent": true/false (false si hors sujet pour la DGEFP malgré les mots-clés), '
            '"titre_fr": titre traduit en français si nécessaire sinon identique, '
            '"resume": 2 phrases factuelles maximum, '
            '"pourquoi": 1 phrase d\'analyse sur ce que cela change pour l\'action publique, '
            '"niveau": "faible"|"modere"|"important"|"critique", '
            '"nature": "reglementaire"|"rapport"|"etude"|"chiffres"|"actualite"|"innovation"|"tribune"}\n'
            "Niveau : critique = texte réglementaire ou décision qui modifie un dispositif suivi à court "
            "terme ; important = rapport officiel, réforme annoncée, chiffres nationaux ; modéré = "
            "actualité utile ; faible = mention périphérique.\n\n"
            + json.dumps(entree, ensure_ascii=False)
        )
        try:
            rep = client.messages.create(
                model=modele, max_tokens=4000, system=CONTEXTE,
                messages=[{"role": "user", "content": consigne}],
            )
            resultats = {r["id"]: r for r in _extraire_json(rep.content[0].text)}
        except Exception as err:  # noqa: BLE001
            log.warning("Enrichissement IA en échec (lot %s) : %s", i // lot, err)
            continue
        for a in paquet:
            r = resultats.get(a["id"])
            if not r:
                continue
            a["pertinent"] = bool(r.get("pertinent", True))
            a["titre_fr"] = r.get("titre_fr") or a["titre"]
            a["resume"] = r.get("resume", "")
            a["pourquoi"] = r.get("pourquoi", "")
            a["niveau"] = r.get("niveau") if r.get("niveau") in NIVEAUX else "modere"
            a["nature"] = r.get("nature", "actualite")


GRILLE_SYNTHESE = """Rédige la note de veille hebdomadaire à partir des articles fournis (et d'eux seuls).
Renvoie UNIQUEMENT un objet JSON :
{
 "synthese": "synthèse exécutive pour un décideur, 10 lignes maximum",
 "faits_marquants": [{"titre": "...", "analyse": "résumé analytique", "pourquoi": "pourquoi c'est important", "ids": ["id article", ...]}],
 "tendances": [{"intitule": "...", "statut": "Forte progression"|"Émergente"|"À surveiller"|"En recul", "explication": "..."}],
 "chiffres_cles": [{"chiffre": "...", "contexte": "...", "id": "id article"}],
 "innovations": [{"titre": "...", "description": "...", "id": "id article"}],
 "signaux_faibles": [{"titre": "...", "description": "...", "id": "id article"}],
 "impacts": {"DGEFP": "...", "France Travail": "...", "Collectivités": "...", "Opérateurs et organismes de formation": "...", "Acteurs de l'insertion": "..."},
 "recommandations": {"strategiques": ["...", "...", "..."], "operationnelles": ["...", "...", "..."]},
 "a_retenir": ["5 enseignements clés maximum"],
 "niveau_attention": {"niveau": "faible"|"modere"|"important"|"critique", "justification": "..."},
 "a_surveiller_30_jours": ["...", "...", "..."]
}
Règles : 4 à 8 faits marquants ; chaque affirmation doit renvoyer aux ids des articles qui la fondent ;
si une rubrique n'a pas de matière, renvoie une liste vide plutôt que d'inventer ; un chiffre n'est cité
que s'il figure dans un article."""


def synthese_hebdo(articles: list[dict], modele: str) -> dict | None:
    if not disponible() or not articles:
        return None
    entree = [{
        "id": a["id"], "titre": a.get("titre_fr") or a["titre"], "source": a["source"],
        "date": a["date"][:10], "niveau": a.get("niveau"), "themes": a.get("themes"),
        "dispositifs": a.get("dispositifs"),
        "contenu": (a.get("resume") or a.get("extrait", ""))[:600],
    } for a in articles[:80]]
    try:
        rep = _client().messages.create(
            model=modele, max_tokens=8000, system=CONTEXTE,
            messages=[{"role": "user", "content": GRILLE_SYNTHESE + "\n\nArticles :\n" + json.dumps(entree, ensure_ascii=False)}],
        )
        return _extraire_json(rep.content[0].text)
    except Exception as err:  # noqa: BLE001
        log.warning("Synthèse hebdomadaire IA en échec : %s", err)
        return None
