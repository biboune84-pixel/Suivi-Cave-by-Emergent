# PRD — Carnet de vendanges (suivi vinification)

## Problème initial (verbatim)
Créer une application web qui fonctionne sur mobile et tablette : Une application qui permet au vigneron de suivre ses vendanges. Le workflow est de la prise de maturité (intégration de résultats de laboratoire), vendanges, mise en cuves, relevé quotidien des densité et température, entrée ponctuelle de résultat de laboratoire, action humaine sur les cuves (remontage, ajout de produit et tout autre opération qui se fait dans les caves), suivi de la fermentation alcoolique, suivi des fermentations malolactiques, suivi de soutirages, perte de lies etc jusqu'a fin du processus clos par une mise en bouteille (déclaratif seulement).

## Demandes complémentaires (itération 2)
CRUD complet sur les cuves, les parcelles et les analyses. Le poids n'est pas obligatoire à l'entrée d'une vendange. Lorsque la cuve est pleine on ne peut pas ajouter de vendange. Lorsque la cuve est embouteillée elle est vidée et disponible pour d'autres vendanges. La gestion doit se faire par millésime (2026 par défaut, 2027 l'année prochaine, pas de rattrapage de données).

## Choix utilisateur
- Auth : Google (Emergent-managed)
- Résultats labo : saisie manuelle
- IA : assistant œnologue (Claude Sonnet 4.6 via EMERGENT_LLM_KEY)
- MVP : cuves + relevés quotidiens + fermentation d'abord
- Design : thème sombre obsidienne/bordeaux, Outfit + Inter + JetBrains Mono

## Architecture
- Backend FastAPI (`/app/backend/server.py`), routes `/api/*`, MongoDB (motor), isolation par `user_id`
- Collections : users, user_sessions, millesimes, parcelles, maturites, cuves, vinifications, vendanges, releves, analyses, operations, embouteillages, chat_messages
- Modèle clé : `Vinification` = un cycle/lot (mise en cuve → mise en bouteille). Relevés, analyses et opérations sont rattachés au cycle, ce qui isole les lots successifs d'une même cuve et conserve l'historique.
- Frontend React 19 + Tailwind + shadcn/ui + Recharts. Contexte `MillesimeContext` (persistance localStorage + `/api/millesimes`)
- Pages : Login, Cuves, CuveDetail, Vignoble, Assistant

## Personas
- Vigneron / chef de cave : saisie rapide au chai sur tablette ou mobile (cibles tactiles ≥44px)
- Œnologue : lecture des analyses, courbes et historique des cycles

## Implémenté
### Itération 1 (juin 2026)
- Auth Google Emergent (cookie httpOnly 7j), isolation des données
- Parcelles, contrôles de maturité (TAV potentiel auto), vendanges/mise en cuve
- Cuves : dashboard, statuts, détail, relevés quotidiens + courbe densité/température
- Analyses labo par cuve, opérations de cave (17 types, perte de lies)
- Alertes automatiques (fermentation bloquée/rapide, températures, fin de FA)
- Mise en bouteille déclarative, assistant IA streaming
### Itération 2-3 (juin 2026)
- CRUD complet cuves / parcelles / analyses / maturités (PUT + DELETE + UI)
- Poids de vendange optionnel ; refus si cuve pleine ou volume > place disponible
- Embouteillage → cuve vidée, cycle clôturé, cuve réutilisable (autre millésime inclus)
- Gestion par millésime : sélecteur persistant, création du millésime suivant, filtrage cuves/parcelles/vendanges/dashboard
- Cycles de vinification : isolation des lots, onglet Historique, transfert entre cuves (soutirage)
- Saisie possible sur une cuve sans vendange (cycle créé à la volée)
- Suppression de vendange → cuve réinitialisée ; cascade complète à la suppression d'une cuve
- 59 tests backend verts (`/app/backend/tests/`)

### Itération 4 (juin 2026) — verrouillages temporels & historique des cycles
- `check_date()` : refus de toute saisie dans le futur, antérieure à la mise en cuve du cycle, ou sur un cycle clôturé (relevés, analyses, opérations, vendanges, maturités, mise en bouteille)
- Cycle créé à la volée daté de la première saisie (cuve sans vendange)
- Page `/vinifications/:id` : historique intégral d'un cycle (parcours en cave, vendanges, courbe, relevés, opérations, analyses, mises en bouteille) — accessible en cliquant sur un cycle dans Vignoble ▸ Vinifications
- Champs date bornés à aujourd'hui côté UI (`max`)

## Backlog priorisé- P0 : suivi FML dédié (courbe acide malique, seuil < 0,2 g/L), export PDF/CSV du carnet de cave
- P1 : rappels/planning des remontages, assemblages multi-cuves, comparaison inter-millésimes
- P2 : import CSV labo, photos de cuves, rôles multi-utilisateurs par domaine, calendrier shadcn pour les dates
