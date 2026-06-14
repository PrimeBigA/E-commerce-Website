import sqlite3
import os
from werkzeug.security import generate_password_hash

DB_PATH  = os.path.join(os.path.dirname(__file__), 'database.db')
SQL_PATH = os.path.join(os.path.dirname(__file__), 'setupdb.sql')


def initialise():
    with open(SQL_PATH, 'r') as f:
        schema = f.read()

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.executescript(schema)

    try:
        users = [
            ("Arlo",  generate_password_hash("Arlo6767!", method="pbkdf2:sha256"),  0, "arlo@example.com",   "1 Main St, Sydney NSW"),
            ("Goon",  generate_password_hash("Goon6767!", method="pbkdf2:sha256"),  0, "goon@example.com",   "42 Beach Rd, Bondi NSW"),
            ("Admin", generate_password_hash("Admin1234!", method="pbkdf2:sha256"), 1, "admin@primebiga.com", None),
        ]
        cursor.executemany(
            "INSERT INTO users (username, password, role, email, address) VALUES (?, ?, ?, ?, ?)",
            users
        )

        products = [
            ("Beats Studio Pro",
             "Over-ear wireless headphones with ANC, 40hr battery, USB-C charging.",
             100, 299.99, "beats_studio_pro.jpg"),

            ("Apple AirPods Pro (2nd Gen)",
             "True wireless in-ear with Adaptive Transparency and Personalised Spatial Audio.",
             58, 399.00, "airpods_pro2.jpg"),

            ("Sony WH-1000XM5",
             "Industry-leading noise cancelling with 30hr battery and multipoint connection.",
             40, 449.99, "sony_xm5.jpg"),

            ("Bose QuietComfort 45",
             "Wireless Bluetooth headphones, world-class noise cancellation, 24hr battery.",
             25, 379.95, "bose_qc45.jpg"),

            ("Samsung Galaxy Buds2 Pro",
             "Intelligent ANC earbuds with 360 Audio and 29hr total battery life.",
             60, 249.00, "galaxy_buds2pro.jpg"),

            ("Jabra Evolve2 55",
             "Professional-grade wireless headset with hybrid ANC and busylight.",
             15, 549.00, "jabra_evolve2_55.jpg"),
        ]
        cursor.executemany(
            "INSERT INTO products (name, description, stock_level, cost, image) VALUES (?, ?, ?, ?, ?)",
            products
        )

        cursor.execute("SELECT id FROM users    WHERE username = ?", ("Arlo",))
        arlo_id = cursor.fetchone()[0]

        cursor.execute("SELECT id FROM users    WHERE username = ?", ("Goon",))
        goon_id = cursor.fetchone()[0]

        cursor.execute("SELECT id FROM products WHERE name = ?",    ("Beats Studio Pro",))
        beats_id = cursor.fetchone()[0]

        cursor.execute("SELECT id FROM products WHERE name = ?",    ("Apple AirPods Pro (2nd Gen)",))
        airpods_id = cursor.fetchone()[0]

        cursor.execute("SELECT id FROM products WHERE name = ?",    ("Sony WH-1000XM5",))
        sony_id = cursor.fetchone()[0]

        # ── Seed sample orders ────────────────────────────────
        orders = [
            (arlo_id, beats_id,   2, 299.99),   # Arlo bought 2× Beats
            (arlo_id, airpods_id, 1, 399.00),   # Arlo bought 1× AirPods
            (goon_id, sony_id,    1, 449.99),   # Goon bought 1× Sony
        ]
        cursor.executemany(
            "INSERT INTO orders (user_id, product_id, quantity, unit_cost) VALUES (?, ?, ?, ?)",
            orders
        )

        cursor.execute(
            "INSERT INTO cart (user_id, product_id, quantity) VALUES (?, ?, ?)",
            (goon_id, beats_id, 1)
        )

        conn.commit()
        print("✓ Database initialised successfully.")
        print(f"  DB location: {DB_PATH}")

    except Exception as e:
        conn.rollback()
        print(f"✗ Error during seeding: {e}")
        raise

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    initialise()