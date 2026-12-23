import os, sqlite3
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-development-key")
DB = os.path.join(app.root_path, "database.db")

def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL)")
        c.execute("""CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            name TEXT NOT NULL, description TEXT NOT NULL, location TEXT NOT NULL,
            contact TEXT NOT NULL, item_type TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id))""")

def required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return fn(*a, **kw)
    return wrapper

@app.route("/")
def index():
    return redirect(url_for("dashboard" if session.get("user_id") else "login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        u, p = request.form.get("username", "").strip(), request.form.get("password", "")
        if len(u) < 3 or len(p) < 6:
            flash("Username must be at least 3 characters and password at least 6.", "danger")
        else:
            try:
                with db() as c:
                    c.execute("INSERT INTO users(username,password_hash) VALUES(?,?)", (u, generate_password_hash(p)))
                flash("Account created. Please log in.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("Username already exists.", "danger")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        with db() as c:
            user = c.execute("SELECT * FROM users WHERE username=?", (request.form.get("username","").strip(),)).fetchone()
        if user and check_password_hash(user["password_hash"], request.form.get("password","")):
            session.clear()
            session["user_id"], session["username"] = user["id"], user["username"]
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@required
def dashboard():
    q = request.args.get("q", "").strip()
    kind = request.args.get("type", "")
    sql = "SELECT items.*, users.username FROM items JOIN users ON users.id=items.user_id WHERE 1=1"
    args = []
    if q:
        sql += " AND (name LIKE ? OR description LIKE ? OR location LIKE ?)"
        args += [f"%{q}%"] * 3
    if kind in ("Lost", "Found"):
        sql += " AND item_type=?"
        args.append(kind)
    sql += " ORDER BY created_at DESC"
    with db() as c:
        items = c.execute(sql, args).fetchall()
        totals = c.execute("SELECT SUM(item_type='Lost') lost, SUM(item_type='Found') found FROM items").fetchone()
    return render_template("dashboard.html", items=items, totals=totals, q=q, selected_type=kind)

@app.route("/report/<kind>", methods=["GET", "POST"])
@required
def report(kind):
    if kind not in ("lost", "found"):
        return redirect(url_for("dashboard"))
    label = kind.capitalize()
    if request.method == "POST":
        vals = [request.form.get(k, "").strip() for k in ("name","description","location","contact")]
        if not all(vals):
            flash("Please complete every field.", "danger")
        else:
            with db() as c:
                c.execute("INSERT INTO items(user_id,name,description,location,contact,item_type) VALUES(?,?,?,?,?,?)",
                          (session["user_id"], *vals, label))
            flash(label + " item reported.", "success")
            return redirect(url_for("dashboard"))
    return render_template("report.html", item_type=label)

@app.route("/delete/<int:item_id>", methods=["POST"])
@required
def delete_item(item_id):
    with db() as c:
        c.execute("DELETE FROM items WHERE id=? AND user_id=?", (item_id, session["user_id"]))
    flash("Your report was deleted.", "success")
    return redirect(url_for("dashboard"))

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
