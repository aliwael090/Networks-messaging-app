import os
import sqlite3
import tempfile
import unittest
import uuid
from database import db


class TestDatabase(unittest.TestCase):
    def setUp(self):
        fd, self.temp_db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.original_db_path = db.DB_PATH
        db.DB_PATH = self.temp_db_path
        db.init_db()

    def tearDown(self):
        db.DB_PATH = self.original_db_path
        if os.path.exists(self.temp_db_path):
            os.remove(self.temp_db_path)

    def test_register_and_login(self):
        res = db.register_user("ali", "secret123")
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["username"], "ali")
        self.assertEqual(db.get_user_id("ali"), res["user_id"])
        self.assertIsNone(db.get_user_id("nobody"))

        login_ok = db.login_user("ali", "secret123")
        self.assertEqual(login_ok["status"], "ok")
        self.assertEqual(login_ok["user_id"], res["user_id"])

    def test_wrong_password_refused(self):
        db.register_user("ali", "secret123")
        login_bad = db.login_user("ali", "wrongpass")
        self.assertEqual(login_bad["status"], "error")

    def test_duplicate_username_refused(self):
        first = db.register_user("ali", "secret123")
        second = db.register_user("ali", "anotherpass")
        self.assertEqual(first["status"], "ok")
        self.assertEqual(second["status"], "error")

    def test_password_stored_as_salt_and_hash(self):
        db.register_user("ali", "secret123")
        conn = sqlite3.connect(self.temp_db_path)
        stored = conn.execute(
            "SELECT password FROM users WHERE username = ?", ("ali",)
        ).fetchone()[0]
        conn.close()

        self.assertNotEqual(stored, "secret123")
        self.assertIn("$", stored)
        salt_hex, digest_hex = stored.split("$")
        self.assertEqual(len(salt_hex), 32)
        self.assertEqual(len(digest_hex), 64)

    def test_save_message_deduplication(self):
        u1 = db.register_user("ali", "p1")["user_id"]
        u2 = db.register_user("anas", "p2")["user_id"]
        conv_id = db.get_or_create_dm(u1, u2)

        msg_uuid = str(uuid.uuid4())
        first = db.save_message(msg_uuid, conv_id, u1, "JSON", "Hello!")
        second = db.save_message(msg_uuid, conv_id, u1, "JSON", "Hello!")

        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(first["msg_id"], second["msg_id"])

    def test_offline_queue_and_delivery_ack(self):
        u1 = db.register_user("ali", "p1")["user_id"]
        u2 = db.register_user("anas", "p2")["user_id"]
        conv_id = db.get_or_create_dm(u1, u2)

        m1 = db.save_message(str(uuid.uuid4()), conv_id, u1, "JSON", "First")
        m2 = db.save_message(str(uuid.uuid4()), conv_id, u1, "TLV", "Second")

        pending = db.get_undelivered_messages(u2)
        self.assertEqual(len(pending), 2)
        self.assertEqual(pending[0]["content"], "First")
        self.assertEqual(pending[1]["content"], "Second")
        self.assertEqual(pending[0]["is_group"], 0)

        db.mark_messages_delivered(u2, [m1["msg_id"]])
        remaining = db.get_undelivered_messages(u2)
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0]["msg_id"], m2["msg_id"])

    def test_groups(self):
        u1 = db.register_user("ali", "p1")["user_id"]
        u2 = db.register_user("anas", "p2")["user_id"]
        u3 = db.register_user("omar", "p3")["user_id"]

        gid = db.create_group("Team", [u1, u2, u3])
        members = db.get_group_members(gid)
        self.assertEqual([m["username"] for m in members], ["ali", "anas", "omar"])

        dm_id = db.get_or_create_dm(u1, u2)
        self.assertIsNone(db.get_group_members(dm_id))

        u2_groups = db.get_user_groups(u2)
        self.assertEqual(len(u2_groups), 1)
        self.assertEqual(u2_groups[0]["name"], "Team")
        self.assertEqual(u2_groups[0]["members"], ["ali", "anas", "omar"])

    def test_user_conversations_and_chat_history(self):
        u1 = db.register_user("ali", "p1")["user_id"]
        u2 = db.register_user("anas", "p2")["user_id"]
        u3 = db.register_user("omar", "p3")["user_id"]

        dm_id = db.get_or_create_dm(u1, u2)
        gid = db.create_group("Project", [u1, u2, u3])

        db.save_message(str(uuid.uuid4()), dm_id, u1, "JSON", "DM msg")
        db.save_message(str(uuid.uuid4()), gid, u3, "JSON", "Group msg")

        convs = db.get_user_conversations(u1)
        self.assertEqual(len(convs), 2)
        self.assertEqual(convs[0]["is_group"], 0)
        self.assertEqual(convs[1]["is_group"], 1)
        self.assertEqual(convs[1]["name"], "Project")

        history = db.get_chat_history(gid)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["sender"], "omar")
        self.assertEqual(history[0]["content"], "Group msg")

    def test_get_or_create_dm_reuses_existing_and_ignores_groups(self):
        u1 = db.register_user("ali", "p1")["user_id"]
        u2 = db.register_user("anas", "p2")["user_id"]
        u3 = db.register_user("omar", "p3")["user_id"]

        # Even if u1 and u2 share a group, get_or_create_dm must create a 1-to-1 DM
        group_id = db.create_group("StudyGroup", [u1, u2, u3])
        dm_id_1 = db.get_or_create_dm(u1, u2)
        self.assertNotEqual(dm_id_1, group_id)

        # Calling again in either user order returns the exact same DM conv_id
        dm_id_2 = db.get_or_create_dm(u2, u1)
        self.assertEqual(dm_id_1, dm_id_2)


if __name__ == "__main__":
    unittest.main()
