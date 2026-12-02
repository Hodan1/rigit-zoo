from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "replace-this-with-a-private-secret-key"
DATABASE = "database.db"


def get_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def create_tables():
    connection = get_db()

    connection.execute("PRAGMA foreign_keys = ON")

    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS TicketTypes (
            ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_name TEXT NOT NULL,
            price REAL NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS Bookings (
            booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            ticket_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            total_price REAL NOT NULL,
            booking_date TEXT DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'Pending',

            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (ticket_id) REFERENCES TicketTypes(ticket_id)
        )
    """)

    connection.execute("""
        INSERT OR IGNORE INTO TicketTypes
        (ticket_id, ticket_name, price)
        VALUES
        (1, 'Adult', 18.00),
        (2, 'Child', 12.00),
        (3, 'Student', 14.00)
    """)

    connection.commit()
    connection.close()


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access that page.")
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/education")
def education():
    return render_template("education.html")


@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        message = request.form.get("message", "").strip()
        if not name or not email or not message:
            flash("Please complete all the fields.")
            return render_template("contact.html", name=name, email=email, message=message)
        flash("Thank you. Your message has been received.")
        return redirect(url_for("contact"))
    return render_template("contact.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        if not username or not email or not password or not confirm_password:
            flash("Please complete every field.")
            return render_template("register.html", username=username, email=email)
        if len(username) < 3:
            flash("Your username must contain at least 3 characters.")
            return render_template("register.html", username=username, email=email)
        if "@" not in email or "." not in email.split("@")[-1]:
            flash("Please enter a valid email address.")
            return render_template("register.html", username=username, email=email)
        if len(password) < 8:
            flash("Your password must be at least 8 characters.")
            return render_template("register.html", username=username, email=email)
        if password != confirm_password:
            flash("Your passwords do not match.")
            return render_template("register.html", username=username, email=email)

        password_hash = generate_password_hash(password)
        connection = get_db()
        existing = connection.execute(
            "SELECT id FROM users WHERE username = ? OR email = ?", (username, email)
        ).fetchone()
        if existing:
            connection.close()
            flash("That username or email is already registered.")
            return render_template("register.html", username=username, email=email)
        connection.execute(
            "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
            (username, email, password_hash)
        )
        connection.commit()
        connection.close()
        flash("Your account has been created. Please log in.")
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        connection = get_db()
        user = connection.execute(
            "SELECT id, username, password FROM users WHERE username = ?", (username,)
        ).fetchone()
        connection.close()
        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            flash("You have logged in successfully.")
            return redirect(url_for("account"))
        flash("Your username or password is incorrect.")
    return render_template("login.html")


@app.route("/account")
@login_required
def account():
    connection = get_db()
    bookings = connection.execute(
        """
        SELECT
            Bookings.booking_id AS id,
            TicketTypes.ticket_name AS booking_type,
            Bookings.booking_date AS visit_date,
            Bookings.quantity AS number_of_visitors
        FROM Bookings
        JOIN TicketTypes
        ON Bookings.ticket_id = TicketTypes.ticket_id
        WHERE Bookings.user_id = ?
        ORDER BY Bookings.booking_id DESC
        """,
        (session["user_id"],)
    ).fetchall()
    connection.close()
    return render_template("user.html", bookings=bookings)

@app.route("/booking", methods=["GET", "POST"])
@login_required
def booking():
    connection = get_db()

    tickets = connection.execute(
        "SELECT * FROM TicketTypes"
    ).fetchall()

    if request.method == "POST":
        booking_items = []
        grand_total = 0

        for ticket in tickets:
            ticket_id = ticket["ticket_id"]

            quantity_text = request.form.get(
                f"quantity_{ticket_id}",
                "0"
            )

            try:
                quantity = int(quantity_text)
            except ValueError:
                connection.close()
                flash("Please enter a valid quantity.")
                return redirect(url_for("booking"))

            if quantity < 0 or quantity > 20:
                connection.close()
                flash("Each ticket quantity must be between 0 and 20.")
                return redirect(url_for("booking"))

            if quantity > 0:
                price = float(ticket["price"])
                line_total = price * quantity

                booking_items.append({
                    "ticket_id": ticket_id,
                    "ticket_name": ticket["ticket_name"],
                    "quantity": quantity,
                    "unit_price": price,
                    "total_price": line_total
                })

                grand_total += line_total

        connection.close()

        if not booking_items:
            flash("Please select at least one ticket.")
            return redirect(url_for("booking"))

        session["booking_items"] = booking_items
        session["grand_total"] = grand_total

        return redirect(url_for("booking_summary"))

    connection.close()

    return render_template(
        "booking.html",
        tickets=tickets
    )

@app.route("/booking_summary")
@login_required
def booking_summary():
    booking_items = session.get("booking_items", [])
    grand_total = session.get("grand_total", 0)

    if not booking_items:
        flash("Choose your tickets before viewing the summary.")
        return redirect(url_for("booking"))

    return render_template(
        "booking_summary.html",
        booking_items=booking_items,
        grand_total=grand_total
    )

    # Check booking exists
    if booking is None:
        return "Booking not found."

    return render_template(
        'booking_summary.html',
        booking=booking
    )
@app.route("/pay", methods=["POST"])
@login_required
def pay():
    booking_items = session.get("booking_items", [])

    if not booking_items:
        flash("There are no tickets to save.")
        return redirect(url_for("booking"))

    connection = get_db()
    booking_id = None

    for item in booking_items:
        cursor = connection.execute("""
            INSERT INTO Bookings
            (user_id, ticket_id, quantity, unit_price, total_price, status)
            VALUES (?, ?, ?, ?, ?, 'Paid')
        """, (
            session["user_id"],
            item["ticket_id"],
            item["quantity"],
            item["unit_price"],
            item["total_price"]
        ))

        booking_id = cursor.lastrowid

    connection.commit()
    connection.close()

    session.pop("booking_items", None)
    session.pop("grand_total", None)

    return render_template(
        "confirmation.html",
        booking_id=booking_id
    )
@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out.")
    return redirect(url_for("home"))


if __name__ == "__main__":
    create_tables()
    app.run(debug=True)
