"""
main.py - the chat server (Student 2: Anas).

What it does:
- A phone connects to /ws?proto=json (or ?proto=text for Mahmoud's CTP/1).
- First message: REGISTER (new account) or LOGIN (existing account).
- Right after login, the server sends the user's groups, then every message
  they missed while offline.
- SEND: the server SAVES the message first, delivers it, then ACKs the sender.
- When the receiver's phone ACKs a message, it is marked delivered in the DB.
- HISTORY: sends every stored message of the user's chats (second device).
- Group chat (CREATE_GROUP, SEND with to = "") lives in server/groups.py.
- Live statistics at /metrics, Omar's chat page at /, test page at /test.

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
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from protocols import json_protocol, text_protocol
from protocols.message_types import (REGISTER, LOGIN, LOGIN_OK, SEND, DELIVER,
                                     ACK, ERROR, CREATE_GROUP, HISTORY)
from server import groups, storage
from server.connection_manager import ConnectionManager
from server.metrics import Metrics


@asynccontextmanager
async def lifespan(app):
    """Runs once when the server starts: make sure the database tables exist."""
    await storage.init()
    yield


app = FastAPI(lifespan=lifespan)

HERE = Path(__file__).parent
CLIENT_DIR = HERE.parent / "client"   # Student 4's chat page

# The two application-layer protocols (Mahmoud's code), chosen by ?proto=...
PROTOCOLS = {json_protocol.NAME: json_protocol, text_protocol.NAME: text_protocol}

# Live statistics, and who is online right now.
metrics = Metrics()
manager = ConnectionManager(metrics)


@app.get("/test")
async def test_page():
    """Anas's small test page (the real chat page is served at /)."""
    return FileResponse(HERE / "static" / "test.html")


@app.get("/metrics")
async def metrics_page():
    """The live dashboard (open it on the laptop during the demo)."""
    return FileResponse(HERE / "static" / "metrics.html")


@app.get("/metrics/data")
async def metrics_data():
    """The numbers, as JSON. The dashboard asks for them every second."""
    return JSONResponse(metrics.snapshot(manager))


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, proto: str = "json"):
    """Runs once for EACH phone, for as long as that phone stays connected."""
    # 1. Pick the protocol the phone asked for. Unknown -> refuse the connection.
    protocol = PROTOCOLS.get(proto)
    if protocol is None:
        await ws.close(code=1008)   # 1008 = "policy violation"
        return

    await ws.accept()
    metrics.socket_opened()
    user = None   # becomes {"user_id": ..., "username": ...} after login

    async def reply(msg):
        """Send a message back to THIS phone, in its own protocol."""
        text = protocol.encode(msg)
        await ws.send_text(text)
        metrics.bytes_out(text)

    try:
        while True:
            # 2. Wait for the next message (does not block other phones).
            raw = await ws.receive_text()
            metrics.bytes_in(raw)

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
                    await groups.send_user_groups(user, reply)   # R7: groups first
                    await send_missed_messages(user, reply)
                continue

            # 5. Logged in: handle the message by its type.
            if msg["type"] == SEND:
                await handle_send(user, msg, protocol, reply, ws)
            elif msg["type"] == HISTORY:
                await handle_history(user, msg, reply)
            elif msg["type"] == CREATE_GROUP:
                await groups.handle_create_group(user, msg, reply, manager)
            elif msg["type"] == ACK:
                metrics.delivery_confirmed(msg["msg_id"], user["username"])
                await storage.mark_delivered(user["user_id"], msg["msg_id"])
            else:
                await reply({"type": ERROR, "code": 400,
                             "reason": msg["type"] + " is not supported yet"})

    except WebSocketDisconnect:
        pass   # the phone closed the page; cleanup happens below

    finally:
        # 6. Runs however the connection ended: forget this phone only.
        metrics.socket_closed()
        if user is not None:
            manager.remove(user["username"], ws)
            print(user["username"], "disconnected | online:", manager.count())


async def handle_login(msg, reply):
    """Handle REGISTER or LOGIN. Returns the user dict, or None if it failed."""
    if msg["type"] == REGISTER:
        # R1: group members are sent as "ali,anas,omar", so a comma in a
        # username would break that list.
        if "," in msg["username"]:
            await reply({"type": ERROR, "code": 400,
                         "reason": "username cannot contain a comma"})
            return None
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


async def handle_history(user, msg, reply):
    """HISTORY {conv_id}: send every stored message of the user's chats again
    (conv_id = 0 means all chats). This is how a second device, or a reloaded
    page, gets the full history. The page skips msg_ids it already shows."""
    history = await storage.history_for(user["user_id"], user["username"], msg["conv_id"])
    if history is None:
        await reply({"type": ERROR, "code": 403,
                     "reason": "not a member of conversation " + str(msg["conv_id"])})
        return
    for message in history:
        await reply(message)
    print("  sent history:", len(history), "message(s) to", user["username"])


async def handle_send(user, msg, protocol, reply, ws):
    """A logged-in user sent a chat message (ws = the sender's own socket)."""
    metrics.message_received()
    if msg["to"] == "":
        # to = "" means a group message (Feature 2): see server/groups.py.
        await groups.handle_group_send(user, msg, protocol, reply, manager, metrics, ws)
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

    # 3. A re-sent copy of an old message is NOT delivered again.
    #    Just tell the sender "stored safely" so it stops resending.
    if saved["duplicate"]:
        print("  duplicate", msg["uuid"], "ignored")
        await reply({"type": ACK, "uuid": msg["uuid"], "msg_id": saved["msg_id"]})
        return

    # 4. Deliver now if the receiver is online. If not, it stays "undelivered"
    #    in the DB and is sent when they log in (send_missed_messages).
    #    This happens BEFORE the ACK below: if the sender's socket dies while we
    #    ACK it, the receiver must already have the message, because the
    #    sender's re-sent copy will be ignored as a duplicate.
    deliver = {"type": DELIVER, "uuid": msg["uuid"], "msg_id": saved["msg_id"],
               "conv_id": conv_id, "from": user["username"], "to": msg["to"],
               "content": msg["content"], "ts": msg["ts"]}
    metrics.delivery_started(saved["msg_id"], msg["to"])
    if not await manager.send_to(msg["to"], deliver):
        metrics.delivery_cancelled(saved["msg_id"], msg["to"])
        print("  ", msg["to"], "is offline: message", saved["msg_id"], "kept for later")
    # The sender's OTHER devices (e.g. a second phone) show it too.
    await manager.send_to(user["username"], deliver, exclude=ws)

    # 5. Tell the sender "stored safely".
    await reply({"type": ACK, "uuid": msg["uuid"], "msg_id": saved["msg_id"]})


class NoCacheStaticFiles(StaticFiles):
    """Serves files, but tells phones to always check for a newer version,
    so a phone never keeps running an old copy of the chat page."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


# Student 4's chat page: http://<laptop-ip>:8000/ serves client/index.html,
# and its css/ and js/ files. Mounted LAST, so /ws, /metrics and /test above
# are matched first; anything else is looked up in the client/ folder.
if CLIENT_DIR.is_dir():
    app.mount("/", NoCacheStaticFiles(directory=CLIENT_DIR, html=True), name="client")
