"""
nl2sql.py — Moteur de traduction Langage Naturel → SQL
Utilise LangChain + Google Gemini (ou OpenAI / Claude)
"""

import os, re, logging
from typing import Optional
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger(__name__)

DB_URL       = os.getenv("SUPABASE_DB_URL")
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini")
LLM_MODEL    = os.getenv("LLM_MODEL", "gemini-1.5-flash")

# ─────────────────────────────────────────────
# INITIALISATION DU LLM (selon le provider)
# ─────────────────────────────────────────────

def get_llm():
    if LLM_PROVIDER == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(
            model=LLM_MODEL,
            google_api_key=os.getenv("GEMINI_API_KEY"),
            temperature=0
        )
    elif LLM_PROVIDER == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=LLM_MODEL, temperature=0)
    elif LLM_PROVIDER == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model=LLM_MODEL, temperature=0)
    else:
        raise ValueError(f"Provider LLM inconnu : {LLM_PROVIDER}")


# ─────────────────────────────────────────────
# CONTEXTE DU SCHÉMA (lu depuis le DWH)
# ─────────────────────────────────────────────

def get_schema_context(engine) -> str:
    """Construit un résumé du schéma depuis la table dwh_metadata pour le prompt."""
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT nom_table, nom_colonne, type_donnee, description_fr, exemple_valeur "
            "FROM dwh_metadata ORDER BY nom_table, nom_colonne"
        )).fetchall()

    tables: dict = {}
    for row in rows:
        t = row[0]
        if t not in tables:
            tables[t] = []
        ex = f" (ex: {row[4]})" if row[4] else ""
        tables[t].append(f"  - {row[1]} ({row[2]}) : {row[3]}{ex}")

    contexte = ""
    for table, colonnes in tables.items():
        contexte += f"\nTable `{table}` :\n" + "\n".join(colonnes) + "\n"
    return contexte


# ─────────────────────────────────────────────
# PROMPT SYSTÈME
# ─────────────────────────────────────────────

SYSTEM_PROMPT_TEMPLATE = """
Tu es un assistant expert en SQL pour la Banque de l'Habitat de Côte d'Ivoire (BHCI).
Tu dois convertir des questions en français en requêtes SQL PostgreSQL valides.

SCHÉMA DU DATA WAREHOUSE :
{schema}

RÈGLES IMPORTANTES :
1. Génère UNIQUEMENT du SQL SELECT valide — jamais d'INSERT, UPDATE, DELETE, DROP.
2. Utilise toujours des alias clairs dans les SELECT (ex: COUNT(*) AS nombre_conges).
3. Pour les jointures : utilise INNER JOIN ou LEFT JOIN selon le contexte.
4. Pour les dates : utilise les fonctions PostgreSQL (EXTRACT, DATE_TRUNC, etc.).
5. Pour les montants : affiche en FCFA sans décimales inutiles.
6. Joins typiques :
   - employe : fait_XXX JOIN dim_employe ON fait_XXX.employe_id = dim_employe.employe_id
   - date    : fait_XXX JOIN dim_temps ON fait_XXX.temps_XXX_id = dim_temps.temps_id
   - statut  : fait_XXX JOIN dim_statut ON fait_XXX.statut_id = dim_statut.statut_id
7. Si la question est ambiguë, fais une hypothèse raisonnable et commente-la.
8. Réponds UNIQUEMENT avec le bloc SQL entre balises ```sql et ```.

EXEMPLE :
Question : Combien de congés ont été approuvés en 2024 ?
Réponse :
```sql
SELECT COUNT(*) AS nombre_conges_approuves
FROM fait_conge fc
JOIN dim_statut s ON fc.statut_id = s.statut_id
JOIN dim_temps t  ON fc.temps_debut_id = t.temps_id
WHERE s.code = 'Approuvé'
  AND t.annee = 2024;
```
"""


# ─────────────────────────────────────────────
# FONCTION PRINCIPALE : question → résultat
# ─────────────────────────────────────────────

def extraire_sql(reponse_llm: str) -> Optional[str]:
    """Extrait le bloc SQL de la réponse du LLM."""
    match = re.search(r"```sql\s*(.*?)```", reponse_llm, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    # Fallback : si pas de balises, retourner tout (en espérant que c'est du SQL)
    if reponse_llm.strip().upper().startswith("SELECT"):
        return reponse_llm.strip()
    return None


def interroger(question: str) -> dict:
    """
    Pipeline complet :
    1. Génère le SQL depuis la question en français
    2. Exécute le SQL sur le DWH
    3. Retourne le résultat
    """
    engine = create_engine(DB_URL)
    llm    = get_llm()

    # Construire le prompt
    schema  = get_schema_context(engine)
    prompt  = SYSTEM_PROMPT_TEMPLATE.format(schema=schema)
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user",   "content": question}
    ]

    # Appel LLM
    log.info(f"Question reçue : {question}")
    from langchain_core.messages import SystemMessage, HumanMessage
    reponse = llm.invoke([
        SystemMessage(content=prompt),
        HumanMessage(content=question)
    ])
    reponse_texte = reponse.content
    log.info(f"Réponse LLM : {reponse_texte[:200]}...")

    # Extraire le SQL
    sql = extraire_sql(reponse_texte)
    if not sql:
        return {
            "success": False,
            "question": question,
            "sql": None,
            "erreur": "Le LLM n'a pas pu générer de SQL valide pour cette question.",
            "donnees": []
        }

    # Exécuter le SQL
    try:
        with engine.connect() as conn:
            result = conn.execute(text(sql))
            colonnes = list(result.keys())
            lignes   = [dict(zip(colonnes, row)) for row in result.fetchall()]
        log.info(f"SQL exécuté avec succès — {len(lignes)} ligne(s)")
        return {
            "success":  True,
            "question": question,
            "sql":      sql,
            "colonnes": colonnes,
            "donnees":  lignes,
            "nb_lignes": len(lignes)
        }
    except Exception as e:
        log.error(f"Erreur SQL : {e}")
        return {
            "success":  False,
            "question": question,
            "sql":      sql,
            "erreur":   f"Erreur lors de l'exécution du SQL : {str(e)}",
            "donnees":  []
        }
