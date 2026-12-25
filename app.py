from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import sqlite3, os, uuid
from collections import deque
from functools import wraps

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key-for-deployment")
DB_PATH = os.path.join(os.path.dirname(__file__), "agrilink.db")
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "static", "uploads")
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_image(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS

MUNICIPALITIES = [
    "Anini-y", "Barbaza", "Belison", "Bugasong", "Caluya", "Culasi",
    "Hamtic", "Laua-an", "Libertad", "Pandan", "Patnongon",
    "San Jose de Buenavista", "San Remigio", "Sebaste", "Sibalom",
    "Tibiao", "Tobias Fornier", "Valderrama"
]
CATEGORIES = ["Vegetables", "Fruits", "Rice & Grains", "Root Crops", "Fish & Seafood", "Other"]

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT NOT NULL,
            municipality TEXT NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('farmer','buyer')),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            farmer_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT,
            price REAL NOT NULL CHECK(price >= 0),
            unit TEXT NOT NULL,
            stock INTEGER NOT NULL DEFAULT 0 CHECK(stock >= 0),
            municipality TEXT NOT NULL,
            image_filename TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(farmer_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            buyer_id INTEGER NOT NULL,
            farmer_id INTEGER NOT NULL,
            total REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(buyer_id) REFERENCES users(id),
            FOREIGN KEY(farmer_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            product_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE,
            FOREIGN KEY(product_id) REFERENCES products(id)
        );
        """)
        # Add the image column to databases created by an earlier version.
        product_columns = [row[1] for row in db.execute("PRAGMA table_info(products)").fetchall()]
        if "image_filename" not in product_columns:
            db.execute("ALTER TABLE products ADD COLUMN image_filename TEXT")
        # Small sample catalog so the website is useful on first launch.
        count = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if count == 0:
            demo_pw = generate_password_hash("demo123")
            db.execute("INSERT OR IGNORE INTO users(name,email,phone,municipality,password,role) VALUES(?,?,?,?,?,?)",
                       ("Demo Farmer", "farmer@agrilink.local", "09170000001", "Sibalom", demo_pw, "farmer"))
            farmer = db.execute("SELECT id FROM users WHERE email=?", ("farmer@agrilink.local",)).fetchone()
            if farmer:
                samples = [
                    ("Fresh Tomatoes", "Vegetables", "Freshly harvested local tomatoes.", 65, "kg", 30, "Sibalom"),
                    ("Native Eggplant", "Vegetables", "Fresh native eggplant.", 55, "kg", 25, "Hamtic"),
                    ("Banana (Latundan)", "Fruits", "Sweet locally grown bananas.", 50, "kg", 40, "Belison"),
                    ("Rice", "Rice & Grains", "Locally produced rice.", 52, "kg", 100, "San Jose de Buenavista"),
                    ("Sweet Potato", "Root Crops", "Fresh kamote harvest.", 45, "kg", 35, "Tibiao")
                ]
                db.executemany("""INSERT INTO products(farmer_id,name,category,description,price,unit,stock,municipality)
                                  VALUES(?,?,?,?,?,?,?,?)""",
                               [(farmer["id"], *p) for p in samples])

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in first.", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def role_required(role):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if session.get("role") != role:
                flash("You do not have permission to access that page.", "warning")
                return redirect(url_for("index"))
            return fn(*args, **kwargs)
        return wrapper
    return decorator

@app.context_processor
def common_data():
    return {"municipalities": MUNICIPALITIES, "categories": CATEGORIES}

@app.route("/")
def index():
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    municipality = request.args.get("municipality", "").strip()
    sql = """SELECT products.*, users.name AS farmer_name, users.phone AS farmer_phone,
                    users.municipality AS farmer_municipality
             FROM products JOIN users ON products.farmer_id=users.id WHERE 1=1"""
    params = []
    if search:
        sql += " AND (products.name LIKE ? OR products.description LIKE ?)"
        params += [f"%{search}%", f"%{search}%"]
    if category:
        sql += " AND products.category=?"
        params.append(category)
    if municipality:
        sql += " AND products.municipality=?"
        params.append(municipality)
    sql += " ORDER BY products.created_at DESC"
    with get_db() as db:
        # DSTRU: a Python LIST stores the retrieved product records for display.
        product_list = [dict(row) for row in db.execute(sql, params).fetchall()]
    return render_template("index.html", products=product_list, q=search,
                           selected_category=category, selected_municipality=municipality)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        municipality = request.form.get("municipality", "")
        password = request.form.get("password", "")
        role = request.form.get("role", "buyer")
        if not all([name, email, phone, municipality, password]) or role not in ("farmer", "buyer"):
            flash("Please complete all fields.", "danger")
            return render_template("register.html")
        if len(password) < 6:
            flash("Password must contain at least 6 characters.", "danger")
            return render_template("register.html")
        try:
            with get_db() as db:
                db.execute("""INSERT INTO users(name,email,phone,municipality,password,role)
                              VALUES(?,?,?,?,?,?)""",
                           (name, email, phone, municipality, generate_password_hash(password), role))
            flash("Account created. You can now log in.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("That email address is already registered.", "danger")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with get_db() as db:
            user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password"], password):
            session.clear()
            session.update(user_id=user["id"], name=user["name"], role=user["role"])
            flash(f"Welcome, {user['name']}!", "success")
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password.", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out.", "success")
    return redirect(url_for("index"))

@app.route("/dashboard")
@login_required
def dashboard():
    uid = session["user_id"]
    with get_db() as db:
        if session["role"] == "farmer":
            products = db.execute("SELECT * FROM products WHERE farmer_id=? ORDER BY id DESC", (uid,)).fetchall()
            farmer_profile = db.execute("SELECT name,email,phone,municipality FROM users WHERE id=?", (uid,)).fetchone()
            orders = db.execute("""SELECT orders.*, users.name AS buyer_name, users.phone AS buyer_phone
                                   FROM orders JOIN users ON orders.buyer_id=users.id
                                   WHERE orders.farmer_id=? ORDER BY orders.created_at DESC""", (uid,)).fetchall()
            # DSTRU: QUEUE (FIFO) of pending orders, oldest first.
            pending_order_queue = deque(dict(o) for o in db.execute(
                """SELECT id,status,created_at FROM orders WHERE farmer_id=? AND status='Pending'
                   ORDER BY created_at ASC, id ASC""", (uid,)).fetchall())
            return render_template("farmer_dashboard.html", products=products, orders=orders,
                                   farmer_profile=farmer_profile, pending_queue=list(pending_order_queue))
        orders = db.execute("""SELECT orders.*, users.name AS farmer_name
                               FROM orders JOIN users ON orders.farmer_id=users.id
                               WHERE orders.buyer_id=? ORDER BY orders.created_at DESC""", (uid,)).fetchall()
    return render_template("buyer_dashboard.html", orders=orders)

@app.route("/product/new", methods=["GET", "POST"])
@login_required
@role_required("farmer")
def new_product():
    if request.method == "POST":
        return save_product()
    return render_template("product_form.html", product=None)

@app.route("/product/<int:product_id>/edit", methods=["GET", "POST"])
@login_required
@role_required("farmer")
def edit_product(product_id):
    with get_db() as db:
        product = db.execute("SELECT * FROM products WHERE id=? AND farmer_id=?",
                              (product_id, session["user_id"])).fetchone()
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        return save_product(product_id)
    return render_template("product_form.html", product=product)

def save_product(product_id=None):
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "")
    description = request.form.get("description", "").strip()
    unit = request.form.get("unit", "").strip()
    municipality = request.form.get("municipality", "")
    image = request.files.get("image")
    image_filename = None
    if image and image.filename:
        if not allowed_image(image.filename):
            flash("Please upload a JPG, PNG, GIF, or WEBP image.", "danger")
            return redirect(request.referrer or url_for("dashboard"))
        extension = secure_filename(image.filename).rsplit(".", 1)[1].lower()
        image_filename = f"product_{uuid.uuid4().hex}.{extension}"
        image.save(os.path.join(UPLOAD_FOLDER, image_filename))
    try:
        price = float(request.form.get("price", ""))
        stock = int(request.form.get("stock", ""))
        if price < 0 or stock < 0:
            raise ValueError
    except ValueError:
        flash("Enter a valid non-negative price and stock quantity.", "danger")
        return redirect(request.referrer or url_for("dashboard"))
    if not all([name, category, unit, municipality]):
        flash("Please complete all required fields.", "danger")
        return redirect(request.referrer or url_for("dashboard"))
    with get_db() as db:
        if product_id:
            if image_filename:
                db.execute("""UPDATE products SET name=?,category=?,description=?,price=?,unit=?,stock=?,municipality=?,image_filename=?
                              WHERE id=? AND farmer_id=?""",
                           (name, category, description, price, unit, stock, municipality, image_filename, product_id, session["user_id"]))
            else:
                db.execute("""UPDATE products SET name=?,category=?,description=?,price=?,unit=?,stock=?,municipality=?
                              WHERE id=? AND farmer_id=?""",
                           (name, category, description, price, unit, stock, municipality, product_id, session["user_id"]))
            flash("Product updated.", "success")
        else:
            db.execute("""INSERT INTO products(farmer_id,name,category,description,price,unit,stock,municipality,image_filename)
                          VALUES(?,?,?,?,?,?,?,?,?)""",
                       (session["user_id"], name, category, description, price, unit, stock, municipality, image_filename))
            flash("Product added to the marketplace.", "success")
    return redirect(url_for("dashboard"))

@app.route("/product/<int:product_id>/delete", methods=["POST"])
@login_required
@role_required("farmer")
def delete_product(product_id):
    with get_db() as db:
        db.execute("DELETE FROM products WHERE id=? AND farmer_id=?", (product_id, session["user_id"]))
    flash("Product deleted.", "success")
    return redirect(url_for("dashboard"))

@app.route("/cart")
def cart():
    cart_data = session.get("cart", {})
    items, total = [], 0
    if cart_data:
        ids = [int(i) for i in cart_data.keys()]
        placeholders = ",".join("?" for _ in ids)
        with get_db() as db:
            rows = db.execute(f"""SELECT products.*, users.name AS farmer_name
                                  FROM products JOIN users ON products.farmer_id=users.id
                                  WHERE products.id IN ({placeholders})""", ids).fetchall()
        for row in rows:
            qty = int(cart_data.get(str(row["id"]), 0))
            subtotal = row["price"] * qty
            items.append({"product": row, "quantity": qty, "subtotal": subtotal})
            total += subtotal
    return render_template("cart.html", items=items, total=total)

@app.route("/cart/add/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):
    try:
        quantity = max(1, int(request.form.get("quantity", 1)))
    except ValueError:
        quantity = 1
    with get_db() as db:
        product = db.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    if not product or product["stock"] < quantity:
        flash("Product is unavailable or there is not enough stock.", "danger")
        return redirect(url_for("index"))
    cart_data = session.get("cart", {})
    cart_data[str(product_id)] = int(cart_data.get(str(product_id), 0)) + quantity
    session["cart"] = cart_data
    flash("Added to your cart.", "success")
    return redirect(url_for("cart"))

@app.route("/cart/update", methods=["POST"])
def update_cart():
    cart_data = session.get("cart", {})
    with get_db() as db:
        for product_id in list(cart_data.keys()):
            try:
                qty = int(request.form.get(f"qty_{product_id}", 0))
            except ValueError:
                qty = 0
            product = db.execute("SELECT stock FROM products WHERE id=?", (product_id,)).fetchone()
            if qty <= 0 or not product:
                cart_data.pop(product_id, None)
            else:
                cart_data[product_id] = min(qty, product["stock"])
    session["cart"] = cart_data
    flash("Cart updated.", "success")
    return redirect(url_for("cart"))

@app.route("/checkout", methods=["POST"])
@login_required
@role_required("buyer")
def checkout():
    cart_data = session.get("cart", {})
    if not cart_data:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("cart"))
    with get_db() as db:
        try:
            # Validate stock and group items by farmer; one order per farmer.
            grouped = {}
            for product_id, qty in cart_data.items():
                row = db.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
                qty = int(qty)
                if not row or row["stock"] < qty:
                    raise ValueError("Some items no longer have enough stock. Please review your cart.")
                grouped.setdefault(row["farmer_id"], []).append((row, qty))
            for farmer_id, entries in grouped.items():
                total = sum(row["price"] * qty for row, qty in entries)
                cursor = db.execute("INSERT INTO orders(buyer_id,farmer_id,total) VALUES(?,?,?)",
                                     (session["user_id"], farmer_id, total))
                order_id = cursor.lastrowid
                for row, qty in entries:
                    db.execute("INSERT INTO order_items(order_id,product_id,product_name,quantity,unit_price) VALUES(?,?,?,?,?)",
                               (order_id, row["id"], row["name"], qty, row["price"]))
                    db.execute("UPDATE products SET stock=stock-? WHERE id=?", (qty, row["id"]))
            session["cart"] = {}
            flash("Order placed! Contact the farmer to confirm pickup or delivery.", "success")
        except ValueError as error:
            flash(str(error), "danger")
            return redirect(url_for("cart"))
    return redirect(url_for("dashboard"))

@app.route("/order/<int:order_id>/status", methods=["POST"])
@login_required
@role_required("farmer")
def update_order_status(order_id):
    status = request.form.get("status")
    if status not in ("Pending", "Confirmed", "Completed", "Cancelled"):
        flash("Invalid order status.", "danger")
        return redirect(url_for("dashboard"))
    with get_db() as db:
        result = db.execute("UPDATE orders SET status=? WHERE id=? AND farmer_id=?",
                            (status, order_id, session["user_id"]))
        if result.rowcount:
            flash("Order status updated.", "success")
        else:
            flash("Order not found.", "danger")
    return redirect(url_for("dashboard"))

@app.route("/order/<int:order_id>")
@login_required
def order_detail(order_id):
    with get_db() as db:
        order = db.execute("""SELECT orders.*, buyer.name AS buyer_name, buyer.phone AS buyer_phone,
                              farmer.name AS farmer_name, farmer.phone AS farmer_phone
                              FROM orders JOIN users buyer ON orders.buyer_id=buyer.id
                              JOIN users farmer ON orders.farmer_id=farmer.id WHERE orders.id=?""",
                           (order_id,)).fetchone()
        if not order:
            flash("Order not found.", "danger")
            return redirect(url_for("dashboard"))
        if session["user_id"] not in (order["buyer_id"], order["farmer_id"]):
            flash("You cannot view this order.", "danger")
            return redirect(url_for("dashboard"))
        items = db.execute("SELECT * FROM order_items WHERE order_id=?", (order_id,)).fetchall()
    return render_template("order_detail.html", order=order, items=items)

@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
