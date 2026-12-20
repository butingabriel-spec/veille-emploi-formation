"""Tri : rattachement aux thèmes et dispositifs, exclusions, dédoublonnage."""
from __future__ import annotations

import datetime as dt
import re

from .common import cle_titre, maintenant, normaliser


def _est_sigle(terme: str) -> bool:
    """Sigle court (CPF, VAE, E2C...) : recherche sensible à la casse."""
    t = terme.replace("-", "")
    return len(t) <= 6 and t.upper() == t and any(c.isalpha() for c in t)


class Correspondance:
    def __init__(self, cfg: dict):
        self.regles = []  # (motif compilé, sensible_casse, theme_id, dispositif|None, terme)
        for th in cfg["themes"]:
            for disp, variantes in (th.get("dispositifs") or {}).items():
                for v in variantes:
                    self._ajouter(v, th["id"], disp)
            for terme in th.get("termes") or []:
                self._ajouter(terme, th["id"], None)
        self.exclusions = [normaliser(x) for x in cfg.get("exclure") or []]
        self.sources_exclues = [normaliser(x) for x in cfg.get("sources_exclues") or []]
        self.titres_exclus = [normaliser(x) for x in cfg.get("titres_exclus") or []]
        self.labels = {th["id"]: th["label"] for th in cfg["themes"]}

    def _ajouter(self, terme: str, theme: str, disp: str | None):
        if _est_sigle(terme):
            motif = re.compile(r"(?<![A-Za-z0-9])" + re.escape(terme) + r"(?![A-Za-z0-9])")
            self.regles.append((motif, True, theme, disp, terme))
        else:
            motif = re.compile(r"(?<![a-z0-9])" + re.escape(normaliser(terme)) + r"(?![a-z0-9])")
            self.regles.append((motif, False, theme, disp, terme))

    def source_exclue(self, source: str) -> bool:
        s = normaliser(source)
        return any(x and x in s for x in self.sources_exclues)

    def analyser(self, titre: str, extrait: str) -> dict | None:
        brut = f"{titre} {extrait}"
        norm = normaliser(brut)
        if any(x and x in norm for x in self.exclusions):
            return None
        if any(x and x in normaliser(titre) for x in self.titres_exclus):
            return None
        themes, dispositifs, termes = set(), set(), set()
        score = 0
        norm_titre = normaliser(titre)
        for motif, casse, theme, disp, terme in self.regles:
            cible, cible_titre = (brut, titre) if casse else (norm, norm_titre)
            if motif.search(cible):
                themes.add(theme)
                termes.add(terme)
                if disp:
                    dispositifs.add(disp)
                score += 3 if motif.search(cible_titre) else 1
                score += 1 if disp else 0
        if not themes:
            return None
        return {
            "themes": sorted(themes),
            "dispositifs": sorted(dispositifs),
            "termes": sorted(termes)[:12],
            "score": score,
        }


def trier(bruts: list[dict], cfg: dict, deja_vus: set[str]) -> list[dict]:
    """Garde les articles récents, pertinents et nouveaux ; fusionne les doublons."""
    jours = int(cfg["parametres"].get("fenetre_jours", 14))
    limite = maintenant() - dt.timedelta(days=jours)
    corr = Correspondance(cfg)
    retenus: dict[str, dict] = {}
    for a in bruts:
        if not a.get("titre") or not a.get("url"):
            continue
        try:
            date = dt.datetime.fromisoformat(a["date"])
        except ValueError:
            continue
        if date > maintenant():  # dates de publication futures (revues) : ramenées à aujourd'hui
            date = maintenant()
            a = {**a, "date": date.isoformat(timespec="seconds")}
        # Le JO et les publications académiques passent même sans date récente précise.
        if date < limite and a["type_source"] not in ("jo",):
            continue
        if corr.source_exclue(a.get("source", "")):
            continue
        cle = cle_titre(a["titre"])
        if cle in deja_vus:
            continue
        analyse = corr.analyser(a["titre"], a.get("extrait", ""))
        if analyse is None:
            # Les requêtes thématiques et le JO sont déjà ciblés : on garde, score faible.
            if a["type_source"] in ("jo",):
                analyse = {"themes": [], "dispositifs": [], "termes": [], "score": 1}
            else:
                continue
        art = {**a, **analyse, "id": cle}
        if cle in retenus:
            ancien = retenus[cle]
            ancien.setdefault("autres_sources", [])
            if art["source"] != ancien["source"] and art["source"] not in ancien["autres_sources"]:
                ancien["autres_sources"].append(art["source"])
            continue
        retenus[cle] = art
    return sorted(retenus.values(), key=lambda x: (x["score"], x["date"]), reverse=True)
