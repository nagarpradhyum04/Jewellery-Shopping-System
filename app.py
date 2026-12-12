from datetime import date
from decimal import Decimal
import csv
import io
from functools import wraps

from flask import (
    Flask,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_bcrypt import Bcrypt
import mysql.connector

from config import Config

app = Flask(__name__)
app.config.from_object(Config)
bcrypt = Bcrypt(app)

TEMP_DEFAULT_PASSWORDS = {
    "TEMP_HASH_ADMIN": "admin123",
    "TEMP_HASH_RIYA": "riya123",
    "TEMP_HASH_KARAN": "karan123",
}


def get_db_connection():
    """Open a connection to the configured MySQL database."""
    return mysql.connector.connect(
        host=app.config["MYSQL_HOST"],
        user=app.config["MYSQL_USER"],
        password=app.config["MYSQL_PASSWORD"],
        database=app.config["MYSQL_DATABASE"],
    )


def verify_user_password(stored_hash: str, candidate: str) -> bool:
    """Verify either a seeded TEMP_HASH_* password or a real bcrypt hash."""
    if stored_hash in TEMP_DEFAULT_PASSWORDS:
        return candidate == TEMP_DEFAULT_PASSWORDS[stored_hash]
    try:
        return bcrypt.check_password_hash(stored_hash, candidate)
    except ValueError:
        return False


def login_required(view):
    """Require an active session unless user has not logged out."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("logged_out"):
            flash("Please sign in to access LUXE JEWELS.", "info")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


@app.context_processor
def inject_globals():
    """Provide current user info and active navigation helper to all templates."""
    current_user = session.get(
        "user",
        {"user_id": 1, "username": "admin", "role": "Admin"},
    )
    return {
        "current_user": current_user,
        "today_iso": date.today().isoformat(),
    }


def serialize_item(row: dict) -> dict:
    """Convert Decimal/datetime fields in a jewellery item row for JSON APIs."""
    return {
        "item_id": row["item_id"],
        "item_code": row["item_code"],
        "item_name": row["item_name"],
        "category_id": row.get("category_id"),
        "category_name": row.get("category_name", row.get("metal_type", "")),
        "metal_type": row["metal_type"],
        "purity": row.get("purity") or "",
        "gross_weight": float(row.get("gross_weight") or 0),
        "stone_weight": float(row.get("stone_weight") or 0),
        "making_charges": float(row.get("making_charges") or 0),
        "selling_price": float(row.get("selling_price") or 0),
        "stock_quantity": int(row.get("stock_quantity") or 0),
        "description": row.get("description") or "",
    }


def recalc_sale_payment_status(cursor, sale_id: int):
    """Update a sale's payment_status based on recorded successful payments."""
    cursor.execute("SELECT total_amount FROM sales WHERE sale_id = %s", (sale_id,))
    sale = cursor.fetchone()
    if not sale:
        return
    total_amount = Decimal(str(sale["total_amount"]))

    cursor.execute(
        """
        SELECT COALESCE(SUM(amount), 0) AS paid
        FROM payments
        WHERE sale_id = %s AND payment_type = 'Sale' AND payment_status = 'Successful'
        """,
        (sale_id,),
    )
    paid = Decimal(str(cursor.fetchone()["paid"]))
    if paid <= 0:
        status = "Pending"
    elif paid >= total_amount:
        status = "Paid"
    else:
        status = "Partial"

    cursor.execute(
        "UPDATE sales SET payment_status = %s WHERE sale_id = %s",
        (status, sale_id),
    )


def recalc_purchase_payment_status(cursor, purchase_id: int):
    """Update a purchase's payment_status based on recorded successful payments."""
    cursor.execute(
        "SELECT total_amount FROM purchases WHERE purchase_id = %s", (purchase_id,)
    )
    purchase = cursor.fetchone()
    if not purchase:
        return
    total_amount = Decimal(str(purchase["total_amount"]))

    cursor.execute(
        """
        SELECT COALESCE(SUM(amount), 0) AS paid
        FROM payments
        WHERE purchase_id = %s AND payment_type = 'Purchase' AND payment_status = 'Successful'
        """,
        (purchase_id,),
    )
    paid = Decimal(str(cursor.fetchone()["paid"]))
    if paid <= 0:
        status = "Pending"
    elif paid >= total_amount:
        status = "Paid"
    else:
        status = "Partial"

    cursor.execute(
        "UPDATE purchases SET payment_status = %s WHERE purchase_id = %s",
        (status, purchase_id),
    )


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT * FROM users WHERE username = %s",
                (username,),
            )
            user = cursor.fetchone()
            if not user:
                flash("Invalid username or password.", "error")
                return render_template("login.html")
            if user["account_status"] != "Active":
                flash("This account is currently inactive.", "error")
                return render_template("login.html")
            if not verify_user_password(user["password_hash"], password):
                flash("Invalid username or password.", "error")
                return render_template("login.html")

            session.pop("logged_out", None)
            session["user"] = {
                "user_id": user["user_id"],
                "username": user["username"],
                "role": user["role"],
            }
            flash(f"Welcome back, {user['username']}.", "success")
            return redirect(url_for("home"))
        finally:
            cursor.close()
            connection.close()

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.pop("user", None)
    session["logged_out"] = True
    flash("You have been signed out.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Dashboard & 3D Studio
# ---------------------------------------------------------------------------
@app.route("/")
@login_required
def home():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT j.*, c.category_name
            FROM jewellery_items j
            JOIN categories c ON j.category_id = c.category_id
            ORDER BY j.item_id ASC
            """
        )
        items = [serialize_item(r) for r in cursor.fetchall()]

        cursor.execute(
            """
            SELECT s.sale_id, s.invoice_number, s.sale_date, s.total_amount,
                   s.payment_status, s.sale_status,
                   CONCAT(c.first_name, ' ', COALESCE(c.last_name, '')) AS customer_name
            FROM sales s
            JOIN customers c ON s.customer_id = c.customer_id
            ORDER BY s.sale_id DESC
            LIMIT 5
            """
        )
        recent_sales = cursor.fetchall()

        cursor.execute(
            """
            SELECT item_id, item_code, item_name, metal_type, stock_quantity, selling_price
            FROM jewellery_items
            WHERE stock_quantity <= 5
            ORDER BY stock_quantity ASC
            LIMIT 5
            """
        )
        low_stock_items = cursor.fetchall()

        return render_template(
            "dashboard.html",
            items=items,
            recent_sales=recent_sales,
            low_stock_items=low_stock_items,
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/studio-3d")
@login_required
def studio_3d():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT j.*, c.category_name
            FROM jewellery_items j
            JOIN categories c ON j.category_id = c.category_id
            ORDER BY j.item_id ASC
            """
        )
        items = [serialize_item(r) for r in cursor.fetchall()]
        selected_id = request.args.get("item_id", type=int)
        return render_template("studio_3d.html", items=items, selected_id=selected_id)
    finally:
        cursor.close()
        connection.close()


