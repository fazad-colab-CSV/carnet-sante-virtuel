import db
from champs import NOMS

def creer():
    n = 0
    for i, (nom, prenom, naissance, sexe, gs, kg) in enumerate([
            ("Test", "Amina", "1990-03-12", "F", "O+", "64"),
            ("Test", "Karim", "1975-11-02", "M", "A-", "82"),
            ("Test", "Lina", "2021-06-20", "F", "B+", "17")], 1):
        code = "FICT-%03d" % i
        if db.query("SELECT 1 FROM patients WHERE code_dossier=?", (code,)):
            continue
        pid = db.query("""INSERT INTO patients(code_dossier,nom,prenom,date_naissance,sexe,groupe_sanguin,matricule,
            origine,lieu_naissance,urgence_nom,urgence_tel) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (code, nom, prenom, naissance, sexe, gs, "M-" + code, "Origine fictive", "Ville fictive", "Contact fictif", "0000000000"))
        db.query("INSERT INTO constantes(patient_id,date_acte,poids) VALUES(?,?,?)", (pid, "2026-12-01", kg))
        db.query("INSERT INTO consultations(patient_id,date_acte,motif,hopital) VALUES(?,?,?,?)", (pid, "2026-12-01", "Contrôle (test)", "Hôpital fictif"))
        if i == 1:
            db.query("INSERT INTO allergies(patient_id,substance,severite) VALUES(?,?,?)", (pid, "Pénicilline", "sévère"))
        if i == 2:
            db.query("INSERT INTO antecedents(patient_id,type,libelle) VALUES(?,?,?)", (pid, "Traitement en cours", "Traitement fictif pour test"))
        n += 1
    from auth import hacher
    db.query("UPDATE patients SET code_acces=? WHERE code_dossier LIKE 'FICT-%'", (hacher("246810"),))
    return n
