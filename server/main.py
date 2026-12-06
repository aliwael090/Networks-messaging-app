"""
main.py - the chat server (Student 2: Anas).

STEP 3 version (connected to Ali's database):
- A phone connects to /ws?proto=json (or ?proto=text for Mahmoud's CTP/1).
- First message: REGISTER (new account) or LOGIN (existing account).
- Right after login, the server sends every message the user missed while offline.
- SEND: the server SAVES the message first, ACKs the sender, then delivers it.
- When the receiver's phone ACKs a message, it is marked delivered in the DB.

Guarantees:
- No loss: a message is stored before anything else, and stays "undelivered"
  until the receiver's phone confirms it (ACK). Unconfirmed = sent again at login.
- No duplicates: the phone's uuid is unique in the DB, so a re-sent copy is not
  stored or delivered twice.

Run from the main project folder:
    python3 -m server        (see server/__main__.py for the heartbeat settings)
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from protocols import json_protocol, text_protocol
from protocols.message_types import (REGISTER, LOGIN, LOGIN_OK, SEND, DELIVER,
                                     ACK, ERROR)
from server import storage
from server.connection_manager import ConnectionManager


@asynccontextmanager
async def lifespan(app):
    """Runs once when the server starts: make sure the database tables exist."""
    await storage.init()
    yield


app = FastAPI(lifespan=lifespan)

HERE = Path(__file__).parent

# The two application-layer protocols (Mahmoud's code), chosen by ?proto=...
PROTOCOLS = {json_protocol.NAME: json_protocol, text_protocol.NAME: text_protocol}

# Who is online right now.
manager = ConnectionManager()


@app.get("/")
async def home():
    """When a phone opens the address, send it the test page."""
    return FileResponse(HERE / "static" / "test.html")


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, proto: str = "json"):
    """Runs once for EACH phone, for as long as that phone stays connected."""
    # 1. Pick the protocol the phone asked for. Unknown -> refuse the connection.
    protocol = PROTOCOLS.get(proto)
    if protocol is None:
        await ws.close(code=1008)   # 1008 = "policy violation"
        return

    await ws.accept()
    user = None   # becomes {"user_id": ..., "username": ...} after login

    async def reply(msg):
        """Send a message back to THIS phone, in its own protocol."""
        await ws.send_text(protocol.encode(msg))

    try:
        while True:
            # 2. Wait for the next message (does not block other phones).
            raw = await ws.receive_text()

            # 3. Turn the text into a dict. Bad input -> ERROR, never a crash.
            try:
                msg = protocol.decode(raw)
            except ValueError as error:
                await reply({"type": ERROR, "code": 400, "reason": str(error)})
                continue

            # 4. Not logged in yet: only REGISTER or LOGIN are allowed.
            if user is None:
                user = await handle_login(msg, reply)
                if user is not None:
                    manager.add(user["username"], ws, protocol)
                    print(user["username"], "logged in using", protocol.NAME,
                          "| online:", manager.count())
                    await send_missed_messages(user, reply)
                continue

            # 5. Logged in: handle the message by its type.
            if msg["type"] == SEND:
                await handle_send(user, msg, protocol, reply)
            elif msg["type"] == ACK:
                await storage.mark_delivered(user["user_id"], msg["msg_id"])
            else:
                await reply({"type": ERROR, "code": 400,
                             "reason": msg["type"] + " is not supported yet"})

    except WebSocketDisconnect:
        pass   # the phone closed the page; cleanup happens below

    finally:
        # 6. Runs however the connection ended: forget this phone only.
        if user is not None:
            manager.remove(user["username"], ws)
            print(user["username"], "disconnected | online:", manager.count())


async def handle_login(msg, reply):
    """Handle REGISTER or LOGIN. Returns the user dict, or None if it failed."""
    if msg["type"] == REGISTER:
        result = await storage.register(msg["username"], msg["password"])
    elif msg["type"] == LOGIN:
        result = await storage.login(msg["username"], msg["password"])
    else:
        await reply({"type": ERROR, "code": 401, "reason": "log in first"})
        return None

    if result["status"] != "ok":
        await reply({"type": ERROR, "code": 401, "reason": result["message"]})
        return None

    user = {"user_id": result["user_id"], "username": result["username"]}
    await reply({"type": LOGIN_OK, "user_id": user["user_id"],
                 "username": user["username"]})
    return user


async def send_missed_messages(user, reply):
    """Offline sync: send everything this user has not confirmed yet."""
    missed = await storage.undelivered_for(user["user_id"], user["username"])
    for msg in missed:
        await reply(msg)
    if missed:
        print("  sent", len(missed), "missed message(s) to", user["username"])


async def handle_send(user, msg, protocol, reply):
    """A logged-in user sent a chat message."""
    if msg["to"] == "":
        await reply({"type": ERROR, "code": 400,
                     "reason": "group messages are not supported yet"})
        return
    if msg["to"] == user["username"]:
        await reply({"type": ERROR, "code": 400,
                     "reason": "you cannot message yourself"})
        return

    # 1. Find the receiver and their one-to-one conversation.
    receiver_id = await storage.user_id_of(msg["to"])
    if receiver_id is None:
        await reply({"type": ERROR, "code": 404, "reason": "no user " + msg["to"]})
        return
    conv_id = await storage.dm_conversation(user["user_id"], receiver_id)

    # 2. SAVE FIRST. From here on the message cannot be lost.
    saved = await storage.save_message(msg["uuid"], conv_id, user["user_id"],
                                       protocol.NAME, msg["content"])

    # 3. Tell the sender "stored safely" (also for a duplicate, so it stops resending).
    await reply({"type": ACK, "uuid": msg["uuid"], "msg_id": saved["msg_id"]})

    # 4. A re-sent copy of an old message is NOT delivered again.
    if saved["duplicate"]:
        print("  duplicate", msg["uuid"], "ignored")
        return

    # 5. Deliver now if the receiver is online. If not, it stays "undelivered"
    #    in the DB and is sent when they log in (send_missed_messages).
    deliver = {"type": DELIVER, "uuid": msg["uuid"], "msg_id": saved["msg_id"],
               "conv_id": conv_id, "from": user["username"], "to": msg["to"],
               "content": msg["content"], "ts": msg["ts"]}
    if not await manager.send_to(msg["to"], deliver):
        print("  ", msg["to"], "is offline: message", saved["msg_id"], "kept for later")
