import hashlib
import hmac
import os
import sqlite3

# Paths are built from this file's folder, so the database works no matter
# which folder the server is started from.
HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "chat.db")
SCHEMA_PATH = os.path.join(HERE, "schema.sql")

# Password hashing settings (PBKDF2 with SHA-256 and a random salt per user).
HASH_ITERATIONS = 100_000


def get_connection():
    """Open a SQLite connection and enforce foreign key constraints."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def hash_password(password):
    """Return 'salt$hash' (both in hex). The plain password is never stored."""
    salt = os.urandom(16)  # a new random salt for every user
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, HASH_ITERATIONS)
    return salt.hex() + "$" + digest.hex()


def check_password(password, stored):
    """Hash the typed password with the stored salt and compare."""
    salt_hex, digest_hex = stored.split("$")
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 bytes.fromhex(salt_hex), HASH_ITERATIONS)
    # compare_digest takes the same time whether the passwords match or not
    return hmac.compare_digest(digest.hex(), digest_hex)


def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    with open(SCHEMA_PATH, "r", encoding="utf-8") as file:
        sql_script = file.read()
    cursor.executescript(sql_script)
    conn.commit()
    conn.close()


def register_user(username, password):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM users WHERE username = ?", (username,))
    existing = cursor.fetchone()
    if existing is not None:
        conn.close()
        return {"status": "error", "message": "Username already exists"}

    cursor.execute("INSERT INTO users (username, password) VALUES (?, ?)", (username, hash_password(password)))
    user_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {"status": "ok", "user_id": user_id, "username": username}


def login_user(username, password):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, username, password FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    if row is not None and check_password(password, row[2]):
        return {"status": "ok", "user_id": row[0], "username": row[1]}
    return {"status": "error", "message": "Invalid username or password"}


def get_or_create_dm(user1_id, user2_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT conv_id FROM conversations WHERE is_group = 0")
    dms = cursor.fetchall()

    for dm in dms:
        cid = dm[0]
        cursor.execute("SELECT * FROM conversation_members WHERE conv_id = ? AND user_id = ?", (cid, user1_id))
        m1 = cursor.fetchone()
        cursor.execute("SELECT * FROM conversation_members WHERE conv_id = ? AND user_id = ?", (cid, user2_id))
        m2 = cursor.fetchone()
        if m1 is not None and m2 is not None:
            conn.close()
            return cid

    cursor.execute("INSERT INTO conversations (is_group) VALUES (0)")
    conv_id = cursor.lastrowid
    cursor.execute("INSERT INTO conversation_members (conv_id, user_id) VALUES (?, ?)", (conv_id, user1_id))
    cursor.execute("INSERT INTO conversation_members (conv_id, user_id) VALUES (?, ?)", (conv_id, user2_id))
    conn.commit()
    conn.close()
    return conv_id


def create_group(group_name, member_ids):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO conversations (conv_name, is_group) VALUES (?, 1)", (group_name,))
    conv_id = cursor.lastrowid
    for uid in member_ids:
        cursor.execute("INSERT INTO conversation_members (conv_id, user_id) VALUES (?, ?)", (conv_id, uid))
    conn.commit()
    conn.close()
    return conv_id


def save_message(client_msg_uuid, conv_id, sender_id, protocol_used, content):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT msg_id, sent_at FROM messages WHERE client_msg_uuid = ?", (client_msg_uuid,))
    existing = cursor.fetchone()
    if existing is not None:
        conn.close()
        return {"msg_id": existing[0], "duplicate": True, "sent_at": existing[1]}

    cursor.execute(
        "INSERT INTO messages (client_msg_uuid, conv_id, sender_id, protocol_used, content) VALUES (?, ?, ?, ?, ?)",
        (client_msg_uuid, conv_id, sender_id, protocol_used, content)
    )
    msg_id = cursor.lastrowid

    cursor.execute("SELECT user_id FROM conversation_members WHERE conv_id = ? AND user_id != ?", (conv_id, sender_id))
    recipients = cursor.fetchall()
    for r in recipients:
        cursor.execute("INSERT INTO message_status (msg_id, recipient_id, is_delivered) VALUES (?, ?, 0)", (msg_id, r[0]))

    cursor.execute("SELECT sent_at FROM messages WHERE msg_id = ?", (msg_id,))
    sent_at = cursor.fetchone()[0]
    conn.commit()
    conn.close()
    return {"msg_id": msg_id, "duplicate": False, "sent_at": sent_at}


def get_undelivered_messages(user_id):
    conn = get_connection()
    cursor = conn.cursor()
    # ORDER BY msg_id: missed messages are sent back in the order they were saved.
    cursor.execute("SELECT msg_id FROM message_status WHERE recipient_id = ? AND is_delivered = 0 ORDER BY msg_id", (user_id,))
    pending = cursor.fetchall()

    results = []
    for item in pending:
        cursor.execute("SELECT msg_id, client_msg_uuid, conv_id, sender_id, protocol_used, content, sent_at FROM messages WHERE msg_id = ?", (item[0],))
        msg = cursor.fetchone()
        cursor.execute("SELECT username FROM users WHERE user_id = ?", (msg[3],))
        sender = cursor.fetchone()
        cursor.execute("SELECT is_group FROM conversations WHERE conv_id = ?", (msg[2],))
        is_group = cursor.fetchone()[0]
        results.append({
            "msg_id": msg[0],
            "client_msg_uuid": msg[1],
            "conv_id": msg[2],
            "sender": sender[0],
            "protocol_used": msg[4],
            "content": msg[5],
            "sent_at": msg[6],
            "is_group": is_group   # 1 = group message, 0 = one-to-one
        })
    conn.close()
    return results


def mark_messages_delivered(user_id, msg_ids):
    conn = get_connection()
    cursor = conn.cursor()
    for mid in msg_ids:
        cursor.execute("UPDATE message_status SET is_delivered = 1 WHERE recipient_id = ? AND msg_id = ?", (user_id, mid))
    conn.commit()
    conn.close()


def get_chat_history(conv_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT msg_id, client_msg_uuid, sender_id, protocol_used, content, sent_at FROM messages WHERE conv_id = ? ORDER BY msg_id ASC", (conv_id,))
    rows = cursor.fetchall()

    history = []
    for msg in rows:
        cursor.execute("SELECT username FROM users WHERE user_id = ?", (msg[2],))
        sender = cursor.fetchone()
        history.append({
            "msg_id": msg[0],
            "client_msg_uuid": msg[1],
            "sender": sender[0],
            "protocol_used": msg[3],
            "content": msg[4],
            "sent_at": msg[5]
        })
    conn.close()
    return history


def get_user_id(username):
    """Return the user_id for a username, or None if no such user exists."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    if row is None:
        return None
    return row[0]


