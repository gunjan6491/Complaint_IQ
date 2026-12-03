
from flask import Flask, render_template, redirect, url_for,request,flash,session
import sqlite3
from werkzeug.security import generate_password_hash,check_password_hash
from functools import wraps
import joblib 
import os 


app = Flask(__name__)
app.secret_key = "complaintiq_secret_key"
BASE_DIR=os.path.dirname(os.path.abspath(__file__))

category_model=joblib.load(
    os.path.join(BASE_DIR,"models/category_classification.pkl")
)
category_encoder = joblib.load(
    os.path.join(BASE_DIR, "models/category_encoder.pkl")
)

sentiment_model =joblib.load(
    os.path.join(BASE_DIR, "models/naive_bayes.pkl")
)
def create_database():
    conn=sqlite3.connect("complaintiq.db")

    cursor=conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS user(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL)
                            """)
    
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS complaint(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    reference TEXT,
    complaint TEXT NOT NULL,
    category TEXT,
    sentiment TEXT,
    department TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES user(id)
    )
    """)


    cursor.execute("PRAGMA table_info(complaint)")
    columns = [column[1] for column in cursor.fetchall()]

    if "status" not in columns:
        cursor.execute("""
            ALTER TABLE complaint
            ADD COLUMN status TEXT DEFAULT 'Pending'
          """)

    conn.commit()
    conn.close()

create_database()

def login_required(route_function):
    @wraps(route_function)
    def wrapper(*args,**kwargs):
        if "user_id" not in session:
            flash("please login first")
            return redirect(url_for("login"))
        return route_function(*args,**kwargs)
    return wrapper


# Landing Page
@app.route("/")
def index():
    return render_template("index.html")


# Login Page
@app.route("/login",methods=["GET","POST"])
def login():
    if request.method=="POST":

        email=request.form.get("email")
        password=request.form.get("password")

        if not email or not password:
            flash("please enter email and password")
            return redirect(url_for("login"))

        conn=sqlite3.connect("complaintiq.db")
        cursor=conn.cursor()

        cursor.execute("SELECT id,full_name,email,password FROM user WHERE email=?",
                       (email,))

        user=cursor.fetchone()
        conn.close()

        if user and check_password_hash(user[3],password):
            session["user_id"]=user[0]
            session["user_name"]=user[1]

            return redirect(url_for("home"))

        flash("Invalid email or password")
        return redirect(url_for("login"))

    return render_template("login.html")


# Sign Up Page
@app.route("/signup",methods=["POST","GET"])
def signup():
    if request.method== "POST":
        full_name=request.form.get("name")
        email=request.form.get("email")
        password=request.form.get("password")
        confirm_password=request.form.get("confirm-password")

        if not full_name or not email or not password or not confirm_password:
            flash("Please fill all fields")
            return redirect(url_for("signup"))

        if password!=confirm_password:
            flash("Password does not match ")
            return redirect(url_for("signup"))

        hashed_password=generate_password_hash(password)

        try:
            conn=sqlite3.connect("complaintiq.db")
            cursor=conn.cursor()
            cursor.execute("""
                INSERT INTO user(full_name,email,password)
                values(?,?,?)
                        """,(full_name,email,hashed_password))

            conn.commit()
            conn.close()
            flash("Account Created Successfully! Please Login.")
            return redirect(url_for("login"))

        except sqlite3.IntegrityError:
            flash("This email is already registered.")
            return redirect(url_for("signup"))
            
    return render_template("signup.html")


# Home Page
@app.route("/home")
@login_required
def home():
    conn=sqlite3.connect('complaintiq.db')
    cursor=conn.cursor()
    
    cursor.execute("""
    SELECT COUNT(*),
    COALESCE(SUM(CASE WHEN status="Pending" THEN 1 ELSE 0 END ),0),
    COALESCE(SUM(CASE WHEN status="In Progress" THEN 1 ELSE 0 END ),0),
    COALESCE(SUM(CASE WHEN status="Resolved" THEN 1 ELSE 0 END ),0)
    FROM complaint
    WHERE user_id=?
    """,(session["user_id"],))

    result=cursor.fetchone()

    total_complaint=result[0]
    pending_complaint=result[1]
    inprogress_complaint=result[2]
    resolved_complaint=result[3]
    
    return render_template("home.html",total_complaint=total_complaint,
                               pending_complaint=pending_complaint,
                               inprogress_complaint=inprogress_complaint,
                               resolved_complaint=resolved_complaint)


