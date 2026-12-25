import os, secrets, datetime
from flask import Flask, request, session, abort, g
import db
from auth import jeton
from modules import connexion, patients, admin

VERSION = "1.9.0"
db.init()
app = Flask(__name__)
cle = os.path.join(db.DATA, "secret.key")
if not os.path.exists(cle):
    with open(cle, "w") as f: f.write(secrets.token_hex(32))
with open(cle) as f: app.secret_key = f.read()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
app.jinja_env.globals.update(csrf=jeton, VERSION=VERSION)

@app.template_filter("fr")
def fr(d):
    return "/".join(reversed(d.split("-"))) if d else "—"

@app.template_filter("age")
def age(d):
    try: n = datetime.date.fromisoformat(d)
    except (TypeError, ValueError): return "âge inconnu"
    j = datetime.date.today()
    mois = (j.year - n.year) * 12 + j.month - n.month - (j.day < n.day)
    return "%d ans" % (mois // 12) if mois >= 24 else "%d mois" % mois

app.config["MAX_CONTENT_LENGTH"] = 3 * 1024 * 1024

@app.context_processor
def nombre_alertes():
    u = g.get("user")
    if not u or not u["autorite"]: return {}
    return dict(nb_alertes=db.query("""SELECT COUNT(*) AS n FROM audit_log l WHERE l.action='acces urgence' AND NOT EXISTS
        (SELECT 1 FROM audit_log v WHERE v.action='alerte examinee' AND v.cible=CAST(l.id AS TEXT))""")[0]["n"])

@app.before_request
def verifier_csrf():
    if request.method == "POST" and request.form.get("csrf") != session.get("csrf"):
        abort(400)

def inserer(table, champs, **plus):
    d = {c: request.form.get(c, "").strip() for c in champs}
    d.update(plus)
    return db.query("INSERT INTO %s(%s) VALUES(%s)" % (table, ",".join(d), ",".join("?" * len(d))), tuple(d.values()))

for module in (connexion, patients, admin):
    app.register_blueprint(module.bp)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
