
import sqlite3
from datetime import datetime

DB_NAME = "factoryflow.db"


def get_connection():
    conn = sqlite3.connect(
        DB_NAME,
        timeout=30,
        check_same_thread=False
    )

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA busy_timeout = 30000")

    return conn


def init_db():
    conn = get_connection()

    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        role TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS materials (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        unit TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS inventory_ledger (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_type TEXT NOT NULL,
        item_name TEXT NOT NULL,
        quantity REAL NOT NULL,
        transaction_type TEXT NOT NULL,
        reference TEXT,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        selling_price REAL NOT NULL
    );

    CREATE TABLE IF NOT EXISTS production_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER,
        planned_output INTEGER,
        actual_good INTEGER,
        damaged INTEGER,
        flour_used REAL,
        oil_used REAL,
        spice_used REAL,
        labour_cost REAL,
        utility_cost REAL,
        created_at TEXT
    );

    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer TEXT NOT NULL,
        state TEXT,
        quantity INTEGER,
        status TEXT DEFAULT 'Pending',
        created_at TEXT
    );

    CREATE TABLE IF NOT EXISTS invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER,
        invoice_number TEXT UNIQUE,
        amount REAL,
        gst_rate REAL DEFAULT 0,
        created_at TEXT
    );

    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invoice_id INTEGER,
        amount REAL,
        payment_date TEXT
    );

    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        action TEXT,
        details TEXT,
        created_at TEXT
    );
    """)

    # Create demo users
    conn.execute("""
        INSERT OR IGNORE INTO users (id, name, role)
        VALUES (1, 'Admin', 'Admin')
    """)

    conn.execute("""
        INSERT OR IGNORE INTO users (id, name, role)
        VALUES (2, 'Sales User', 'Sales')
    """)

    conn.execute("""
        INSERT OR IGNORE INTO users (id, name, role)
        VALUES (3, 'Production User', 'Production')
    """)

    conn.execute("""
        INSERT OR IGNORE INTO users (id, name, role)
        VALUES (4, 'Auditor', 'Auditor')
    """)

    # Create Murukku product
    conn.execute("""
        INSERT OR IGNORE INTO products (name, selling_price)
        VALUES ('Murukku', 52.50)
    """)

    # Create material master
    materials = [
        ('Flour', 'kg'),
        ('Oil', 'litre'),
        ('Spice', 'kg'),
        ('Pouches', 'pieces'),
        ('Murukku Finished Stock', 'packets')
    ]

    for name, unit in materials:
        conn.execute("""
            INSERT OR IGNORE INTO materials (name, unit)
            VALUES (?, ?)
        """, (name, unit))

    # Seed opening stock only once
    existing = conn.execute(
        "SELECT COUNT(*) FROM inventory_ledger"
    ).fetchone()[0]

    if existing == 0:
        opening_stock = [
            ('Raw Material', 'Flour', 100),
            ('Raw Material', 'Oil', 30),
            ('Raw Material', 'Spice', 5),
            ('Raw Material', 'Pouches', 500),
            ('Finished Product', 'Murukku', 50)
        ]

        for item_type, name, quantity in opening_stock:
            conn.execute("""
                INSERT INTO inventory_ledger
                (item_type, item_name, quantity,
                 transaction_type, reference, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                item_type, name, quantity,
                'OPENING', 'Initial Stock',
                datetime.now().isoformat()
            ))

    conn.commit()
    conn.close()


def get_stock(item_name):
    conn = get_connection()

    result = conn.execute("""
        SELECT COALESCE(SUM(quantity), 0)
        FROM inventory_ledger
        WHERE item_name = ?
    """, (item_name,)).fetchone()

    conn.close()
    return result[0]


def add_stock(item_type, item_name, quantity,
              transaction_type, reference=""):
    conn = get_connection()

    conn.execute("""
        INSERT INTO inventory_ledger
        (item_type, item_name, quantity,
         transaction_type, reference, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        item_type, item_name, quantity,
        transaction_type, reference,
        datetime.now().isoformat()
    ))

    conn.commit()
    conn.close()


def log_action(action, details):
    conn = get_connection()

    conn.execute("""
        INSERT INTO audit_logs (action, details, created_at)
        VALUES (?, ?, ?)
    """, (action, details, datetime.now().isoformat()))

    conn.commit()
    conn.close()
