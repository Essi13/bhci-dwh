"""
app.py — Chatbot BHCI
Interface Streamlit pour interroger le DWH en langage naturel
Déployer sur share.streamlit.io
"""

import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import os

# ─────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────

API_URL = os.getenv("API_URL", st.secrets.get("API_URL", "http://localhost:8000"))

st.set_page_config(
    page_title="BHCI — Assistant Data",
    page_icon="🏦",
    layout="wide"
)

# ─────────────────────────────────────────────
# STYLES
# ─────────────────────────────────────────────

st.markdown("""
<style>
.stChatMessage { border-radius: 12px; }
.sql-box {
    background: #f8f9fa;
    border: 1px solid #dee2e6;
    border-radius: 8px;
    padding: 12px;
    font-family: monospace;
    font-size: 13px;
    white-space: pre-wrap;
    color: #212529;
}
.metric-card {
    background: #f0f4ff;
    border-radius: 10px;
    padding: 16px;
    text-align: center;
    margin: 4px;
}
</style>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────
# ENTÊTE
# ─────────────────────────────────────────────

col1, col2 = st.columns([1, 4])
with col1:
    st.markdown("## 🏦")
with col2:
    st.title("Assistant Data — BHCI")
    st.caption("Posez vos questions en français. L'assistant interroge automatiquement le Data Warehouse.")

st.divider()

# ─────────────────────────────────────────────
# QUESTIONS TYPES (raccourcis)
# ─────────────────────────────────────────────

st.markdown("**Questions fréquentes :**")
col_q1, col_q2, col_q3, col_q4 = st.columns(4)
questions_rapides = [
    "Combien de congés approuvés en 2024 ?",
    "Quels prêts sont en attente ?",
    "Top 5 des catégories de réclamations",
    "Montant total accordé par direction",
]
if col_q1.button(questions_rapides[0], use_container_width=True):
    st.session_state["question_rapide"] = questions_rapides[0]
if col_q2.button(questions_rapides[1], use_container_width=True):
    st.session_state["question_rapide"] = questions_rapides[1]
if col_q3.button(questions_rapides[2], use_container_width=True):
    st.session_state["question_rapide"] = questions_rapides[2]
if col_q4.button(questions_rapides[3], use_container_width=True):
    st.session_state["question_rapide"] = questions_rapides[3]

st.divider()

# ─────────────────────────────────────────────
# HISTORIQUE DE CONVERSATION
# ─────────────────────────────────────────────

if "messages" not in st.session_state:
    st.session_state.messages = []

# Afficher l'historique
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.markdown(msg["content"])
        else:
            afficher_reponse(msg["content"])  # voir fonction ci-dessous


def afficher_reponse(data: dict):
    """Affiche la réponse de l'API sous forme lisible."""
    if not data.get("success"):
        st.error(f"❌ {data.get('erreur', 'Erreur inconnue')}")
        if data.get("sql"):
            with st.expander("SQL généré (avec erreur)"):
                st.code(data["sql"], language="sql")
        return

    nb = data.get("nb_lignes", 0)
    donnees = data.get("donnees", [])
    colonnes = data.get("colonnes", [])

    # Résumé
    st.success(f"✅ {nb} résultat(s) trouvé(s)")

    # SQL généré (dans un expander discret)
    if data.get("sql"):
        with st.expander("📋 SQL généré"):
            st.code(data["sql"], language="sql")

    if not donnees:
        st.info("Aucune donnée ne correspond à cette question.")
        return

    df = pd.DataFrame(donnees)

    # Affichage des données
    st.dataframe(df, use_container_width=True)

    # Visualisation automatique
    if len(df) > 1:
        cols_num = df.select_dtypes(include="number").columns.tolist()
        cols_cat = df.select_dtypes(include="object").columns.tolist()

        if cols_num and cols_cat:
            # Graphique en barres
            fig = px.bar(
                df,
                x=cols_cat[0],
                y=cols_num[0],
                title=f"{cols_num[0]} par {cols_cat[0]}",
                color_discrete_sequence=["#1E6FD9"],
                text_auto=True
            )
            fig.update_layout(xaxis_tickangle=-30, height=350)
            st.plotly_chart(fig, use_container_width=True)
        elif len(cols_num) >= 2:
            fig = px.scatter(df, x=cols_num[0], y=cols_num[1], title="Corrélation")
            st.plotly_chart(fig, use_container_width=True)
        elif cols_num and len(df) <= 10:
            fig = px.pie(df, values=cols_num[0], names=df.index.astype(str))
            st.plotly_chart(fig, use_container_width=True)


# ─────────────────────────────────────────────
# SAISIE UTILISATEUR
# ─────────────────────────────────────────────

# Récupérer une question rapide si cliquée
valeur_initiale = st.session_state.pop("question_rapide", "")

question = st.chat_input("Posez votre question en français... ex: Combien d'employés ont pris des congés en 2024 ?")

# Utiliser la question rapide si aucune saisie directe
if not question and valeur_initiale:
    question = valeur_initiale

if question:
    # Ajouter la question à l'historique
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    # Appel à l'API
    with st.chat_message("assistant"):
        with st.spinner("Analyse en cours..."):
            try:
                response = requests.post(
                    f"{API_URL}/query",
                    json={"question": question},
                    timeout=60
                )
                if response.status_code == 200:
                    data = response.json()
                else:
                    data = {
                        "success": False,
                        "question": question,
                        "donnees": [],
                        "erreur": f"Erreur serveur : {response.status_code}"
                    }
            except requests.exceptions.ConnectionError:
                data = {
                    "success": False,
                    "question": question,
                    "donnees": [],
                    "erreur": "Impossible de joindre l'API. Vérifiez que le serveur est démarré."
                }
            except Exception as e:
                data = {
                    "success": False,
                    "question": question,
                    "donnees": [],
                    "erreur": str(e)
                }

        afficher_reponse(data)
        st.session_state.messages.append({"role": "assistant", "content": data})

# Bouton pour effacer l'historique
if st.session_state.messages:
    if st.button("🗑️ Effacer la conversation"):
        st.session_state.messages = []
        st.rerun()