@app.route("/test-db")
def test_db():
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute("SHOW TABLES")
        tables = cursor.fetchall()
        cursor.close()
        connection.close()
        return {
            "status": "success",
            "database": app.config["MYSQL_DATABASE"],
            "tables": [table[0] for table in tables],
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}, 500


@app.route("/api/dashboard-stats")
@login_required
def dashboard_stats():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("SELECT COUNT(*) AS total FROM jewellery_items")
        products = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM customers")
        customers = cursor.fetchone()["total"]

        cursor.execute(
            """
            SELECT COALESCE(SUM(total_amount), 0) AS total
            FROM sales
            WHERE sale_status != 'Cancelled'
            """
        )
        sales = float(cursor.fetchone()["total"])

        cursor.execute(
            """
            SELECT COUNT(*) AS total
            FROM jewellery_items
            WHERE stock_quantity <= 5
            """
        )
        low_stock = cursor.fetchone()["total"]

        cursor.execute(
            """
            SELECT COALESCE(SUM(total_amount), 0) AS total
            FROM purchases
            WHERE purchase_status != 'Cancelled'
            """
        )
        purchases = float(cursor.fetchone()["total"])

        return jsonify(
            {
                "products": products,
                "customers": customers,
                "sales": sales,
                "low_stock": low_stock,
                "purchases": purchases,
            }
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/api/items/<int:item_id>")
@login_required
def api_item_detail(item_id):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT j.*, c.category_name
            FROM jewellery_items j
            JOIN categories c ON j.category_id = c.category_id
            WHERE j.item_id = %s
            """,
            (item_id,),
        )
        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Item not found"}), 404
        return jsonify(serialize_item(row))
    finally:
        cursor.close()
        connection.close()


# ---------------------------------------------------------------------------
# Inventory & Products
# ---------------------------------------------------------------------------
@app.route("/inventory")
@login_required
def inventory():
    search = request.args.get("q", "").strip()
    metal_filter = request.args.get("metal", "").strip()
    category_filter = request.args.get("category_id", "").strip()

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        query = """
            SELECT j.*, c.category_name
            FROM jewellery_items j
            JOIN categories c ON j.category_id = c.category_id
            WHERE 1=1
        """
        params = []
        if search:
            query += " AND (j.item_name LIKE %s OR j.item_code LIKE %s)"
            like = f"%{search}%"
            params.extend([like, like])
        if metal_filter:
            query += " AND j.metal_type = %s"
            params.append(metal_filter)
        if category_filter:
            query += " AND j.category_id = %s"
            params.append(category_filter)

        query += " ORDER BY j.item_id DESC"
        cursor.execute(query, tuple(params))
        raw_items = cursor.fetchall()
        items = [serialize_item(r) for r in raw_items]

        cursor.execute("SELECT * FROM categories ORDER BY category_name")
        categories = cursor.fetchall()

        return render_template(
            "inventory.html",
            items=items,
            categories=categories,
            search=search,
            metal_filter=metal_filter,
            category_filter=category_filter,
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/add-product", methods=["GET", "POST"])
@login_required
def add_product():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        if request.method == "POST":
            try:
                query = """
                    INSERT INTO jewellery_items (
                        item_code, item_name, category_id,
                        metal_type, purity, gross_weight,
                        stone_weight, making_charges,
                        selling_price, stock_quantity, description
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """
                values = (
                    request.form["item_code"].strip(),
                    request.form["item_name"].strip(),
                    request.form["category_id"],
                    request.form["metal_type"],
                    request.form["purity"].strip(),
                    request.form["gross_weight"],
                    request.form["stone_weight"] or 0,
                    request.form["making_charges"] or 0,
                    request.form["selling_price"],
                    request.form["stock_quantity"] or 0,
                    request.form.get("description", "").strip(),
                )
                cursor.execute(query, values)
                connection.commit()
                flash("Jewellery product added to inventory.", "success")
                return redirect(url_for("inventory"))
            except mysql.connector.Error as err:
                connection.rollback()
                flash(f"Could not add product: {err.msg}", "error")

        cursor.execute("SELECT * FROM categories ORDER BY category_name")
        categories = cursor.fetchall()
        return render_template("add_product.html", categories=categories)
    finally:
        cursor.close()
        connection.close()


@app.route("/edit-product/<int:item_id>", methods=["GET", "POST"])
@login_required
def edit_product(item_id):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        if request.method == "POST":
            try:
                query = """
                    UPDATE jewellery_items
                    SET item_code=%s, item_name=%s, category_id=%s,
                        metal_type=%s, purity=%s, gross_weight=%s,
                        stone_weight=%s, making_charges=%s,
                        selling_price=%s, stock_quantity=%s, description=%s
                    WHERE item_id=%s
                """
                values = (
                    request.form["item_code"].strip(),
                    request.form["item_name"].strip(),
                    request.form["category_id"],
                    request.form["metal_type"],
                    request.form["purity"].strip(),
                    request.form["gross_weight"],
                    request.form["stone_weight"] or 0,
                    request.form["making_charges"] or 0,
                    request.form["selling_price"],
                    request.form["stock_quantity"] or 0,
                    request.form.get("description", "").strip(),
                    item_id,
                )
                cursor.execute(query, values)
                connection.commit()
                flash("Product updated successfully.", "success")
                return redirect(url_for("inventory"))
            except mysql.connector.Error as err:
                connection.rollback()
                flash(f"Update failed: {err.msg}", "error")

        cursor.execute("SELECT * FROM jewellery_items WHERE item_id=%s", (item_id,))
        item = cursor.fetchone()
        if not item:
            flash("Product not found.", "error")
            return redirect(url_for("inventory"))

        cursor.execute("SELECT * FROM categories ORDER BY category_name")
        categories = cursor.fetchall()
        return render_template("edit_product.html", item=item, categories=categories)
    finally:
        cursor.close()
        connection.close()


@app.route("/delete-product/<int:item_id>", methods=["POST"])
@login_required
def delete_product(item_id):
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("DELETE FROM jewellery_items WHERE item_id = %s", (item_id,))
        connection.commit()
        flash("Product removed from inventory.", "success")
    except mysql.connector.Error:
        connection.rollback()
        flash(
            "Cannot delete this item because it is referenced in existing sales or purchase records.",
            "error",
        )
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("inventory"))


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------
@app.route("/customers")
@login_required
def customers():
    search = request.args.get("q", "").strip()
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        query = """
            SELECT c.*,
                   COUNT(DISTINCT s.sale_id) AS total_orders,
                   COALESCE(SUM(CASE WHEN s.sale_status != 'Cancelled' THEN s.total_amount ELSE 0 END), 0) AS total_spent
            FROM customers c
            LEFT JOIN sales s ON c.customer_id = s.customer_id
            WHERE 1=1
        """
        params = []
        if search:
            query += " AND (c.first_name LIKE %s OR c.last_name LIKE %s OR c.phone LIKE %s OR c.email LIKE %s)"
            like = f"%{search}%"
            params.extend([like, like, like, like])

        query += " GROUP BY c.customer_id ORDER BY c.customer_id DESC"
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
        return render_template("customers.html", customers=rows, search=search)
    finally:
        cursor.close()
        connection.close()


@app.route("/customers/add", methods=["POST"])
@login_required
def add_customer():
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO customers (first_name, last_name, phone, email, address)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                request.form["first_name"].strip(),
                request.form.get("last_name", "").strip() or None,
                request.form.get("phone", "").strip() or None,
                request.form.get("email", "").strip() or None,
                request.form.get("address", "").strip() or None,
            ),
        )
        connection.commit()
        flash("Customer added successfully.", "success")
    except mysql.connector.Error as err:
        connection.rollback()
        flash(f"Could not add customer: {err.msg}", "error")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("customers"))


@app.route("/customers/edit/<int:customer_id>", methods=["POST"])
@login_required
def edit_customer(customer_id):
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            UPDATE customers
            SET first_name=%s, last_name=%s, phone=%s, email=%s, address=%s
            WHERE customer_id=%s
            """,
            (
                request.form["first_name"].strip(),
                request.form.get("last_name", "").strip() or None,
                request.form.get("phone", "").strip() or None,
                request.form.get("email", "").strip() or None,
                request.form.get("address", "").strip() or None,
                customer_id,
            ),
        )
        connection.commit()
        flash("Customer updated.", "success")
    except mysql.connector.Error as err:
        connection.rollback()
        flash(f"Could not update customer: {err.msg}", "error")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("customers"))


