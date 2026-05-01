-- ============================================================
-- DATA WAREHOUSE BHCI — Schéma en étoile
-- À exécuter dans Supabase > SQL Editor
-- ============================================================

-- ─────────────────────────────────────────────
-- DIMENSIONS (tables de référence)
-- ─────────────────────────────────────────────

-- Dimension Employé (source : GAP)
CREATE TABLE IF NOT EXISTS dim_employe (
    employe_id      SERIAL PRIMARY KEY,
    matricule       VARCHAR(20)  UNIQUE NOT NULL,
    nom             VARCHAR(100) NOT NULL,
    prenom          VARCHAR(100) NOT NULL,
    date_naissance  DATE,
    sexe            VARCHAR(1),            -- M / F
    poste           VARCHAR(100),
    direction       VARCHAR(100),
    service         VARCHAR(100),
    date_embauche   DATE,
    statut          VARCHAR(50),           -- Actif, Suspendu, Retraité
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);

-- Dimension Temps
CREATE TABLE IF NOT EXISTS dim_temps (
    temps_id    SERIAL PRIMARY KEY,
    date_val    DATE UNIQUE NOT NULL,
    jour        INTEGER,
    mois        INTEGER,
    trimestre   INTEGER,
    annee       INTEGER,
    nom_mois    VARCHAR(20),
    nom_jour    VARCHAR(20),
    est_weekend BOOLEAN DEFAULT FALSE
);

-- Dimension Statut (états transversaux)
CREATE TABLE IF NOT EXISTS dim_statut (
    statut_id   SERIAL PRIMARY KEY,
    code        VARCHAR(50) UNIQUE NOT NULL,
    libelle     VARCHAR(100) NOT NULL,
    domaine     VARCHAR(50)   -- 'CONGE', 'PRET', 'RECLAMATION'
);

-- Dimension Type de Prêt (source : PPO)
CREATE TABLE IF NOT EXISTS dim_type_pret (
    type_pret_id SERIAL PRIMARY KEY,
    code         VARCHAR(50)  UNIQUE NOT NULL,
    libelle      VARCHAR(100) NOT NULL,
    taux_nominal NUMERIC(5,2),
    duree_max_mois INTEGER
);

-- Dimension Catégorie Réclamation
CREATE TABLE IF NOT EXISTS dim_categorie_reclamation (
    categorie_id SERIAL PRIMARY KEY,
    code         VARCHAR(50)  UNIQUE NOT NULL,
    libelle      VARCHAR(150) NOT NULL,
    priorite     INTEGER DEFAULT 2   -- 1=haute 2=normale 3=basse
);

-- ─────────────────────────────────────────────
-- TABLES DE FAITS
-- ─────────────────────────────────────────────

-- Fait Congé (source : GAP)
CREATE TABLE IF NOT EXISTS fait_conge (
    conge_id          SERIAL PRIMARY KEY,
    employe_id        INTEGER REFERENCES dim_employe(employe_id),
    temps_debut_id    INTEGER REFERENCES dim_temps(temps_id),
    temps_fin_id      INTEGER REFERENCES dim_temps(temps_id),
    temps_demande_id  INTEGER REFERENCES dim_temps(temps_id),
    statut_id         INTEGER REFERENCES dim_statut(statut_id),
    type_conge        VARCHAR(50),         -- Annuel, Maladie, Maternité, etc.
    nb_jours          INTEGER,
    motif             TEXT,
    approuve_par      VARCHAR(100),
    date_approbation  DATE,
    source_json       JSONB                -- données brutes d'origine
);

-- Fait Prêt PPO (source : PPO Workflow)
CREATE TABLE IF NOT EXISTS fait_pret (
    pret_id              SERIAL PRIMARY KEY,
    employe_id           INTEGER REFERENCES dim_employe(employe_id),
    type_pret_id         INTEGER REFERENCES dim_type_pret(type_pret_id),
    temps_demande_id     INTEGER REFERENCES dim_temps(temps_id),
    temps_approbation_id INTEGER REFERENCES dim_temps(temps_id),
    temps_echeance_id    INTEGER REFERENCES dim_temps(temps_id),
    statut_id            INTEGER REFERENCES dim_statut(statut_id),
    montant_demande      NUMERIC(15,2),
    montant_accorde      NUMERIC(15,2),
    taux_applique        NUMERIC(5,2),
    duree_mois           INTEGER,
    mensualite           NUMERIC(12,2),
    motif_refus          TEXT,
    source_json          JSONB
);

-- Fait Réclamation (source : Réclamation)
CREATE TABLE IF NOT EXISTS fait_reclamation (
    reclamation_id      SERIAL PRIMARY KEY,
    employe_id          INTEGER REFERENCES dim_employe(employe_id),
    categorie_id        INTEGER REFERENCES dim_categorie_reclamation(categorie_id),
    temps_creation_id   INTEGER REFERENCES dim_temps(temps_id),
    temps_resolution_id INTEGER REFERENCES dim_temps(temps_id),
    statut_id           INTEGER REFERENCES dim_statut(statut_id),
    objet               VARCHAR(255),
    description         TEXT,
    delai_resolution_j  INTEGER,           -- nb jours pour résoudre
    satisfaction_score  INTEGER,           -- note 1-5 si évaluée
    traite_par          VARCHAR(100),
    source_json         JSONB
);

