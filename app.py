from __future__ import annotations

import os
import re
import sqlite3
import secrets
from datetime import date
from functools import wraps
from pathlib import Path
from typing import Any, Callable

from flask import Flask, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(exist_ok=True)
DATABASE = INSTANCE_DIR / "velora.db"

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("VELORA_SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("VELORA_HTTPS", "0") == "1",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 8,
    JSON_SORT_KEYS=False,
)

ROOM_TYPES = {
    "Deluxe Room": {
        "slug": "deluxe-room",
        "rate": 240,
        "capacity": 2,
        "count": 6,
        "size": "42 m²",
        "view": "Garden & Courtyard View",
        "bed": "King Bed",
        "image": "/static/images/deluxe-room.jpg",
        "summary": "Calm ivory sanctuary featuring a bespoke writing desk, rainfall marble shower, and private Juliet balcony.",
        "amenities": ["High-Speed Wi-Fi", "Espresso Bar", "24/7 Room Service", "Rainfall Marble Shower", "Juliet Balcony", "Egyptian Cotton Linens"],
    },
    "Superior Room": {
        "slug": "superior-room",
        "rate": 300,
        "capacity": 2,
        "count": 5,
        "size": "48 m²",
        "view": "City & Poolside View",
        "bed": "King or Twin Beds",
        "image": "/static/images/superior-room.jpg",
        "summary": "Elevated corner accommodations with warm oak paneling, lounge seating, and panoramic views over the olive courtyard.",
        "amenities": ["High-Speed Wi-Fi", "Nespresso Machine", "24/7 Room Service", "Soaking Tub & Shower", "Private Balcony", "Smart TV & Audio"],
    },
    "Executive Suite": {
        "slug": "executive-suite",
        "rate": 420,
        "capacity": 3,
        "count": 4,
        "size": "68 m²",
        "view": "Nile River View",
        "bed": "King Bed + Salon",
        "image": "/static/images/executive-suite.jpg",
        "summary": "Separate living salon, deep soaking tub, and priority access to our executive lounge and thermal spa.",
        "amenities": ["Executive Lounge Access", "Thermal Spa Priority", "Butler Service", "Airport Chauffeur Option", "Deep Soaking Tub", "Nile Terrace"],
    },
    "Presidential Suite": {
        "slug": "presidential-suite",
        "rate": 890,
        "capacity": 4,
        "count": 2,
        "size": "135 m²",
        "view": "Panoramic Nile Riverfront",
        "bed": "Master King + Private Dining",
        "image": "/static/images/presidential-suite.jpg",
        "summary": "Top-floor residence with panoramic riverfront views, private dining salon, and dedicated 24-hour butler.",
        "amenities": ["Dedicated 24h Butler", "Private Dining for 6", "Complimentary Thermal Spa", "Private Riverfront Terrace", "Chauffeur Transfer", "In-Suite Bar"],
    },
    "Family Room": {
        "slug": "family-room",
        "rate": 520,
        "capacity": 5,
        "count": 3,
        "size": "85 m²",
        "view": "Nile & Garden View",
        "bed": "1 King + 2 Twin Beds",
        "image": "/static/images/family-room.jpg",
        "summary": "Two interconnected bedrooms with a shared living lounge, ideal for families seeking space and quiet comfort.",
        "amenities": ["Two Interconnected Bedrooms", "Family Living Lounge", "Complimentary Kids Welcome", "24/7 Room Service", "Dual Marble Bathrooms", "High-Speed Wi-Fi"],
    },
}

STAFF_SEED = [
    ("Hotel Administrator", "admin@velora.local", "admin", "Velora@2026"),
    ("General Manager", "manager@velora.local", "management", "Manager@123"),
    ("Reception Officer", "reception@velora.local", "reception", "Reception@123"),
    ("Housekeeping Officer", "housekeeping@velora.local", "housekeeping", "House@123"),
    ("Accounting Officer", "accounting@velora.local", "accounting", "Accounts@123"),
    ("Restaurant Officer", "restaurant@velora.local", "restaurant", "Restaurant@123"),
]

MENU_SEED = [
    ("Nile Breakfast Tray", "Breakfast", "Artisanal pastries, local honey, seasonal fruit, eggs to order, and fresh orange juice.", 18.0, 1),
    ("Egyptian Mezze Platter", "Starters", "Hummus, baba ghanoush, labneh, warm flatbread, and marinated Delta olives.", 16.0, 1),
    ("Al-Nile Grilled Sea Bass", "Mains", "Line-caught Mediterranean sea bass with lemon herb butter, saffron rice, and roasted vegetables.", 38.0, 1),
    ("Nile Signature Dinner", "Mains", "Slow-braised lamb shank with spiced jus, truffle mash, and caramelized shallots.", 42.0, 1),
    ("Fresh Juice & Artisanal Dessert", "Desserts", "Cold-pressed pomegranate or mango juice paired with pistachio baklava and vanilla bean gelato.", 14.0, 1),
    ("Single-Origin Espresso & Dates", "Beverages", "Double espresso served with stuffed Medjool dates and dark chocolate.", 9.0, 1),
]

