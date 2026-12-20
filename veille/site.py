"""Génération du site statique (dossier site/)."""
from __future__ import annotations

import datetime as dt
import html
import shutil

from .common import RACINE, SEMAINES, SITE, ecrire_json, iso, lire_json, maintenant

NIV_LIB = {"faible": "Faible", "modere": "Modéré", "important": "Important", "critique": "Critique"}


def e(x) -> str:
    return html.escape(str(x or ""))


def _refs(ids, index) -> str:
    liens = []
    for i in ids or []:
        a = index.get(i)
        if a:
            liens.append(f'<a href="{e(a["url"])}" target="_blank" rel="noopener">{e(a["source"])}, {a["date"][:10]}</a>')
    return f'<p class="refs">Sources : {" ; ".join(liens)}</p>' if liens else ""


MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


def date_fr(iso_date: str) -> str:
    d = dt.date.fromisoformat(iso_date[:10])
    return f"{d.day} {MOIS[d.month - 1]} {d.year}"


def page_semaine(sem: dict, index: dict, titre_site: str) -> str:
    s = sem.get("synthese_ia")
    corps = [f'<p class="surtitre">{e(titre_site)}</p>',
             f'<h1>Note de veille · semaine {e(sem["libelle"])}</h1>',
             f'<p class="meta">Du {date_fr(sem["du"])} au {date_fr(sem["au"])} · {sem["nb_articles"]} articles analysés</p>',
             '<p class="barre-outils"><a href="../">← Retour à la veille</a><a href="#" onclick="window.print();return false">Imprimer / enregistrer en PDF</a></p>']
    if s:
        corps.append(f'<h2>Synthèse exécutive</h2><div class="encadre"><p>{e(s.get("synthese"))}</p></div>')
        if s.get("faits_marquants"):
            corps.append("<h2>Actualités et évolutions majeures</h2>")
            for f in s["faits_marquants"]:
                corps.append(f'<h3>{e(f.get("titre"))}</h3><p>{e(f.get("analyse"))}</p>'
                             f'<p class="pourquoi"><b>Pourquoi c\'est important :</b> {e(f.get("pourquoi"))}</p>{_refs(f.get("ids"), index)}')
        if s.get("tendances"):
            corps.append("<h2>Tendances observées</h2>")
            for t in s["tendances"]:
                corps.append(f'<h3><span class="statut">{e(t.get("statut"))}</span> · {e(t.get("intitule"))}</h3><p>{e(t.get("explication"))}</p>')
        for cle, titre in (("chiffres_cles", "Chiffres clés"), ("innovations", "Innovations et expérimentations"), ("signaux_faibles", "Signaux faibles")):
            if s.get(cle):
                corps.append(f"<h2>{titre}</h2><ul>")
                for x in s[cle]:
                    tete = x.get("chiffre") or x.get("titre")
                    suite = x.get("contexte") or x.get("description")
                    corps.append(f"<li><b>{e(tete)}</b> : {e(suite)}{_refs([x.get('id')], index)}</li>")
                corps.append("</ul>")
        if s.get("impacts"):
            corps.append("<h2>Impacts pour les acteurs publics</h2>")
            for acteur, txt in s["impacts"].items():
                if txt:
                    corps.append(f"<h3>{e(acteur)}</h3><p>{e(txt)}</p>")
        rec = s.get("recommandations") or {}
        if rec.get("strategiques") or rec.get("operationnelles"):
            corps.append("<h2>Recommandations</h2>")
            for cle, titre in (("strategiques", "Stratégiques"), ("operationnelles", "Opérationnelles")):
                if rec.get(cle):
                    corps.append(f"<h3>{titre}</h3><ul>" + "".join(f"<li>{e(r)}</li>" for r in rec[cle]) + "</ul>")
        corps.append('<h2>Ce qu\'il faut retenir</h2><div class="encadre"><ul>' +
                     "".join(f"<li>{e(x)}</li>" for x in s.get("a_retenir", [])) + "</ul>")
        na = s.get("niveau_attention") or {}
        if na:
            corps.append(f'<p><span class="niveau {e(na.get("niveau"))}">Niveau d\'attention : {e(NIV_LIB.get(na.get("niveau"), na.get("niveau")))}</span> · {e(na.get("justification"))}</p>')
        corps.append("</div>")
        if s.get("a_surveiller_30_jours"):
            corps.append("<h2>À surveiller dans les 30 prochains jours</h2><ul>" +
                         "".join(f"<li>{e(x)}</li>" for x in s["a_surveiller_30_jours"]) + "</ul>")
        corps.append('<p class="refs">Note générée automatiquement à partir des seuls articles collectés ; à vérifier à la source avant diffusion.</p>')
    else:
        corps.append('<div class="encadre"><p>Synthèse rédigée indisponible (IA non activée). Voici les articles les plus pertinents de la semaine, par thème.</p></div>')
        for theme_id, label in sem["themes"].items():
            sel = [index[i] for i in sem["selection"] if i in index and theme_id in index[i].get("themes", [])][:12]
            if sel:
                corps.append(f"<h2>{e(label)}</h2><ul>" + "".join(
                    f'<li><a href="{e(a["url"])}" target="_blank" rel="noopener">{e(a.get("titre_fr") or a["titre"])}</a> <span class="refs">— {e(a["source"])}, {a["date"][:10]}</span></li>'
                    for a in sel) + "</ul>")
    return (f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<meta name="robots" content="noindex, nofollow"><title>Semaine {e(sem["libelle"])} · {e(titre_site)}</title>'
            f'<link rel="stylesheet" href="../style.css"></head><body><main class="note">{"".join(corps)}</main></body></html>')


