import sqlite3
conn = sqlite3.connect("db.sqlite3")
cur = conn.cursor()
cur.execute("DELETE FROM django_migrations WHERE app='kyc' AND name >= '0003_'")
cur.execute("DROP TABLE IF EXISTS kyc_kycdocument")
conn.commit()
conn.close()
print("SQLite cleaned")
