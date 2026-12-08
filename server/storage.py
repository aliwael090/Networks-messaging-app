"""
storage.py - the bridge between the server and Ali's database (Student 2: Anas).

Why this file exists:
1. Ali's db.py functions are normal (blocking) functions: while SQLite reads or
   writes the disk, the whole program would wait, and ALL phones would freeze.
   asyncio.to_thread() runs each database call in a separate thread, so the
   server keeps serving other phones while the database works.
2. The database uses different names than Mahmoud's messages
   (client_msg_uuid vs uuid, sender vs from, sent_at vs ts).
   This file converts between them, so main.py never deals with SQL details.
"""

import asyncio
from datetime import datetime, timezone

from database import db


async def init():
    """Create the tables if they don't exist yet (runs once at server start)."""
    await asyncio.to_thread(db.init_db)


async def register(username, password):
    return await asyncio.to_thread(db.register_user, username, password)


async def login(username, password):
    return await asyncio.to_thread(db.login_user, username, password)


async def user_id_of(username):
    """user_id for a username, or None if the user does not exist."""
    return await asyncio.to_thread(db.get_user_id, username)


async def dm_conversation(user1_id, user2_id):
    """The conv_id of the one-to-one chat between two users (created if new)."""
    return await asyncio.to_thread(db.get_or_create_dm, user1_id, user2_id)


async def save_message(uuid, conv_id, sender_id, protocol_name, content):
    """Store a message. Returns {"msg_id", "duplicate", "sent_at"}.
    If the same uuid was already saved, nothing new is stored (duplicate=True).
    """
    return await asyncio.to_thread(db.save_message, uuid, conv_id, sender_id,
                                   protocol_name, content)


async def undelivered_for(user_id, username):
    """All messages this user has not confirmed yet, as DELIVER dicts."""
    rows = await asyncio.to_thread(db.get_undelivered_messages, user_id)
    messages = []
    for row in rows:
        messages.append({
            "type": "DELIVER",
            "uuid": row["client_msg_uuid"],
            "msg_id": row["msg_id"],
            "conv_id": row["conv_id"],
            "from": row["sender"],
            # R11: a group message keeps to = "", so the page files it under
            # the group and never in a one-to-one chat.
            "to": "" if row["is_group"] else username,
            "content": row["content"],
            "ts": _to_timestamp(row["sent_at"]),
        })
    return messages


async def create_group(name, member_ids):
    """Create a group conversation. Returns its conv_id."""
    return await asyncio.to_thread(db.create_group, name, member_ids)


async def group_members(conv_id):
    """[{"user_id", "username"}, ...], or None if conv_id is not a group."""
    return await asyncio.to_thread(db.get_group_members, conv_id)


async def user_groups(user_id):
    """[{"conv_id", "name", "members": [usernames]}, ...] for every group the user is in."""
    return await asyncio.to_thread(db.get_user_groups, user_id)


async def history_for(user_id, username, conv_id):
    """Every message of the user's conversations, as DELIVER dicts in msg_id order.
    conv_id = 0 means ALL of the user's conversations, otherwise just that one.
    Returns None if the user is not in that conversation."""
    convs = await asyncio.to_thread(db.get_user_conversations, user_id)
    if conv_id != 0:
        convs = [c for c in convs if c["conv_id"] == conv_id]
        if not convs:
            return None

    messages = []
    for conv in convs:
        rows = await asyncio.to_thread(db.get_chat_history, conv["conv_id"])
        for row in rows:
            if conv["is_group"]:
                to = ""                                   # group message
            elif row["sender"] == username:               # I sent it: to = the other member
                others = [m for m in conv["members"] if m != username]
                to = others[0] if others else username
            else:                                          # someone sent it to me
                to = username
            messages.append({
                "type": "DELIVER",
                "uuid": row["client_msg_uuid"],
                "msg_id": row["msg_id"],
                "conv_id": conv["conv_id"],
                "from": row["sender"],
                "to": to,
                "content": row["content"],
                "ts": _to_timestamp(row["sent_at"]),
            })
    messages.sort(key=lambda m: m["msg_id"])
    return messages


async def mark_delivered(user_id, msg_id):
    """The phone confirmed (ACK) it received msg_id: stop re-sending it."""
    await asyncio.to_thread(db.mark_messages_delivered, user_id, [msg_id])


def _to_timestamp(sent_at):
    """SQLite stores '2026-12-06 19:20:22' (UTC); messages use seconds since 1970."""
    moment = datetime.strptime(sent_at, "%Y-%m-%d %H:%M:%S")
    return moment.replace(tzinfo=timezone.utc).timestamp()