@app.route("/customers/delete/<int:customer_id>", methods=["POST"])
@login_required
def delete_customer(customer_id):
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("DELETE FROM customers WHERE customer_id = %s", (customer_id,))
        connection.commit()
        flash("Customer deleted.", "success")
    except mysql.connector.Error:
        connection.rollback()
        flash("Cannot delete customer with existing sales invoices.", "error")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("customers"))


# ---------------------------------------------------------------------------
# Suppliers
# ---------------------------------------------------------------------------
@app.route("/suppliers")
@login_required
def suppliers():
    search = request.args.get("q", "").strip()
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        query = """
            SELECT sp.*,
                   COUNT(DISTINCT p.purchase_id) AS total_orders,
                   COALESCE(SUM(CASE WHEN p.purchase_status != 'Cancelled' THEN p.total_amount ELSE 0 END), 0) AS total_supplied
            FROM suppliers sp
            LEFT JOIN purchases p ON sp.supplier_id = p.supplier_id
            WHERE 1=1
        """
        params = []
        if search:
            query += " AND (sp.supplier_name LIKE %s OR sp.contact_person LIKE %s OR sp.phone LIKE %s OR sp.gst_number LIKE %s)"
            like = f"%{search}%"
            params.extend([like, like, like, like])

        query += " GROUP BY sp.supplier_id ORDER BY sp.supplier_id DESC"
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
        return render_template("suppliers.html", suppliers=rows, search=search)
    finally:
        cursor.close()
        connection.close()


