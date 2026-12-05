import uuid
import db

db.init_db()
print("1. Database initialized.")

alice = db.register_user("alice", "pass123")
bob = db.register_user("bob", "pass456")
print("2. Users registered:", alice, bob)

dm_id = db.get_or_create_dm(alice["user_id"], bob["user_id"])
print("3. DM Conversation ID:", dm_id)

msg_uuid = str(uuid.uuid4())
first_send = db.save_message(msg_uuid, dm_id, alice["user_id"], "JSON", "Hey Bob, are you online?")
duplicate_send = db.save_message(msg_uuid, dm_id, alice["user_id"], "JSON", "Hey Bob, are you online?")
print("4. First send:", first_send)
print("   Duplicate retry blocked:", duplicate_send)

offline_queue = db.get_undelivered_messages(bob["user_id"])
print("5. Bob reconnects - undelivered messages:", offline_queue)

msg_ids = []
for m in offline_queue:
    msg_ids.append(m["msg_id"])

db.mark_messages_delivered(bob["user_id"], msg_ids)
print("6. After acknowledgment - undelivered queue:", db.get_undelivered_messages(bob["user_id"]))