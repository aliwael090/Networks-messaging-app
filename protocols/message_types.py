"""
message_types.py - the message "contract" of our chat app.

Every message, in either protocol, becomes the same flat Python dict.
This file lists every message type and the exact fields it must have.
"""

# ---------------------------------------------------------------
# 1. The names of all message types (C = client, S = server)
# ---------------------------------------------------------------
REGISTER      = "REGISTER"       # C -> S : create an account
LOGIN         = "LOGIN"          # C -> S : log in
LOGIN_OK      = "LOGIN_OK"       # S -> C : register/login worked
SEND          = "SEND"           # C -> S : I want to send a chat message
ACK           = "ACK"            # both   : "I got message msg_id"
DELIVER       = "DELIVER"        # S -> C : here is a chat message for you
HISTORY       = "HISTORY"        # C -> S : give me the old messages of a chat
ERROR         = "ERROR"          # S -> C : something went wrong
CREATE_GROUP  = "CREATE_GROUP"   # C -> S : make a group (Feature 2)
GROUP_CREATED = "GROUP_CREATED"  # S -> C : you are now in a group (Feature 2)

# ---------------------------------------------------------------
# 2. The fields each type must carry, and the Python type of each.
#    A message must have EXACTLY these fields, plus "type".
# ---------------------------------------------------------------
FIELDS = {
    REGISTER:      {"username": str, "password": str},
    LOGIN:         {"username": str, "password": str},
    LOGIN_OK:      {"user_id": int, "username": str},
    SEND:          {"uuid": str, "conv_id": int, "from": str, "to": str,
                    "content": str, "ts": float},
    ACK:           {"uuid": str, "msg_id": int},
    DELIVER:       {"uuid": str, "msg_id": int, "conv_id": int, "from": str,
                    "to": str, "content": str, "ts": float},
    HISTORY:       {"conv_id": int},
    ERROR:         {"code": int, "reason": str},
    CREATE_GROUP:  {"name": str, "members": str},
    GROUP_CREATED: {"conv_id": int, "name": str, "members": str},
}


def validate(msg: dict) -> dict:
    """Check that msg follows the contract above.

    Returns msg unchanged if it is valid.
    Raises ValueError with a clear reason if it is not.
    """
    # Rule 1: every message must say what type it is.
    if "type" not in msg:
        raise ValueError("message has no 'type' field")

    msg_type = msg["type"]

    # Rule 2: the type must be one we know.
    if msg_type not in FIELDS:
        raise ValueError("unknown message type: " + str(msg_type))

    expected = FIELDS[msg_type]

    # Rule 3: every required field must be there, with the right type.
    for field, field_type in expected.items():
        if field not in msg:
            raise ValueError(msg_type + " is missing field '" + field + "'")
        value = msg[field]
        # A whole number like 5 is fine where a float like 5.0 is expected.
        if field_type is float and isinstance(value, int):
            continue
        if not isinstance(value, field_type):
            raise ValueError(msg_type + " field '" + field + "' must be "
                             + field_type.__name__)

    # Rule 4: no extra fields allowed (both protocols must carry the same data).
    for field in msg:
        if field != "type" and field not in expected:
            raise ValueError(msg_type + " has unexpected field '" + field + "'")

    return msg


# Quick self-check: run  py -m protocols.message_types
if __name__ == "__main__":
    good = {"type": "SEND", "uuid": "a1b2", "conv_id": 3, "from": "ali",
            "to": "anas", "content": "hi", "ts": 1733500000.123}
    print("valid:", validate(good))

    bad = {"type": "SEND", "uuid": "a1b2", "content": "hi"}
    try:
        validate(bad)
    except ValueError as error:
        print("rejected:", error)