@app.route("/suppliers/add", methods=["POST"])
@login_required
def add_supplier():
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO suppliers (supplier_name, contact_person, phone, email, address, gst_number)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                request.form["supplier_name"].strip(),
                request.form.get("contact_person", "").strip() or None,
                request.form.get("phone", "").strip() or None,
                request.form.get("email", "").strip() or None,
                request.form.get("address", "").strip() or None,
                request.form.get("gst_number", "").strip() or None,
            ),
        )
        connection.commit()
        flash("Supplier added successfully.", "success")
    except mysql.connector.Error as err:
        connection.rollback()
        flash(f"Could not add supplier: {err.msg}", "error")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("suppliers"))


@app.route("/suppliers/edit/<int:supplier_id>", methods=["POST"])
@login_required
def edit_supplier(supplier_id):
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            UPDATE suppliers
            SET supplier_name=%s, contact_person=%s, phone=%s, email=%s, address=%s, gst_number=%s
            WHERE supplier_id=%s
            """,
            (
                request.form["supplier_name"].strip(),
                request.form.get("contact_person", "").strip() or None,
                request.form.get("phone", "").strip() or None,
                request.form.get("email", "").strip() or None,
                request.form.get("address", "").strip() or None,
                request.form.get("gst_number", "").strip() or None,
                supplier_id,
            ),
        )
        connection.commit()
        flash("Supplier updated.", "success")
    except mysql.connector.Error as err:
        connection.rollback()
        flash(f"Could not update supplier: {err.msg}", "error")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("suppliers"))


@app.route("/suppliers/delete/<int:supplier_id>", methods=["POST"])
@login_required
def delete_supplier(supplier_id):
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("DELETE FROM suppliers WHERE supplier_id = %s", (supplier_id,))
        connection.commit()
        flash("Supplier deleted.", "success")
    except mysql.connector.Error:
        connection.rollback()
        flash("Cannot delete supplier with existing purchase records.", "error")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("suppliers"))


# ---------------------------------------------------------------------------
# Sales & Invoices
# ---------------------------------------------------------------------------
@app.route("/sales")
@login_required
def sales():
    status_filter = request.args.get("payment_status", "").strip()
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        query = """
            SELECT s.*,
                   CONCAT(c.first_name, ' ', COALESCE(c.last_name, '')) AS customer_name,
                   c.phone AS customer_phone,
                   CONCAT(e.first_name, ' ', COALESCE(e.last_name, '')) AS employee_name
            FROM sales s
            JOIN customers c ON s.customer_id = c.customer_id
            LEFT JOIN employees e ON s.employee_id = e.employee_id
            WHERE 1=1
        """
        params = []
        if status_filter:
            query += " AND s.payment_status = %s"
            params.append(status_filter)
        query += " ORDER BY s.sale_id DESC"
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
        return render_template("sales.html", sales=rows, status_filter=status_filter)
    finally:
        cursor.close()
        connection.close()


@app.route("/sales/new", methods=["GET", "POST"])
@login_required
def new_sale():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        if request.method == "POST":
            item_ids = request.form.getlist("item_id[]")
            quantities = request.form.getlist("quantity[]")
            unit_prices = request.form.getlist("unit_price[]")

            if not item_ids:
                flash("Add at least one jewellery item to create a sale.", "error")
                return redirect(url_for("new_sale"))

            try:
                connection.start_transaction()
                line_items = []
                subtotal = Decimal("0.00")

                for iid, qty_raw, price_raw in zip(item_ids, quantities, unit_prices):
                    if not iid:
                        continue
                    qty = int(qty_raw)
                    unit_price = Decimal(str(price_raw))
                    line_sub = unit_price * qty
                    subtotal += line_sub
                    line_items.append((int(iid), qty, unit_price, line_sub))

                if not line_items:
                    raise ValueError("Please select at least one valid product.")

                discount = Decimal(str(request.form.get("discount_amount") or 0))
                tax_rate = Decimal(str(request.form.get("tax_rate") or 0))
                taxable = max(subtotal - discount, Decimal("0.00"))
                tax_amount = (taxable * tax_rate / Decimal("100")).quantize(Decimal("0.01"))
                total_amount = max(taxable + tax_amount, Decimal("0.00"))

                initial_paid = Decimal(str(request.form.get("initial_payment") or 0))
                if initial_paid <= 0:
                    pay_status = "Pending"
                elif initial_paid >= total_amount:
                    pay_status = "Paid"
                else:
                    pay_status = "Partial"

                cursor.execute(
                    """
                    INSERT INTO sales (
                        customer_id, employee_id, invoice_number, sale_date,
                        subtotal, discount_amount, tax_amount, total_amount,
                        payment_status, sale_status, notes
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'Completed',%s)
                    """,
                    (
                        request.form["customer_id"],
                        request.form.get("employee_id") or None,
                        request.form["invoice_number"].strip(),
                        request.form["sale_date"],
                        subtotal,
                        discount,
                        tax_amount,
                        total_amount,
                        pay_status,
                        request.form.get("notes", "").strip() or None,
                    ),
                )
                sale_id = cursor.lastrowid

                # Trigger before_sale_detail_insert checks stock; after_sale_detail_insert deducts stock
                for iid, qty, unit_price, line_sub in line_items:
                    cursor.execute(
                        """
                        INSERT INTO sale_details (sale_id, item_id, quantity, unit_price, subtotal)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        (sale_id, iid, qty, unit_price, line_sub),
                    )

                if initial_paid > 0:
                    cursor.execute(
                        """
                        INSERT INTO payments (
                            sale_id, purchase_id, payment_type, payment_method,
                            amount, payment_date, transaction_reference, payment_status
                        )
                        VALUES (%s, NULL, 'Sale', %s, %s, %s, %s, 'Successful')
                        """,
                        (
                            sale_id,
                            request.form.get("payment_method", "Cash"),
                            initial_paid,
                            request.form["sale_date"],
                            request.form.get("transaction_reference", "").strip() or None,
                        ),
                    )
                    recalc_sale_payment_status(cursor, sale_id)

                connection.commit()
                flash("Sale invoice created and stock updated.", "success")
                return redirect(url_for("sale_detail", sale_id=sale_id))

            except (mysql.connector.Error, ValueError) as err:
                connection.rollback()
                msg = getattr(err, "msg", str(err))
                flash(f"Could not complete sale: {msg}", "error")

        cursor.execute("SELECT * FROM customers ORDER BY first_name")
        customers_list = cursor.fetchall()
        cursor.execute("SELECT * FROM employees WHERE status='Active' ORDER BY first_name")
        employees_list = cursor.fetchall()
        cursor.execute("SELECT * FROM jewellery_items WHERE stock_quantity > 0 ORDER BY item_name")
        items_list = [serialize_item(r) for r in cursor.fetchall()]

        cursor.execute("SELECT COALESCE(MAX(sale_id), 0) + 1 AS next_id FROM sales")
        next_num = cursor.fetchone()["next_id"]
        suggested_invoice = f"SALE-{next_num:03d}"

        return render_template(
            "sale_form.html",
            customers=customers_list,
            employees=employees_list,
            items=items_list,
            suggested_invoice=suggested_invoice,
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/sales/<int:sale_id>")
@login_required
def sale_detail(sale_id):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT s.*,
                   CONCAT(c.first_name, ' ', COALESCE(c.last_name, '')) AS customer_name,
                   c.phone AS customer_phone, c.email AS customer_email, c.address AS customer_address,
                   CONCAT(e.first_name, ' ', COALESCE(e.last_name, '')) AS employee_name
            FROM sales s
            JOIN customers c ON s.customer_id = c.customer_id
            LEFT JOIN employees e ON s.employee_id = e.employee_id
            WHERE s.sale_id = %s
            """,
            (sale_id,),
        )
        sale = cursor.fetchone()
        if not sale:
            flash("Sale invoice not found.", "error")
            return redirect(url_for("sales"))

        cursor.execute(
            """
            SELECT sd.*, j.item_code, j.item_name, j.metal_type, j.purity, j.gross_weight
            FROM sale_details sd
            JOIN jewellery_items j ON sd.item_id = j.item_id
            WHERE sd.sale_id = %s
            """,
            (sale_id,),
        )
        details = cursor.fetchall()

        cursor.execute(
            """
            SELECT * FROM payments
            WHERE sale_id = %s AND payment_type = 'Sale'
            ORDER BY payment_date DESC, payment_id DESC
            """,
            (sale_id,),
        )
        sale_payments = cursor.fetchall()
        total_paid = sum(
            Decimal(str(p["amount"]))
            for p in sale_payments
            if p["payment_status"] == "Successful"
        )
        balance_due = max(Decimal(str(sale["total_amount"])) - total_paid, Decimal("0.00"))

        return render_template(
            "sale_detail.html",
            sale=sale,
            details=details,
            payments=sale_payments,
            total_paid=total_paid,
            balance_due=balance_due,
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/sales/<int:sale_id>/status", methods=["POST"])
@login_required
def update_sale_status(sale_id):
    new_status = request.form.get("sale_status")
    if new_status not in ("Completed", "Pending", "Cancelled"):
        flash("Invalid sale status.", "error")
        return redirect(url_for("sale_detail", sale_id=sale_id))

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "UPDATE sales SET sale_status = %s WHERE sale_id = %s",
            (new_status, sale_id),
        )
        connection.commit()
        flash(f"Sale status updated to {new_status}.", "success")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("sale_detail", sale_id=sale_id))


# ---------------------------------------------------------------------------
# Purchases
# ---------------------------------------------------------------------------
@app.route("/purchases")
@login_required
def purchases():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT p.*, sp.supplier_name,
                   CONCAT(e.first_name, ' ', COALESCE(e.last_name, '')) AS employee_name
            FROM purchases p
            JOIN suppliers sp ON p.supplier_id = sp.supplier_id
            LEFT JOIN employees e ON p.employee_id = e.employee_id
            ORDER BY p.purchase_id DESC
            """
        )
        rows = cursor.fetchall()
        return render_template("purchases.html", purchases=rows)
    finally:
        cursor.close()
        connection.close()


