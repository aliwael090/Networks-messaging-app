"""
text_protocol.py - Protocol B: our own text protocol, "CTP/1" (Chat Text Protocol).

Format:
    Line 1 (header):  CTP/1 <TYPE> <NUMBER_OF_FIELDS>
    Then one line per field, in the order of FIELDS[TYPE]:
                      <LENGTH_IN_BYTES>:<VALUE>

Example (a SEND with content "hi"):
    CTP/1 SEND 6
    4:a1b2
    1:3
    3:ali
    4:anas
    2:hi
    14:1733500000.123

Main design decision: LENGTH PREFIX instead of escaping.
Each value says how many bytes it has, so the reader copies exactly that
many bytes. Quotes, |, {}, backslashes, Arabic and even real line breaks
inside a value need no escaping and can never be mistaken for the end.
"""

from protocols.message_types import FIELDS, validate

# The name the client uses to pick this protocol:  /ws?proto=text
NAME = "text"

# The first word of every message, so we can reject anything that isn't ours.
VERSION = "CTP/1"


def encode(msg: dict) -> str:
    """Turn a message dict into a CTP/1 string."""
    # 1. Never send a broken message.
    validate(msg)

    msg_type = msg["type"]
    field_names = FIELDS[msg_type]   # the fixed order of the fields

    # 2. Header line: version, type, number of fields.
    parts = [VERSION + " " + msg_type + " " + str(len(field_names)) + "\n"]

    # 3. One line per field: <length in bytes>:<value>
    #    Field names are NOT sent: both sides know the order from FIELDS.
    for name in field_names:
        value = str(msg[name])                   # numbers become text
        size = len(value.encode("utf-8"))        # Arabic letter = 2 bytes
        parts.append(str(size) + ":" + value + "\n")

    return "".join(parts)


def decode(raw: str) -> dict:
    """Turn a CTP/1 string back into a message dict."""
    # Work on bytes, because the lengths are counted in bytes.
    data = raw.encode("utf-8")

    # ---- 1. Read the header line ----
    header_end = data.find(b"\n")
    if header_end == -1:
        raise ValueError("no header line")
    header = data[:header_end].decode("utf-8").split(" ")
    if len(header) != 3 or header[0] != VERSION:
        raise ValueError("bad header, expected 'CTP/1 <TYPE> <N>'")
    msg_type = header[1]
    if msg_type not in FIELDS:
        raise ValueError("unknown message type: " + msg_type)
    field_types = FIELDS[msg_type]
    if header[2] != str(len(field_types)):
        raise ValueError(msg_type + " must have " + str(len(field_types)) + " fields")

    # ---- 2. Read each field: <length>:<value>\n ----
    msg = {"type": msg_type}
    pos = header_end + 1                      # where the next field starts
    for name, field_type in field_types.items():
        colon = data.find(b":", pos)
        if colon == -1:
            raise ValueError("field '" + name + "' has no length")
        length_text = data[pos:colon]
        if not length_text.isdigit():
            raise ValueError("field '" + name + "' has a bad length")
        length = int(length_text)

        start = colon + 1
        stop = start + length                 # value is data[start:stop]
        # Right after the value there MUST be a line break, otherwise the
        # length was wrong (message cut short or merged with another).
        if data[stop:stop + 1] != b"\n":
            raise ValueError("field '" + name + "' length does not match")

        text = data[start:stop].decode("utf-8")
        msg[name] = _convert(text, field_type, name)
        pos = stop + 1                        # jump past the line break

    # ---- 3. Nothing may come after the last field ----
    if pos != len(data):
        raise ValueError("extra data after the last field")

    return validate(msg)


def _convert(text: str, field_type, name: str):
    """Turn the text of a value back into its Python type (from FIELDS)."""
    try:
        if field_type is int:
            return int(text)
        if field_type is float:
            return float(text)
        return text
    except ValueError:
        raise ValueError("field '" + name + "' must be " + field_type.__name__)


# Quick self-check: run  py -m protocols.text_protocol
if __name__ == "__main__":
    tricky = 'مرحبا "quotes" {braces} | pipe \\ backslash \\n \\t\nsecond line'
    msg = {"type": "SEND", "uuid": "a1b2", "conv_id": 3, "from": "ali",
           "to": "anas", "content": tricky, "ts": 1733500000.123}

    wire = encode(msg)
    print("on the wire:")
    print(wire)
    print("size in bytes:", len(wire.encode("utf-8")))

    back = decode(wire)
    print("same as original?", back == msg)
    