ROLE_LABELS = {
    "admin": "Administrator",
    "management": "Management",
    "reception": "Reception",
    "housekeeping": "Housekeeping",
    "accounting": "Accounting",
    "restaurant": "Restaurant",
}


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        conn = sqlite3.connect(DATABASE, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(_error: BaseException | None = None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode = WAL")
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS staff (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            role TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_number TEXT NOT NULL UNIQUE,
            room_type TEXT NOT NULL,
            rate REAL NOT NULL,
            capacity INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'clean',
            notes TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS guests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS reservations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_ref TEXT NOT NULL UNIQUE,
            guest_id INTEGER NOT NULL REFERENCES guests(id),
            room_id INTEGER NOT NULL REFERENCES rooms(id),
            check_in TEXT NOT NULL,
            check_out TEXT NOT NULL,
            guests INTEGER NOT NULL,
            total_price REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'confirmed',
            payment_status TEXT NOT NULL DEFAULT 'unpaid',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS newsletter_subscribers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS menu_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            price REAL NOT NULL,
            available INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS restaurant_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_ref TEXT NOT NULL UNIQUE,
            guest_name TEXT NOT NULL,
            room_number TEXT NOT NULL,
            item_name TEXT NOT NULL,
            amount REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'received',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS contact_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT NOT NULL DEFAULT '',
            subject TEXT NOT NULL,
            message TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'new',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )

    for name, email, role, password in STAFF_SEED:
        db.execute(
            "INSERT OR IGNORE INTO staff(full_name,email,role,password_hash) VALUES(?,?,?,?)",
            (name, email, role, generate_password_hash(password)),
        )

    if db.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 0:
        room_no = 101
        for room_type, details in ROOM_TYPES.items():
            for _ in range(details["count"]):
                db.execute(
                    "INSERT INTO rooms(room_number,room_type,rate,capacity,status) VALUES(?,?,?,?, 'clean')",
                    (str(room_no), room_type, details["rate"], details["capacity"]),
                )
                room_no += 1

    if db.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO menu_items(name,category,description,price,available) VALUES(?,?,?,?,?)",
            MENU_SEED,
        )

    if db.execute("SELECT COUNT(*) FROM restaurant_orders").fetchone()[0] == 0:
        demo_orders = [
            ("VLR-ORD-1001", "Nadia El-Masry", "108", "Nile Breakfast Tray", 18, "received"),
            ("VLR-ORD-1002", "Karim Mansour", "114", "Nile Signature Dinner", 42, "preparing"),
            ("VLR-ORD-1003", "Hana Zaki", "115", "Fresh Juice & Artisanal Dessert", 14, "delivered"),
        ]
        db.executemany(
            "INSERT INTO restaurant_orders(order_ref,guest_name,room_number,item_name,amount,status) VALUES(?,?,?,?,?,?)",
            demo_orders,
        )
    db.commit()
    db.close()


def json_error(message: str, status: int = 400):
    return jsonify({"error": message}), status


def current_user() -> dict[str, Any] | None:
    user = session.get("user")
    return user if isinstance(user, dict) else None


def current_guest() -> dict[str, Any] | None:
    guest = session.get("guest")
    return guest if isinstance(guest, dict) else None


def login_required(view: Callable):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            if request.path.startswith("/api/"):
                return json_error("Please sign in to continue.", 401)
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def roles_required(*roles: str):
    def decorator(view: Callable):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            user = current_user()
            if not user or user.get("role") not in roles:
                return json_error("You do not have permission to perform this action.", 403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def parse_iso_date(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def nights_between(check_in: date, check_out: date) -> int:
    return (check_out - check_in).days


def room_is_free(db: sqlite3.Connection, room_id: int, check_in: str, check_out: str) -> bool:
    room = db.execute("SELECT status FROM rooms WHERE id=?", (room_id,)).fetchone()
    if not room or room["status"] in ("dirty", "maintenance"):
        return False
    clash = db.execute(
        """SELECT 1 FROM reservations
           WHERE room_id=? AND status IN ('pending','confirmed','checked_in')
             AND check_in < ? AND check_out > ? LIMIT 1""",
        (room_id, check_out, check_in),
    ).fetchone()
    return clash is None


def booking_ref() -> str:
    return "VLR-" + secrets.token_hex(3).upper()


def order_ref() -> str:
    return "VLR-ORD-" + secrets.token_hex(2).upper()


def get_room_catalog(db: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = db.execute(
        """SELECT room_type, MIN(rate) AS rate, MAX(capacity) AS capacity,
                  COUNT(*) AS total_count,
                  SUM(CASE WHEN status='clean' THEN 1 ELSE 0 END) AS clean_count
           FROM rooms GROUP BY room_type"""
    ).fetchall()
    by_type = {r["room_type"]: dict(r) for r in rows}
    catalog = []
    for rtype, meta in ROOM_TYPES.items():
        db_info = by_type.get(rtype)
        catalog.append({
            "room_type": rtype,
            "slug": meta["slug"],
            "rate": db_info["rate"] if db_info else meta["rate"],
            "capacity": db_info["capacity"] if db_info else meta["capacity"],
            "total_count": db_info["total_count"] if db_info else 0,
            "clean_count": db_info["clean_count"] if db_info else 0,
            "size": meta["size"],
            "view": meta["view"],
            "bed": meta["bed"],
            "image": meta["image"],
            "summary": meta["summary"],
            "amenities": meta["amenities"],
        })
    for rtype, db_info in by_type.items():
        if rtype not in ROOM_TYPES:
            slug = re.sub(r"[^a-z0-9]+", "-", rtype.lower()).strip("-")
            catalog.append({
                "room_type": rtype,
                "slug": slug,
                "rate": db_info["rate"],
                "capacity": db_info["capacity"],
                "total_count": db_info["total_count"],
                "clean_count": db_info["clean_count"],
                "size": "45 m²",
                "view": "Hotel View",
                "bed": "King Bed",
                "image": "/static/images/deluxe-room.jpg",
                "summary": "Bespoke VELORA accommodation.",
                "amenities": ["High-Speed Wi-Fi", "24/7 Room Service"],
            })
    return catalog


# ── Public Website Routes ──────────────────────────────────────────────────────

@app.get("/")
def home():
    db = get_db()
    catalog = get_room_catalog(db)
    return render_template("index.html", catalog=catalog)


@app.get("/rooms")
def rooms_page():
    db = get_db()
    catalog = get_room_catalog(db)
    return render_template("rooms.html", catalog=catalog)


@app.get("/rooms/<slug>")
def room_details_page(slug: str):
    db = get_db()
    catalog = get_room_catalog(db)
    room_info = next((c for c in catalog if c["slug"] == slug), None)
    if not room_info:
        return render_template("rooms.html", catalog=catalog), 404
    physical_rooms = db.execute(
        "SELECT id, room_number, rate, capacity, status FROM rooms WHERE room_type=? ORDER BY CAST(room_number AS INTEGER)",
        (room_info["room_type"],),
    ).fetchall()
    return render_template("room_details.html", room=room_info, physical_rooms=physical_rooms, catalog=catalog)


@app.get("/about")
def about_page():
    return render_template("about.html")


@app.get("/services")
def services_page():
    db = get_db()
    menu_items = db.execute("SELECT * FROM menu_items WHERE available=1 ORDER BY category, name").fetchall()
    return render_template("services.html", menu_items=menu_items)


@app.get("/contact")
def contact_page():
    return render_template("contact.html")


@app.get("/booking")
def booking_page():
    db = get_db()
    catalog = get_room_catalog(db)
    selected_type = request.args.get("room_type", "")
    return render_template("booking.html", catalog=catalog, selected_type=selected_type)


@app.get("/guest")
def guest_dashboard_page():
    db = get_db()
    menu_items = db.execute("SELECT * FROM menu_items WHERE available=1 ORDER BY category, name").fetchall()
    return render_template("guest.html", guest=current_guest(), menu_items=menu_items)


# ── Auth & Staff Portal Routes ─────────────────────────────────────────────────

@app.get("/login")
def login():
    if current_user():
        return redirect(url_for("portal"))
    return render_template("login.html", error=None, next_url=request.args.get("next", ""))


@app.post("/login")
def login_post():
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    db = get_db()
    staff = db.execute("SELECT * FROM staff WHERE email=? AND active=1", (email,)).fetchone()
    if not staff or not check_password_hash(staff["password_hash"], password):
        return render_template("login.html", error="Email or password is incorrect.", next_url=request.form.get("next", "")), 401
    session.clear()
    session.permanent = True
    session["user"] = {
        "id": staff["id"],
        "name": staff["full_name"],
        "email": staff["email"],
        "role": staff["role"],
        "role_label": ROLE_LABELS.get(staff["role"], staff["role"].title()),
    }
    next_url = request.form.get("next", "")
    if next_url.startswith("/") and not next_url.startswith("//"):
        return redirect(next_url)
    return redirect(url_for("portal"))


@app.post("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("home"))


@app.get("/portal")
@login_required
def portal():
    user = current_user()
    return render_template("portal.html", user=user, role=user["role"])


# ── Public Booking, Contact & Guest API ────────────────────────────────────────

@app.get("/api/availability")
def api_availability():
    check_in = parse_iso_date(request.args.get("check_in"))
    check_out = parse_iso_date(request.args.get("check_out"))
    try:
        guests = int(request.args.get("guests", "1"))
    except ValueError:
        return json_error("Guest count must be a number.")
    room_type_filter = request.args.get("room_type", "All")
    if not check_in or not check_out or check_out <= check_in or check_in < date.today():
        return json_error("Choose a future check-in date and a later check-out date.")
    if guests < 1 or guests > 6:
        return json_error("Guest count must be between 1 and 6.")

    db = get_db()
    catalog = get_room_catalog(db)
    valid_types = {c["room_type"] for c in catalog}
    if room_type_filter != "All" and room_type_filter not in valid_types:
        return json_error("Unknown room category.")

    result = []
    for item in catalog:
        rtype = item["room_type"]
        if room_type_filter != "All" and rtype != room_type_filter:
            continue
        rooms = db.execute("SELECT id, rate, capacity FROM rooms WHERE room_type=?", (rtype,)).fetchall()
        eligible = [r for r in rooms if r["capacity"] >= guests]
        available = sum(room_is_free(db, r["id"], check_in.isoformat(), check_out.isoformat()) for r in eligible)
        rate = min((r["rate"] for r in eligible), default=item["rate"])
        result.append({
            "room_type": rtype,
            "slug": item["slug"],
            "rate": rate,
            "capacity": item["capacity"],
            "available_count": available,
        })
    return jsonify({
        "check_in": check_in.isoformat(),
        "check_out": check_out.isoformat(),
        "nights": nights_between(check_in, check_out),
        "guests": guests,
        "rooms": result,
    })


@app.post("/api/bookings")
def api_create_booking():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    phone = str(data.get("phone", "")).strip()
    room_type = str(data.get("room_type", "")).strip()
    check_in = parse_iso_date(data.get("check_in"))
    check_out = parse_iso_date(data.get("check_out"))
    try:
        guests = int(data.get("guests", 1))
    except (ValueError, TypeError):
        return json_error("Guest count is invalid.")
    if not name or len(name) > 120:
        return json_error("Please enter the guest's full name.")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return json_error("Please enter a valid email address.")
    if len(phone) < 7 or len(phone) > 30:
        return json_error("Please enter a valid phone number.")
    if not check_in or not check_out or check_in < date.today() or check_out <= check_in:
        return json_error("Please choose valid future check-in and check-out dates.")

    db = get_db()
    type_rooms = db.execute("SELECT id, room_number, rate, capacity FROM rooms WHERE room_type=? ORDER BY CAST(room_number AS INTEGER)", (room_type,)).fetchall()
    if not type_rooms:
        return json_error("Please select a valid room category.")
    max_cap = max(r["capacity"] for r in type_rooms)
    if guests < 1 or guests > max_cap:
        return json_error(f"{room_type} accommodates up to {max_cap} guest(s).")

    try:
        db.execute("BEGIN IMMEDIATE")
        candidates = [r for r in type_rooms if r["capacity"] >= guests]
        selected = next((room for room in candidates if room_is_free(db, room["id"], check_in.isoformat(), check_out.isoformat())), None)
        if not selected:
            db.rollback()
            return json_error("Sorry, this room category is no longer available for those dates. Please search again.", 409)
        guest = db.execute("SELECT id FROM guests WHERE lower(email)=lower(?) ORDER BY id LIMIT 1", (email,)).fetchone()
        if guest:
            guest_id = guest["id"]
            db.execute("UPDATE guests SET full_name=?,phone=? WHERE id=?", (name, phone, guest_id))
        else:
            cursor = db.execute("INSERT INTO guests(full_name,email,phone) VALUES(?,?,?)", (name, email, phone))
            guest_id = cursor.lastrowid
        nights = nights_between(check_in, check_out)
        total = selected["rate"] * nights
        ref = booking_ref()
        db.execute(
            """INSERT INTO reservations(booking_ref,guest_id,room_id,check_in,check_out,guests,total_price,status,payment_status)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (ref, guest_id, selected["id"], check_in.isoformat(), check_out.isoformat(), guests, total, "confirmed", "unpaid"),
        )
        db.commit()
        return jsonify({
            "message": "Reservation saved successfully.",
            "booking_ref": ref,
            "room_type": room_type,
            "room_number": selected["room_number"],
            "nights": nights,
            "total_price": total,
            "status": "confirmed",
        }), 201
    except sqlite3.Error:
        db.rollback()
        app.logger.exception("Could not create reservation")
        return json_error("The booking could not be saved. Please try again.", 500)


@app.post("/api/newsletter")
def api_newsletter():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return json_error("Enter a valid email address.")
    db = get_db()
    try:
        db.execute("INSERT OR IGNORE INTO newsletter_subscribers(email) VALUES(?)", (email,))
        db.commit()
    except sqlite3.Error:
        return json_error("Could not save your subscription.", 500)
    return jsonify({"message": "Subscription saved."})


@app.post("/api/contact")
def api_create_contact():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    phone = str(data.get("phone", "")).strip()
    subject = str(data.get("subject", "")).strip() or "General Inquiry"
    message = str(data.get("message", "")).strip()
    if not name or len(name) > 120:
        return json_error("Please enter your name.")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return json_error("Please enter a valid email address.")
    if not message or len(message) < 5:
        return json_error("Please enter a message (at least 5 characters).")
    db = get_db()
    db.execute(
        "INSERT INTO contact_messages(name,email,phone,subject,message) VALUES(?,?,?,?,?)",
        (name, email, phone, subject, message),
    )
    db.commit()
    return jsonify({"message": "Thank you. Your inquiry has been received by our concierge team."}), 201


@app.post("/api/guest/lookup")
def api_guest_lookup():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    ref = str(data.get("booking_ref", "")).strip().upper()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or not ref:
        return json_error("Enter your email address and booking reference (e.g. VLR-XXXXXX).")
    db = get_db()
    match = db.execute(
        """SELECT g.id, g.full_name, g.email, g.phone
           FROM reservations r JOIN guests g ON g.id = r.guest_id
           WHERE lower(g.email)=? AND upper(r.booking_ref)=? LIMIT 1""",
        (email, ref),
    ).fetchone()
    if not match:
        return json_error("No reservation found matching that email and booking reference.", 404)
    session["guest"] = {
        "id": match["id"],
        "name": match["full_name"],
        "email": match["email"],
        "phone": match["phone"],
    }
    return jsonify({"guest": session["guest"]})


@app.post("/api/guest/logout")
def api_guest_logout():
    session.pop("guest", None)
    return jsonify({"message": "Signed out of guest portal."})


@app.get("/api/guest/reservations")
def api_guest_reservations():
    guest = current_guest()
    if not guest:
        return json_error("Please sign in with your email and booking reference.", 401)
    db = get_db()
    rows = db.execute(
        """SELECT r.id, r.booking_ref, r.check_in, r.check_out, r.guests, r.total_price,
                  r.status, r.payment_status, r.created_at, rm.room_number, rm.room_type
           FROM reservations r
           JOIN guests g ON g.id = r.guest_id
           JOIN rooms rm ON rm.id = r.room_id
           WHERE lower(g.email) = ?
           ORDER BY r.id DESC""",
        (guest["email"].lower(),),
    ).fetchall()
    orders = db.execute(
        "SELECT * FROM restaurant_orders WHERE lower(guest_name)=lower(?) ORDER BY id DESC",
        (guest["name"],),
    ).fetchall()
    return jsonify({
        "guest": guest,
        "reservations": [dict(r) for r in rows],
        "orders": [dict(o) for o in orders],
    })


@app.patch("/api/guest/reservations/<int:reservation_id>/cancel")
def api_guest_cancel_reservation(reservation_id: int):
    guest = current_guest()
    if not guest:
        return json_error("Please sign in first.", 401)
    db = get_db()
    row = db.execute(
        """SELECT r.id, r.status, r.room_id FROM reservations r
           JOIN guests g ON g.id = r.guest_id
           WHERE r.id=? AND lower(g.email)=?""",
        (reservation_id, guest["email"].lower()),
    ).fetchone()
    if not row:
        return json_error("Reservation not found.", 404)
    if row["status"] not in ("pending", "confirmed"):
        return json_error("Only pending or confirmed reservations can be cancelled online.", 409)
    db.execute("UPDATE reservations SET status='cancelled' WHERE id=?", (reservation_id,))
    db.commit()
    return jsonify({"message": "Reservation cancelled."})


@app.get("/api/menu")
def api_menu():
    db = get_db()
    rows = db.execute("SELECT * FROM menu_items ORDER BY category, name").fetchall()
    return jsonify([dict(r) for r in rows])


# ── Staff Portal API ───────────────────────────────────────────────────────────

@app.get("/api/dashboard")
@roles_required("admin", "management", "reception", "housekeeping", "accounting", "restaurant")
def api_dashboard():
    db = get_db()
    active_bookings = db.execute("SELECT COUNT(*) FROM reservations WHERE status IN ('pending','confirmed','checked_in')").fetchone()[0]
    today_checkins = db.execute("SELECT COUNT(*) FROM reservations WHERE check_in=? AND status IN ('confirmed','checked_in')", (date.today().isoformat(),)).fetchone()[0]
    today_checkouts = db.execute("SELECT COUNT(*) FROM reservations WHERE check_out=? AND status IN ('checked_in','confirmed')", (date.today().isoformat(),)).fetchone()[0]
    clean_rooms = db.execute("SELECT COUNT(*) FROM rooms WHERE status='clean'").fetchone()[0]
    total_rooms = db.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
    occupied_rooms = db.execute("SELECT COUNT(*) FROM rooms WHERE status='occupied'").fetchone()[0]
    revenue = db.execute("SELECT COALESCE(SUM(total_price),0) FROM reservations WHERE payment_status='paid'").fetchone()[0]
    pending_payments = db.execute("SELECT COUNT(*) FROM reservations WHERE payment_status='unpaid' AND status NOT IN ('cancelled')").fetchone()[0]
    new_inquiries = db.execute("SELECT COUNT(*) FROM contact_messages WHERE status='new'").fetchone()[0]
    return jsonify({
        "active_bookings": active_bookings,
        "today_checkins": today_checkins,
        "today_checkouts": today_checkouts,
        "clean_rooms": clean_rooms,
        "total_rooms": total_rooms,
        "occupied_rooms": occupied_rooms,
        "revenue": round(revenue, 2),
        "pending_payments": pending_payments,
        "new_inquiries": new_inquiries,
    })


@app.get("/api/reservations")
@roles_required("admin", "management", "reception", "accounting")
def api_reservations():
    db = get_db()
    rows = db.execute(
        """SELECT r.id,r.booking_ref,r.check_in,r.check_out,r.guests,r.total_price,r.status,r.payment_status,r.created_at,
                  g.full_name AS guest_name,g.email,g.phone,rm.room_number,rm.room_type,rm.status AS room_status
           FROM reservations r JOIN guests g ON g.id=r.guest_id JOIN rooms rm ON rm.id=r.room_id
           ORDER BY r.id DESC"""
    ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.patch("/api/reservations/<int:reservation_id>/status")
@roles_required("admin", "management", "reception")
def api_update_reservation_status(reservation_id: int):
    data = request.get_json(silent=True) or {}
    status = data.get("status")
    allowed = {"pending", "confirmed", "checked_in", "checked_out", "cancelled"}
    if status not in allowed:
        return json_error("Invalid reservation status.")
    db = get_db()
    reservation = db.execute(
        """SELECT r.room_id, r.status AS current_status, rm.status AS room_status, rm.room_number
           FROM reservations r JOIN rooms rm ON rm.id=r.room_id WHERE r.id=?""",
        (reservation_id,),
    ).fetchone()
    if not reservation:
        return json_error("Reservation not found.", 404)
    if status == "checked_in":
        if reservation["room_status"] in ("dirty", "maintenance"):
            return json_error(
                f"Room {reservation['room_number']} is currently '{reservation['room_status']}'. Housekeeping must mark it clean before check-in.",
                409,
            )
        if reservation["room_status"] == "occupied" and reservation["current_status"] != "checked_in":
            return json_error(f"Room {reservation['room_number']} is already occupied.", 409)
    db.execute("UPDATE reservations SET status=? WHERE id=?", (status, reservation_id))
    if status == "checked_in":
        db.execute("UPDATE rooms SET status='occupied' WHERE id=?", (reservation["room_id"],))
    elif status == "checked_out":
        db.execute("UPDATE rooms SET status='dirty' WHERE id=?", (reservation["room_id"],))
    elif status == "cancelled":
        other = db.execute(
            "SELECT 1 FROM reservations WHERE room_id=? AND id<>? AND status='checked_in' LIMIT 1",
            (reservation["room_id"], reservation_id),
        ).fetchone()
        if not other:
            db.execute("UPDATE rooms SET status='clean' WHERE id=? AND status='occupied'", (reservation["room_id"],))
    db.commit()
    return jsonify({"message": "Reservation status updated."})


@app.patch("/api/reservations/<int:reservation_id>/payment")
@roles_required("admin", "management", "accounting")
def api_update_payment(reservation_id: int):
    data = request.get_json(silent=True) or {}
    payment_status = data.get("payment_status")
    if payment_status not in ("paid", "unpaid", "refunded"):
        return json_error("Invalid payment status.")
    db = get_db()
    cursor = db.execute("UPDATE reservations SET payment_status=? WHERE id=?", (payment_status, reservation_id))
    if cursor.rowcount == 0:
        return json_error("Reservation not found.", 404)
    db.commit()
    return jsonify({"message": "Payment status updated."})


@app.get("/api/rooms")
@roles_required("admin", "management", "reception", "housekeeping")
def api_rooms():
    db = get_db()
    rows = db.execute(
        """SELECT rm.id,rm.room_number,rm.room_type,rm.rate,rm.capacity,rm.status,rm.notes,
                  (SELECT g.full_name FROM reservations r JOIN guests g ON g.id=r.guest_id
                   WHERE r.room_id=rm.id AND r.status='checked_in' LIMIT 1) AS current_guest
           FROM rooms rm ORDER BY CAST(rm.room_number AS INTEGER), rm.room_number"""
    ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.post("/api/rooms")
@roles_required("admin", "management")
def api_create_room():
    data = request.get_json(silent=True) or {}
    room_number = str(data.get("room_number", "")).strip()
    room_type = str(data.get("room_type", "")).strip()
    notes = str(data.get("notes", "")).strip()
    try:
        rate = float(data.get("rate", 0))
        capacity = int(data.get("capacity", 0))
    except (ValueError, TypeError):
        return json_error("Rate and capacity must be valid numbers.")
    if not room_number or not room_type or rate <= 0 or capacity < 1:
        return json_error("Provide room number, room type, positive rate, and capacity.")
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO rooms(room_number,room_type,rate,capacity,status,notes) VALUES(?,?,?,?, 'clean', ?)",
            (room_number, room_type, rate, capacity, notes),
        )
        db.commit()
        return jsonify({"message": "Room created.", "id": cur.lastrowid}), 201
    except sqlite3.IntegrityError:
        return json_error("A room with that number already exists.", 409)


@app.patch("/api/rooms/<int:room_id>")
@roles_required("admin", "management")
def api_edit_room(room_id: int):
    data = request.get_json(silent=True) or {}
    room_number = str(data.get("room_number", "")).strip()
    room_type = str(data.get("room_type", "")).strip()
    notes = str(data.get("notes", "")).strip()
    try:
        rate = float(data.get("rate", 0))
        capacity = int(data.get("capacity", 0))
    except (ValueError, TypeError):
        return json_error("Rate and capacity must be valid numbers.")
    if not room_number or not room_type or rate <= 0 or capacity < 1:
        return json_error("Provide valid room number, type, rate, and capacity.")
    db = get_db()
    try:
        cur = db.execute(
            "UPDATE rooms SET room_number=?, room_type=?, rate=?, capacity=?, notes=? WHERE id=?",
            (room_number, room_type, rate, capacity, notes, room_id),
        )
        if cur.rowcount == 0:
            return json_error("Room not found.", 404)
        db.commit()
        return jsonify({"message": "Room updated."})
    except sqlite3.IntegrityError:
        return json_error("Another room already uses that room number.", 409)


@app.delete("/api/rooms/<int:room_id>")
@roles_required("admin", "management")
def api_delete_room(room_id: int):
    db = get_db()
    active = db.execute(
        "SELECT 1 FROM reservations WHERE room_id=? AND status IN ('pending','confirmed','checked_in') LIMIT 1",
        (room_id,),
    ).fetchone()
    if active:
        return json_error("Cannot delete a room with active or upcoming reservations.", 409)
    has_history = db.execute("SELECT 1 FROM reservations WHERE room_id=? LIMIT 1", (room_id,)).fetchone()
    if has_history:
        return json_error("Cannot delete a room that has historical reservation records.", 409)
    cur = db.execute("DELETE FROM rooms WHERE id=?", (room_id,))
    if cur.rowcount == 0:
        return json_error("Room not found.", 404)
    db.commit()
    return jsonify({"message": "Room deleted."})


@app.patch("/api/rooms/bulk-rate")
@roles_required("admin", "management")
def api_bulk_room_rate():
    data = request.get_json(silent=True) or {}
    room_type = str(data.get("room_type", "")).strip()
    try:
        rate = float(data.get("rate", 0))
    except (ValueError, TypeError):
        return json_error("Rate must be a number.")
    if not room_type or rate <= 0:
        return json_error("Select a room type and a positive rate.")
    db = get_db()
    cur = db.execute("UPDATE rooms SET rate=? WHERE room_type=?", (rate, room_type))
    db.commit()
    return jsonify({"message": f"Updated {cur.rowcount} room(s) in {room_type} to ${rate:.2f}/night."})


@app.patch("/api/rooms/<int:room_id>/status")
@roles_required("admin", "management", "housekeeping")
def api_update_room_status(room_id: int):
    data = request.get_json(silent=True) or {}
    status = data.get("status")
    if status not in ("clean", "dirty", "maintenance"):
        return json_error("Room status must be clean, dirty, or maintenance.")
    db = get_db()
    room = db.execute("SELECT status FROM rooms WHERE id=?", (room_id,)).fetchone()
    if not room:
        return json_error("Room not found.", 404)
    if room["status"] == "occupied":
        return json_error("An occupied room cannot be changed by housekeeping before check-out.", 409)
    db.execute("UPDATE rooms SET status=? WHERE id=?", (status, room_id))
    db.commit()
    return jsonify({"message": "Room status updated."})


@app.get("/api/staff")
@roles_required("admin", "management")
def api_staff():
    db = get_db()
    rows = db.execute("SELECT id,full_name,email,role,active,created_at FROM staff ORDER BY role,full_name").fetchall()
    return jsonify([dict(row) for row in rows])


@app.post("/api/staff")
@roles_required("admin", "management")
def api_create_staff():
    data = request.get_json(silent=True) or {}
    full_name = str(data.get("full_name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    role = str(data.get("role", "")).strip()
    password = str(data.get("password", ""))
    if not full_name or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return json_error("Provide a valid name and email.")
    if role not in ROLE_LABELS:
        return json_error("Invalid department role.")
    if len(password) < 6:
        return json_error("Password must be at least 6 characters.")
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO staff(full_name,email,role,password_hash,active) VALUES(?,?,?,?,1)",
            (full_name, email, role, generate_password_hash(password)),
        )
        db.commit()
        return jsonify({"message": "Employee account created.", "id": cur.lastrowid}), 201
    except sqlite3.IntegrityError:
        return json_error("An employee with that email already exists.", 409)


@app.patch("/api/staff/<int:staff_id>")
@roles_required("admin", "management")
def api_edit_staff(staff_id: int):
    data = request.get_json(silent=True) or {}
    full_name = str(data.get("full_name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    role = str(data.get("role", "")).strip()
    active = 1 if data.get("active", True) else 0
    password = str(data.get("password", "")).strip()
    if not full_name or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return json_error("Provide a valid name and email.")
    if role not in ROLE_LABELS:
        return json_error("Invalid department role.")
    db = get_db()
    try:
        if password:
            if len(password) < 6:
                return json_error("New password must be at least 6 characters.")
            cur = db.execute(
                "UPDATE staff SET full_name=?, email=?, role=?, active=?, password_hash=? WHERE id=?",
                (full_name, email, role, active, generate_password_hash(password), staff_id),
            )
        else:
            cur = db.execute(
                "UPDATE staff SET full_name=?, email=?, role=?, active=? WHERE id=?",
                (full_name, email, role, active, staff_id),
            )
        if cur.rowcount == 0:
            return json_error("Employee not found.", 404)
        db.commit()
        return jsonify({"message": "Employee updated."})
    except sqlite3.IntegrityError:
        return json_error("Email is already used by another employee.", 409)


@app.delete("/api/staff/<int:staff_id>")
@roles_required("admin", "management")
def api_delete_staff(staff_id: int):
    me = current_user()
    if me and me.get("id") == staff_id:
        return json_error("You cannot delete your own active account.", 409)
    db = get_db()
    cur = db.execute("DELETE FROM staff WHERE id=?", (staff_id,))
    if cur.rowcount == 0:
        return json_error("Employee not found.", 404)
    db.commit()
    return jsonify({"message": "Employee deleted."})


@app.get("/api/orders")
@roles_required("admin", "management", "restaurant")
def api_orders():
    db = get_db()
    rows = db.execute("SELECT * FROM restaurant_orders ORDER BY id DESC").fetchall()
    return jsonify([dict(row) for row in rows])


@app.post("/api/orders")
def api_create_order():
    user = current_user()
    guest = current_guest()
    if not user and not guest:
        return json_error("Please sign in as a guest or staff member to place an order.", 401)
    if user and user.get("role") not in ("admin", "management", "restaurant", "reception"):
        return json_error("Your role cannot create restaurant orders.", 403)

    data = request.get_json(silent=True) or {}
    guest_name = str(data.get("guest_name") or (guest["name"] if guest else "")).strip()
    room_number = str(data.get("room_number", "")).strip()
    menu_item_id = data.get("menu_item_id")
    item_name = str(data.get("item_name", "")).strip()
    try:
        quantity = int(data.get("quantity", 1))
    except (ValueError, TypeError):
        return json_error("Quantity must be a positive integer.")
    if quantity < 1 or quantity > 20:
        return json_error("Quantity must be between 1 and 20.")
    if not guest_name or not room_number:
        return json_error("Guest name and room number are required.")

    db = get_db()
    if menu_item_id:
        menu = db.execute("SELECT name, price, available FROM menu_items WHERE id=?", (menu_item_id,)).fetchone()
        if not menu or not menu["available"]:
            return json_error("Selected menu item is not available.", 404)
        item_label = f"{menu['name']}" if quantity == 1 else f"{menu['name']} ×{quantity}"
        amount = round(menu["price"] * quantity, 2)
    else:
        try:
            unit_price = float(data.get("amount", 0))
        except (ValueError, TypeError):
            return json_error("Amount must be a number.")
        if not item_name or unit_price <= 0:
            return json_error("Select a menu item or enter a valid item name and amount.")
        item_label = item_name if quantity == 1 else f"{item_name} ×{quantity}"
        amount = round(unit_price * quantity, 2)

    ref = order_ref()
    db.execute(
        "INSERT INTO restaurant_orders(order_ref,guest_name,room_number,item_name,amount,status) VALUES(?,?,?,?,?,'received')",
        (ref, guest_name, room_number, item_label, amount),
    )
    db.commit()
    return jsonify({"message": "Order created.", "order_ref": ref, "amount": amount}), 201


@app.patch("/api/orders/<int:order_id>/status")
@roles_required("admin", "management", "restaurant")
def api_update_order(order_id: int):
    data = request.get_json(silent=True) or {}
    status = data.get("status")
    if status not in ("received", "preparing", "ready", "delivered", "cancelled"):
        return json_error("Invalid restaurant order status.")
    db = get_db()
    cursor = db.execute("UPDATE restaurant_orders SET status=? WHERE id=?", (status, order_id))
    if cursor.rowcount == 0:
        return json_error("Order not found.", 404)
    db.commit()
    return jsonify({"message": "Order status updated."})


@app.post("/api/menu")
@roles_required("admin", "management", "restaurant")
def api_create_menu_item():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    category = str(data.get("category", "Mains")).strip()
    description = str(data.get("description", "")).strip()
    try:
        price = float(data.get("price", 0))
    except (ValueError, TypeError):
        return json_error("Price must be a number.")
    if not name or price <= 0:
        return json_error("Provide item name and positive price.")
    db = get_db()
    cur = db.execute(
        "INSERT INTO menu_items(name,category,description,price,available) VALUES(?,?,?,?,1)",
        (name, category, description, price),
    )
    db.commit()
    return jsonify({"message": "Menu item added.", "id": cur.lastrowid}), 201


@app.delete("/api/menu/<int:item_id>")
@roles_required("admin", "management", "restaurant")
def api_delete_menu_item(item_id: int):
    db = get_db()
    cur = db.execute("DELETE FROM menu_items WHERE id=?", (item_id,))
    if cur.rowcount == 0:
        return json_error("Menu item not found.", 404)
    db.commit()
    return jsonify({"message": "Menu item removed."})


@app.get("/api/contact")
@roles_required("admin", "management", "reception")
def api_list_contact():
    db = get_db()
    rows = db.execute("SELECT * FROM contact_messages ORDER BY id DESC").fetchall()
    return jsonify([dict(r) for r in rows])


@app.patch("/api/contact/<int:msg_id>")
@roles_required("admin", "management", "reception")
def api_update_contact(msg_id: int):
    data = request.get_json(silent=True) or {}
    status = data.get("status", "resolved")
    if status not in ("new", "resolved"):
        return json_error("Invalid inquiry status.")
    db = get_db()
    cur = db.execute("UPDATE contact_messages SET status=? WHERE id=?", (status, msg_id))
    if cur.rowcount == 0:
        return json_error("Message not found.", 404)
    db.commit()
    return jsonify({"message": "Inquiry status updated."})


@app.errorhandler(404)
def not_found(_error):
    if request.path.startswith("/api/"):
        return json_error("Endpoint not found.", 404)
    return "Page not found", 404


@app.errorhandler(500)
def server_error(_error):
    if request.path.startswith("/api/"):
        return json_error("Unexpected server error.", 500)
    return "An unexpected error occurred. Check the terminal for details.", 500


init_db()

if __name__ == "__main__":
    host = os.environ.get("VELORA_HOST", "127.0.0.1")
    port = int(os.environ.get("VELORA_PORT", "5000"))
    app.run(host=host, port=port, debug=os.environ.get("VELORA_DEBUG", "0") == "1")
