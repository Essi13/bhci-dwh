# 🏦 BHCI — Système NL→SQL sur Data Warehouse
> Interrogez le Data Warehouse de la BHCI en langage naturel grâce à un LLM

---

## 🗂️ Structure du projet

```
bhci_dwh/
├── dwh/
│   └── schema.sql          ← Schéma SQL à exécuter sur Supabase
├── etl/
│   ├── run_etl.py          ← Pipeline ETL (Extract → Transform → Load)
│   └── requirements.txt
├── api/
│   ├── main.py             ← API FastAPI (exposer le moteur NL→SQL)
│   ├── nl2sql.py           ← Moteur LangChain de traduction
│   └── requirements.txt
├── app/
│   ├── app.py              ← Interface chatbot Streamlit
│   └── requirements.txt
├── data/
│   └── samples/            ← Données de test JSON
├── .env.example            ← Template variables d'environnement
└── README.md
```

---

## ⚙️ PHASE 1 — Mise en place des comptes (15 min)

### 1. GitHub
1. Créer un compte sur https://github.com
2. Créer un nouveau dépôt public nommé `bhci-dwh`
3. Pousser ce projet : `git init && git add . && git commit -m "init" && git push`

### 2. Supabase (Data Warehouse)
1. Créer un compte sur https://supabase.com
2. Créer un nouveau projet (choisir une région proche : Europe ou US)
3. Aller dans **Settings → Database → Connection String**
4. Copier l'URL PostgreSQL dans votre fichier `.env`

### 3. Google AI Studio (LLM gratuit)
1. Aller sur https://aistudio.google.com
2. Cliquer sur **Get API key → Create API key**
3. Copier la clé dans `.env` → `GEMINI_API_KEY=AIza...`

### 4. Streamlit Cloud
1. Créer un compte sur https://share.streamlit.io
2. Connecter votre compte GitHub (accès au dépôt `bhci-dwh`)

---

## 🗄️ PHASE 2 — Créer le Data Warehouse (10 min)

1. Se connecter à Supabase → cliquer sur **SQL Editor**
2. Coller tout le contenu de `dwh/schema.sql`
3. Cliquer sur **RUN**
4. Vérifier dans **Table Editor** que les tables sont créées

---

## 🔄 PHASE 3 — Exécuter le pipeline ETL (5 min)

```bash
# 1. Se placer dans le dossier ETL
cd etl

# 2. Créer un environnement virtuel Python
python -m venv venv
source venv/bin/activate    # Windows : venv\Scripts\activate

# 3. Installer les dépendances
pip install -r requirements.txt

# 4. Configurer les variables d'environnement
cp ../.env.example ../.env
# Éditer .env avec vos vraies credentials

# 5. Lancer l'ETL
python run_etl.py
```

Vérifier dans Supabase → Table Editor que les données sont bien chargées.

---

## 🧠 PHASE 4 — Démarrer le moteur NL→SQL en local (5 min)

```bash
# 1. Se placer dans le dossier API
cd api

# 2. Créer un environnement virtuel
python -m venv venv
source venv/bin/activate

# 3. Installer les dépendances
pip install -r requirements.txt

# 4. Démarrer le serveur FastAPI
uvicorn main:app --reload --port 8000
```

Tester sur http://localhost:8000/docs → essayer l'endpoint `/query`

**Exemple de test :**
```json
POST /query
{ "question": "Combien de congés ont été approuvés en 2024 ?" }
```

---

## 🚀 PHASE 5 — Déploiement en ligne (20 min)

### Déployer l'API sur Render.com (gratuit)
1. Créer un compte sur https://render.com
2. Cliquer sur **New → Web Service**
3. Connecter votre dépôt GitHub `bhci-dwh`
4. Configurer :
   - **Root Directory** : `api`
   - **Build Command** : `pip install -r requirements.txt`
   - **Start Command** : `uvicorn main:app --host 0.0.0.0 --port $PORT`
5. Dans **Environment Variables**, ajouter :
   - `SUPABASE_DB_URL` = votre URL Supabase
   - `GEMINI_API_KEY` = votre clé Gemini
   - `LLM_PROVIDER` = `gemini`
   - `LLM_MODEL` = `gemini-1.5-flash`
6. Cliquer sur **Deploy** → noter l'URL publique (ex: `https://bhci-api.onrender.com`)

### Déployer le Chatbot sur Streamlit Cloud
1. Aller sur https://share.streamlit.io
2. Cliquer sur **New app**
3. Choisir votre dépôt `bhci-dwh`, branche `main`, fichier `app/app.py`
4. Dans **Advanced settings → Secrets**, ajouter :
   ```toml
   API_URL = "https://bhci-api.onrender.com"
   ```
5. Cliquer sur **Deploy**
6. Votre chatbot est en ligne à une URL publique !

---

## 💡 Questions types testées

| Question | Complexité |
|---|---|
| Combien d'employés sont actifs ? | Simple |
| Quels congés sont en attente d'approbation ? | Simple |
| Montant total des prêts accordés par direction | Agrégation |
| Taux de refus des prêts par type | Calcul |
| Top 5 des catégories de réclamations non résolues | Filtre + tri |
| Évolution mensuelle des demandes de congés en 2024 | Temporel |

---

## 🔧 Dépannage

**L'ETL échoue avec "connection refused"**
→ Vérifier que `SUPABASE_DB_URL` est correctement configurée dans `.env`

**Le LLM génère du SQL incorrect**
→ Améliorer les descriptions dans la table `dwh_metadata`

**L'API Render est lente au premier appel**
→ Normal, le serveur gratuit Render se "réveille" après inactivité (cold start ~30s)

---

## 📚 Technologies utilisées

| Composant | Technologie | Hébergement |
|---|---|---|
| Data Warehouse | PostgreSQL | Supabase (gratuit) |
| Pipeline ETL | Python + Pandas + SQLAlchemy | Local |
| Moteur NL→SQL | LangChain + Gemini API | Render (gratuit) |
| Interface | Streamlit | Streamlit Cloud (gratuit) |
