"""
test_protocols.py - automated tests for BOTH application-layer protocols.

They check everything the TA does in the "Correct message encapsulation" demo:
special characters, multiple lines, and many messages sent quickly
(no message may be changed, merged or split).

Run from the main project folder:   py -m unittest tests.test_protocols -v
"""

import unittest

from protocols import json_protocol, text_protocol

# Every test below runs once for each protocol in this list.
PROTOCOLS = [json_protocol, text_protocol]


def make_send(content, number=1):
    """Build a valid SEND message dict with the given content."""
    return {"type": "SEND", "uuid": "uuid-" + str(number), "conv_id": 3,
            "from": "ali", "to": "anas", "content": content,
            "ts": 1733500000.123}


# Each special case the TA may type, with a name for the test report.
# Remember: in Python code "\\" is ONE backslash, and "\n" is a real line break.
SPECIAL_TEXTS = {
    "arabic":            "مرحبا يا أنس، كيف حالك؟",
    "double quotes":     'he said "hello"',
    "single quotes":     "it's Ali's phone",
    "braces":            "{ } {{ }} {\"type\":\"SEND\"}",
    "pipe":              "a|b||c|",
    "backslashes":       "C:\\Users\\ali \\\\ end\\",
    "literal \\n typed": "line\\nstill same line",
    "literal \\t typed": "col1\\tcol2",
    "multiple lines":    "first line\nsecond line\n\nfourth line",
    "real tab":          "a\tb",
    "colons":            "12:30 4:hi 99:",
    "empty message":     "",
    "only spaces":       "   ",
    "emoji":             "😀👍🏽",
    "looks like CTP":    "CTP/1 SEND 6\n4:a1b2\n2:hi\n",
    "looks like JSON":   '{"type":"ERROR","code":1,"reason":"x"}',
    "everything mixed":  'مرحبا "q" {b} | \\ \\n \\t\nline 2 😀 12:34',
}


class TestSpecialCharacters(unittest.TestCase):
    """Every message must arrive EXACTLY as typed."""

    def test_each_special_text(self):
        for protocol in PROTOCOLS:
            for case_name, text in SPECIAL_TEXTS.items():
                # subTest = each case is reported separately if it fails.
                with self.subTest(protocol=protocol.NAME, case=case_name):
                    original = make_send(text)
                    wire = protocol.encode(original)
                    received = protocol.decode(wire)
                    self.assertEqual(received, original)
                    self.assertEqual(received["content"], text)

    def test_long_message(self):
        long_text = "مرحبا | {x} \\n\n" * 500
        for protocol in PROTOCOLS:
            with self.subTest(protocol=protocol.NAME):
                original = make_send(long_text)
                self.assertEqual(protocol.decode(protocol.encode(original)), original)


class TestManyMessagesQuickly(unittest.TestCase):
    """Many messages in a row: none lost, none merged, none split, order kept."""

    def test_100_messages_in_a_row(self):
        for protocol in PROTOCOLS:
            with self.subTest(protocol=protocol.NAME):
                sent = [make_send("message " + str(i) + " | {}\n", i) for i in range(100)]
                # Each message is its own WebSocket frame -> its own string.
                frames = [protocol.encode(m) for m in sent]
                received = [protocol.decode(f) for f in frames]
                self.assertEqual(len(received), 100)   # none lost or added
                self.assertEqual(received, sent)       # same content, same order

    def test_two_messages_glued_together_are_rejected(self):
        for protocol in PROTOCOLS:
            with self.subTest(protocol=protocol.NAME):
                one = protocol.encode(make_send("first", 1))
                two = protocol.encode(make_send("second", 2))
                with self.assertRaises(ValueError):
                    protocol.decode(one + two)

    def test_cut_message_is_rejected(self):
        for protocol in PROTOCOLS:
            with self.subTest(protocol=protocol.NAME):
                wire = protocol.encode(make_send("hello there"))
                with self.assertRaises(ValueError):
                    protocol.decode(wire[:-5])


class TestSameInternalDict(unittest.TestCase):
    """Both protocols must give the server the exact same dict."""

    def test_every_message_type(self):
        examples = [
            {"type": "REGISTER", "username": "ali", "password": "p|a\"ss"},
            {"type": "LOGIN", "username": "ali", "password": "secret"},
            {"type": "LOGIN_OK", "user_id": 1, "username": "ali"},
            make_send("hi"),
            {"type": "ACK", "uuid": "uuid-1", "msg_id": 12},
            {"type": "DELIVER", "uuid": "uuid-1", "msg_id": 12, "conv_id": 3,
             "from": "ali", "to": "", "content": "group hi", "ts": 1733500000.5},
            {"type": "HISTORY", "conv_id": 3},
            {"type": "ERROR", "code": 400, "reason": "bad message"},
            {"type": "CREATE_GROUP", "name": "Team", "members": "ali,anas,mahmoud"},
            {"type": "GROUP_CREATED", "conv_id": 7, "name": "Team",
             "members": "ali,anas,mahmoud"},
        ]
        for msg in examples:
            with self.subTest(type=msg["type"]):
                from_json = json_protocol.decode(json_protocol.encode(msg))
                from_text = text_protocol.decode(text_protocol.encode(msg))
                self.assertEqual(from_json, msg)
                self.assertEqual(from_text, msg)


class TestBadInputIsRejected(unittest.TestCase):
    """Garbage from the network must raise ValueError, never crash the server."""

    def test_garbage(self):
        garbage = ["", "hello", "{", "[1,2]", "CTP/1 SEND", "CTP/1 NOPE 1\n1:x\n",
                   '{"type":"SEND"}', "CTP/1 SEND 6\nx:abc\n"]
        for protocol in PROTOCOLS:
            for raw in garbage:
                with self.subTest(protocol=protocol.NAME, raw=raw):
                    with self.assertRaises(ValueError):
                        protocol.decode(raw)

    def test_invalid_message_is_not_encoded(self):
        for protocol in PROTOCOLS:
            with self.subTest(protocol=protocol.NAME):
                with self.assertRaises(ValueError):
                    protocol.encode({"type": "SEND", "content": "no other fields"})


if __name__ == "__main__":
    unittest.main()
    