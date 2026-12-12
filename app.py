from datetime import date
from decimal import Decimal, InvalidOperation
import csv
import io
import json
import os
import uuid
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
from gemini_service import (
    PURITY_OPTIONS,
    analyze_jewellery_photo_for_3d,
    calculate_price_with_gemini,
    ensure_pricing_tables,
    get_gemini_api_key,
    get_metal_rates,
    get_setting,
    import_product_from_url,
    refresh_metal_rates_with_gemini,
    set_setting,
    upsert_metal_rate,
)

app = Flask(__name__)
app.config.from_object(Config)
bcrypt = Bcrypt(app)
_PRICING_SCHEMA_READY = False

ALLOWED_METALS = ("Gold", "Silver", "Platinum", "Diamond", "Gemstone")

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
        port=app.config.get("MYSQL_PORT", 3306),
    )


def ensure_pricing_ready(connection, cursor) -> None:
    """Create and seed metal_rates/app_settings tables once per app lifecycle."""
    global _PRICING_SCHEMA_READY
    if _PRICING_SCHEMA_READY:
        return
    ensure_pricing_tables(cursor)
    connection.commit()
    _PRICING_SCHEMA_READY = True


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


def _default_item_image(row: dict) -> str:
    """Return a studio jewellery photo fallback matching the item's design/metal."""
    text = f"{row.get('item_name', '')} {row.get('metal_type', '')}".lower()
    if "ring" in text or "diamond" in text:
        return "/static/images/jewels/diamond_ring.jpg"
    if "bracelet" in text or "bangle" in text or "platinum" in text:
        return "/static/images/jewels/platinum_bracelet.jpg"
    if "anklet" in text or "silver" in text:
        return "/static/images/jewels/silver_anklet.jpg"
    return "/static/images/jewels/gold_necklace.jpg"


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
        "image_url": row.get("image_url") or _default_item_image(row),
        "source_url": row.get("source_url") or "",
    }


def _save_uploaded_product_image(file_storage) -> str:
    """Save an uploaded product photo under static/uploads/products and return its URL path."""
    if not file_storage or not file_storage.filename:
        return ""
    mime = (file_storage.mimetype or "").lower()
    ext_map = {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
    }
    if mime not in ext_map:
        raise ValueError("Uploaded product photo must be PNG, JPG, WEBP, or GIF.")
    data = file_storage.read()
    if len(data) > 10 * 1024 * 1024:
        raise ValueError("Uploaded product photo must be 10 MB or smaller.")
    upload_dir = os.path.join(app.root_path, "static", "uploads", "products")
    os.makedirs(upload_dir, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext_map[mime]}"
    with open(os.path.join(upload_dir, filename), "wb") as f:
        f.write(data)
    return url_for("static", filename=f"uploads/products/{filename}")


def _parse_decimal(raw: str | None, field_label: str, default: str | None = None) -> Decimal:
    """Parse a decimal form field cleanly with a descriptive ValueError."""
    text = (raw or "").strip()
    if not text:
        if default is not None:
            return Decimal(default)
        raise ValueError(f"{field_label} is required.")
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"{field_label} must be a valid number.") from exc