@app.route("/purchases/new", methods=["GET", "POST"])
@login_required
def new_purchase():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        if request.method == "POST":
            item_ids = request.form.getlist("item_id[]")
            quantities = request.form.getlist("quantity[]")
            unit_prices = request.form.getlist("unit_price[]")

            try:
                connection.start_transaction()
                line_items = []
                total_amount = Decimal("0.00")

                for iid, qty_raw, price_raw in zip(item_ids, quantities, unit_prices):
                    if not iid:
                        continue
                    qty = int(qty_raw)
                    unit_price = Decimal(str(price_raw))
                    line_sub = unit_price * qty
                    total_amount += line_sub
                    line_items.append((int(iid), qty, unit_price, line_sub))

                if not line_items:
                    raise ValueError("Please add at least one product line item.")

                initial_paid = Decimal(str(request.form.get("initial_payment") or 0))
                if initial_paid <= 0:
                    pay_status = "Pending"
                elif initial_paid >= total_amount:
                    pay_status = "Paid"
                else:
                    pay_status = "Partial"

                cursor.execute(
                    """
                    INSERT INTO purchases (
                        supplier_id, employee_id, invoice_number, purchase_date,
                        total_amount, payment_status, purchase_status, notes
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                    """,
                    (
                        request.form["supplier_id"],
                        request.form.get("employee_id") or None,
                        request.form["invoice_number"].strip(),
                        request.form["purchase_date"],
                        total_amount,
                        pay_status,
                        request.form.get("purchase_status", "Received"),
                        request.form.get("notes", "").strip() or None,
                    ),
                )
                purchase_id = cursor.lastrowid

                # Trigger after_purchase_detail_insert automatically adds stock_quantity
                for iid, qty, unit_price, line_sub in line_items:
                    cursor.execute(
                        """
                        INSERT INTO purchase_details (purchase_id, item_id, quantity, unit_price, subtotal)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        (purchase_id, iid, qty, unit_price, line_sub),
                    )

                if initial_paid > 0:
                    cursor.execute(
                        """
                        INSERT INTO payments (
                            sale_id, purchase_id, payment_type, payment_method,
                            amount, payment_date, transaction_reference, payment_status
                        )
                        VALUES (NULL, %s, 'Purchase', %s, %s, %s, %s, 'Successful')
                        """,
                        (
                            purchase_id,
                            request.form.get("payment_method", "Bank Transfer"),
                            initial_paid,
                            request.form["purchase_date"],
                            request.form.get("transaction_reference", "").strip() or None,
                        ),
                    )
                    recalc_purchase_payment_status(cursor, purchase_id)

                connection.commit()
                flash("Purchase order recorded and inventory restocked.", "success")
                return redirect(url_for("purchase_detail", purchase_id=purchase_id))

            except (mysql.connector.Error, ValueError) as err:
                connection.rollback()
                msg = getattr(err, "msg", str(err))
                flash(f"Could not record purchase: {msg}", "error")

        cursor.execute("SELECT * FROM suppliers ORDER BY supplier_name")
        suppliers_list = cursor.fetchall()
        cursor.execute("SELECT * FROM employees WHERE status='Active' ORDER BY first_name")
        employees_list = cursor.fetchall()
        cursor.execute("SELECT * FROM jewellery_items ORDER BY item_name")
        items_list = [serialize_item(r) for r in cursor.fetchall()]

        cursor.execute("SELECT COALESCE(MAX(purchase_id), 0) + 1 AS next_id FROM purchases")
        next_num = cursor.fetchone()["next_id"]
        suggested_invoice = f"INV-{next_num:03d}"

        return render_template(
            "purchase_form.html",
            suppliers=suppliers_list,
            employees=employees_list,
            items=items_list,
            suggested_invoice=suggested_invoice,
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/purchases/<int:purchase_id>")
@login_required
def purchase_detail(purchase_id):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT p.*, sp.supplier_name, sp.contact_person, sp.phone AS supplier_phone,
                   sp.gst_number, sp.address AS supplier_address,
                   CONCAT(e.first_name, ' ', COALESCE(e.last_name, '')) AS employee_name
            FROM purchases p
            JOIN suppliers sp ON p.supplier_id = sp.supplier_id
            LEFT JOIN employees e ON p.employee_id = e.employee_id
            WHERE p.purchase_id = %s
            """,
            (purchase_id,),
        )
        purchase = cursor.fetchone()
        if not purchase:
            flash("Purchase order not found.", "error")
            return redirect(url_for("purchases"))

        cursor.execute(
            """
            SELECT pd.*, j.item_code, j.item_name, j.metal_type, j.purity
            FROM purchase_details pd
            JOIN jewellery_items j ON pd.item_id = j.item_id
            WHERE pd.purchase_id = %s
            """,
            (purchase_id,),
        )
        details = cursor.fetchall()

        cursor.execute(
            """
            SELECT * FROM payments
            WHERE purchase_id = %s AND payment_type = 'Purchase'
            ORDER BY payment_date DESC, payment_id DESC
            """,
            (purchase_id,),
        )
        purchase_payments = cursor.fetchall()
        total_paid = sum(
            Decimal(str(p["amount"]))
            for p in purchase_payments
            if p["payment_status"] == "Successful"
        )
        balance_due = max(Decimal(str(purchase["total_amount"])) - total_paid, Decimal("0.00"))

        return render_template(
            "purchase_detail.html",
            purchase=purchase,
            details=details,
            payments=purchase_payments,
            total_paid=total_paid,
            balance_due=balance_due,
        )
    finally:
        cursor.close()
        connection.close()


