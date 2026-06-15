import os
import sqlite3
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create accounts table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            display_name TEXT,
            status TEXT NOT NULL, -- 'pending', 'active', 'error'
            added_at TEXT NOT NULL
        )
    """)
    
    # Check if user_agent column exists in accounts table (migration for existing db)
    cursor.execute("PRAGMA table_info(accounts)")
    columns = [row[1] for row in cursor.fetchall()]
    if "user_agent" not in columns:
        cursor.execute("ALTER TABLE accounts ADD COLUMN user_agent TEXT")
    
    # Create posts table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            image_path TEXT,
            reply_to_url TEXT,
            created_at TEXT NOT NULL
        )
    """)
    
    # Check if reply_to_url column exists in posts table (migration for existing db)
    cursor.execute("PRAGMA table_info(posts)")
    columns = [row[1] for row in cursor.fetchall()]
    if "reply_to_url" not in columns:
        cursor.execute("ALTER TABLE posts ADD COLUMN reply_to_url TEXT")
        
    # Create post_logs table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS post_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            username TEXT NOT NULL,
            status TEXT NOT NULL, -- 'success', 'failed', 'sending'
            error_message TEXT,
            sent_at TEXT NOT NULL,
            FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE,
            FOREIGN KEY (username) REFERENCES accounts(username) ON DELETE CASCADE
        )
    """)
    
    # Create system_settings table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS system_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    
    conn.commit()
    conn.close()
    sync_database_with_sessions()

def add_account(username, display_name=None, status="pending", user_agent=None):
    username = username.strip().lower().replace("@", "")
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()
    try:
        if user_agent:
            cursor.execute(
                "INSERT INTO accounts (username, display_name, status, added_at, user_agent) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(username) DO UPDATE SET display_name=excluded.display_name, status=excluded.status, user_agent=excluded.user_agent",
                (username, display_name or username, status, now, user_agent)
            )
        else:
            cursor.execute(
                "INSERT INTO accounts (username, display_name, status, added_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(username) DO UPDATE SET display_name=excluded.display_name, status=excluded.status",
                (username, display_name or username, status, now)
            )
        conn.commit()
    finally:
        conn.close()
    return username

def get_accounts():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM accounts ORDER BY added_at DESC")
    rows = cursor.fetchall()
    accounts = [dict(row) for row in rows]
    conn.close()
    return accounts

def get_account(username):
    username = username.strip().lower().replace("@", "")
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM accounts WHERE username = ?", (username,))
    row = cursor.fetchone()
    account = dict(row) if row else None
    conn.close()
    return account

def update_account_status(username, status, display_name=None):
    username = username.strip().lower().replace("@", "")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if display_name:
            cursor.execute(
                "UPDATE accounts SET status = ?, display_name = ? WHERE username = ?",
                (status, display_name, username)
            )
        else:
            cursor.execute(
                "UPDATE accounts SET status = ? WHERE username = ?",
                (status, username)
            )
        conn.commit()
    finally:
        conn.close()

def delete_account(username):
    username = username.strip().lower().replace("@", "")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM accounts WHERE username = ?", (username,))
        conn.commit()
    finally:
        conn.close()

def create_post(content, image_path=None, reply_to_url=None):
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()
    try:
        cursor.execute(
            "INSERT INTO posts (content, image_path, reply_to_url, created_at) VALUES (?, ?, ?, ?)",
            (content, image_path, reply_to_url, now)
        )
        post_id = cursor.lastrowid
        conn.commit()
        return post_id
    finally:
        conn.close()

def add_post_log(post_id, username, status, error_message=None):
    username = username.strip().lower().replace("@", "")
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()
    try:
        cursor.execute(
            "INSERT INTO post_logs (post_id, username, status, error_message, sent_at) VALUES (?, ?, ?, ?, ?)",
            (post_id, username, status, error_message, now)
        )
        conn.commit()
    finally:
        conn.close()

def get_logs(limit=50):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT l.id, l.post_id, l.username, l.status, l.error_message, l.sent_at, p.content, p.image_path, p.reply_to_url
        FROM post_logs l
        JOIN posts p ON l.post_id = p.id
        ORDER BY l.sent_at DESC
        LIMIT ?
    """, (limit,))
    rows = cursor.fetchall()
    logs = [dict(row) for row in rows]
    conn.close()
    return logs

def clear_logs():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM post_logs")
        cursor.execute("DELETE FROM posts")
        conn.commit()
    finally:
        conn.close()

def get_setting(key: str, default=None):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM system_settings WHERE key = ?", (key,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return row[0]
    return default

def set_setting(key: str, value):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO system_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value))
        )
        conn.commit()
    finally:
        conn.close()

def sync_database_with_sessions():
    import glob
    sessions_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sessions")
    if not os.path.exists(sessions_dir):
        return
    
    # Get all json files in sessions folder
    json_files = glob.glob(os.path.join(sessions_dir, "*.json"))
    disk_usernames = set()
    for f in json_files:
        name = os.path.splitext(os.path.basename(f))[0].strip().lower().replace("@", "")
        if name:
            disk_usernames.add(name)
            
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Get all accounts from database
        cursor.execute("SELECT username, user_agent FROM accounts")
        db_accounts = cursor.fetchall()
        db_usernames = {row["username"] for row in db_accounts}
        
        # Deletes from DB if not on disk
        to_delete = db_usernames - disk_usernames
        for username in to_delete:
            cursor.execute("DELETE FROM accounts WHERE username = ?", (username,))
            
        # Adds to DB as active if on disk but not in DB
        to_add = disk_usernames - db_usernames
        now = datetime.now().isoformat()
        for username in to_add:
            fallback_uas = [
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            ]
            import random
            ua = random.choice(fallback_uas)
            cursor.execute(
                "INSERT INTO accounts (username, display_name, status, added_at, user_agent) VALUES (?, ?, 'active', ?, ?)",
                (username, username, now, ua)
            )
            
        conn.commit()
    finally:
        conn.close()


def get_successful_posts_count() -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT COUNT(*) FROM post_logs l
            JOIN posts p ON l.post_id = p.id
            WHERE l.status = 'success'
              AND p.content NOT LIKE '[Sinerji%'
              AND p.content NOT LIKE '[Oto%'
        """)
        row = cursor.fetchone()
        return row[0] if row else 0
    except Exception as e:
        print(f"Error getting successful posts count: {e}")
        return 0
    finally:
        conn.close()


