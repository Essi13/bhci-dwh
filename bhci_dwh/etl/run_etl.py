"""
ETL Pipeline BHCI — run_etl.py
Orchestrateur principal : exécuter avec  python run_etl.py
"""

import os, json, logging
from pathlib import Path
from datetime import datetime

import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

DB_URL = os.getenv("SUPABASE_DB_URL")
DATA_DIR = Path("data/samples")

# ─────────────────────────────────────────────
# HELPERS : lecteur multi-format
# ─────────────────────────────────────────────

def lire_fichier(chemin: Path) -> pd.DataFrame:
    """Lit un fichier JSON, CSV, Excel ou XML et retourne un DataFrame."""
    ext = chemin.suffix.lower()
    log.info(f"Lecture du fichier : {chemin.name}")
    if ext == ".json":
        return pd.read_json(chemin)
    elif ext == ".csv":
        return pd.read_csv(chemin, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        return pd.read_excel(chemin)
    elif ext == ".xml":
        return pd.read_xml(chemin)
    else:
        raise ValueError(f"Format non supporté : {ext}")


# ─────────────────────────────────────────────
# ÉTAPE 1 : EXTRACT
# ─────────────────────────────────────────────

def extract():
    log.info("=== EXTRACTION ===")
    employes   = lire_fichier(DATA_DIR / "gap_employes.json")
    conges     = lire_fichier(DATA_DIR / "gap_conges.json")
    prets      = lire_fichier(DATA_DIR / "ppo_prets.json")
    reclamations = lire_fichier(DATA_DIR / "reclamations.json")
    log.info(f"  Employés      : {len(employes)} lignes")
    log.info(f"  Congés        : {len(conges)} lignes")
    log.info(f"  Prêts PPO     : {len(prets)} lignes")
    log.info(f"  Réclamations  : {len(reclamations)} lignes")
    return employes, conges, prets, reclamations


# ─────────────────────────────────────────────
# ÉTAPE 2 : TRANSFORM
# ─────────────────────────────────────────────

def nettoyer_dates(df: pd.DataFrame, colonnes: list) -> pd.DataFrame:
    for col in colonnes:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce").dt.date
    return df

def transform_employes(df: pd.DataFrame) -> pd.DataFrame:
    log.info("Transformation des employés...")
    df = df.copy()
    df.columns = [c.lower().strip() for c in df.columns]
    df = nettoyer_dates(df, ["date_naissance", "date_embauche"])
    df["sexe"] = df["sexe"].str.upper().str.strip()
    df["statut"] = df["statut"].fillna("Actif")
    df = df.drop_duplicates(subset=["matricule"])
    return df

def transform_conges(df: pd.DataFrame) -> pd.DataFrame:
    log.info("Transformation des congés...")
    df = df.copy()
    df.columns = [c.lower().strip() for c in df.columns]
    df = nettoyer_dates(df, ["date_debut", "date_fin", "date_demande"])
    df["nb_jours"] = pd.to_numeric(df["nb_jours"], errors="coerce").fillna(0).astype(int)
    df["statut"] = df["statut"].fillna("En attente")
    df["source_json"] = df.apply(lambda row: row.to_dict(), axis=1)
    return df

def transform_prets(df: pd.DataFrame) -> pd.DataFrame:
    log.info("Transformation des prêts PPO...")
    df = df.copy()
    df.columns = [c.lower().strip() for c in df.columns]
    df = nettoyer_dates(df, ["date_demande", "date_approbation", "date_echeance"])
    for col in ["montant_demande", "montant_accorde", "mensualite", "taux_applique"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["statut"] = df["statut"].fillna("En attente")
    df["source_json"] = df.apply(lambda row: row.to_dict(), axis=1)
    return df

def transform_reclamations(df: pd.DataFrame) -> pd.DataFrame:
    log.info("Transformation des réclamations...")
    df = df.copy()
    df.columns = [c.lower().strip() for c in df.columns]
    df = nettoyer_dates(df, ["date_creation", "date_resolution"])
    # Calcul délai de résolution en jours
    df["delai_resolution_j"] = (
        pd.to_datetime(df["date_resolution"]) - pd.to_datetime(df["date_creation"])
    ).dt.days
    df["satisfaction_score"] = pd.to_numeric(df["satisfaction_score"], errors="coerce")
    df["statut"] = df["statut"].fillna("En attente")
    df["source_json"] = df.apply(lambda row: row.to_dict(), axis=1)
    return df


# ─────────────────────────────────────────────
# ÉTAPE 3 : LOAD
# ─────────────────────────────────────────────

def get_engine():
    if not DB_URL:
        raise ValueError("SUPABASE_DB_URL non définie dans .env")
    return create_engine(DB_URL)

def upsert_employes(engine, df: pd.DataFrame):
    """Insère ou met à jour les employés dans dim_employe."""
    log.info(f"Chargement de {len(df)} employés...")
    colonnes = ["matricule","nom","prenom","date_naissance","sexe",
                "poste","direction","service","date_embauche","statut"]
    df_load = df[colonnes].copy()
    with engine.begin() as conn:
        for _, row in df_load.iterrows():
            conn.execute(text("""
                INSERT INTO dim_employe (matricule,nom,prenom,date_naissance,sexe,poste,direction,service,date_embauche,statut)
                VALUES (:matricule,:nom,:prenom,:date_naissance,:sexe,:poste,:direction,:service,:date_embauche,:statut)
                ON CONFLICT (matricule) DO UPDATE SET
                    nom=EXCLUDED.nom, prenom=EXCLUDED.prenom,
                    poste=EXCLUDED.poste, direction=EXCLUDED.direction,
                    service=EXCLUDED.service, statut=EXCLUDED.statut,
                    updated_at=now()
            """), row.to_dict())
    log.info("  ✓ dim_employe chargée")

def get_employe_id(conn, matricule: str) -> int | None:
    result = conn.execute(
        text("SELECT employe_id FROM dim_employe WHERE matricule = :m"),
        {"m": matricule}
    ).fetchone()
    return result[0] if result else None

def get_or_create_statut(conn, code: str, domaine: str) -> int:
    result = conn.execute(
        text("SELECT statut_id FROM dim_statut WHERE code = :c"),
        {"c": code}
    ).fetchone()
    if result:
        return result[0]
    r = conn.execute(
        text("INSERT INTO dim_statut (code, libelle, domaine) VALUES (:c,:l,:d) RETURNING statut_id"),
        {"c": code, "l": code, "d": domaine}
    ).fetchone()
    return r[0]

def get_temps_id(conn, date_val) -> int | None:
    if pd.isnull(date_val):
        return None
    result = conn.execute(
        text("SELECT temps_id FROM dim_temps WHERE date_val = :d"),
        {"d": date_val}
    ).fetchone()
    return result[0] if result else None

def upsert_conges(engine, df: pd.DataFrame):
    log.info(f"Chargement de {len(df)} congés...")
    with engine.begin() as conn:
        for _, row in df.iterrows():
            emp_id = get_employe_id(conn, row["matricule"])
            if not emp_id:
                log.warning(f"  Employé inconnu : {row['matricule']}, congé ignoré.")
                continue
            statut_id = get_or_create_statut(conn, row["statut"], "CONGE")
            t_debut   = get_temps_id(conn, row.get("date_debut"))
            t_fin     = get_temps_id(conn, row.get("date_fin"))
            t_demande = get_temps_id(conn, row.get("date_demande"))
            conn.execute(text("""
                INSERT INTO fait_conge
                    (employe_id, temps_debut_id, temps_fin_id, temps_demande_id,
                     statut_id, type_conge, nb_jours, motif, approuve_par, source_json)
                VALUES
                    (:emp,:td,:tf,:tdm,:st,:tc,:nj,:motif,:app,:src::jsonb)
            """), {
                "emp": emp_id, "td": t_debut, "tf": t_fin, "tdm": t_demande,
                "st": statut_id, "tc": row.get("type_conge"),
                "nj": int(row.get("nb_jours", 0)),
                "motif": row.get("motif"), "app": row.get("approuve_par"),
                "src": json.dumps(row.get("source_json", {}), default=str)
            })
    log.info("  ✓ fait_conge chargée")

def upsert_prets(engine, df: pd.DataFrame):
    log.info(f"Chargement de {len(df)} prêts...")
    with engine.begin() as conn:
        for _, row in df.iterrows():
            emp_id = get_employe_id(conn, row["matricule"])
            if not emp_id:
                log.warning(f"  Employé inconnu : {row['matricule']}, prêt ignoré.")
                continue
            statut_id  = get_or_create_statut(conn, row["statut"], "PRET")
            t_demande  = get_temps_id(conn, row.get("date_demande"))
            t_appro    = get_temps_id(conn, row.get("date_approbation"))
            t_echeance = get_temps_id(conn, row.get("date_echeance"))
            conn.execute(text("""
                INSERT INTO fait_pret
                    (employe_id, temps_demande_id, temps_approbation_id, temps_echeance_id,
                     statut_id, montant_demande, montant_accorde, taux_applique,
                     duree_mois, mensualite, motif_refus, source_json)
                VALUES
                    (:emp,:td,:ta,:te,:st,:md,:ma,:tx,:dm,:mn,:mr,:src::jsonb)
            """), {
                "emp": emp_id, "td": t_demande, "ta": t_appro, "te": t_echeance,
                "st": statut_id,
                "md": float(row["montant_demande"]) if pd.notna(row.get("montant_demande")) else None,
                "ma": float(row["montant_accorde"]) if pd.notna(row.get("montant_accorde")) else None,
                "tx": float(row["taux_applique"])   if pd.notna(row.get("taux_applique"))   else None,
                "dm": int(row["duree_mois"])         if pd.notna(row.get("duree_mois"))      else None,
                "mn": float(row["mensualite"])       if pd.notna(row.get("mensualite"))      else None,
                "mr": row.get("motif_refus"),
                "src": json.dumps(row.get("source_json", {}), default=str)
            })
    log.info("  ✓ fait_pret chargée")

def upsert_reclamations(engine, df: pd.DataFrame):
    log.info(f"Chargement de {len(df)} réclamations...")
    with engine.begin() as conn:
        for _, row in df.iterrows():
            emp_id = get_employe_id(conn, row["matricule"])
            if not emp_id:
                log.warning(f"  Employé inconnu : {row['matricule']}, réclamation ignorée.")
                continue
            statut_id  = get_or_create_statut(conn, row["statut"], "RECLAMATION")
            t_creation = get_temps_id(conn, row.get("date_creation"))
            t_resol    = get_temps_id(conn, row.get("date_resolution"))
            # Catégorie
            cat_code = row.get("categorie", "Autre")
            cat = conn.execute(
                text("SELECT categorie_id FROM dim_categorie_reclamation WHERE code=:c"),
                {"c": cat_code}
            ).fetchone()
            if not cat:
                cat = conn.execute(
                    text("INSERT INTO dim_categorie_reclamation (code, libelle) VALUES (:c,:l) RETURNING categorie_id"),
                    {"c": cat_code, "l": cat_code}
                ).fetchone()
            cat_id = cat[0]
            conn.execute(text("""
                INSERT INTO fait_reclamation
                    (employe_id, categorie_id, temps_creation_id, temps_resolution_id,
                     statut_id, objet, description, delai_resolution_j,
                     satisfaction_score, traite_par, source_json)
                VALUES
                    (:emp,:cat,:tc,:tr,:st,:ob,:des,:del,:sat,:trait,:src::jsonb)
            """), {
                "emp": emp_id, "cat": cat_id, "tc": t_creation, "tr": t_resol,
                "st": statut_id, "ob": row.get("objet"), "des": row.get("description"),
                "del": int(row["delai_resolution_j"]) if pd.notna(row.get("delai_resolution_j")) else None,
                "sat": int(row["satisfaction_score"])  if pd.notna(row.get("satisfaction_score")) else None,
                "trait": row.get("traite_par"),
                "src": json.dumps(row.get("source_json", {}), default=str)
            })
    log.info("  ✓ fait_reclamation chargée")


# ─────────────────────────────────────────────
# ORCHESTRATEUR PRINCIPAL
# ─────────────────────────────────────────────

def run():
    debut = datetime.now()
    log.info("╔══════════════════════════════════╗")
    log.info("║   ETL BHCI — Démarrage           ║")
    log.info("╚══════════════════════════════════╝")

    # 1. Extract
    employes, conges, prets, reclamations = extract()

    # 2. Transform
    employes_t      = transform_employes(employes)
    conges_t        = transform_conges(conges)
    prets_t         = transform_prets(prets)
    reclamations_t  = transform_reclamations(reclamations)

    # 3. Load
    engine = get_engine()
    upsert_employes(engine, employes_t)
    upsert_conges(engine, conges_t)
    upsert_prets(engine, prets_t)
    upsert_reclamations(engine, reclamations_t)

    duree = (datetime.now() - debut).seconds
    log.info(f"╔══════════════════════════════════╗")
    log.info(f"║   ETL terminé en {duree}s            ║")
    log.info(f"╚══════════════════════════════════╝")

if __name__ == "__main__":
    run()