# ---------------------------------------------------------------------------
# Payments
# ---------------------------------------------------------------------------
@app.route("/payments")
@login_required
def payments():
    type_filter = request.args.get("type", "").strip()
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        query = """
            SELECT py.*,
                   s.invoice_number AS sale_invoice,
                   p.invoice_number AS purchase_invoice
            FROM payments py
            LEFT JOIN sales s ON py.sale_id = s.sale_id
            LEFT JOIN purchases p ON py.purchase_id = p.purchase_id
            WHERE 1=1
        """
        params = []
        if type_filter in ("Sale", "Purchase"):
            query += " AND py.payment_type = %s"
            params.append(type_filter)
        query += " ORDER BY py.payment_id DESC"
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()

        cursor.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN payment_type='Sale' AND payment_status='Successful' THEN amount ELSE 0 END), 0) AS total_received,
                COALESCE(SUM(CASE WHEN payment_type='Purchase' AND payment_status='Successful' THEN amount ELSE 0 END), 0) AS total_paid_out
            FROM payments
            """
        )
        summary = cursor.fetchone()

        cursor.execute(
            """
            SELECT sale_id, invoice_number, total_amount, payment_status
            FROM sales WHERE sale_status != 'Cancelled' ORDER BY sale_id DESC
            """
        )
        sales_list = cursor.fetchall()

        cursor.execute(
            """
            SELECT purchase_id, invoice_number, total_amount, payment_status
            FROM purchases WHERE purchase_status != 'Cancelled' ORDER BY purchase_id DESC
            """
        )
        purchases_list = cursor.fetchall()

        return render_template(
            "payments.html",
            payments=rows,
            summary=summary,
            sales_list=sales_list,
            purchases_list=purchases_list,
            type_filter=type_filter,
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/payments/add", methods=["POST"])
@login_required
def add_payment():
    payment_type = request.form.get("payment_type")
    sale_id = request.form.get("sale_id") or None
    purchase_id = request.form.get("purchase_id") or None

    if payment_type == "Sale":
        purchase_id = None
    elif payment_type == "Purchase":
        sale_id = None

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        connection.start_transaction()
        cursor.execute(
            """
            INSERT INTO payments (
                sale_id, purchase_id, payment_type, payment_method,
                amount, payment_date, transaction_reference, payment_status, notes
            )
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            (
                sale_id,
                purchase_id,
                payment_type,
                request.form["payment_method"],
                request.form["amount"],
                request.form["payment_date"],
                request.form.get("transaction_reference", "").strip() or None,
                request.form.get("payment_status", "Successful"),
                request.form.get("notes", "").strip() or None,
            ),
        )
        if payment_type == "Sale" and sale_id:
            recalc_sale_payment_status(cursor, int(sale_id))
        elif payment_type == "Purchase" and purchase_id:
            recalc_purchase_payment_status(cursor, int(purchase_id))

        connection.commit()
        flash("Payment recorded and invoice status updated.", "success")
    except mysql.connector.Error as err:
        connection.rollback()
        flash(f"Payment error: {err.msg}", "error")
    finally:
        cursor.close()
        connection.close()

    next_url = request.form.get("next_url")
    if next_url:
        return redirect(next_url)
    return redirect(url_for("payments"))


