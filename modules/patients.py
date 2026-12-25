import sqlite3, datetime, time
from flask import session, Response, Blueprint, request, redirect, render_template, abort, g, flash
import db
from auth import role, journal, NIVEAU, hacher, check_password_hash
from champs import CHAMPS, NOMS

bp = Blueprint("patients", __name__)

def inserer(table, champs, **plus):
    d = {c: request.form.get(c, "").strip() for c in champs}
    d.update(plus)
    return db.query("INSERT INTO %s(%s) VALUES(%s)" % (table, ",".join(d), ",".join("?" * len(d))), tuple(d.values()))

@bp.route("/connexion", methods=["GET", "POST"])
def connexion():
    premier = not db.query("SELECT 1 FROM users")
    if request.method == "POST":
        nom, mdp = request.form["username"].strip(), request.form["password"]
        if premier:
            if not nom or len(mdp) < 8:
                flash("Identifiant requis et mot de passe de 8 caractères minimum.")
                return redirect("/connexion")
            db.query("INSERT INTO users(username,password_hash,role) VALUES(?,?,'admin')", (nom, hacher(mdp)))
        u = db.query("SELECT * FROM users WHERE username=? AND active=1", (nom,))
        if u and check_password_hash(u[0]["password_hash"], mdp):
            session.clear(); session["uid"] = u[0]["id"]
            return redirect("/")
        flash("Identifiant ou mot de passe incorrect.")
    return render_template("login.html", premier=premier)

@bp.post("/deconnexion")
def deconnexion():
    session.clear()
    return redirect("/connexion")

@bp.route("/", methods=["GET", "POST"])
@role()
def patients():
    if request.method == "POST":
        if NIVEAU[g.user["role"]] < 2: abort(403)
        mat = request.form.get("matricule", "").strip()
        code = request.form.get("code", "")
        if len(code) != 6 or not code.isdigit():
            flash("Le patient doit choisir un code secret de 6 chiffres.")
            return redirect("/nouveau")
        if not mat or db.query("SELECT 1 FROM patients WHERE matricule=?", (mat,)):
            flash("Matricule obligatoire et unique.")
            return redirect("/nouveau")
        try:
            pid = inserer("patients", ["code_dossier"] + NOMS, hopital=g.user["hopital"], code_acces=hacher(code))
        except sqlite3.IntegrityError:
            flash("Ce code dossier existe déjà.")
            return redirect("/")
        photo(pid)
        journal("creation patient", pid)
        autoriser(pid)
        return redirect("/patient/%d" % pid)
    return render_template("patients.html", champs=CHAMPS, patients=db.query("SELECT *, EXISTS(SELECT 1 FROM allergies a WHERE a.patient_id=patients.id AND a.severite='sévère') AS grave FROM patients WHERE hopital=? ORDER BY nom, prenom", (g.user["hopital"],)))

def dossier_de(pid):
    p = db.query("SELECT * FROM patients WHERE id=?", (pid,))
    if not p: abort(404)
    liste = lambda t, tri: db.query("SELECT * FROM %s WHERE patient_id=? ORDER BY %s DESC" % (t, tri), (pid,))
    return dict(p=p[0], champs=CHAMPS, a_photo=db.query("SELECT 1 FROM photos WHERE patient_id=?", (pid,)), allergies=liste("allergies", "severite='sévère'"),
                actes=liste("consultations", "date_acte"), vaccins=liste("vaccins", "date_admin"),
                antecedents=liste("antecedents", "actif DESC, id"), mesures=liste("constantes", "date_acte DESC, id"))

@bp.route("/patient/<int:pid>")
@role()
def dossier(pid):
    d = dossier_de(pid); journal("ouverture dossier", pid)
    return render_template("dossier.html", **d)

@bp.route("/patient/<int:pid>/resume")
@role()
def resume(pid):
    d = dossier_de(pid); cats = [("identite", "Identité"), ("allergies", "Allergies"), ("antecedents", "Antécédents"), ("constantes", "Constantes"), ("consultations", "Consultations"), ("vaccins", "Vaccins")]
    choix = request.args.getlist("c") or [k for k, t in cats]
    d.update(categories=cats, choix=choix)
    journal("export PDF", pid, details=", ".join(choix))
    return render_template("resume.html", edition=datetime.datetime.now().strftime("%d/%m/%Y à %H:%M"), **d)

