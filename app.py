from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import os

from dotenv import load_dotenv           # load .env values [web:114][web:123]
from google import genai                 # Gemini SDK [web:96]

# ---------- App setup ----------
app = Flask(__name__)
app.secret_key = "change-this-key"

# ---------- Env & Gemini setup ----------
load_dotenv()                            # reads .env near app.py [web:114]
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY not set in .env")

client = genai.Client(api_key=GEMINI_API_KEY)
MODEL_NAME = "gemini-2.5-flash"          # fast text model [web:95]

# ---------- Database ----------
def init_db():
    conn = sqlite3.connect("goals.db")
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT UNIQUE,
            password TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY,
            user_id INTEGER,
            goal_type TEXT,
            objective TEXT,
            details TEXT,
            target_date TEXT
        )
    """)
    conn.commit()
    conn.close()

# ---------- Routes ----------
@app.route("/")
def index():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("goals.db")
    c = conn.cursor()
    c.execute(
        "SELECT goal_type, objective, details, target_date FROM goals WHERE user_id=?",
        (session["user_id"],),
    )
    goals = c.fetchall()
    conn.close()
    return render_template("index.html", goals=goals)

@app.route("/create_goal", methods=["POST"])
def create_goal():
    if "user_id" not in session:
        return redirect(url_for("login"))

    business = request.form["business"]
    goal_type = request.form["goal_type"]  # SMART or OKR

    prompt = f"""
    You are a business goal planning assistant for a small shop called "{business}".
    Write a {goal_type} style goal plan.

    If SMART:
    - Give one clear Objective line.
    - Then lines for: Specific, Measurable, Achievable, Relevant, Time-bound.

    If OKR:
    - Give one Objective line.
    - Then 3 numbered Key Results.

    Always end with a line: Target Date: <some realistic date within 90 days>.
    Make it concise and suitable for an Indian small retail shop.
    """

    # ---- Try Gemini first ----
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
        )  # standard Gemini call [web:55][web:93]
        ai_text = response.text.strip()
    except Exception as e:
        # Fallback text when Gemini is overloaded / 503 etc.
        flash(f"Gemini error (using fallback text): {e}")
        if goal_type == "SMART":
            ai_text = (
                f"SMART: Increase monthly profit for {business}\n"
                f"Specific: Improve profit by better expense control for {business}.\n"
                "Measurable: Raise net profit by 15%.\n"
                "Achievable: Optimize top 3 expense categories.\n"
                "Relevant: Supports shop growth.\n"
                "Time-bound: Achieve within 90 days.\n"
                "Target Date: 90 days from now"
            )
        else:
            ai_text = (
                f"OKR: Make {business} more efficient in 3 months\n"
                "KR1: Reduce monthly expenses by 10%.\n"
                "KR2: Increase average daily revenue by 8%.\n"
                "KR3: Keep stock-out incidents below 3 per month.\n"
                "Target Date: End of quarter"
            )

    # ---- Common parsing for Gemini or fallback ----
    lines = [l for l in ai_text.splitlines() if l.strip()]
    objective = lines[0] if lines else f"{goal_type} goal for {business}"
    target_line = next((l for l in lines if "Target Date:" in l), "Target Date: 90 days from now")
    target_date = target_line.split("Target Date:")[-1].strip()
    details = "\n".join(lines[1:])

    conn = sqlite3.connect("goals.db")
    c = conn.cursor()
    c.execute(
        "INSERT INTO goals (user_id, goal_type, objective, details, target_date) VALUES (?, ?, ?, ?, ?)",
        (session["user_id"], goal_type, objective, details, target_date),
    )
    conn.commit()
    conn.close()

    flash("Goal created (Gemini or fallback).")
    return redirect(url_for("index"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = sqlite3.connect("goals.db")
        c = conn.cursor()
        c.execute("SELECT id FROM users WHERE username=? AND password=?", (username, password))
        user = c.fetchone()
        conn.close()

        if user:
            session["user_id"] = user[0]
            return redirect(url_for("index"))
        flash("Invalid credentials.")
    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = sqlite3.connect("goals.db")
        c = conn.cursor()
        try:
            c.execute("INSERT INTO users (username, password) VALUES (?, ?)", (username, password))
            conn.commit()
            conn.close()
            flash("Registered! Please log in.")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            conn.close()
            flash("Username already exists.")
    return render_template("register.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