# ---------------------------------------------------------------------------
# Reports (Powered by MySQL Views & Stored Procedures)
# ---------------------------------------------------------------------------
@app.route("/reports")
@login_required
def reports():
    stock_limit = request.args.get("stock_limit", default=5, type=int)
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM customersalesreport ORDER BY sale_id DESC")
        sales_report = cursor.fetchall()

        cursor.execute("SELECT * FROM purchasereport ORDER BY purchase_id DESC")
        purchase_report = cursor.fetchall()

        cursor.execute("SELECT * FROM paymentreport ORDER BY payment_id DESC")
        payment_report = cursor.fetchall()

        cursor.execute("SELECT * FROM jewelleryinventory ORDER BY item_id DESC")
        inventory_report = cursor.fetchall()

        # Call stored procedure GetLowStockItems(stockLimit)
        proc_cursor = connection.cursor()
        proc_cursor.callproc("GetLowStockItems", (stock_limit,))
        low_stock_report = []
        for res in proc_cursor.stored_results():
            cols = res.column_names
            low_stock_report = [dict(zip(cols, row)) for row in res.fetchall()]
        proc_cursor.close()

        return render_template(
            "reports.html",
            sales_report=sales_report,
            purchase_report=purchase_report,
            payment_report=payment_report,
            inventory_report=inventory_report,
            low_stock_report=low_stock_report,
            stock_limit=stock_limit,
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/reports/export/<report_type>")
@login_required
def export_report(report_type):
    view_map = {
        "sales": "SELECT * FROM customersalesreport ORDER BY sale_id DESC",
        "purchases": "SELECT * FROM purchasereport ORDER BY purchase_id DESC",
        "payments": "SELECT * FROM paymentreport ORDER BY payment_id DESC",
        "inventory": "SELECT * FROM jewelleryinventory ORDER BY item_id DESC",
    }
    if report_type not in view_map:
        return "Invalid report type", 400

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(view_map[report_type])
        rows = cursor.fetchall()

        output = io.StringIO()
        if rows:
            writer = csv.DictWriter(output, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=luxe_{report_type}_report.csv"
            },
        )
    finally:
        cursor.close()
        connection.close()