def get_group_members(conv_id):
    """Members of a group as [{"user_id": 1, "username": "ali"}, ...],
    in the order they were added. Returns None if conv_id is not a group."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT is_group FROM conversations WHERE conv_id = ?", (conv_id,))
    row = cursor.fetchone()
    if row is None or row[0] != 1:
        conn.close()
        return None
    # rowid = the order the rows were inserted, i.e. the order members were added
    cursor.execute(
        "SELECT users.user_id, users.username FROM conversation_members "
        "JOIN users ON users.user_id = conversation_members.user_id "
        "WHERE conversation_members.conv_id = ? ORDER BY conversation_members.rowid",
        (conv_id,))
    members = [{"user_id": r[0], "username": r[1]} for r in cursor.fetchall()]
    conn.close()
    return members


def get_user_groups(user_id):
    """Every group the user is in, ordered by conv_id:
    [{"conv_id": 7, "name": "Team", "members": ["ali", "anas", "omar"]}, ...]"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT conversations.conv_id, conversations.conv_name FROM conversations "
        "JOIN conversation_members ON conversation_members.conv_id = conversations.conv_id "
        "WHERE conversations.is_group = 1 AND conversation_members.user_id = ? "
        "ORDER BY conversations.conv_id",
        (user_id,))
    groups = cursor.fetchall()
    conn.close()

    result = []
    for conv_id, name in groups:
        members = get_group_members(conv_id)
        result.append({"conv_id": conv_id, "name": name,
                       "members": [m["username"] for m in members]})
    return result


def get_user_conversations(user_id):
    """Every conversation (one-to-one and group) the user is in, ordered by conv_id:
    [{"conv_id": 3, "is_group": 0, "name": None, "members": ["ali", "anas"]}, ...]
    Used to send a user's full history, e.g. when they log in on a second device."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT conversations.conv_id, conversations.is_group, conversations.conv_name "
        "FROM conversations JOIN conversation_members "
        "ON conversation_members.conv_id = conversations.conv_id "
        "WHERE conversation_members.user_id = ? ORDER BY conversations.conv_id",
        (user_id,))
    convs = cursor.fetchall()

    result = []
    for conv_id, is_group, name in convs:
        cursor.execute(
            "SELECT users.username FROM conversation_members "
            "JOIN users ON users.user_id = conversation_members.user_id "
            "WHERE conversation_members.conv_id = ? ORDER BY conversation_members.rowid",
            (conv_id,))
        members = [row[0] for row in cursor.fetchall()]
        result.append({"conv_id": conv_id, "is_group": is_group, "name": name,
                       "members": members})
    conn.close()
    return result
    