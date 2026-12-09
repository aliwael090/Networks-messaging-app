CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
    conv_id INTEGER PRIMARY KEY AUTOINCREMENT,
    conv_name TEXT,
    is_group INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS conversation_members (
    conv_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (conv_id, user_id),
    FOREIGN KEY (conv_id) REFERENCES conversations(conv_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS messages (
    msg_id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_msg_uuid TEXT NOT NULL UNIQUE,
    conv_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    protocol_used TEXT NOT NULL,
    content TEXT NOT NULL,
    sent_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (conv_id) REFERENCES conversations(conv_id),
    FOREIGN KEY (sender_id) REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS message_status (
    msg_id INTEGER NOT NULL,
    recipient_id INTEGER NOT NULL,
    is_delivered INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (msg_id, recipient_id),
    FOREIGN KEY (msg_id) REFERENCES messages(msg_id),
    FOREIGN KEY (recipient_id) REFERENCES users(user_id)
);

CREATE INDEX IF NOT EXISTS idx_message_status_recipient_delivered
ON message_status (recipient_id, is_delivered);

CREATE INDEX IF NOT EXISTS idx_conversation_members_user
ON conversation_members (user_id);

CREATE INDEX IF NOT EXISTS idx_messages_conv
ON messages (conv_id);