def validate_product_form(form, cursor, exclude_item_id: int | None = None) -> tuple[tuple, dict]:
    """Validate and normalize inventory product form data, preventing weight/price/duplicate loopholes."""
    item_code = (form.get("item_code") or "").strip().upper()
    item_name = (form.get("item_name") or "").strip()
    category_raw = (form.get("category_id") or "").strip()
    metal_type = (form.get("metal_type") or "").strip()
    purity = (form.get("purity") or "").strip()
    description = (form.get("description") or "").strip()

    image_url = (form.get("image_url") or "").strip()[:500]
    source_url = (form.get("source_url") or "").strip()[:500]

    preserved = {
        "item_code": item_code,
        "item_name": item_name,
        "category_id": category_raw,
        "metal_type": metal_type,
        "purity": purity,
        "gross_weight": (form.get("gross_weight") or "").strip(),
        "stone_weight": (form.get("stone_weight") or "0").strip(),
        "making_charges": (form.get("making_charges") or "0").strip(),
        "selling_price": (form.get("selling_price") or "").strip(),
        "stock_quantity": (form.get("stock_quantity") or "0").strip(),
        "description": description,
        "image_url": image_url,
        "source_url": source_url,
    }

    if not item_code:
        raise ValueError("Item Code cannot be empty or whitespace.")
    if len(item_code) > 30:
        raise ValueError("Item Code must be 30 characters or fewer.")
    if not item_name:
        raise ValueError("Product Name cannot be empty or whitespace.")
    if not category_raw or not category_raw.isdigit():
        raise ValueError("Please select a valid category.")
    category_id = int(category_raw)
    cursor.execute("SELECT category_id FROM categories WHERE category_id = %s", (category_id,))
    if not cursor.fetchone():
        raise ValueError("Selected category does not exist.")

    if metal_type not in ALLOWED_METALS:
        raise ValueError("Please select a valid metal type.")
    if not purity:
        raise ValueError("Purity cannot be empty or whitespace.")

    # Duplicate item_code check (case-insensitive)
    if exclude_item_id is None:
        cursor.execute(
            "SELECT item_id FROM jewellery_items WHERE UPPER(item_code) = %s",
            (item_code,),
        )
    else:
        cursor.execute(
            "SELECT item_id FROM jewellery_items WHERE UPPER(item_code) = %s AND item_id != %s",
            (item_code, exclude_item_id),
        )
    if cursor.fetchone():
        raise ValueError(f"Item Code '{item_code}' already exists in inventory. Use a unique code or edit the existing item.")

    gross_weight = _parse_decimal(form.get("gross_weight"), "Gross Weight")
    stone_weight = _parse_decimal(form.get("stone_weight"), "Stone Weight", default="0")
    making_charges = _parse_decimal(form.get("making_charges"), "Making Charges", default="0")
    selling_price = _parse_decimal(form.get("selling_price"), "Selling Price")

    stock_raw = (form.get("stock_quantity") or "0").strip()
    try:
        stock_quantity = int(stock_raw)
    except ValueError as exc:
        raise ValueError("Stock Quantity must be a whole number.") from exc

    if gross_weight <= 0:
        raise ValueError("Gross Weight must be greater than 0 grams.")
    if stone_weight < 0:
        raise ValueError("Stone Weight cannot be negative.")
    if stone_weight > gross_weight:
        raise ValueError("Stone Weight cannot exceed Gross Weight (net metal weight would be negative).")
    if metal_type in ("Gold", "Silver", "Platinum") and (gross_weight - stone_weight) <= 0:
        raise ValueError(f"{metal_type} items must have positive net metal weight (Gross Weight > Stone Weight).")
    if making_charges < 0:
        raise ValueError("Making Charges cannot be negative.")
    if selling_price <= 0:
        raise ValueError("Selling Price must be greater than ₹0.")
    if selling_price < making_charges:
        raise ValueError("Selling Price cannot be less than Making Charges.")
    if stock_quantity < 0:
        raise ValueError("Stock Quantity cannot be negative.")

    values = (
        item_code,
        item_name,
        category_id,
        metal_type,
        purity,
        gross_weight,
        stone_weight,
        making_charges,
        selling_price,
        stock_quantity,
        description,
        image_url or None,
        source_url or None,
    )
    return values, preserved


