import os, sqlite3
# Données hors du dossier de version : elles survivent aux mises à jour
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "donnees")
DB = os.path.join(DATA, "carnet.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
 password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN('lecture','soignant','admin')),
 active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS patients(id INTEGER PRIMARY KEY, code_dossier TEXT UNIQUE NOT NULL,
 nom TEXT NOT NULL, prenom TEXT NOT NULL, date_naissance TEXT, sexe TEXT, groupe_sanguin TEXT, telephone TEXT);
CREATE TABLE IF NOT EXISTS allergies(id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id),
 substance TEXT NOT NULL, severite TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS consultations(id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id),
 date_acte TEXT NOT NULL, motif TEXT NOT NULL, constantes TEXT, diagnostic TEXT, prescription TEXT,
 auteur_id INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS vaccins(id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id),
 vaccin TEXT NOT NULL, dose TEXT, date_admin TEXT NOT NULL, lot TEXT, prochain_rappel TEXT);
CREATE TABLE IF NOT EXISTS antecedents(id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id),
 type TEXT NOT NULL, libelle TEXT NOT NULL, notes TEXT, actif INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS constantes(id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id),
 date_acte TEXT NOT NULL, ta_sys TEXT, ta_dia TEXT, fc TEXT, temperature TEXT, spo2 TEXT, poids TEXT, taille TEXT,
 auteur_id INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY, user_id INTEGER, action TEXT, cible TEXT,
 timestamp TEXT DEFAULT CURRENT_TIMESTAMP);
"""

def connect():
    os.makedirs(DATA, exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c

def query(sql, args=()):
    c = connect()
    try:
        with c:
            cur = c.execute(sql, args)
            return cur.fetchall() if cur.description else cur.lastrowid
    finally:
        c.close()

def init():
    from champs import NOMS
    c = connect(); c.executescript(SCHEMA)
    c.execute("CREATE TABLE IF NOT EXISTS photos(patient_id INTEGER PRIMARY KEY REFERENCES patients(id), data BLOB, mime TEXT)")
    voulu = {"patients": NOMS + ["hopital", "code_acces"], "consultations": ["hopital"], "audit_log": ["motif", "details", "hopital", "agent"], "users": ["hopital", "fonction", "autorite"]}
    manque = [(t, n) for t, noms in voulu.items() for n in noms
              if n not in [r["name"] for r in c.execute("PRAGMA table_info(%s)" % t)]]
    if manque:  # copie de sécurité avant de modifier la structure
        os.makedirs(os.path.join(DATA, "sauvegardes"), exist_ok=True)
        copie = sqlite3.connect(os.path.join(DATA, "sauvegardes", "avant_v1.8.0.db"))
        c.backup(copie); copie.close()
        for t, n in manque:
            c.execute("ALTER TABLE %s ADD COLUMN %s TEXT" % (t, n))
        c.commit()
    for t in ("users", "patients"):
        c.execute("UPDATE %s SET hopital='Hôpital principal' WHERE hopital IS NULL" % t)
    c.commit(); c.close()