AJOUTS = {"allergies": ["substance", "severite", "notes"],
          "consultations": ["date_acte", "hopital", "motif", "constantes", "diagnostic", "prescription"],
          "vaccins": ["vaccin", "dose", "date_admin", "lot", "prochain_rappel"],
          "antecedents": ["type", "libelle", "notes"],
          "constantes": ["date_acte", "ta_sys", "ta_dia", "fc", "temperature", "spo2", "poids", "taille"]}

@bp.post("/patient/<int:pid>/<table>")
@role("soignant")
def ajouter(pid, table):
    if table not in AJOUTS: abort(404)
    plus = {"patient_id": pid}
    if table in ("consultations", "constantes"): plus["auteur_id"] = g.user["id"]
    if table == "consultations": plus["hopital"] = g.user["hopital"]
    inserer(table, AJOUTS[table], **plus)
    journal("ajout " + table, pid, details=" ; ".join("%s : %s" % (n, request.form[n]) for n in AJOUTS[table] if request.form.get(n)))
    return redirect("/patient/%d#%s" % (pid, table))

@bp.post("/patient/<int:pid>/antecedents/<int:aid>/terminer")
@role("soignant")
def terminer(pid, aid):
    motif = request.form.get("motif", "").strip()
    if not motif: abort(400)
    db.query("UPDATE antecedents SET actif=0 WHERE id=? AND patient_id=?", (aid, pid))
    journal("fin antecedent ou traitement %d" % aid, pid, motif)
    return redirect("/patient/%d#antecedents" % pid)


def photo(pid):
    f = request.files.get("photo")
    if not f or not f.filename: return False
    data = f.read(2 * 1024 * 1024 + 1)
    mime = "image/jpeg" if data[:3] == b"\xff\xd8\xff" else "image/png" if data[:4] == b"\x89PNG" else None
    if not mime or len(data) > 2 * 1024 * 1024:
        flash("Photo refusée : JPG ou PNG de 2 Mo maximum.")
        return False
    db.query("INSERT OR REPLACE INTO photos VALUES(?,?,?)", (pid, data, mime))
    return True

@bp.route("/patient/<int:pid>/photo")
@role()
def voir_photo(pid):
    r = db.query("SELECT data, mime FROM photos WHERE patient_id=?", (pid,))
    if not r: abort(404)
    return Response(r[0]["data"], mimetype=r[0]["mime"])

@bp.post("/patient/<int:pid>/modifier")
@role("soignant")
def modifier(pid):
    p = dossier_de(pid)["p"]
    motif = request.form.get("motif", "").strip()
    if not motif: abort(400)
    neuf = {n: request.form.get(n, "").strip() for n in NOMS}
    diff = {n: v for n, v in neuf.items() if v != (p[n] or "")}
    mat = diff.get("matricule")
    if mat is not None and (not mat or db.query("SELECT 1 FROM patients WHERE matricule=? AND id<>?", (mat, pid))):
        flash("Matricule obligatoire et unique.")
        return redirect("/patient/%d#identite" % pid)
    if diff:
        db.query("UPDATE patients SET %s WHERE id=?" % ",".join(n + "=?" for n in diff), tuple(diff.values()) + (pid,))
    details = ["%s : %s -> %s" % (n, p[n] or "vide", v or "vide") for n, v in diff.items()]
    if photo(pid): details.append("photo remplacée")
    if details: journal("modification patient", pid, motif, " ; ".join(details))
    return redirect("/patient/%d#identite" % pid)

def autoriser(pid):
    acces = {k: v for k, v in session.get("acces", {}).items() if v > time.time()}
    acces[str(pid)] = time.time() + 1800
    session["acces"] = acces

@bp.before_request
def garde():
    pid = (request.view_args or {}).get("pid")
    if pid is None or not session.get("uid"): return
    if session.get("acces", {}).get(str(pid), 0) <= time.time():
        return redirect("/recherche")

