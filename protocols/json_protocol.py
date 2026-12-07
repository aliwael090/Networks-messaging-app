"""
json_protocol.py - Protocol A: every message is one JSON object.

Example on the wire:
{"type":"SEND","uuid":"a1b2","conv_id":3,"from":"ali","to":"anas","content":"hi","ts":1733500000.123}
"""

import json

from protocols.message_types import FIELDS, validate

# The name the client uses to pick this protocol:  /ws?proto=json
NAME = "json"


def encode(msg: dict) -> str:
    """Turn a message dict into a JSON string to send over the WebSocket."""
    # 1. Never send a broken message: check it against the contract first.
    validate(msg)

    # 2. Put the fields in the contract's order: "type" first, then FIELDS order.
    #    The JavaScript twin (client/json_protocol.js) uses the same order,
    #    so Python and JavaScript always send exactly the same bytes.
    ordered = {"type": msg["type"]}
    for name in FIELDS[msg["type"]]:
        ordered[name] = msg[name]

    # 3. Convert the dict to text.
    #    ensure_ascii=False -> Arabic stays as real letters, not \u0645 codes
    #                          (smaller and readable).
    #    separators=(",", ":") -> no extra spaces (smaller).
    #    json.dumps escapes quotes, backslashes, newlines and tabs for us.
    return json.dumps(ordered, ensure_ascii=False, separators=(",", ":"))


def decode(raw: str) -> dict:
    """Turn a JSON string received from the WebSocket back into a message dict."""
    # 1. Parse the text. Bad JSON becomes a ValueError the server can catch.
    try:
        msg = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError("not valid JSON: " + str(error))

    # 2. A message must be a JSON object {...}, not a list or a number.
    if not isinstance(msg, dict):
        raise ValueError("a JSON message must be an object {...}")

    # 3. Check it against the contract, then hand it to the server.
    return validate(msg)


# Quick self-check: run  py -m protocols.json_protocol
if __name__ == "__main__":
    tricky = 'مرحبا "quotes" {braces} | pipe \\ backslash \\n \\t\nsecond line'
    msg = {"type": "SEND", "uuid": "a1b2", "conv_id": 3, "from": "ali",
           "to": "anas", "content": tricky, "ts": 1733500000.123}

    wire = encode(msg)
    print("on the wire:", wire)
    print("size in bytes:", len(wire.encode("utf-8")))

    back = decode(wire)
    print("same as original?", back == msg)
    