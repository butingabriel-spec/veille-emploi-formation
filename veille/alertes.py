"""Alertes Teams pour les nouveautés urgentes (Journal officiel, niveau critique)."""
from __future__ import annotations

import logging
import os

import requests

log = logging.getLogger("veille.alertes")


def a_alerter(a: dict) -> bool:
    return a.get("type_source") == "jo" or a.get("niveau") == "critique"


def envoyer_teams(nouveaux: list[dict], url_site: str = "") -> int:
    webhook = os.environ.get("TEAMS_WEBHOOK_URL")
    urgents = [a for a in nouveaux if a_alerter(a) and a.get("pertinent", True)][:10]
    if not webhook or not urgents:
        return 0
    corps = [{"type": "TextBlock", "size": "Medium", "weight": "Bolder",
              "text": f"Veille : {len(urgents)} nouveauté(s) à signaler", "wrap": True}]
    for a in urgents:
        corps.append({"type": "TextBlock", "wrap": True, "spacing": "Medium",
                      "text": f"**[{a.get('titre_fr') or a['titre']}]({a['url']})**  \n"
                              f"{a['source']} · {a['date'][:10]}"})
        if a.get("resume"):
            corps.append({"type": "TextBlock", "wrap": True, "isSubtle": True, "text": a["resume"]})
    if url_site:
        corps.append({"type": "TextBlock", "wrap": True, "text": f"[Ouvrir la veille]({url_site})"})
    carte = {"type": "message", "attachments": [{
        "contentType": "application/vnd.microsoft.card.adaptive",
        "content": {"$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard", "version": "1.4", "body": corps},
    }]}
    try:
        r = requests.post(webhook, json=carte, timeout=20)
        r.raise_for_status()
        return len(urgents)
    except Exception as err:  # noqa: BLE001
        log.warning("Alerte Teams en échec : %s", err)
        return 0
