import sqlite3

DB_FILE = "transactions.db"

def get_db_connection():
    # Connect to the SQLite database with a 30-second timeout
    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    # Configure rows to behave like dictionaries for easier attribute access
    conn.row_factory = sqlite3.Row
    return conn

def init_db():

    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create users table to track user volumes and transaction counts
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            total_volume REAL DEFAULT 0.0,
            transaction_count INTEGER DEFAULT 0,
            last_updated TEXT
        )
    """)
    
    # Create transactions table to record individual transactions
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            transaction_id TEXT PRIMARY KEY,
            user_id TEXT,
            amount REAL,
            timestamp TEXT,
            FOREIGN KEY (user_id) REFERENCES users (user_id)
        )
    """)
    
    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
