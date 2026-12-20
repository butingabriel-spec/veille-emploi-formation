# Veille Emploi · Formation · Insertion

Veille automatisée en sources ouvertes sur la formation professionnelle, les personnes éloignées de l'emploi et l'insertion professionnelle des personnes étrangères.

Chaque matin, GitHub exécute le programme, qui :

1. **collecte** les sources : Google News (requêtes par mot-clé et suivi de sites), publications académiques (HAL, OpenAlex), Journal officiel (Légifrance) ;
2. **trie** les articles : rattachement aux thèmes et aux dispositifs, exclusions, suppression des doublons ;
3. **analyse** (si une clé API est configurée) : résumé, « pourquoi c'est important », niveau d'attention ;
4. **publie** le site, avec chaque lundi la note hebdomadaire de la semaine écoulée ;
5. **alerte** sur Teams en cas de parution au Journal officiel ou d'information critique (facultatif).

## Mise en route (une seule fois)

1. **Déposer ces fichiers** dans le dépôt GitHub `veille-emploi-formation`.
2. **Activer le site** : *Settings → Pages → Build and deployment → Source : GitHub Actions*.
3. **Lancer un premier passage** : onglet *Actions → Veille quotidienne → Run workflow*. Le site apparaît à l'adresse indiquée dans *Settings → Pages* (environ 3 minutes).
4. **(Facultatif) Ajouter les secrets** dans *Settings → Secrets and variables → Actions → New repository secret* :

| Secret | À quoi il sert | Où l'obtenir |
|---|---|---|
| `ANTHROPIC_API_KEY` | Résumés et note hebdomadaire rédigée | platform.claude.com → API keys |
| `PISTE_CLIENT_ID` et `PISTE_CLIENT_SECRET` | Suivi du Journal officiel | piste.gouv.fr (compte gratuit, puis souscription à l'API Légifrance) |
| `TEAMS_WEBHOOK_URL` | Alertes dans un canal Teams | Teams → canal → Workflows → « Publier dans un canal lorsqu'une demande webhook est reçue » |

Dans l'onglet *Variables* du même écran, on peut aussi définir `SITE_URL` (adresse du site, utilisée dans les alertes).

Sans aucun secret, la veille fonctionne déjà : collecte, tri, filtres et archive. Il n'y a simplement pas de résumés rédigés.

## Ajuster la veille

Tout se règle dans **`config/veille.yaml`** : mots-clés, dispositifs, sites suivis, requêtes, exclusions. On peut modifier ce fichier directement sur GitHub (icône crayon) ; le changement s'applique au passage suivant.

En bas du site, l'encadré **État des sources** montre quelles sources renvoient des articles et lesquelles sont en erreur. C'est l'outil de réglage des premières semaines.

## Coûts

- GitHub (Actions et Pages) : gratuit pour ce volume.
- API Claude : facturée à l'usage, séparément de tout abonnement Claude. Pour fixer un plafond : platform.claude.com → Billing → Limits.

## Limites connues

- Les résumés reposent sur le titre et l'extrait fournis par la source, pas sur l'article complet : ils sont prudents par construction.
- Médias payants (AEF info, ASH…) : seuls les titres et extraits publics sont accessibles.
- LinkedIn et X ne sont pas collectés : leurs conditions d'utilisation l'interdisent.
- Site GitHub Pages public, mais non référencé par les moteurs de recherche (`noindex`). Pour restreindre l'accès, publier le dossier `site/` sur Cloudflare Pages avec Cloudflare Access.

## Test hors ligne

```
pip install -r requirements.txt
python tests/test_demo.py
```
