import sqlite3

conn = sqlite3.connect("database.db")
cursor = conn.cursor()

try:
    cursor.execute("""
    ALTER TABLE orders
    ADD COLUMN payment_method TEXT
    """)
    print("Payment column added!")
except:
    print("Column already exists")

conn.commit()
conn.close()