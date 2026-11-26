"""
One-time, conservative recovery for the supplied FactoryFlow database.

Run from the project folder:
    python repair_factoryflow.py

This script DOES NOT delete or update existing ledger rows. It:
1. Makes a timestamped backup of factoryflow.db.
2. Verifies the exact incomplete-ledger signature seen in the supplied DB.
3. Adds compensating reversal rows in one SQLite transaction.
4. Marks benchmark_recovered=yes so the corrected app can proceed.

If the database differs from the inspected copy, it stops without changing it.
"""
import sqlite3
import shutil
from pathlib import Path
from datetime import datetime

DB = Path(__file__).with_name("factoryflow.db")
if not DB.exists():
    raise SystemExit(f"Database not found: {DB}")

con = sqlite3.connect(DB, timeout=30)
con.row_factory = sqlite3.Row

try:
    # Exact known state from the uploaded database.
    expected = [
        ("Raw Material", "Flour", 60.0, "PURCHASE", "Purchase - ₹45/kg"),
        ("Raw Material", "Flour", -40.0, "PRODUCTION ISSUE", "Murukku Batch"),
        ("Raw Material", "Oil", -10.5, "PRODUCTION ISSUE", "Murukku Batch"),
        ("Raw Material", "Spice", -1.2, "PRODUCTION ISSUE", "Murukku Batch"),
        ("Raw Material", "Pouches", -194.0, "PRODUCTION ISSUE", "Murukku Batch"),
        ("Raw Material", "Cartons", -9.0, "PRODUCTION ISSUE", "Murukku Batch"),
        ("Finished Product", "Murukku", 188.0, "PRODUCTION OUTPUT", "Murukku Batch"),
    ]
    # The observed ledger contains 2 complete batches plus 3 flour-only partial attempts.
    rows = con.execute("""
        SELECT item_type, item_name, quantity, transaction_type, reference
        FROM inventory_ledger
        WHERE reference IN ('Purchase - ₹45/kg', 'Murukku Batch')
        ORDER BY id
    """).fetchall()
    actual = [
        (r["item_type"], r["item_name"], float(r["quantity"]),
         r["transaction_type"], r["reference"])
        for r in rows
    ]
    expected_all = expected * 2 + [
        ("Raw Material", "Flour", 60.0, "PURCHASE", "Purchase - ₹45/kg"),
        ("Raw Material", "Flour", -40.0, "PRODUCTION ISSUE", "Murukku Batch"),
    ] * 3

    counts = {}
    for table in ("production_runs", "orders", "invoices", "payments"):
        counts[table] = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    flag_rows = dict(con.execute("SELECT flag, value FROM app_flags").fetchall())
    if actual != expected_all:
        raise SystemExit("STOP: benchmark ledger rows do not exactly match the inspected database. No changes made.")
    if any(counts.values()):
        raise SystemExit(f"STOP: business records already exist ({counts}). No changes made.")
    if flag_rows.get("benchmark_completed") == "yes":
        raise SystemExit("STOP: benchmark is already marked completed. No changes made.")
    if flag_rows.get("benchmark_recovered") == "yes":
        raise SystemExit("Recovery was already applied. No changes made.")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = DB.with_name(f"{DB.stem}_backup_before_recovery_{stamp}{DB.suffix}")
    shutil.copy2(DB, backup)
    print(f"Backup created: {backup}")

    con.execute("BEGIN IMMEDIATE")
    # Reverse every non-opening transaction belonging to the incomplete benchmark attempts.
    for r in rows:
        con.execute("""
            INSERT INTO inventory_ledger
            (item_type, item_name, quantity, transaction_type, reference, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            r["item_type"], r["item_name"], -float(r["quantity"]),
            "RECOVERY REVERSAL", "Reverse incomplete NIT benchmark transaction",
            datetime.now().isoformat(timespec="seconds")
        ))

    con.execute("""
        INSERT INTO app_flags(flag, value) VALUES('benchmark_recovered', 'yes')
        ON CONFLICT(flag) DO UPDATE SET value='yes'
    """)
    con.commit()

    print("Recovery completed. Original ledger rows were preserved.")
    print("Restored stock totals:")
    for item in ("Flour", "Oil", "Spice", "Pouches", "Cartons", "Murukku"):
        total = con.execute(
            "SELECT COALESCE(SUM(quantity),0) FROM inventory_ledger WHERE item_name=?",
            (item,)
        ).fetchone()[0]
        print(f"  {item}: {total:g}")
    print("\nExpected restored balances: Flour 100, Oil 30, Spice 5, Pouches 500, Cartons 30, Murukku 50.")
    print("Next: replace app.py with app_corrected.py (rename it to app.py), then run Streamlit.")
except Exception:
    if con.in_transaction:
        con.rollback()
    raise
finally:
    con.close()
