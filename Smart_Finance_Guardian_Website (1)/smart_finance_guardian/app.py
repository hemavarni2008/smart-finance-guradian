from flask import Flask, render_template, request, redirect, url_for, session, flash, make_response
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3, os, io, csv
from datetime import datetime, date, timedelta
from functools import wraps

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")
DB = os.path.join(os.path.dirname(__file__), "finance.db")

def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT DEFAULT 'user')""")
        con.execute("""CREATE TABLE IF NOT EXISTS transactions(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            title TEXT NOT NULL, category TEXT NOT NULL, amount REAL NOT NULL,
            kind TEXT NOT NULL, txn_date TEXT NOT NULL, note TEXT DEFAULT '')""")
        con.execute("""CREATE TABLE IF NOT EXISTS goals(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            title TEXT NOT NULL, target REAL NOT NULL, saved REAL DEFAULT 0)""")
        admin = con.execute("SELECT id FROM users WHERE email=?", ("admin@guardian.local",)).fetchone()
        if not admin:
            con.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
                        ("Administrator", "admin@guardian.local",
                         generate_password_hash("Admin@123"), "admin"))

init_db()

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

def current_user():
    if not session.get("user_id"): return None
    with db() as con:
        return con.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()

def fraud_check(amount, category, kind, txn_date, note):
    # Educational demo rules only; not a bank-grade fraud model.
    reasons = []
    hour = datetime.now().hour
    if amount >= 10000: reasons.append("High-value transaction (₹10,000 or more)")
    if amount >= 5000 and category.lower() in ("food", "entertainment", "shopping"):
        reasons.append("Large discretionary-category transaction")
    if kind == "expense" and amount >= 3000 and hour >= 23:
        reasons.append("Large late-night expense")
    if len(note.strip()) < 3:
        reasons.append("Very limited transaction description")
    return reasons

@app.route("/")
def index():
    if session.get("user_id"): return redirect(url_for("dashboard"))
    return render_template("landing.html")

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        name, email = request.form["name"].strip(), request.form["email"].strip().lower()
        password = request.form["password"]
        try:
            with db() as con:
                con.execute("INSERT INTO users(name,email,password) VALUES(?,?,?)",
                            (name,email,generate_password_hash(password)))
            flash("Account created. Please sign in.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("That email is already registered.", "danger")
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE email=?", (request.form["email"].lower(),)).fetchone()
        if user and check_password_hash(user["password"], request.form["password"]):
            session["user_id"], session["role"] = user["id"], user["role"]
            return redirect(url_for("admin" if user["role"]=="admin" else "dashboard"))
        flash("Invalid email or password.", "danger")
    return render_template("auth.html", mode="login")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    with db() as con:
        rows = con.execute("SELECT * FROM transactions WHERE user_id=? ORDER BY txn_date DESC,id DESC",
                           (user["id"],)).fetchall()
        goals = con.execute("SELECT * FROM goals WHERE user_id=?", (user["id"],)).fetchall()
    income = sum(r["amount"] for r in rows if r["kind"]=="income")
    expenses = sum(r["amount"] for r in rows if r["kind"]=="expense")
    alerts = []
    for r in rows:
        reasons = fraud_check(r["amount"], r["category"], r["kind"], r["txn_date"], r["note"])
        if reasons: alerts.append({"title":r["title"],"amount":r["amount"],"reasons":reasons})
    cats = {}
    for r in rows:
        if r["kind"]=="expense": cats[r["category"]] = cats.get(r["category"],0)+r["amount"]
    return render_template("dashboard.html", user=user, rows=rows[:8], income=income,
        expenses=expenses, balance=income-expenses, goals=goals, alerts=alerts[:5],
        categories=cats, today=date.today().isoformat())

@app.route("/transactions", methods=["GET","POST"])
@login_required
def transactions():
    user=current_user()
    if request.method=="POST":
        amount=float(request.form["amount"])
        if amount <= 0:
            flash("Amount must be greater than zero.", "danger")
            return redirect(url_for("transactions"))
        with db() as con:
            con.execute("""INSERT INTO transactions(user_id,title,category,amount,kind,txn_date,note)
                VALUES(?,?,?,?,?,?,?)""", (user["id"],request.form["title"],request.form["category"],
                amount,request.form["kind"],request.form["txn_date"],request.form.get("note","")))
        reasons=fraud_check(amount,request.form["category"],request.form["kind"],
                            request.form["txn_date"],request.form.get("note",""))
        if reasons: flash("Safety alert: " + "; ".join(reasons), "warning")
        else: flash("Transaction saved.", "success")
        return redirect(url_for("transactions"))
    with db() as con:
        rows=con.execute("SELECT * FROM transactions WHERE user_id=? ORDER BY txn_date DESC,id DESC",
                         (user["id"],)).fetchall()
    return render_template("transactions.html", rows=rows, today=date.today().isoformat())

@app.post("/transactions/<int:tid>/delete")
@login_required
def delete_transaction(tid):
    with db() as con:
        con.execute("DELETE FROM transactions WHERE id=? AND user_id=?", (tid,session["user_id"]))
    flash("Transaction deleted.", "success")
    return redirect(url_for("transactions"))

@app.route("/budget", methods=["GET","POST"])
@login_required
def budget():
    user=current_user()
    categories=["Food","Education","Transport","Personal","Savings","Emergency"]
    if request.method=="POST":
        budgets={c:float(request.form.get(c,0) or 0) for c in categories}
        session["budgets"]=budgets
        flash("Your monthly budget plan has been saved on this device session.", "success")
    budgets=session.get("budgets", {"Food":3000,"Education":2000,"Transport":1500,
        "Personal":1500,"Savings":2000,"Emergency":1000})
    with db() as con:
        spent=con.execute("""SELECT category,SUM(amount) total FROM transactions
            WHERE user_id=? AND kind='expense' AND substr(txn_date,1,7)=? GROUP BY category""",
            (user["id"],date.today().strftime("%Y-%m"))).fetchall()
    spent_map={r["category"]:r["total"] for r in spent}
    return render_template("budget.html", categories=categories,budgets=budgets,spent=spent_map)

@app.route("/goals", methods=["GET","POST"])
@login_required
def goals():
    user=current_user()
    if request.method=="POST":
        with db() as con:
            con.execute("INSERT INTO goals(user_id,title,target,saved) VALUES(?,?,?,?)",
                (user["id"],request.form["title"],float(request.form["target"]),float(request.form.get("saved",0))))
        flash("Savings goal added.", "success")
        return redirect(url_for("goals"))
    with db() as con:
        rows=con.execute("SELECT * FROM goals WHERE user_id=?", (user["id"],)).fetchall()
    return render_template("goals.html", goals=rows)

@app.route("/assistant", methods=["GET","POST"])
@login_required
def assistant():
    answer=None
    if request.method=="POST":
        question=request.form.get("question","").lower()
        if any(w in question for w in ["save","saving","budget"]):
            answer="Try the 50/30/20 approach as a starting point: plan needs first, keep wants within a limit, and move a fixed amount to savings when you receive your allowance. Adjust the split to your actual student expenses."
        elif any(w in question for w in ["fraud","upi","scam","safe"]):
            answer="Never share your UPI PIN or OTP. Verify the receiver name before paying, avoid unknown collect requests, and contact your bank immediately if you notice an unauthorised transaction."
        elif any(w in question for w in ["expense","spend","cost"]):
            answer="Review your last 30 days of transactions, identify the category with the largest spend, and set a realistic weekly limit for it."
        else:
            answer="Start by recording every income and expense. A clear record helps you set realistic category limits and build an emergency fund."
    return render_template("assistant.html", answer=answer)

@app.route("/report")
@login_required
def report():
    period=request.args.get("period","month")
    start=date.today()-timedelta(days=6 if period=="week" else 29 if period=="month" else 364)
    with db() as con:
        rows=con.execute("""SELECT * FROM transactions WHERE user_id=? AND txn_date>=?
            ORDER BY txn_date DESC""",(session["user_id"],start.isoformat())).fetchall()
    income=sum(r["amount"] for r in rows if r["kind"]=="income")
    expenses=sum(r["amount"] for r in rows if r["kind"]=="expense")
    return render_template("report.html", rows=rows,period=period,income=income,expenses=expenses)

@app.route("/report.csv")
@login_required
def report_csv():
    with db() as con:
        rows=con.execute("SELECT title,category,amount,kind,txn_date,note FROM transactions WHERE user_id=? ORDER BY txn_date DESC",
                         (session["user_id"],)).fetchall()
    out=io.StringIO()
    writer=csv.writer(out); writer.writerow(["Title","Category","Amount (INR)","Type","Date","Note"])
    for r in rows: writer.writerow(list(r))
    response=make_response(out.getvalue())
    response.headers["Content-Disposition"]="attachment; filename=smart_finance_report.csv"
    response.headers["Content-Type"]="text/csv"
    return response

@app.route("/admin")
@login_required
def admin():
    if session.get("role")!="admin": return redirect(url_for("dashboard"))
    with db() as con:
        users=con.execute("SELECT id,name,email FROM users WHERE role='user' ORDER BY id DESC").fetchall()
        rows=con.execute("""SELECT t.*,u.name user_name,u.email FROM transactions t
            JOIN users u ON u.id=t.user_id ORDER BY t.id DESC LIMIT 50""").fetchall()
    flagged=[]
    for r in rows:
        reasons=fraud_check(r["amount"],r["category"],r["kind"],r["txn_date"],r["note"])
        if reasons: flagged.append((r,reasons))
    return render_template("admin.html",users=users,rows=rows,flagged=flagged)

if __name__ == "__main__":
    app.run(debug=True)
