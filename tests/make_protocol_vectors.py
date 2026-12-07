"""
make_protocol_vectors.py - writes the "answer key" for the JavaScript protocols.
(Student 3: Mahmoud)

For every test message it saves:
  - the message itself,
  - what PYTHON's json_protocol.encode() produces,
  - what PYTHON's text_protocol.encode() produces.
Then tests/check_js_protocols.mjs checks that JavaScript produces exactly
the same text, and decodes Python's text back into the same message.

Run from the main project folder:   py -m tests.make_protocol_vectors
"""

import json

from protocols import json_protocol, text_protocol
from tests.test_protocols import SPECIAL_TEXTS, make_send

OUTPUT_PATH = "tests/protocol_vectors.json"


def build_messages():
    """Return a list of (name, message) pairs to test."""
    cases = []

    # 1. Every tricky text the TA may type (same list as the Python tests).
    for name, text in SPECIAL_TEXTS.items():
        cases.append(("SEND: " + name, make_send(text)))

    # 2. One example of every message type.
    cases += [
        ("REGISTER", {"type": "REGISTER", "username": "ali", "password": "p|a\"ss"}),
        ("LOGIN", {"type": "LOGIN", "username": "ali", "password": "secret"}),
        ("LOGIN_OK", {"type": "LOGIN_OK", "user_id": 1, "username": "ali"}),
        ("ACK", {"type": "ACK", "uuid": "uuid-1", "msg_id": 12}),
        ("DELIVER to a group", {"type": "DELIVER", "uuid": "uuid-1", "msg_id": 12,
                                "conv_id": 7, "from": "ali", "to": "",
                                "content": "group hi", "ts": 1733500000.5}),
        ("HISTORY", {"type": "HISTORY", "conv_id": 3}),
        ("ERROR", {"type": "ERROR", "code": 404, "reason": "no user omar"}),
        ("CREATE_GROUP", {"type": "CREATE_GROUP", "name": "Networks team",
                          "members": "ali,anas,omar"}),
        ("GROUP_CREATED", {"type": "GROUP_CREATED", "conv_id": 7,
                           "name": "مجموعة | {team}", "members": "ali,anas,mahmoud,omar"}),
    ]

    # 3. Tricky numbers: a whole-number timestamp (sent by offline sync)
    #    must be written "1733500000.0" by BOTH sides.
    whole = make_send("whole-number ts")
    whole["ts"] = 1733500000.0
    cases.append(("SEND: whole-number ts", whole))

    # 4. The same message with its keys in a different order:
    #    both sides must still write the fields in the contract's order.
    shuffled = {"ts": 1733500000.123, "content": "keys shuffled", "to": "anas",
                "from": "ali", "conv_id": 3, "uuid": "uuid-9", "type": "SEND"}
    cases.append(("SEND: keys in another order", shuffled))
    return cases


def main():
    vectors = []
    for name, msg in build_messages():
        vectors.append({
            "name": name,
            "msg": msg,
            "json": json_protocol.encode(msg),
            "text": text_protocol.encode(msg),
        })
    # ensure_ascii=False keeps Arabic readable inside the file.
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(vectors, f, ensure_ascii=False, indent=2)
    print("Wrote", len(vectors), "test messages to", OUTPUT_PATH)


if __name__ == "__main__":
    main()