def get_next_item_code(cursor) -> str:
    """Suggest the next sequential product code (e.g. JWL008)."""
    cursor.execute("SELECT COALESCE(MAX(item_id), 0) + 1 AS next_id FROM jewellery_items")
    next_id = cursor.fetchone()["next_id"]
    return f"JWL{next_id:03d}"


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
        ensure_pricing_ready(connection, cursor)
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

        metal_rates = get_metal_rates(cursor)
        last_rate_sync_summary = get_setting(cursor, "last_rate_sync_summary", "")
        gemini_configured = bool(get_gemini_api_key(cursor, app.config.get("GEMINI_API_KEY", "")))

        return render_template(
            "dashboard.html",
            items=items,
            recent_sales=recent_sales,
            low_stock_items=low_stock_items,
            metal_rates=metal_rates,
            last_rate_sync_summary=last_rate_sync_summary,
            gemini_configured=gemini_configured,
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
        ensure_pricing_ready(connection, cursor)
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
        gemini_configured = bool(get_gemini_api_key(cursor, app.config.get("GEMINI_API_KEY", "")))
        return render_template(
            "studio_3d.html",
            items=items,
            selected_id=selected_id,
            gemini_configured=gemini_configured,
        )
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
# Gemini Real-Time Metal Rates & Weight-Based Price Calculator APIs
# ---------------------------------------------------------------------------
@app.route("/api/metal-rates")
@login_required
def api_metal_rates():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        ensure_pricing_ready(connection, cursor)
        rates = get_metal_rates(cursor)
        summary = get_setting(cursor, "last_rate_sync_summary", "")
        raw_sources = get_setting(cursor, "last_rate_sync_sources", "[]")
        try:
            sources = json.loads(raw_sources) if raw_sources else []
        except json.JSONDecodeError:
            sources = []
        return jsonify(
            {
                "rates": rates,
                "market_summary": summary,
                "sources": sources,
                "gemini_configured": bool(get_gemini_api_key(cursor, app.config.get("GEMINI_API_KEY", ""))),
            }
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/api/metal-rates/refresh", methods=["POST"])
@login_required
def api_refresh_metal_rates():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        ensure_pricing_ready(connection, cursor)
        api_key = get_gemini_api_key(cursor, app.config.get("GEMINI_API_KEY", ""))
        if not api_key:
            return (
                jsonify(
                    {
                        "error": "Gemini API key not configured. Go to Settings to add your Gemini API key.",
                        "needs_key": True,
                    }
                ),
                400,
            )
        result = refresh_metal_rates_with_gemini(
            cursor,
            api_key=api_key,
            model_name=app.config.get("GEMINI_MODEL", "gemini-2.5-flash"),
        )
        connection.commit()
        return jsonify(result)
    except Exception as exc:
        connection.rollback()
        return jsonify({"error": f"Failed to fetch live rates from Gemini: {exc}"}), 500
    finally:
        cursor.close()
        connection.close()


@app.route("/api/gemini/calculate-price", methods=["POST"])
@login_required
def api_gemini_calculate_price():
    payload = request.get_json(silent=True) or {}
    metal_type = str(payload.get("metal_type") or "Gold").strip()
    purity = str(payload.get("purity") or "22K").strip()
    mode = str(payload.get("mode") or "selling").strip().lower()
    if mode not in ("selling", "purchase"):
        mode = "selling"
    item_name = str(payload.get("item_name") or "").strip()

    try:
        gross_weight = Decimal(str(payload.get("gross_weight") or "0"))
        stone_weight = Decimal(str(payload.get("stone_weight") or "0"))
        mk_raw = payload.get("making_charges")
        making_charges = Decimal(str(mk_raw)) if mk_raw not in (None, "") else None
    except InvalidOperation:
        return jsonify({"error": "Weights and making charges must be valid numbers."}), 400

    if gross_weight <= 0:
        return jsonify({"error": "Gross weight must be greater than 0 grams."}), 400
    if stone_weight < 0 or stone_weight > gross_weight:
        return jsonify({"error": "Stone weight must be between 0 and gross weight."}), 400
    if making_charges is not None and making_charges < 0:
        return jsonify({"error": "Making charges cannot be negative."}), 400

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        ensure_pricing_ready(connection, cursor)
        rates = get_metal_rates(cursor)
        api_key = get_gemini_api_key(cursor, app.config.get("GEMINI_API_KEY", ""))
        result = calculate_price_with_gemini(
            rates=rates,
            metal_type=metal_type,
            purity=purity,
            gross_weight=gross_weight,
            stone_weight=stone_weight,
            making_charges=making_charges,
            mode=mode,
            item_name=item_name,
            api_key=api_key,
            model_name=app.config.get("GEMINI_MODEL", "gemini-2.5-flash"),
        )
        result["gemini_configured"] = bool(api_key)
        return jsonify(result)
    finally:
        cursor.close()
        connection.close()


@app.route("/api/gemini/photo-to-3d", methods=["POST"])
@login_required
def api_gemini_photo_to_3d():
    file = request.files.get("photo")
    if not file or not file.filename:
        return jsonify({"error": "Please upload a jewellery image file (PNG, JPG, or WEBP)."}), 400

    mime_type = (file.mimetype or "").lower()
    allowed_mimes = {"image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif"}
    if mime_type == "image/jpg":
        mime_type = "image/jpeg"
    if mime_type not in allowed_mimes:
        return jsonify({"error": "Unsupported image format. Please upload PNG, JPG, or WEBP."}), 400

    image_bytes = file.read()
    if not image_bytes:
        return jsonify({"error": "Uploaded image file is empty."}), 400
    if len(image_bytes) > 10 * 1024 * 1024:
        return jsonify({"error": "Image must be 10 MB or smaller."}), 400

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        ensure_pricing_ready(connection, cursor)
        api_key = get_gemini_api_key(cursor, app.config.get("GEMINI_API_KEY", ""))
        result = analyze_jewellery_photo_for_3d(
            image_bytes=image_bytes,
            mime_type=mime_type,
            api_key=api_key,
            model_name=app.config.get("GEMINI_MODEL", "gemini-2.5-flash"),
        )
        return jsonify(result)
    except Exception as exc:
        return jsonify(
            {
                "powered_by": "photo_relief",
                "gemini_configured": bool(api_key) if "api_key" in locals() else False,
                "warning": f"Gemini Vision analysis failed ({exc}). Falling back to in-browser 3D photo reconstruction.",
            }
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/api/import-product-link", methods=["POST"])
@login_required
def api_import_product_link():
    payload = request.get_json(silent=True) or {}
    url = str(payload.get("url") or "").strip()
    if not url:
        return jsonify({"error": "Please enter a jewellery product URL."}), 400

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        ensure_pricing_ready(connection, cursor)
        api_key = get_gemini_api_key(cursor, app.config.get("GEMINI_API_KEY", ""))
        result = import_product_from_url(
            url=url,
            api_key=api_key,
            model_name=app.config.get("GEMINI_MODEL", "gemini-2.5-flash"),
        )
        return jsonify(result)
    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    except Exception as exc:
        return jsonify({"error": f"Could not import product link: {exc}"}), 500
    finally:
        cursor.close()
        connection.close()


# ---------------------------------------------------------------------------
# Product Detail Page
# ---------------------------------------------------------------------------
@app.route("/item/<int:item_id>")
@login_required
def product_detail_page(item_id):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        ensure_pricing_ready(connection, cursor)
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
            flash("Jewellery piece not found.", "error")
            return redirect(url_for("inventory"))

        item = serialize_item(row)
        cursor.execute(
            """
            SELECT j.*, c.category_name
            FROM jewellery_items j
            JOIN categories c ON j.category_id = c.category_id
            WHERE j.item_id != %s
            ORDER BY (j.metal_type = %s) DESC, j.item_id DESC
            LIMIT 4
            """,
            (item_id, item["metal_type"]),
        )
        related_items = [serialize_item(r) for r in cursor.fetchall()]
        metal_rates = get_metal_rates(cursor)
        return render_template(
            "product_detail.html",
            item=item,
            related_items=related_items,
            metal_rates=metal_rates,
        )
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
        ensure_pricing_ready(connection, cursor)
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
        ensure_pricing_ready(connection, cursor)
        form_data = None
        if request.method == "POST":
            try:
                values, preserved = validate_product_form(request.form, cursor)
                uploaded_path = _save_uploaded_product_image(request.files.get("product_image"))
                if uploaded_path:
                    values = values[:-2] + (uploaded_path, values[-1])
                query = """
                    INSERT INTO jewellery_items (
                        item_code, item_name, category_id,
                        metal_type, purity, gross_weight,
                        stone_weight, making_charges,
                        selling_price, stock_quantity, description,
                        image_url, source_url
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """
                cursor.execute(query, values)
                connection.commit()
                flash("Jewellery product added to inventory.", "success")
                return redirect(url_for("inventory"))
            except (mysql.connector.Error, ValueError) as err:
                connection.rollback()
                form_data = {
                    "item_code": (request.form.get("item_code") or "").strip().upper(),
                    "item_name": (request.form.get("item_name") or "").strip(),
                    "category_id": (request.form.get("category_id") or "").strip(),
                    "metal_type": (request.form.get("metal_type") or "").strip(),
                    "purity": (request.form.get("purity") or "").strip(),
                    "gross_weight": (request.form.get("gross_weight") or "").strip(),
                    "stone_weight": (request.form.get("stone_weight") or "0").strip(),
                    "making_charges": (request.form.get("making_charges") or "0").strip(),
                    "selling_price": (request.form.get("selling_price") or "").strip(),
                    "stock_quantity": (request.form.get("stock_quantity") or "1").strip(),
                    "description": (request.form.get("description") or "").strip(),
                    "image_url": (request.form.get("image_url") or "").strip(),
                    "source_url": (request.form.get("source_url") or "").strip(),
                }
                msg = getattr(err, "msg", str(err))
                flash(f"Could not add product: {msg}", "error")

        cursor.execute("SELECT * FROM categories ORDER BY category_name")
        categories = cursor.fetchall()
        metal_rates = get_metal_rates(cursor)
        gemini_configured = bool(get_gemini_api_key(cursor, app.config.get("GEMINI_API_KEY", "")))
        suggested_code = get_next_item_code(cursor)
        return render_template(
            "add_product.html",
            categories=categories,
            form_data=form_data,
            suggested_code=suggested_code,
            metal_rates=metal_rates,
            purity_options=PURITY_OPTIONS,
            gemini_configured=gemini_configured,
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/edit-product/<int:item_id>", methods=["GET", "POST"])
@login_required
def edit_product(item_id):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        ensure_pricing_ready(connection, cursor)
        cursor.execute("SELECT * FROM jewellery_items WHERE item_id=%s", (item_id,))
        item = cursor.fetchone()
        if not item:
            flash("Product not found.", "error")
            return redirect(url_for("inventory"))

        if request.method == "POST":
            try:
                values, _ = validate_product_form(request.form, cursor, exclude_item_id=item_id)
                uploaded_path = _save_uploaded_product_image(request.files.get("product_image"))
                if uploaded_path:
                    values = values[:-2] + (uploaded_path, values[-1])
                query = """
                    UPDATE jewellery_items
                    SET item_code=%s, item_name=%s, category_id=%s,
                        metal_type=%s, purity=%s, gross_weight=%s,
                        stone_weight=%s, making_charges=%s,
                        selling_price=%s, stock_quantity=%s, description=%s,
                        image_url=%s, source_url=%s
                    WHERE item_id=%s
                """
                cursor.execute(query, values + (item_id,))
                connection.commit()
                flash("Product updated successfully.", "success")
                return redirect(url_for("inventory"))
            except (mysql.connector.Error, ValueError) as err:
                connection.rollback()
                item = {
                    **item,
                    "item_code": (request.form.get("item_code") or "").strip().upper(),
                    "item_name": (request.form.get("item_name") or "").strip(),
                    "category_id": int(request.form["category_id"]) if (request.form.get("category_id") or "").isdigit() else item["category_id"],
                    "metal_type": (request.form.get("metal_type") or "").strip(),
                    "purity": (request.form.get("purity") or "").strip(),
                    "gross_weight": request.form.get("gross_weight") or item["gross_weight"],
                    "stone_weight": request.form.get("stone_weight") or item["stone_weight"],
                    "making_charges": request.form.get("making_charges") or item["making_charges"],
                    "selling_price": request.form.get("selling_price") or item["selling_price"],
                    "stock_quantity": request.form.get("stock_quantity") or item["stock_quantity"],
                    "description": (request.form.get("description") or "").strip(),
                    "image_url": (request.form.get("image_url") or "").strip(),
                    "source_url": (request.form.get("source_url") or "").strip(),
                }
                msg = getattr(err, "msg", str(err))
                flash(f"Update failed: {msg}", "error")

        cursor.execute("SELECT * FROM categories ORDER BY category_name")
        categories = cursor.fetchall()
        metal_rates = get_metal_rates(cursor)
        gemini_configured = bool(get_gemini_api_key(cursor, app.config.get("GEMINI_API_KEY", "")))
        return render_template(
            "edit_product.html",
            item=item,
            categories=categories,
            metal_rates=metal_rates,
            purity_options=PURITY_OPTIONS,
            gemini_configured=gemini_configured,
        )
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
        ensure_pricing_ready(connection, cursor)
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
                requested_by_item = {}

                for iid, qty_raw, price_raw in zip(item_ids, quantities, unit_prices):
                    if not iid:
                        continue
                    item_id_int = int(iid)
                    qty = int(qty_raw)
                    unit_price = Decimal(str(price_raw))
                    if qty <= 0:
                        raise ValueError("Line item quantity must be at least 1.")
                    if unit_price < 0:
                        raise ValueError("Unit price cannot be negative.")
                    line_sub = unit_price * qty
                    subtotal += line_sub
                    requested_by_item[item_id_int] = requested_by_item.get(item_id_int, 0) + qty
                    line_items.append((item_id_int, qty, unit_price, line_sub))

                if not line_items:
                    raise ValueError("Please select at least one valid product.")

                # Verify aggregate stock per item before creating sale header
                for check_iid, req_qty in requested_by_item.items():
                    cursor.execute(
                        "SELECT item_name, stock_quantity FROM jewellery_items WHERE item_id = %s",
                        (check_iid,),
                    )
                    stock_row = cursor.fetchone()
                    if not stock_row:
                        raise ValueError("Selected product no longer exists.")
                    if stock_row["stock_quantity"] < req_qty:
                        raise ValueError(
                            f"Insufficient stock for {stock_row['item_name']} (requested {req_qty}, available {stock_row['stock_quantity']})."
                        )

                discount = Decimal(str(request.form.get("discount_amount") or 0))
                tax_rate = Decimal(str(request.form.get("tax_rate") or 0))
                if discount < 0 or tax_rate < 0:
                    raise ValueError("Discount and tax rate cannot be negative.")
                if discount > subtotal:
                    raise ValueError("Discount amount cannot exceed subtotal.")
                taxable = max(subtotal - discount, Decimal("0.00"))
                tax_amount = (taxable * tax_rate / Decimal("100")).quantize(Decimal("0.01"))
                total_amount = max(taxable + tax_amount, Decimal("0.00"))

                initial_paid = Decimal(str(request.form.get("initial_payment") or 0))
                if initial_paid < 0:
                    raise ValueError("Initial payment cannot be negative.")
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

            except (mysql.connector.Error, ValueError, InvalidOperation) as err:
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

        metal_rates = get_metal_rates(cursor)
        gemini_configured = bool(get_gemini_api_key(cursor, app.config.get("GEMINI_API_KEY", "")))

        return render_template(
            "sale_form.html",
            customers=customers_list,
            employees=employees_list,
            items=items_list,
            suggested_invoice=suggested_invoice,
            metal_rates=metal_rates,
            gemini_configured=gemini_configured,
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
        ensure_pricing_ready(connection, cursor)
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
                    if qty <= 0:
                        raise ValueError("Purchase quantity must be at least 1.")
                    if unit_price < 0:
                        raise ValueError("Unit cost cannot be negative.")
                    line_sub = unit_price * qty
                    total_amount += line_sub
                    line_items.append((int(iid), qty, unit_price, line_sub))

                if not line_items:
                    raise ValueError("Please add at least one product line item.")

                initial_paid = Decimal(str(request.form.get("initial_payment") or 0))
                if initial_paid < 0:
                    raise ValueError("Initial payment cannot be negative.")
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

            except (mysql.connector.Error, ValueError, InvalidOperation) as err:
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

        metal_rates = get_metal_rates(cursor)
        gemini_configured = bool(get_gemini_api_key(cursor, app.config.get("GEMINI_API_KEY", "")))

        return render_template(
            "purchase_form.html",
            suppliers=suppliers_list,
            employees=employees_list,
            items=items_list,
            suggested_invoice=suggested_invoice,
            metal_rates=metal_rates,
            gemini_configured=gemini_configured,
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
        ensure_pricing_ready(connection, cursor)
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

        metal_rates = get_metal_rates(cursor)
        active_key = get_gemini_api_key(cursor, app.config.get("GEMINI_API_KEY", ""))
        masked_key = f"{active_key[:6]}••••{active_key[-4:]}" if len(active_key) > 12 else ("Configured" if active_key else "")
        last_rate_sync_summary = get_setting(cursor, "last_rate_sync_summary", "")

        return render_template(
            "settings.html",
            categories=categories,
            employees=employees_list,
            users=users_list,
            metal_rates=metal_rates,
            gemini_configured=bool(active_key),
            masked_gemini_key=masked_key,
            last_rate_sync_summary=last_rate_sync_summary,
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/settings/gemini-key", methods=["POST"])
@login_required
def save_gemini_key():
    api_key = (request.form.get("gemini_api_key") or "").strip()
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        ensure_pricing_ready(connection, cursor)
        set_setting(cursor, "gemini_api_key", api_key)
        connection.commit()
        if api_key:
            flash("Gemini API key saved. You can now refresh live metal rates and use AI pricing.", "success")
        else:
            flash("Gemini API key cleared from app settings.", "info")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("settings"))


@app.route("/settings/metal-rates/update", methods=["POST"])
@login_required
def update_metal_rate_manual():
    metal_type = (request.form.get("metal_type") or "").strip()
    purity = (request.form.get("purity") or "").strip()
    unit = (request.form.get("unit") or "per_gram").strip()
    try:
        rate_inr = Decimal((request.form.get("rate_inr") or "0").strip())
        if rate_inr <= 0:
            raise ValueError("Rate must be greater than 0.")
    except (InvalidOperation, ValueError):
        flash("Please enter a valid positive rate in ₹.", "error")
        return redirect(url_for("settings"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        ensure_pricing_ready(connection, cursor)
        upsert_metal_rate(cursor, metal_type, purity, rate_inr, unit=unit, source="Manual")
        connection.commit()
        flash(f"Updated {metal_type} {purity} rate to ₹{rate_inr:,.2f}.", "success")
    finally:
        cursor.close()
        connection.close()
    return redirect(url_for("settings"))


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
