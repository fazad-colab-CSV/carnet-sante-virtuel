import os, sqlite3, datetime
from flask import request, abort, g, Blueprint, request, redirect, render_template, flash
import db
from auth import role, journal, hacher, NIVEAU
from modules import fictifs

EXT = "/storage/emulated/0/Download/CarnetSante"

def externes():
    try:
        res = []
        for f in sorted(os.listdir(EXT), reverse=True)[:10]:
            if not f.endswith(".db"): continue
            st = os.stat(os.path.join(EXT, f))
            c = sqlite3.connect(os.path.join(EXT, f))
            try: etat = c.execute("PRAGMA quick_check").fetchone()[0]
            except sqlite3.Error: etat = "illisible"
            finally: c.close()
            res.append(dict(nom=f, taille=round(st.st_size / 1024, 1), etat=etat,
                            date=datetime.datetime.fromtimestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M")))
        return res
    except OSError:
        return []

bp = Blueprint("admin", __name__)

@bp.route("/admin", methods=["GET", "POST"])
@role("admin")
def admin():
    if request.method == "POST":
        if request.form["action"] != "compte" and g.user["id"] != 1: abort(403)
        if request.form["action"] == "fictifs":
            n = fictifs.creer()
            db.query("UPDATE patients SET hopital=? WHERE hopital IS NULL", (g.user["hopital"],))
            journal("patients fictifs", n); flash("%d patient(s) fictif(s) créé(s)." % n)
        elif request.form["action"] == "externe":
            try:
                os.makedirs(EXT, exist_ok=True)
                nom = "carnet_%s.db" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                src, dst = db.connect(), sqlite3.connect(os.path.join(EXT, nom))
                src.backup(dst); src.close(); dst.close()
                journal("sauvegarde externe", nom); flash("Copié dans Download/CarnetSante : " + nom)
            except (OSError, sqlite3.Error):
                flash("Échec : autorisez Pydroid 3 à accéder au stockage dans les réglages Android.")
        elif request.form["action"] == "sauvegarde":
            dossier_s = os.path.join(db.DATA, "sauvegardes")
            os.makedirs(dossier_s, exist_ok=True)
            nom = "carnet_%s.db" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            src, dst = db.connect(), sqlite3.connect(os.path.join(dossier_s, nom))
            src.backup(dst); src.close(); dst.close()
            journal("sauvegarde", nom); flash("Sauvegarde créée : " + nom)
        else:
            u, m, r = request.form["username"].strip(), request.form["password"], request.form["role"]
            if not u or len(m) < 8 or r not in NIVEAU:
                flash("Identifiant requis et mot de passe de 8 caractères minimum.")
            else:
                try:
                    h = (g.user["id"] == 1 and request.form.get("hopital", "").strip()) or g.user["hopital"]
                    db.query("INSERT INTO users(username,password_hash,role,hopital,fonction,autorite) VALUES(?,?,?,?,?,?)", (u, hacher(m), r, h, request.form.get("fonction"), "1" if g.user["id"] == 1 and request.form.get("autorite") else None))
                    journal("creation compte", u); flash("Compte créé.")
                except sqlite3.IntegrityError:
                    flash("Cet identifiant existe déjà.")
        return redirect("/admin")
    rep = os.path.join(db.DATA, "sauvegardes")
    fichiers = sorted(f for f in os.listdir(rep) if f.endswith(".db")) if os.path.isdir(rep) else []
    derniere = None
    if fichiers:
        st = os.stat(os.path.join(rep, fichiers[-1]))
        derniere = dict(nom=fichiers[-1], taille=round(st.st_size / 1024, 1),
                        date=datetime.datetime.fromtimestamp(st.st_mtime).strftime("%d/%m/%Y à %H:%M:%S"))
    return render_template("admin.html", externes=externes(), derniere=derniere, users=db.query("SELECT username, role, hopital, fonction FROM users WHERE ?=1 OR hopital=?", (g.user["id"], g.user["hopital"])))


@bp.route("/journal")
@bp.route("/journal/complet", endpoint="complet")
@role("admin")
def voir_journal():
    complet = request.path.endswith("complet")
    page = max(request.args.get("page", 1, type=int), 1) if complet else 1
    lignes = db.query("""SELECT datetime(l.timestamp,'localtime') AS quand, u.username, l.* FROM audit_log l
        LEFT JOIN users u ON u.id=l.user_id WHERE ?=1 OR l.hopital=? ORDER BY l.id DESC LIMIT 500 OFFSET ?""",
        (g.user["id"], g.user["hopital"], (page - 1) * 500))
    return render_template("journal.html", lignes=lignes, complet=complet, page=page,
                           titre="Historique complet" if complet else "Journal")
