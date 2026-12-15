"""Look up an order by customer email."""
import sqlite3


def find_orders(db_path, email):
    connection = sqlite3.connect(db_path)
    try:
        rows = connection.execute("SELECT id, total FROM orders WHERE email = ?", (email,))
        return rows.fetchall()
    finally:
        connection.close()
