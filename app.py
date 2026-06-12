from flask import Flask, render_template, request, redirect, session
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

app = Flask(__name__)
app.secret_key = "canteen123"


# ---------------- DB CONNECTION ----------------
def db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn


# ---------------- HOME ----------------
@app.route("/")
def home():
    return redirect("/login")

# ---------------- REGISTER ----------------
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        conn = db()

        # Check if username already exists
        existing = conn.execute(
            "SELECT * FROM users WHERE username=?",
            (username,)
        ).fetchone()

        if existing:
            conn.close()
            return "Username already exists. Please choose another username."

        # Hash password
        hashed_password = generate_password_hash(password)

        # Insert new user
        conn.execute(
            """
            INSERT INTO users(username, password, role)
            VALUES (?, ?, ?)
            """,
            (username, hashed_password, "user")
        )

        conn.commit()
        conn.close()

        return redirect("/login")

    return render_template("register.html")

# ---------------- LOGIN ----------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = db()
        user = conn.execute(
            "SELECT * FROM users WHERE username=?",
            (username,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]

            return redirect("/dashboard")

        return "Invalid login"

    return render_template("login.html")


# ---------------- DASHBOARD ----------------
@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/login")

    return render_template("dashboard.html")


# ---------------- MENU ----------------
@app.route("/menu")
def menu():

    if "user_id" not in session:
        return redirect("/login")

    search = request.args.get("search", "")

    conn = db()

    foods = conn.execute(
        """
        SELECT * FROM menu
        WHERE name LIKE ?
        """,
        (f"%{search}%",)
    ).fetchall()

    conn.close()

    return render_template(
        "menu.html",
        foods=foods,
        search=search
    )

# ---------------- CART ----------------
@app.route("/add_to_cart/<int:food_id>")
def add_to_cart(food_id):

    if "user_id" not in session:
        return redirect("/login")

    cart = session.get("cart", {})

    fid = str(food_id)

    cart[fid] = cart.get(fid, 0) + 1

    session["cart"] = cart

    return redirect("/menu")


@app.route("/cart")
def cart():

    if "user_id" not in session:
        return redirect("/login")

    cart = session.get("cart", {})

    conn = db()

    items = []
    total = 0

    for food_id, qty in cart.items():
        food = conn.execute(
            "SELECT * FROM menu WHERE id=?",
            (int(food_id),)
        ).fetchone()

        if food:
            subtotal = food["price"] * qty
            total += subtotal

            items.append({
                "id": food["id"],
                "name": food["name"],
                "price": food["price"],
                "qty": qty,
                "subtotal": subtotal
            })

    conn.close()

    return render_template("cart.html", items=items, total=total)


# ---------------- PLACE ORDER ----------------
@app.route("/place_order", methods=["POST"])
def place_order():

    if "user_id" not in session:
        return redirect("/login")

    cart = session.get("cart", {})
    payment_method = request.form["payment_method"]

    if not cart:
        return "Cart empty"

    conn = db()

    total = 0
    order_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for food_id, qty in cart.items():
        food = conn.execute(
            "SELECT price FROM menu WHERE id=?",
            (int(food_id),)
        ).fetchone()

        if food:
            total += food["price"] * qty

    cursor = conn.execute(
    """
    INSERT INTO orders
    (user_id, total_price, status, order_time, payment_method)
    VALUES (?, ?, ?, ?, ?)
    """,
    (
        session["user_id"],
        total,
        "Pending",
        order_time,
        payment_method
    )
)

    order_id = cursor.lastrowid

    for food_id, qty in cart.items():
        conn.execute(
            "INSERT INTO order_items(order_id, food_id, quantity) VALUES (?,?,?)",
            (order_id, int(food_id), qty)
        )

    conn.commit()
    conn.close()

    session.pop("cart", None)

    return redirect("/my_orders")


# ---------------- MY ORDERS ----------------
@app.route("/my_orders")
def my_orders():

    if "user_id" not in session:
        return redirect("/login")

    conn = db()

    orders = conn.execute(
        "SELECT * FROM orders WHERE user_id=? ORDER BY id DESC",
        (session["user_id"],)
    ).fetchall()

    conn.close()

    return render_template("my_orders.html", orders=orders)


# ---------------- CANCEL ORDER ----------------
@app.route("/cancel_order/<int:order_id>")
def cancel_order(order_id):

    if "user_id" not in session:
        return redirect("/login")

    conn = db()

    conn.execute(
        """
        UPDATE orders
        SET status='Cancelled'
        WHERE id=? AND user_id=?
        """,
        (order_id, session["user_id"])
    )

    conn.commit()
    conn.close()

    return redirect("/my_orders")

# ---------------- ADMIN CHECK ----------------
def admin_check():
    return session.get("role") == "admin"


# ---------------- ADMIN DASHBOARD ----------------
@app.route("/admin")
def admin():

    if not admin_check():
        return "Access Denied"

    return render_template("admin.html")


# ---------------- ADMIN ORDERS ----------------
@app.route("/admin_orders")
def admin_orders():

    if not admin_check():
        return "Access Denied"

    conn = db()

    orders = conn.execute("""
    SELECT orders.id,
           users.username,
           orders.total_price,
           orders.status,
           orders.payment_method
    FROM orders
    JOIN users ON orders.user_id = users.id
    ORDER BY orders.id DESC
""").fetchall()

    conn.close()

    return render_template("admin_orders.html", orders=orders)


# ---------------- ADMIN MENU ----------------
@app.route("/admin_menu")
def admin_menu():

    if not admin_check():
        return "Access Denied"

    conn = db()

    foods = conn.execute(
        "SELECT * FROM menu"
    ).fetchall()

    conn.close()

    return render_template(
        "admin_menu.html",
        foods=foods
    )


@app.route("/add_food", methods=["GET", "POST"])
def add_food():

    if not admin_check():
        return "Access Denied"

    if request.method == "POST":

        name = request.form["name"]
        price = request.form["price"]

        conn = db()

        conn.execute(
            "INSERT INTO menu(name, price) VALUES (?, ?)",
            (name, price)
        )

        conn.commit()
        conn.close()

        return redirect("/admin_menu")

    return render_template("add_food.html")


@app.route("/delete_food/<int:id>")
def delete_food(id):

    if not admin_check():
        return "Access Denied"

    conn = db()

    conn.execute(
        "DELETE FROM menu WHERE id=?",
        (id,)
    )

    conn.commit()
    conn.close()

    return redirect("/admin_menu")


# ---------------- EDIT FOOD ----------------
@app.route("/edit_food/<int:id>", methods=["GET", "POST"])
def edit_food(id):

    if not admin_check():
        return "Access Denied"

    conn = db()

    if request.method == "POST":

        name = request.form["name"]
        price = request.form["price"]

        conn.execute(
            """
            UPDATE menu
            SET name=?, price=?
            WHERE id=?
            """,
            (name, price, id)
        )

        conn.commit()
        conn.close()

        return redirect("/admin_menu")

    food = conn.execute(
        "SELECT * FROM menu WHERE id=?",
        (id,)
    ).fetchone()

    conn.close()

    return render_template(
        "edit_food.html",
        food=food
    )


# ---------------- UPDATE STATUS ----------------
@app.route("/update_status/<int:order_id>/<status>")
def update_status(order_id, status):

    if not admin_check():
        return "Access Denied"

    conn = db()

    conn.execute(
        "UPDATE orders SET status=? WHERE id=?",
        (status, order_id)
    )

    conn.commit()
    conn.close()

    return redirect("/admin_orders")


@app.route("/remove_from_cart/<int:food_id>")
def remove_from_cart(food_id):

    if "user_id" not in session:
        return redirect("/login")

    cart = session.get("cart", {})

    fid = str(food_id)

    if fid in cart:
        del cart[fid]

    session["cart"] = cart

    return redirect("/cart")


# ---------------- LOGOUT ----------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


# ---------------- SALES REPORT ----------------
@app.route("/sales_report")
def sales_report():

    if not admin_check():
        return "Access Denied"

    conn = db()

    total_orders = conn.execute(
        "SELECT COUNT(*) FROM orders"
    ).fetchone()[0]

    revenue = conn.execute(
        """
        SELECT SUM(total_price)
        FROM orders
        WHERE status != 'Cancelled'
        """
    ).fetchone()[0]

    if revenue is None:
        revenue = 0

    pending = conn.execute(
        """
        SELECT COUNT(*)
        FROM orders
        WHERE status='Pending'
        """
    ).fetchone()[0]

    delivered = conn.execute(
        """
        SELECT COUNT(*)
        FROM orders
        WHERE status='Delivered'
        """
    ).fetchone()[0]

    conn.close()

    return render_template(
        "sales_report.html",
        total_orders=total_orders,
        revenue=revenue,
        pending=pending,
        delivered=delivered
    )


if __name__ == "__main__":
    app.run(debug=True)