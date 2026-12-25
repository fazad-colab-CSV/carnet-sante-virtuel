import secrets
from functools import wraps
from flask import session, redirect, request, abort, g
from werkzeug.security import generate_password_hash, check_password_hash
from db import query

NIVEAU = {"lecture": 1, "soignant": 2, "admin": 3}

def hacher(mdp):
    return generate_password_hash(mdp, method="pbkdf2:sha256")

def jeton():
    session.setdefault("csrf", secrets.token_hex(16))
    return session["csrf"]

def role(minimum="lecture"):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            u = query("SELECT * FROM users WHERE id=? AND active=1", (session.get("uid"),))
            if not u:
                return redirect("/connexion")
            g.user = u[0]
            if NIVEAU[g.user["role"]] < NIVEAU[minimum]:
                abort(403)
            return f(*a, **k)
        return w
    return deco

def journal(action, cible, motif="", details=""):
    agent = "%s (%s)" % (g.user["username"], g.user["fonction"] or g.user["role"])
    query("INSERT INTO audit_log(user_id,action,cible,motif,details,hopital,agent) VALUES(?,?,?,?,?,?,?)",
          (g.user["id"], action, str(cible), motif, details, g.user["hopital"], agent))