-- ─────────────────────────────────────────────
-- TABLE MÉTADONNÉES (contexte pour le LLM)
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS dwh_metadata (
    meta_id         SERIAL PRIMARY KEY,
    nom_table       VARCHAR(100) NOT NULL,
    nom_colonne     VARCHAR(100) NOT NULL,
    type_donnee     VARCHAR(50),
    description_fr  TEXT NOT NULL,   -- description en français pour le LLM
    exemple_valeur  VARCHAR(200),
    est_jointure    BOOLEAN DEFAULT FALSE,
    table_cible     VARCHAR(100)     -- si est_jointure = TRUE
);

-- Insertion des métadonnées descriptives
INSERT INTO dwh_metadata (nom_table, nom_colonne, type_donnee, description_fr, exemple_valeur) VALUES
('dim_employe',  'matricule',      'VARCHAR',  'Numéro unique identifiant un employé de la BHCI', 'EMP-0042'),
('dim_employe',  'nom',            'VARCHAR',  'Nom de famille de l''employé', 'KONAN'),
('dim_employe',  'prenom',         'VARCHAR',  'Prénom de l''employé', 'Aya'),
('dim_employe',  'poste',          'VARCHAR',  'Intitulé du poste occupé', 'Chargé de clientèle'),
('dim_employe',  'direction',      'VARCHAR',  'Direction ou département de l''employé', 'Direction des Risques'),
('dim_employe',  'date_embauche',  'DATE',     'Date à laquelle l''employé a rejoint la BHCI', '2020-03-15'),
('dim_employe',  'statut',         'VARCHAR',  'État actuel de l''employé : Actif, Suspendu ou Retraité', 'Actif'),
('fait_conge',   'type_conge',     'VARCHAR',  'Catégorie du congé demandé', 'Congé annuel'),
('fait_conge',   'nb_jours',       'INTEGER',  'Nombre de jours ouvrables de congé demandés', '5'),
('fait_conge',   'statut_id',      'FK',       'État du congé : En attente, Approuvé ou Refusé', NULL),
('fait_pret',    'montant_demande','NUMERIC',  'Montant en FCFA demandé par l''employé pour le prêt', '2500000'),
('fait_pret',    'montant_accorde','NUMERIC',  'Montant en FCFA effectivement accordé après étude', '2000000'),
('fait_pret',    'duree_mois',     'INTEGER',  'Durée de remboursement du prêt en mois', '24'),
('fait_pret',    'mensualite',     'NUMERIC',  'Montant mensuel de remboursement en FCFA', '95000'),
('fait_reclamation', 'objet',      'VARCHAR',  'Titre court résumant la réclamation de l''employé', 'Erreur sur bulletin de salaire'),
('fait_reclamation', 'delai_resolution_j', 'INTEGER', 'Nombre de jours entre la création et la résolution de la réclamation', '3'),
('fait_reclamation', 'satisfaction_score', 'INTEGER', 'Note de satisfaction donnée par l''employé après résolution (1 à 5)', '4'),
('dim_temps',    'annee',          'INTEGER',  'Année calendaire', '2024'),
('dim_temps',    'mois',           'INTEGER',  'Mois de l''année (1 à 12)', '3'),
('dim_temps',    'trimestre',      'INTEGER',  'Trimestre (1 à 4)', '1');

-- ─────────────────────────────────────────────
-- INDEX (pour accélérer les requêtes analytiques)
-- ─────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_fait_conge_employe   ON fait_conge(employe_id);
CREATE INDEX IF NOT EXISTS idx_fait_conge_temps     ON fait_conge(temps_debut_id);
CREATE INDEX IF NOT EXISTS idx_fait_pret_employe    ON fait_pret(employe_id);
CREATE INDEX IF NOT EXISTS idx_fait_pret_statut     ON fait_pret(statut_id);
CREATE INDEX IF NOT EXISTS idx_fait_rec_employe     ON fait_reclamation(employe_id);
CREATE INDEX IF NOT EXISTS idx_fait_rec_categorie   ON fait_reclamation(categorie_id);
CREATE INDEX IF NOT EXISTS idx_dim_temps_date       ON dim_temps(date_val);
CREATE INDEX IF NOT EXISTS idx_dim_temps_annee_mois ON dim_temps(annee, mois);

-- Peupler dim_temps pour 2020-2030
INSERT INTO dim_temps (date_val, jour, mois, trimestre, annee, nom_mois, nom_jour, est_weekend)
SELECT
    d::date,
    EXTRACT(DAY FROM d),
    EXTRACT(MONTH FROM d),
    EXTRACT(QUARTER FROM d),
    EXTRACT(YEAR FROM d),
    TO_CHAR(d, 'TMMonth'),
    TO_CHAR(d, 'TMDay'),
    EXTRACT(DOW FROM d) IN (0, 6)
FROM generate_series('2020-01-01'::date, '2030-12-31'::date, '1 day') d
ON CONFLICT (date_val) DO NOTHING;
