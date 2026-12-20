"""Test hors ligne : simule une collecte, vérifie le tri, construit le site de démonstration.

Lancer : python tests/test_demo.py   (n'écrit que dans un dossier temporaire)
"""
import datetime as dt
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from veille import common, filtrage, site  # noqa: E402
from veille.common import iso, maintenant  # noqa: E402

cfg = common.charger_config()
J = lambda n: iso(maintenant() - dt.timedelta(days=n))  # noqa: E731

bruts = [
    {"titre": "Le CPF désormais soumis à un reste à charge relevé - Les Echos", "url": "https://ex.fr/1", "source": "Les Echos", "date": J(0), "extrait": "Le gouvernement relève la participation forfaitaire au compte personnel de formation.", "type_source": "presse", "origine": "t"},
    {"titre": "Le CPF désormais soumis à un reste à charge relevé", "url": "https://ex.fr/1b", "source": "Le Monde", "date": J(0), "extrait": "", "type_source": "presse", "origine": "t"},
    {"titre": "Crédit d'impôt recherche : le CIR remanié", "url": "https://ex.fr/2", "source": "X", "date": J(0), "extrait": "formation professionnelle des chercheurs", "type_source": "presse", "origine": "t"},
    {"titre": "Décret relatif au contrat d'engagement jeune", "url": "https://ex.fr/3", "source": "Journal officiel", "date": J(1), "extrait": "", "type_source": "jo", "origine": "t"},
    {"titre": "Les EPIDE accueillent 4 000 jeunes NEET en 2026", "url": "https://ex.fr/4", "source": "Localtis", "date": J(2), "extrait": "Les centres EPIDE et écoles de la deuxième chance.", "type_source": "medias_specialises", "origine": "t"},
    {"titre": "Bilan des formations linguistiques pour les primo-arrivants", "url": "https://ex.fr/5", "source": "OFII", "date": J(3), "extrait": "Le contrat d'intégration républicaine et le FLE.", "type_source": "institutionnel", "origine": "t"},
    {"titre": "Match de football : victoire en Ligue des champions", "url": "https://ex.fr/6", "source": "L'Équipe", "date": J(0), "extrait": "apprentissage tactique", "type_source": "presse", "origine": "t"},
    {"titre": "Rapport ancien sur l'apprentissage", "url": "https://ex.fr/7", "source": "Cour des comptes", "date": J(60), "extrait": "", "type_source": "controle_et_strategie", "origine": "t"},
    {"titre": "La vie du quartier", "url": "https://ex.fr/8", "source": "Blog", "date": J(0), "extrait": "rien à voir", "type_source": "presse", "origine": "t"},
    {"titre": "Le RSA conditionné à 15 heures d'activité : premier bilan par France Travail", "url": "https://ex.fr/9", "source": "AEF info", "date": J(4), "extrait": "", "type_source": "medias_specialises", "origine": "t"},
]

res = filtrage.trier(bruts, cfg, set())
titres = [a["titre"] for a in res]
assert not any("CIR" in t for t in titres), "exclusion CIR"
assert not any("football" in t for t in titres), "exclusion Ligue des champions"
assert not any("ancien" in t for t in titres), "fenêtre de dates"
assert not any("quartier" in t for t in titres), "hors sujet"
cpf = next(a for a in res if "CPF" in a["titre"])
assert cpf["autres_sources"] == ["Le Monde"], cpf
assert "CPF" in cpf["dispositifs"]
assert any(a["type_source"] == "jo" and "CEJ" in a["dispositifs"] for a in res)
epide = next(a for a in res if "EPIDE" in a["titre"])
assert "E2C / EPIDE" in epide["dispositifs"] and "eloignes" in epide["themes"]
fle = next(a for a in res if "primo" in a["titre"])
assert "etrangers" in fle["themes"]
print(f"Tri OK : {len(res)} articles retenus sur {len(bruts)}")
for a in res:
    print(f"  [{a['score']:>2}] {a['titre'][:60]:60} {a['themes']} {a['dispositifs']}")

# Enrichissement simulé + note hebdo simulée, pour voir le rendu complet.
niveaux = ["critique", "important", "modere", "important", "faible", "modere"]
for a, n in zip(res, niveaux):
    a.update(pertinent=True, niveau=n, resume="Résumé factuel de démonstration en deux phrases. Il reprend les faits de l'article.",
             pourquoi="Effet attendu sur la mise en œuvre du dispositif par les services déconcentrés.")

tmp = pathlib.Path(tempfile.mkdtemp())
common.SEMAINES = site.SEMAINES = tmp / "semaines"
site.SITE = tmp / "site"
lundi = maintenant().date() - dt.timedelta(days=maintenant().date().weekday() + 7)
common.ecrire_json(common.SEMAINES / "2026-S51.json", {
    "libelle": "2026-S51", "du": lundi.isoformat(), "au": (lundi + dt.timedelta(days=6)).isoformat(),
    "nb_articles": len(res), "selection": [a["id"] for a in res],
    "themes": {t["id"]: t["label"] for t in cfg["themes"]},
    "synthese_ia": {
        "synthese": "Semaine dominée par l'ajustement du CPF et le premier bilan de la conditionnalité du RSA.",
        "faits_marquants": [{"titre": "Reste à charge du CPF relevé", "analyse": "Analyse de démonstration.", "pourquoi": "Impact sur la demande.", "ids": [cpf["id"]]}],
        "tendances": [{"intitule": "Conditionnalité des aides", "statut": "Forte progression", "explication": "…"}],
        "chiffres_cles": [{"chiffre": "4 000 jeunes", "contexte": "accueillis en EPIDE", "id": epide["id"]}],
        "innovations": [], "signaux_faibles": [],
        "impacts": {"DGEFP": "…", "France Travail": "…"},
        "recommandations": {"strategiques": ["A", "B", "C"], "operationnelles": ["D", "E", "F"]},
        "a_retenir": ["Le CPF se resserre", "Le RSA conditionné entre en phase de bilan", "Les EPIDE montent en charge"],
        "niveau_attention": {"niveau": "important", "justification": "Deux évolutions réglementaires."},
        "a_surveiller_30_jours": ["Décret CEJ", "Bilan RSA", "Loi de finances"],
    },
})
sante = [{"source": "GNews · CPF", "articles": 42, "erreur": None}, {"source": "Site · igas.gouv.fr", "articles": 0, "erreur": None},
         {"source": "Légifrance (JO) · non configuré", "articles": 0, "erreur": None}]
site.construire(res, sante, cfg)
assert (site.SITE / "index.html").exists() and (site.SITE / "semaines" / "2026-S51.html").exists()
print("Site OK :", site.SITE)