# Register Complaint Page
@app.route("/register-complaint",methods=["GET","POST"])
@login_required
def register_complaint():

    if request.method=="POST":
        title=request.form.get('title')
        reference=request.form.get('reference')
        complaint=request.form.get('complaint')

        if not title or not complaint:
            flash("Please fill all required fields.")
            return redirect(url_for('register_complaint'))

        predicted_label=category_model.predict([complaint])[0]
        predicted_category = category_encoder.inverse_transform(
       [predicted_label]
                     )[0]
        print("Predicted label:", predicted_label)
        print("Predicted category:", predicted_category)

        sentiment_prediction=sentiment_model.predict([complaint])[0]
        if sentiment_prediction == 1:
            sentiment = "Positive"
        else:
            sentiment = "Negative"

        print(sentiment)
        

        conn=sqlite3.connect("complaintiq.db")
        cursor=conn.cursor()

        cursor.execute("""
        INSERT INTO complaint(user_id,title,reference,complaint,category,sentiment)
        VALUES(?,?,?,?,?,?)
        """, (session["user_id"],
        title,
        reference,
        complaint,
        predicted_category,sentiment))
        conn.commit()
        conn.close()

        flash("complaint submitted succesfully!")

        return redirect(url_for('dashboard'))
    return render_template("register_complaint.html")


# Dashboard Page
@app.route("/dashboard")
@login_required
def dashboard():

    conn=sqlite3.connect('complaintiq.db')
    cursor=conn.cursor()

    cursor.execute("""
    SELECT COUNT(*),
    COALESCE(SUM(CASE WHEN status="Pending" THEN 1 ELSE 0 END ),0),
    COALESCE(SUM(CASE WHEN status="In Progress" THEN 1 ELSE 0 END ),0),
    COALESCE(SUM(CASE WHEN status="Resolved" THEN 1 ELSE 0 END ),0)
    FROM complaint
    WHERE user_id=?
    """,(session["user_id"],))

    result=cursor.fetchone()

    total_complaint=result[0]
    pending_complaint=result[1]
    inprogress_complaint=result[2]
    resolved_complaint=result[3]

    cursor.execute("""
    SELECT category, COUNT(*)
    FROM complaint
    WHERE user_id=?
    GROUP BY category
    """,(session["user_id"],))

    category_counts={
        row[0]:row[1]
        for row in cursor.fetchall()
    }

    categories=[
    "Mortgage",
    "Credit Reporting",
    "Debt Collection",
    "Bank Account",
    "Other"
]
    max_category_count=max(category_counts.values(),default=0)

    cursor.execute("""
    SELECT id ,title,status,category,created_at
    FROM complaint
    WHERE user_id=?
    ORDER BY id DESC 
    LIMIT 5
    """, (session["user_id"],))

    recent_complaints=cursor.fetchall()
    print("Recent complaints:", recent_complaints)

    cursor.execute("""
    SELECT
        COALESCE(SUM(CASE WHEN UPPER(sentiment) LIKE '%NEGATIVE%' THEN 1 ELSE 0 END), 0),
        COALESCE(SUM(CASE WHEN UPPER(sentiment) LIKE '%POSITIVE%' THEN 1 ELSE 0 END), 0),
        COALESCE(SUM(CASE WHEN UPPER(sentiment) LIKE '%NEUTRAL%' THEN 1 ELSE 0 END), 0)
    FROM complaint
    WHERE user_id=?
""", (session["user_id"],))

    sentiment_result = cursor.fetchone()

    negative_count = sentiment_result[0]
    positive_count = sentiment_result[1]
    neutral_count = sentiment_result[2]

    conn.close()
    return render_template("dashboard.html",
                           total_complaint=total_complaint,
                           pending_complaint=pending_complaint,
                           inprogress_complaint=inprogress_complaint,
                           resolved_complaint=resolved_complaint,
                           categories=categories,
                           category_counts=category_counts,
                           max_category_count=max_category_count,
                           recent_complaints=recent_complaints,
                           negative_count=negative_count,
                           positive_count=positive_count,
                           neutral_count=neutral_count
                           )


# Profile Page
@app.route("/profile")
@login_required
def profile():
    conn = sqlite3.connect("complaintiq.db")
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT full_name, email
        FROM user
        WHERE id=?
    """, (session["user_id"],))
    
    user = cursor.fetchone()
    
    conn.close()
    return render_template("profile.html",
                           user=user)


# Logout
@app.route("/logout")
def logout():
    session.clear()
    flash("you have been logged out ")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)
