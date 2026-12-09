from database import Database

db = Database("monitor_test.db")

try:
    db.conn.execute("""
        UPDATE watched_folder
        SET status = 'active'
        WHERE path LIKE '%Test1'
    """)

    db.conn.commit()

    print("Test1 permission restored")

finally:
    db.close()