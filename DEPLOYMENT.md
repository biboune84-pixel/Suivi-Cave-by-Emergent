# Déploiement — Firebase Hosting + Cloud Run + MongoDB Atlas

Ce projet est conçu pour être déployé hors de la plateforme Emergent, sur Google Cloud :
- **Frontend** (React/CRA) → Firebase Hosting
- **Backend** (FastAPI) → Cloud Run, conteneurisé via `backend/Dockerfile`
- **Base de données** → MongoDB Atlas (managé)
- **Authentification** → Google Identity Services (OAuth), indépendante d'Emergent

## 1. Prérequis

- Un projet Google Cloud (facturation activée pour Cloud Run/Artifact Registry).
- Un cluster MongoDB Atlas (tier gratuit M0 suffit pour démarrer).
- Un identifiant client OAuth Google : [console.cloud.google.com/apis/credentials](https://console.cloud.google.com/apis/credentials) → "Créer des identifiants" → "ID client OAuth" → type "Application Web" → ajouter l'URL Firebase Hosting (`https://<projet>.web.app`) dans "Origines JavaScript autorisées".

## 2. Configuration des secrets (Google Secret Manager)

Créez ces secrets dans le projet GCP (`gcloud secrets create <nom> --data-file=-`) :

| Secret | Valeur |
|---|---|
| `MONGO_URL` | chaîne de connexion Atlas |
| `DB_NAME` | nom de la base (ex. `suivi_cave`) |
| `CORS_ORIGINS` | URL exacte du frontend Firebase Hosting (ex. `https://votre-projet.web.app`) |
| `ALLOWED_DOMAINS` | domaines autorisés, format `domaine\|Nom affiché`, séparés par des virgules |
| `GOOGLE_CLIENT_ID` | l'ID client OAuth créé à l'étape 1 |
| `EMERGENT_LLM_KEY` | optionnel — seulement si vous gardez l'assistant IA (`/api/assistant`), qui dépend du package `emergentintegrations` propre à Emergent |

## 3. Déploiement initial (manuel, une seule fois)

```bash
# Backend
cd backend
gcloud run deploy suivi-cave-backend \
  --source . \
  --region europe-west1 \
  --allow-unauthenticated \
  --set-secrets MONGO_URL=MONGO_URL:latest,DB_NAME=DB_NAME:latest,CORS_ORIGINS=CORS_ORIGINS:latest,ALLOWED_DOMAINS=ALLOWED_DOMAINS:latest,GOOGLE_CLIENT_ID=GOOGLE_CLIENT_ID:latest

# Frontend
cd ../frontend
yarn install
REACT_APP_BACKEND_URL=<url Cloud Run> REACT_APP_GOOGLE_CLIENT_ID=<client id> yarn build
firebase deploy --only hosting
```

Renseignez ensuite votre `projectId` réel dans `.firebaserc` (remplace `REMPLACER_PAR_VOTRE_PROJET_GCP`), et le `serviceId`/`region` dans `firebase.json` si vous changez de nom de service ou de région.

## 4. CI/CD (GitHub Actions)

Le workflow `.github/workflows/deploy.yml` automatise les déploiements à chaque push sur `main`. Il faut configurer :

**Variables du repo** (Settings → Secrets and variables → Actions → Variables) :
- `GCP_PROJECT_ID`
- `BACKEND_URL` (URL Cloud Run, à mettre à jour après le premier déploiement manuel)
- `GOOGLE_CLIENT_ID`

**Secrets du repo** :
- `GCP_WORKLOAD_IDENTITY_PROVIDER` et `GCP_DEPLOY_SERVICE_ACCOUNT` (Workload Identity Federation — voir [google-github-actions/auth](https://github.com/google-github-actions/auth))
- `FIREBASE_SERVICE_ACCOUNT` (clé de compte de service Firebase, générée via `firebase init hosting:github` ou la console GCP)

## 5. Points restants à votre charge

- **Assistant IA** (`/api/assistant`) : utilise encore le package propriétaire `emergentintegrations` + `EMERGENT_LLM_KEY`. Si vous voulez une indépendance complète vis-à-vis d'Emergent, il faudra le remplacer par un appel direct à l'API Anthropic (SDK `anthropic`) — non fait ici car hors du périmètre auth/hébergement demandé.
- **Domaine personnalisé + HTTPS** : Firebase Hosting fournit HTTPS automatiquement sur `*.web.app` ; pour un domaine personnalisé, suivez [Firebase Hosting - domaines personnalisés](https://firebase.google.com/docs/hosting/custom-domain).
