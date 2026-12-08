# Application-layer protocols and group chat — Student 3 (Mahmoud)

## Message types and fields (the same in both protocols)

- Both protocols carry exactly the same messages, defined once in
  `protocols/message_types.py` (JavaScript twin: `client/message_types.js`).
- **Message types** (C = phone, S = server):
  - REGISTER / LOGIN (C→S): username, password
  - LOGIN_OK (S→C): user_id, username
  - SEND (C→S): uuid, conv_id, from, to, content, ts
  - DELIVER (S→C): the SEND fields + msg_id
  - ACK (both ways): uuid, msg_id
  - ERROR (S→C): code, reason
  - CREATE_GROUP (C→S): name, members
  - GROUP_CREATED (S→C): conv_id, name, members
  - HISTORY (C→S): conv_id — defined, not used by the server yet
- **Field meanings:**
  - uuid: id made by the phone, so the server can drop a re-sent duplicate
  - msg_id: id given by the server when the message is stored (order and delivery tracking)
  - conv_id: the conversation (0 = "server, find the one-to-one chat")
  - from / to: usernames; `to = ""` means a group message
  - content: the text exactly as typed
  - ts: send time in seconds since 1970
  - members: usernames separated by commas
  - code / reason: error number and explanation (400 bad request, 401 login, 403 not allowed, 404 no such user)
- **Shared rules:**
  - A message must have exactly its type's fields with the right value types
    (text / whole number / decimal), else ERROR 400 — the server never crashes.
  - One message = one WebSocket frame.
  - The phone picks its protocol with `/ws?proto=json` or `/ws?proto=text`.
  - The server encodes every message in the receiver's protocol, so a JSON
    phone and a CTP/1 phone can chat with each other.

## Protocol A — JSON

- **Format:** one JSON object per frame, UTF-8, no spaces, `type` first and then
  the fields in a fixed order; Arabic stays as real letters (not `\uXXXX`).
  - `{"type":"SEND","uuid":"a1b2","conv_id":3,"from":"ali","to":"anas","content":"hi","ts":1733500000.123}`
- **Rules:**
  - Special characters are escaped: `"` → `\"`, `\` → `\\`, line break → `\n`,
    tab → `\t`; `{ } |` need no escaping inside a string.
  - Decoding rejects text that is not valid JSON, is not an object `{...}`,
    or breaks the shared rules.

## Protocol B — CTP/1 (our own "Chat Text Protocol")

- **Format:** a header line `CTP/1 <TYPE> <N>` (version, type, number of fields),
  then N lines `<length in bytes>:<value>`, in the fixed field order.
  Field names are not sent: both sides know the order.
  - `CTP/1 SEND 6` / `4:a1b2` / `1:3` / `3:ali` / `4:anas` / `2:hi` / `14:1733500000.123` (one per line)
- **Rules:**
  - **Length prefix instead of escaping:** the reader copies exactly `<length>`
    bytes, so `"`, `{}`, `|`, `\`, `:` and real line breaks inside a value need no escaping.
  - Lengths count **UTF-8 bytes** (an Arabic letter = 2 bytes), the same in Python and JavaScript.
  - A message is rejected if: the version, type or field count is wrong; a length
    is not digits; the byte after a value is not a line break (message cut or
    merged); bytes are left after the last field; or a number field is not a number.
  - Numbers come back as numbers, using the field types of the shared definition.

## How the two protocols differ

Size of one DELIVER message (bytes on the wire):

| Message | JSON | CTP/1 | CTP/1 smaller by |
|---|---|---|---|
| short English | 163 | 117 | 28.2% |
| normal English | 216 | 170 | 21.3% |
| Arabic | 248 | 203 | 18.1% |
| special characters | 191 | 140 | 26.7% |
| 1000 characters | 1148 | 1104 | 3.8% |

Encode + decode time (server laptop, `time.perf_counter`, 10 samples × 1000 messages):
JSON **12.03 ± 1.36 µs**, CTP/1 **14.56 ± 1.93 µs** per message.

- **Size:** CTP/1 is 18–28% smaller for normal messages. JSON repeats every field
  name and puts quotes around every text value (about 45 extra bytes per message).
  The saving is a fixed number of bytes, so it shrinks to 4% for a 1000-character message.
- **Parse speed:** JSON is about 2.5 µs faster per message. Python's `json` is
  written in C, while CTP/1 is plain Python. Both take about 0.01 ms, far below
  Wi-Fi delay, so neither one slows down the chat.
- **Readability:** JSON describes itself (field names visible, standard tools
  read it). CTP/1 is compact, but you need the field order to read it.
- **Special characters:** JSON escapes them, so each `"` or `\` costs an extra
  byte. CTP/1 never escapes: the length says where a value ends.
- **Message boundaries:** both send one message per WebSocket frame. Inside a
  frame, JSON ends at the closing brace; CTP/1 knows the exact end from the
  field count and lengths, and rejects cut or merged messages.
- **Tested:** 8 automated tests (17 tricky texts: Arabic, quotes, `{}`, `|`, `\`,
  a typed `\n` and `\t`, several lines) for both protocols, plus 56
  Python-vs-JavaScript checks that the two sides produce identical bytes.

## Feature 2 — Group chat

- **What it does:** a user creates a named group of at least 3 members
  (creator included). A message sent to the group reaches every other member
  exactly once (live, or at their next login if they were offline), and never
  appears in a one-to-one chat.
- **How it works:**
  - CREATE_GROUP (name, members) → the server checks that every member exists
    (else 404), there are at least 3 members and the name is 1–50 characters
    (else 400) → stores the group → sends GROUP_CREATED to every online member.
  - A group message is a SEND with `to = ""` and `conv_id` = the group. The server
    checks the sender is a member (else 403), saves the message first, marks it
    undelivered for every other member, delivers it (`to = ""`) to everyone
    online, then ACKs the sender.
  - An offline member's copy stays undelivered until their phone ACKs it; at
    login it is sent again. The page skips any msg_id it already shows, so each
    message appears **exactly once**.
  - One-to-one chats are found by username, groups by `conv_id` with `to = ""`,
    so the two never mix.
- **Main design decision:** the server **re-sends GROUP_CREATED for every group
  of the user at each login**, before the missed messages (instead of the page
  creating the group from its first message).
  - A member who was offline sees the group with its name and members, even
    before anyone writes in it.
  - Groups come back after the page is reloaded.
  - Receiving it twice changes nothing, so it needs no ACK.
  - Safety net: a message for an unknown group still opens "Group <id>".
- **Known limits:**
  - Members are fixed when the group is created (no adding, removing or leaving), and there is no group admin.
  - Usernames cannot contain commas.
  - A quick double tap could create two groups (CREATE_GROUP has no uuid); the page disables the button to prevent it.
  - After a page reload, groups come back but already-confirmed messages do not (no message history yet).
  - The server sends one copy per online member, so the work grows with group size.