@bp.after_request
def sans_cache(reponse):
    reponse.headers["Cache-Control"] = "no-store"
    return reponse

@bp.route("/nouveau")
@role("soignant")
def nouveau():
    return render_template("nouveau.html", champs=CHAMPS)

@bp.route("/recherche", methods=["GET", "POST"])
@role()
def recherche():
    vers = request.values.get("vers", "")
    if request.method == "POST":
        r = db.query("SELECT id, code_acces FROM patients WHERE matricule=?", (request.form["matricule"].strip(),))
        pid = r[0]["id"] if r else "-"
        code, motif = request.form.get("code", ""), request.form.get("motif", "").strip()
        essais = db.query("""SELECT COUNT(*) AS n FROM audit_log WHERE action='acces refuse'
            AND (cible=? OR user_id=?) AND timestamp > datetime('now','-15 minutes')""", (str(pid), g.user["id"]))[0]["n"]
        par_code = bool(essais < 5 and r and code and r[0]["code_acces"] and check_password_hash(r[0]["code_acces"], code))
        par_autorite = bool(r and g.user["autorite"] and motif)
        if par_code or par_autorite:
            autoriser(pid)
            journal("acces par code patient" if par_code else "acces par autorite de sante", pid, motif)
            return redirect("/patient/%d%s" % (pid, "/resume" if vers == "export" else ""))
        journal("acces refuse", pid)
        flash("Accès refusé. Après 5 échecs, attendez 15 minutes.")
    return render_template("recherche.html", vers=vers)

@bp.post("/patient/<int:pid>/code")
@role()
def changer_code(pid):
    code, motif = request.form.get("code", ""), request.form.get("motif", "").strip()
    if not g.user["autorite"]: abort(403)
    if len(code) != 6 or not code.isdigit() or not motif:
        flash("Code de 6 chiffres et motif obligatoires.")
    else:
        db.query("UPDATE patients SET code_acces=? WHERE id=?", (hacher(code), pid))
        journal("code patient redefini", pid, motif); flash("Code du patient enregistré.")
    return redirect("/patient/%d" % pid)

@bp.route("/urgence", methods=["GET", "POST"])
@role("soignant")
def urgence():
    infos = {}
    if request.method == "POST":
        mat, motif = request.form.get("matricule", "").strip(), request.form.get("motif", "").strip()
        n = db.query("""SELECT COUNT(*) AS n FROM audit_log WHERE user_id=? AND action IN ('acces urgence','urgence refusee')
            AND timestamp > datetime('now','-1 hour')""", (g.user["id"],))[0]["n"]
        r = db.query("SELECT * FROM patients WHERE matricule=?", (mat,))
        if n >= 10:
            flash("Limite de 10 accès d’urgence par heure atteinte. Contactez l’autorité de santé.")
        elif not r or len(motif) < 10:
            journal("urgence refusee", r[0]["id"] if r else "-", motif)
            flash("Matricule introuvable ou motif trop court (10 caractères minimum).")
        else:
            pid = r[0]["id"]
            journal("acces urgence", pid, motif)
            infos = dict(p=r[0], allergies=db.query("SELECT * FROM allergies WHERE patient_id=?", (pid,)),
                traitements=db.query("SELECT * FROM antecedents WHERE patient_id=? AND actif=1 AND type='Traitement en cours'", (pid,)))
    return render_template("urgence.html", **infos)

@bp.route("/alertes", methods=["GET", "POST"])
@role()
def alertes():
    if not g.user["autorite"]: abort(403)
    if request.method == "POST":
        journal("alerte examinee", request.form["id"])
        return redirect("/alertes")
    return render_template("alertes.html", lignes=db.query("""SELECT l.*, datetime(l.timestamp,'localtime') AS quand,
        EXISTS(SELECT 1 FROM audit_log v WHERE v.action='alerte examinee' AND v.cible=CAST(l.id AS TEXT)) AS vue
        FROM audit_log l WHERE l.action='acces urgence' ORDER BY l.id DESC LIMIT 200"""))
