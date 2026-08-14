# PRD — Carnet de vendanges (suivi vinification)

## Problème initial (verbatim)
Créer une application web qui fonctionne sur mobile et tablette : Une application qui permet au vigneron de suivre ses vendanges. Le workflow est de la prise de maturité (intégration de résultats de laboratoire), vendanges, mise en cuves, relevé quotidien des densité et température, entrée ponctuelle de résultat de laboratoire, action humaine sur les cuves (remontage, ajout de produit et tout autre opération qui se fait dans les caves), suivi de la fermentation alcoolique, suivi des fermentations malolactiques, suivi de soutirages, perte de lies etc jusqu'a fin du processus clos par une mise en bouteille (déclaratif seulement).

## Demandes ultérieures
- Itération 2 : CRUD complet cuves/parcelles/analyses ; poids de vendange optionnel ; interdiction d'ajouter une vendange dans une cuve pleine ; mise en bouteille qui vide la cuve et la rend disponible ; gestion par millésime (défaut 2026, 2027 l'année suivante, pas de rattrapage de données).
- Itération 3 : cycles de vinification isolés (une nouvelle vendange dans une cuve vidée ne doit pas hériter des données du cycle précédent, tout en conservant l'historique) ; soutirage transférant le vin d'une cuve à l'autre avec logique de volume (50 hL − 1 hL de lies = 49 hL).

## Choix utilisateur
- Auth : Google (Emergent-managed) · Labo : saisie manuelle · IA : assistant œnologue (Claude Sonnet 4.6)
- Design : thème sombre obsidienne/bordeaux, Outfit + Inter + JetBrains Mono

## Architecture
- Backend FastAPI (`/app/backend/server.py`), routes `/api/*`, MongoDB (motor), isolation par `user_id`
- Collections : users, user_sessions, millesimes, parcelles, maturites, cuves, **vinifications**, vendanges, releves, analyses, operations, embouteillages, chat_messages
- Modèle clé : `Vinification` = cycle (lot) avec `parcours` (suivi des cuves traversées), `cloturee`, `date_debut/date_fin`. Relevés, analyses, opérations et vendanges portent `vinification_id` : c'est le filtre du cycle courant. La cuve porte `vinification_id` (null = vide et disponible).
- Frontend React 19 + Tailwind + shadcn/ui + Recharts : Login, Cuves, CuveDetail (courbe/relevés/opérations/analyses/historique), Vignoble (parcelles/maturité/vendanges/vinifications), Assistant. Sélecteur de millésime global (MillesimeContext + localStorage + POST /api/millesimes).

## Personas
- Vigneron / chef de cave : saisie rapide au chai sur tablette ou mobile (cibles tactiles ≥44px)
- Œnologue : lecture des analyses, courbes et historique des lots

## Implémenté (juin 2026)
- Auth Google Emergent (cookie httpOnly 7j), isolation des données
- Parcelles + contrôles de maturité (TAV potentiel auto), CRUD complet
- Vendanges : poids optionnel, contrôle de capacité, contrôle de millésime, ouverture/alimentation d'un cycle
- Cuves : CRUD complet, statuts (vide → FA → FML → élevage), filtrage par millésime
- Relevés quotidiens + courbe densité/température (cycle courant uniquement)
- Analyses labo par cuve : CRUD complet
- Opérations de cave (17 types) ; soutirage/décuvage/pressurage/assemblage/filtration avec **transfert de cuve** : volume transféré = volume − perte de lies, cuve source vidée, cycle et historique déplacés
- Alertes automatiques : fermentation bloquée, fermentation rapide, températures extrêmes, fin de FA
- Mise en bouteille déclarative : clôture le cycle, vide la cuve
- Historique : onglet Historique par cuve, onglet Vinifications par millésime, `GET /api/vinifications/{id}`
- Assistant IA œnologue en streaming avec contexte cuve
- Tests : 59/59 pytest verts (`/app/backend/tests/`), scénario de référence `/app/scripts/scenario_cycles.sh`

## Backlog priorisé
- P0 : suivi FML dédié (courbe acide malique, seuil < 0,2 g/L), export PDF/CSV du carnet par cycle
- P1 : assemblage de plusieurs cuves vers une seule (transfert multi-sources), planning des remontages avec rappels
- P2 : import CSV labo, calendrier shadcn pour les dates, photos, multi-utilisateurs par domaine (rôles)