# ---------------------------------------------------------------------------
# Settings (Categories, Employees, Users)
# ---------------------------------------------------------------------------
@app.route("/settings")
@login_required
def settings():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT c.*, COUNT(j.item_id) AS item_count
            FROM categories c
            LEFT JOIN jewellery_items j ON c.category_id = j.category_id
            GROUP BY c.category_id
            ORDER BY c.category_id
            """
        )
        categories = cursor.fetchall()

        cursor.execute("SELECT * FROM employees ORDER BY employee_id")
        employees_list = cursor.fetchall()

        cursor.execute(
            """
            SELECT u.user_id, u.username, u.role, u.account_status, u.created_at,
                   CONCAT(e.first_name, ' ', COALESCE(e.last_name, '')) AS employee_name
            FROM users u
            LEFT JOIN employees e ON u.employee_id = e.employee_id
            ORDER BY u.user_id
            """
        )
        users_list = cursor.fetchall()

        return render_template(
            "settings.html",
            categories=categories,
            employees=employees_list,
            users=users_list,
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/settings/categories/add", methods=["POST"])
@login_required
def add_category():
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "INSERT INTO categories (category_name, description) VALUES (%s, %s)",
            (
                request.form["category_name"].strip(),
                request.form.get("description", "").strip() or None,
            ),
        )
        connection.commit()
        flash("Category added.", "success")
    except mysql.connector.Error as err:
        connection.rollback()
        flash(f"Could not add category: {err.msg}", "error")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("settings"))


@app.route("/settings/categories/delete/<int:category_id>", methods=["POST"])
@login_required
def delete_category(category_id):
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("DELETE FROM categories WHERE category_id = %s", (category_id,))
        connection.commit()
        flash("Category deleted.", "success")
    except mysql.connector.Error:
        connection.rollback()
        flash("Cannot delete category in use by inventory items.", "error")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("settings"))


@app.route("/settings/employees/add", methods=["POST"])
@login_required
def add_employee():
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO employees (first_name, last_name, phone, email, designation, salary, hire_date, address, status)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'Active')
            """,
            (
                request.form["first_name"].strip(),
                request.form.get("last_name", "").strip() or None,
                request.form.get("phone", "").strip() or None,
                request.form.get("email", "").strip() or None,
                request.form["designation"].strip(),
                request.form.get("salary") or 0,
                request.form.get("hire_date") or date.today().isoformat(),
                request.form.get("address", "").strip() or None,
            ),
        )
        connection.commit()
        flash("Employee added.", "success")
    except mysql.connector.Error as err:
        connection.rollback()
        flash(f"Could not add employee: {err.msg}", "error")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("settings"))


@app.route("/settings/employees/toggle/<int:employee_id>", methods=["POST"])
@login_required
def toggle_employee(employee_id):
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            UPDATE employees
            SET status = CASE WHEN status = 'Active' THEN 'Inactive' ELSE 'Active' END
            WHERE employee_id = %s
            """,
            (employee_id,),
        )
        connection.commit()
        flash("Employee status updated.", "success")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("settings"))


@app.route("/settings/users/password", methods=["POST"])
@login_required
def update_user_password():
    user_id = request.form["user_id"]
    new_password = request.form["new_password"]
    if len(new_password) < 4:
        flash("Password must be at least 4 characters.", "error")
        return redirect(url_for("settings"))

    pw_hash = bcrypt.generate_password_hash(new_password).decode("utf-8")
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "UPDATE users SET password_hash = %s WHERE user_id = %s",
            (pw_hash, user_id),
        )
        connection.commit()
        flash("User password updated securely with bcrypt.", "success")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("settings"))


if __name__ == "__main__":
    app.run(debug=True)
