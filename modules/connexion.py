from flask import Blueprint, request, session, redirect, render_template, flash
import db
from flask import g
from auth import journal
from auth import hacher, check_password_hash

bp = Blueprint("connexion", __name__)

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
        db.query("UPDATE users SET hopital='Hôpital principal' WHERE hopital IS NULL")
        u = db.query("SELECT * FROM users WHERE username=? AND active=1", (nom,))
        if u and check_password_hash(u[0]["password_hash"], mdp):
            session.clear(); session["uid"] = u[0]["id"]
            g.user = u[0]; journal("connexion", nom)
            return redirect("/")
        flash("Identifiant ou mot de passe incorrect.")
    return render_template("login.html", premier=premier)

@bp.post("/deconnexion")
def deconnexion():
    session.clear()
    return redirect("/connexion")