def construire(articles: list[dict], sante: list[dict], cfg: dict) -> None:
    p = cfg["parametres"]
    titre = p.get("titre_site", "Veille")
    if SITE.exists():
        shutil.rmtree(SITE)
    shutil.copytree(RACINE / "site_src", SITE)

    limite = maintenant() - dt.timedelta(days=int(p.get("affichage_jours", 365)))
    visibles = [a for a in articles if dt.datetime.fromisoformat(a["date"]) >= limite]
    champs = ("id", "titre", "titre_fr", "url", "source", "autres_sources", "date", "extrait", "resume",
              "pourquoi", "niveau", "nature", "pertinent", "themes", "dispositifs", "type_source", "score")
    ecrire_json(SITE / "data" / "articles.json",
                [{k: a[k] for k in champs if k in a and a[k] not in (None, "", [])} for a in visibles])

    index = {a["id"]: a for a in articles}
    semaines = sorted((lire_json(f, {}) for f in SEMAINES.glob("*.json")), key=lambda s: s.get("libelle", ""), reverse=True)
    (SITE / "semaines").mkdir(exist_ok=True)
    liens = []
    for sem in semaines:
        (SITE / "semaines" / f"{sem['libelle']}.html").write_text(page_semaine(sem, index, titre), encoding="utf-8")
        liens.append(f'<li><a href="{e(sem["libelle"])}.html">Semaine {e(sem["libelle"])}</a> <span class="refs">— du {date_fr(sem["du"])} au {date_fr(sem["au"])}</span></li>')
    (SITE / "semaines" / "index.html").write_text(
        f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>Notes hebdomadaires · {e(titre)}</title><link rel="stylesheet" href="../style.css"></head><body><main class="note">'
        f'<p class="barre-outils"><a href="../">← Retour à la veille</a></p><h1>Notes hebdomadaires</h1><ul>{"".join(liens)}</ul></main></body></html>',
        encoding="utf-8")

    derniere = None
    if semaines:
        s0 = semaines[0]
        ia = s0.get("synthese_ia") or {}
        derniere = {"libelle": s0["libelle"], "url": f"semaines/{s0['libelle']}.html",
                    "a_retenir": ia.get("a_retenir", [])[:5],
                    "niveau": (ia.get("niveau_attention") or {}).get("niveau")}
    ecrire_json(SITE / "data" / "meta.json", {
        "titre": titre, "mise_a_jour": iso(maintenant()),
        "themes": [{"id": t["id"], "label": t["label"]} for t in cfg["themes"]],
        "semaines": [s["libelle"] for s in semaines], "derniere_semaine": derniere,
        "sante": sorted(sante, key=lambda x: (x["erreur"] is None, x["articles"] > 0, x["source"])),
    })
