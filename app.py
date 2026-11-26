import sqlite3
from datetime import datetime

import pandas as pd
import streamlit as st

from database import init_db, get_connection, get_stock

# ------------------------------------------------------------
# PAGE SETUP
# ------------------------------------------------------------
st.set_page_config(
    page_title="FactoryFlow",
    page_icon="🏭",
    layout="wide",
)

init_db()


# ------------------------------------------------------------
# DATABASE HELPERS
# ------------------------------------------------------------
def now():
    return datetime.now().isoformat(timespec="seconds")


def table_df(query, params=()):
    conn = get_connection()
    try:
        return pd.read_sql_query(query, conn, params=params)
    finally:
        conn.close()


def read_stock(conn, item_name):
    row = conn.execute(
        """
        SELECT COALESCE(SUM(quantity), 0)
        FROM inventory_ledger
        WHERE item_name = ?
        """,
        (item_name,),
    ).fetchone()
    return float(row[0])


def record_stock(
    conn, item_type, item_name, quantity, transaction_type, reference
):
    conn.execute(
        """
        INSERT INTO inventory_ledger
        (item_type, item_name, quantity, transaction_type, reference, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            item_type,
            item_name,
            quantity,
            transaction_type,
            reference,
            now(),
        ),
    )


def ensure_app_tables():
    conn = get_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_flags (
                flag TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def get_flag(flag_name):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT value FROM app_flags WHERE flag = ?",
            (flag_name,),
        ).fetchone()
        return row["value"] if row else None
    finally:
        conn.close()


def set_flag(conn, flag_name, value):
    conn.execute(
        """
        INSERT INTO app_flags (flag, value)
        VALUES (?, ?)
        ON CONFLICT(flag) DO UPDATE SET value = excluded.value
        """,
        (flag_name, value),
    )


def get_counts(conn):
    table_names = (
        "production_runs",
        "orders",
        "invoices",
        "payments",
    )
    counts = {}
    for table_name in table_names:
        counts[table_name] = conn.execute(
            f"SELECT COUNT(*) FROM {table_name}"
        ).fetchone()[0]
    return counts


ensure_app_tables()


# ------------------------------------------------------------
# SIDEBAR
# ------------------------------------------------------------
st.sidebar.title("🏭 FactoryFlow")
st.sidebar.caption("Order-to-Audit Management System")

page = st.sidebar.radio(
    "Navigation",
    [
        "Dashboard",
        "NIT Benchmark",
        "Inventory",
        "Sales & Orders",
        "Payments",
        "Audit Log",
    ],
)

st.sidebar.divider()
st.sidebar.caption("Small Food Manufacturing Management")


# ------------------------------------------------------------
# DASHBOARD
# ------------------------------------------------------------
if page == "Dashboard":
    st.title("🏭 FactoryFlow Dashboard")
    st.write("Order-to-Audit Management System")

    cols = st.columns(4)
    cols[0].metric("Flour Stock", f"{get_stock('Flour'):,.1f} kg")
    cols[1].metric("Oil Stock", f"{get_stock('Oil'):,.1f} L")
    cols[2].metric("Finished Stock", f"{get_stock('Murukku'):,.1f} packets")
    cols[3].metric("Pouches", f"{get_stock('Pouches'):,.1f} pieces")

    st.divider()
    st.subheader("Business Overview")

    conn = get_connection()
    try:
        order_count = conn.execute(
            "SELECT COUNT(*) FROM orders"
        ).fetchone()[0]
        invoice_count = conn.execute(
            "SELECT COUNT(*) FROM invoices"
        ).fetchone()[0]
        received = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM payments"
        ).fetchone()[0]
    finally:
        conn.close()

    a, b, c = st.columns(3)
    a.metric("Total Orders", order_count)
    b.metric("Invoices Generated", invoice_count)
    c.metric("Payments Received", f"₹{float(received):,.2f}")

    st.info(
        "Use the NIT Benchmark page to inspect stock and execute the "
        "Murukku manufacturing scenario."
    )


# ------------------------------------------------------------
# NIT BENCHMARK
# ------------------------------------------------------------
elif page == "NIT Benchmark":
    st.title("🏭 NIT Benchmark")
    st.write("Murukku manufacturing, customer orders, invoicing and payment scenario.")

    benchmark = [
        ["Flour purchase", "60 kg"],
        ["Flour purchase price", "₹45/kg"],
        ["Planned production", "200 packets"],
        ["Actual good packets", "188"],
        ["Damaged packets", "6"],
        ["Oil used", "10.5 litres"],
        ["Spice used", "1.2 kg"],
        ["Pouches used", "194 pieces"],
        ["Cartons used", "9 pieces"],
        ["Labour cost", "₹1,200"],
        ["Gas and power", "₹600"],
        ["Retailer A order", "150 packets"],
        ["Distributor B order", "120 packets"],
        ["Retailer A invoice", "₹7,875"],
        ["Payment received", "₹4,000"],
    ]
    st.dataframe(
        pd.DataFrame(benchmark, columns=["Parameter", "Benchmark Value"]),
        width="stretch",
        hide_index=True,
    )

    st.subheader("Current Stock Diagnostic")
    stock_items = [
        ("Flour", "kg", 100.0),
        ("Oil", "litres", 30.0),
        ("Spice", "kg", 5.0),
        ("Pouches", "pieces", 500.0),
        ("Cartons", "pieces", 30.0),
        ("Murukku", "packets", 50.0),
    ]

    diagnostic_rows = []
    for item_name, unit, expected_opening in stock_items:
        current = float(get_stock(item_name))
        diagnostic_rows.append(
            {
                "Item": item_name,
                "Current stock": current,
                "Expected opening stock": expected_opening,
                "Unit": unit,
                "Opening balance OK": abs(current - expected_opening) < 0.0001,
            }
        )

    st.dataframe(
        pd.DataFrame(diagnostic_rows),
        width="stretch",
        hide_index=True,
    )

    conn = get_connection()
    try:
        counts = get_counts(conn)
    finally:
        conn.close()

    st.subheader("Existing Business Records")
    st.dataframe(
        pd.DataFrame(
            [{"Record type": name.replace("_", " ").title(), "Count": count}
             for name, count in counts.items()]
        ),
        width="stretch",
        hide_index=True,
    )

    completed = get_flag("benchmark_completed") == "yes"
    stock_matches = all(
        abs(float(get_stock(name)) - expected) < 0.0001
        for name, _, expected in stock_items
    )
    no_business_records = all(value == 0 for value in counts.values())

    if completed:
        st.success("The NIT Benchmark is already marked as completed.")
    elif not stock_matches or not no_business_records:
        st.error(
            "Benchmark execution is blocked. The database does not match "
            "the clean opening state. Do not execute again or delete ledger "
            "rows manually. Restore/repair the database first, then refresh "
            "this page and check the diagnostics."
        )
    else:
        st.warning(
            "The database passes the opening-stock and empty-record checks. "
            "You can execute the benchmark once."
        )

    if st.button(
        "▶ Execute NIT Benchmark",
        type="primary",
        disabled=completed or not stock_matches or not no_business_records,
    ):
        conn = get_connection()
        try:
            # Re-check conditions inside the transaction to avoid a stale UI check.
            conn.execute("BEGIN IMMEDIATE")

            if get_flag("benchmark_completed") == "yes":
                raise RuntimeError("Benchmark has already been completed.")

            current_counts = get_counts(conn)
            if any(value != 0 for value in current_counts.values()):
                raise RuntimeError(
                    "Business records already exist. Execution cancelled."
                )

            opening = {
                "Flour": 100.0,
                "Oil": 30.0,
                "Spice": 5.0,
                "Pouches": 500.0,
                "Cartons": 30.0,
                "Murukku": 50.0,
            }
            for item_name, expected in opening.items():
                if abs(read_stock(conn, item_name) - expected) > 0.0001:
                    raise RuntimeError(
                        f"Opening stock mismatch for {item_name}. "
                        "Execution cancelled."
                    )

            # Purchase 60 kg of flour at ₹45/kg.
            record_stock(
                conn, "Raw Material", "Flour", 60,
                "PURCHASE", "NIT Benchmark - Flour purchase ₹45/kg"
            )

            # Production consumes raw and packaging materials.
            for item_name, quantity in (
                ("Flour", -40),
                ("Oil", -10.5),
                ("Spice", -1.2),
                ("Pouches", -194),
                ("Cartons", -9),
            ):
                item_type = (
                    "Packaging Material"
                    if item_name == "Cartons"
                    else "Raw Material"
                )
                if read_stock(conn, item_name) + quantity < -0.0001:
                    raise RuntimeError(f"Insufficient stock for {item_name}.")
                record_stock(
                    conn, item_type, item_name, quantity,
                    "PRODUCTION ISSUE", "NIT Benchmark - Murukku Batch"
                )

            # Add the good production output.
            product = conn.execute(
                "SELECT id FROM products WHERE name = 'Murukku'"
            ).fetchone()
            if product is None:
                raise RuntimeError("Murukku product is missing from products table.")

            conn.execute(
                """
                INSERT INTO production_runs
                (product_id, planned_output, actual_good, damaged,
                 flour_used, oil_used, spice_used, labour_cost,
                 utility_cost, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (product["id"], 200, 188, 6, 40, 10.5, 1.2, 1200, 600, now()),
            )
            record_stock(
                conn, "Finished Product", "Murukku", 188,
                "PRODUCTION OUTPUT", "NIT Benchmark - Murukku Batch"
            )

            # Dispatch Retailer A's 150 packets.
            available = read_stock(conn, "Murukku")
            retailer_dispatch = min(available, 150)
            retailer_shortage = 150 - retailer_dispatch
            record_stock(
                conn, "Finished Product", "Murukku", -retailer_dispatch,
                "SALES DISPATCH", "NIT Benchmark - Retailer A"
            )
            retailer_status = (
                "Completed" if retailer_shortage == 0
                else f"Partial: {retailer_dispatch} dispatched, "
                     f"{retailer_shortage} shortage"
            )
            retailer_order = conn.execute(
                """
                INSERT INTO orders (customer, state, quantity, status, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                ("Retailer A", "Tamil Nadu", 150, retailer_status, now()),
            )

            # Dispatch remaining stock to Distributor B, recording any shortage.
            available = read_stock(conn, "Murukku")
            distributor_dispatch = min(available, 120)
            distributor_shortage = 120 - distributor_dispatch
            record_stock(
                conn, "Finished Product", "Murukku", -distributor_dispatch,
                "SALES DISPATCH", "NIT Benchmark - Distributor B"
            )
            distributor_status = (
                "Completed" if distributor_shortage == 0
                else f"Partial: {distributor_dispatch} dispatched, "
                     f"{distributor_shortage} shortage"
            )
            conn.execute(
                """
                INSERT INTO orders (customer, state, quantity, status, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                ("Distributor B", "Karnataka", 120, distributor_status, now()),
            )

            # Create the Retailer A invoice and receive ₹4,000 against it.
            conn.execute(
                """
                INSERT INTO invoices
                (order_id, invoice_number, amount, gst_rate, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (retailer_order.lastrowid, "FF-INV-001", 7875, 0, now()),
            )
            invoice = conn.execute(
                "SELECT id FROM invoices WHERE invoice_number = ?",
                ("FF-INV-001",),
            ).fetchone()
            conn.execute(
                """
                INSERT INTO payments (invoice_id, amount, payment_date)
                VALUES (?, ?, ?)
                """,
                (invoice["id"], 4000, now()),
            )

            conn.execute(
                """
                INSERT INTO audit_logs (action, details, created_at)
                VALUES (?, ?, ?)
                """,
                (
                    "NIT Benchmark",
                    "Flour purchase, production, two sales orders, invoice "
                    "and payment recorded in one transaction.",
                    now(),
                ),
            )

            set_flag(conn, "benchmark_completed", "yes")
            conn.commit()
            st.success(
                "NIT Benchmark completed. Retailer A dispatched "
                f"{retailer_dispatch}/150 packets; Distributor B dispatched "
                f"{distributor_dispatch}/120 packets."
            )
            st.rerun()

        except Exception as exc:
            conn.rollback()
            st.error(f"Benchmark failed. All changes from this attempt were rolled back: {exc}")
        finally:
            conn.close()

    st.divider()
    st.subheader("Expected Results After Successful Execution")
    expected_results = [
        ["Flour remaining", "120 kg"],
        ["Oil remaining", "19.5 litres"],
        ["Spice remaining", "3.8 kg"],
        ["Pouches remaining", "306 pieces"],
        ["Cartons remaining", "21 pieces"],
        ["Finished stock remaining", "0 packets"],
        ["Retailer A invoice", "₹7,875"],
        ["Payment received", "₹4,000"],
        ["Retailer A outstanding", "₹3,875"],
        ["Distributor B shortage", "32 packets"],
    ]
    st.dataframe(
        pd.DataFrame(expected_results, columns=["Parameter", "Expected Result"]),
        width="stretch",
        hide_index=True,
    )


# ------------------------------------------------------------
# INVENTORY
# ------------------------------------------------------------
elif page == "Inventory":
    st.title("📦 Inventory Management")

    items = [
        ("Flour", "kg"),
        ("Oil", "litres"),
        ("Spice", "kg"),
        ("Pouches", "pieces"),
        ("Cartons", "pieces"),
        ("Murukku", "packets"),
    ]

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Item": name,
                    "Available Stock": float(get_stock(name)),
                    "Unit": unit,
                }
                for name, unit in items
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    st.divider()
    st.subheader("Stock Transactions")
    st.dataframe(
        table_df("SELECT * FROM inventory_ledger ORDER BY id DESC"),
        width="stretch",
        hide_index=True,
    )


# ------------------------------------------------------------
# SALES & ORDERS
# ------------------------------------------------------------
elif page == "Sales & Orders":
    st.title("🛒 Sales & Orders")

    st.subheader("Customer Orders")
    orders = table_df("SELECT * FROM orders ORDER BY id DESC")
    st.dataframe(orders, width="stretch", hide_index=True)

    st.subheader("GST Invoice Records")
    invoices = table_df("SELECT * FROM invoices ORDER BY id DESC")
    st.dataframe(invoices, width="stretch", hide_index=True)

    if orders.empty:
        st.info(
            "No orders have been created yet. Check the NIT Benchmark page "
            "and execute it only after the database passes its diagnostics."
        )


# ------------------------------------------------------------
# PAYMENTS
# ------------------------------------------------------------
elif page == "Payments":
    st.title("💰 Payment Management")

    payments = table_df(
        """
        SELECT p.id, i.invoice_number, p.amount, p.payment_date
        FROM payments p
        LEFT JOIN invoices i ON p.invoice_id = i.id
        ORDER BY p.id DESC
        """
    )
    st.subheader("Payment Transactions")
    st.dataframe(payments, width="stretch", hide_index=True)

    total_paid = (
        float(payments["amount"].sum()) if not payments.empty else 0.0
    )
    st.metric("Total Payments Received", f"₹{total_paid:,.2f}")

    outstanding = table_df(
        """
        SELECT
            i.invoice_number,
            i.amount AS invoice_amount,
            COALESCE(SUM(p.amount), 0) AS paid,
            i.amount - COALESCE(SUM(p.amount), 0) AS outstanding
        FROM invoices i
        LEFT JOIN payments p ON p.invoice_id = i.id
        GROUP BY i.id
        ORDER BY i.id
        """
    )
    st.subheader("Invoice Outstanding")
    st.dataframe(outstanding, width="stretch", hide_index=True)


# ------------------------------------------------------------
# AUDIT LOG
# ------------------------------------------------------------
elif page == "Audit Log":
    st.title("📋 Audit Trail")

    logs = table_df("SELECT * FROM audit_logs ORDER BY id DESC")
    st.dataframe(logs, width="stretch", hide_index=True)

    if not logs.empty:
        st.download_button(
            "Download Audit Log CSV",
            logs.to_csv(index=False),
            file_name="factoryflow_audit.csv",
            mime="text/csv",
        )
