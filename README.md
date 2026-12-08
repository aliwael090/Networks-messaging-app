# Networks Messaging App — CSEN 503 (Winter 2026)

A real-time chat system for phones on the same Wi-Fi. One laptop runs the
**server**; every phone opens a **web page** served by that laptop and chats
through it over **WebSockets**, using one of two application-layer protocols
of our own: **JSON** or **CTP/1**.

Features: one-to-one chat, **group chat**, user **registration with hashed
passwords**, **persistent storage** (SQLite), **offline sync** (missed
messages arrive by themselves after reconnecting), no message loss or
duplication, chat **history on a second device**, and a **live metrics page**.

## Team

| Student | Part | Folder |
|---|---|---|
| 1 · Ali | Database: users, conversations, messages, delivery status | `database/` |
| 2 · Anas | Server: connections, routing, offline sync, heartbeat, metrics, groups, history | `server/` |
| 3 · Mahmoud | Application-layer protocols (JSON, CTP/1) and the group-chat rules | `protocols/`, `client/*_protocol.js`, `docs/` |
| 4 · Omar | The phone web page and the performance measurements | `client/`, `benchmarks/` |

## Folder layout

```
server/       FastAPI + WebSocket server (start with: python3 -m server)
  main.py               per-phone loop, login, routing, history, offline sync
  connection_manager.py who is online, on which socket(s) and protocol
  groups.py             group chat (create, deliver to every member)
  storage.py            async bridge to the database (asyncio.to_thread)
  metrics.py            live statistics; static/metrics.html shows them
  __main__.py           start-up: heartbeat settings (ping 3 s, timeout 3 s)
database/     SQLite schema and functions (db.py); chat.db is created on start
protocols/    message contract (message_types.py), JSON and CTP/1 encoders
client/       the phone web page (index.html, js/, css/) + JS protocol twins
benchmarks/   performance tests and chart generator for the report
tests/        protocol tests (Python) and Python-vs-JavaScript checks (Node)
docs/         group-chat rules, report sections, the final report PDF
```

## How to run

Needs **Python 3.9+**. All phones and the laptop must be on the **same Wi-Fi or
hotspot** (some hotspots block devices from reaching each other: "client
isolation").

```bash
# 1. once: get the code and install the libraries
git clone https://github.com/aliwael090/Networks-messaging-app.git
cd Networks-messaging-app
python3 -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 2. every time: start the server (from the project folder)
source venv/bin/activate
python3 -m server

# 3. find the laptop's address on the Wi-Fi
ipconfig getifaddr en0              # macOS   (Windows: ipconfig, Linux: hostname -I)
```

Then:

- **Phones:** open `http://<laptop-ip>:8000` (e.g. `http://192.168.1.26:8000`),
  register, and start a chat by typing a username. Tap **New group** for a group
  (at least 3 people).
- **Protocol:** choose JSON or CTP/1 in the **Protocol** dropdown, or open
  `http://<laptop-ip>:8000/?proto=text`. Phones on different protocols can chat
  with each other.
- **Live metrics:** on the laptop, open `http://localhost:8000/metrics`
  (users online, open sockets, messages/s, bytes/s, average delivery latency).
- If macOS asks whether Python may accept incoming connections, click **Allow**.

## How it works (short)

1. The page opens `ws://<laptop-ip>:8000/ws?proto=json|text` and logs in.
2. Every chat message is **saved in the database first**, then delivered to the
   receiver's devices, then **ACKed** to the sender ("stored safely").
3. The receiver's page ACKs each message; until then it stays "undelivered" and
   is sent again at the next login (no loss). The phone's `uuid` is unique in the
   database and the page skips `msg_id`s it already shows (no duplicates).
4. The page reconnects by itself (every 2 s and when the network comes back) and
   logs in again; the server then sends the user's groups, missed messages and
   history.
5. The server pings every phone every 3 s; a phone that stops answering (e.g.
   airplane mode) is removed within about 8 s.

Protocol details: `docs/REPORT_STUDENT3.md`. Group-chat rules: `docs/GROUP_CHAT.md`.

## Tests and measurements

```bash
python3 -m unittest tests.test_protocols      # both protocols, 17 tricky texts
node tests/check_js_protocols.mjs             # JS and Python produce identical bytes
cd database && python3 test_db.py && cd ..    # database functions
python3 -m benchmarks.protocol_benchmark      # message size + encode/decode time (offline)

# with the server running in another terminal:
python3 -m benchmarks.load_test protocol      # JSON vs CTP/1 latency over the server
python3 -m benchmarks.load_test scale         # 2..50 clients at once
python3 -m benchmarks.make_charts             # charts + tables for the report
```

Phone latency test (near vs far from the router): open
`http://<laptop-ip>:8000/?bench=1` on a phone.
