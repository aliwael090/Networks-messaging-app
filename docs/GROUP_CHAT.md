# Group chat (Feature 2) — the rules

Owner: Mahmoud (Student 3). Server side: Anas. Database: Ali. Page: Omar.
Everyone builds against these rules, so the phone, the server and the
database always agree.

## 1. What it does

- A logged-in user creates a named group of at least 3 members (creator included).
- A message sent to the group reaches every other member **exactly once**:
  live if they are online, or at their next login if they were offline.
- Group messages live in the group's own chat and **never** appear in a
  one-to-one chat.

## 2. Messages used

All of them already exist in `protocols/message_types.py` and
`client/message_types.js`, so both protocols (JSON and CTP/1) carry them.

| Type | Direction | Fields | Meaning |
|---|---|---|---|
| CREATE_GROUP | phone → server | name, members | "Make a group called *name* with these members." |
| GROUP_CREATED | server → phone | conv_id, name, members | "You are a member of this group." |
| SEND (group) | phone → server | to = "", conv_id = group id | A message for the whole group. |
| DELIVER (group) | server → phone | to = "", conv_id = group id, from = sender | A group message for you. |
| ACK | both ways | uuid, msg_id | Same as one-to-one. |
| ERROR | server → phone | code, reason | The request was refused (codes below). |

## 3. The rules

- **R1 — No commas in usernames.** REGISTER is refused with
  ERROR 400 "username cannot contain a comma", because group members are
  sent as a comma-separated list.
- **R2 — Members list.** `members` = usernames separated by commas, e.g.
  `"ali,anas,omar"`. The server splits on `,`, removes spaces around each
  name, ignores empty items and repeats, and adds the creator if missing.
- **R3 — Members must exist.** An unknown name → ERROR 404 "no user <name>",
  and nothing is created.
- **R4 — Size.** At least 3 different members, creator included, else
  ERROR 400 "a group needs at least 3 members".
- **R5 — Name.** 1 to 50 characters and not only spaces, else
  ERROR 400 "group name must be 1-50 characters". Any characters are allowed
  (Arabic, `|`, `{}`...): both protocols carry them safely.
- **R6 — Creation.** The server calls `db.create_group(name, member_ids)` and
  sends GROUP_CREATED to every member who is online, **the creator included**
  (that is the creator's confirmation). In GROUP_CREATED, `members` lists the
  creator first, then the others in the order given.
- **R7 — At every login,** after LOGIN_OK and **before** the missed messages,
  the server sends one GROUP_CREATED for each group the user belongs to.
  (Design decision, section 5.)
- **R8 — Group message.** A SEND with `to = ""` and `conv_id` = the group's id.
  The server replaces `from` with the logged-in username.
- **R9 — Members only.** The server checks that `conv_id` is a group and that
  the sender is a member, else ERROR 403 "not a member of group <conv_id>".
- **R10 — Same order as one-to-one:** save first (`save_message` marks the
  message undelivered for every member except the sender) → DELIVER
  (`to = ""`, `from` = sender) to every other member who is online → ACK the
  sender. A repeated uuid is ACKed but not saved or delivered again.
- **R11 — Offline sync.** A missed group message is sent at login as DELIVER
  with `to = ""`, **not** the user's own name. It stays undelivered for that
  member until their phone ACKs its msg_id.
- **R12 — The page** files every DELIVER with `to = ""` under the group with
  that `conv_id`, never in a one-to-one chat, and shows each msg_id at most once.

## 4. How it works

- **Create:** phone → CREATE_GROUP → server checks R2–R5 → `create_group` →
  GROUP_CREATED to every online member.
- **Send:** phone → SEND (`to = ""`, `conv_id = 7`) → server checks R9 →
  save → DELIVER to every online member → ACK to the sender.
- **Member offline:** their DELIVERs are not confirmed, so their rows stay
  `is_delivered = 0`. When they come back:
  LOGIN → LOGIN_OK → GROUP_CREATED (one per group) → every missed DELIVER
  (`to = ""`) → the phone ACKs each one → marked delivered.
- **Exactly once =** the server keeps re-sending until the phone ACKs
  (never lost) + the page skips a msg_id it already shows (never twice).

## 5. Design decision: how an offline member learns about a new group

A member who is offline when the group is created misses the live GROUP_CREATED.

- **(a) Chosen:** at every login the server re-sends GROUP_CREATED for each of
  the user's groups.
- **(b) Rejected as the main rule:** the page creates the group when the first
  DELIVER with an unknown `conv_id` arrives.

Why (a):
1. With (b), a group nobody has written in yet is invisible to that member,
   so they cannot write the first message either.
2. With (b) there is no name and no member list ("Group 7").
3. (a) also brings the group list back after the page is reloaded
   (the page keeps chats in memory only).
4. GROUP_CREATED is safe to receive twice (it just opens the same chat),
   so it needs no ACK: if it is lost, it comes again at the next login.
5. Cost: one database function and one small message per group per login.

(b) still works as a safety net: the page already opens "Group <id>" for an
unknown group, so a lost GROUP_CREATED can never hide a message.

## 6. What each person adds

**Ali — `database/db.py`**
- `get_undelivered_messages(user_id)`: add `"is_group": 1 or 0` to each
  result (from `conversations.is_group`).
- New `get_user_groups(user_id)` → list of
  `{"conv_id": 7, "name": "Team", "members": ["ali", "anas", "omar"]}`,
  one per group the user is in, ordered by conv_id, members in the order
  they were added.
- New `get_group_members(conv_id)` → list of
  `{"user_id": 1, "username": "ali"}`, or `None` if conv_id is not a group.

**Anas — `server/`**
- `storage.py`: async wrappers for the new functions. In `undelivered_for`:
  `"to": "" if row["is_group"] else username` (R11).
- `main.py`:
  - REGISTER refuses commas (R1).
  - New CREATE_GROUP handler (R2–R6).
  - At login, send the user's groups before the missed messages (R7).
  - In `handle_send`: if `to == ""`, take the group path (R8–R10) instead of
    the current "group messages are not supported yet" error.

**Omar — `client/`**
- "New group" screen: a name box and a members box. Send CREATE_GROUP
  **once** with `connection.transmit(...)`, **not** `connection.send(...)`:
  the outbox is keyed by uuid and waits for an ACK, and CREATE_GROUP has
  neither. Disable the button until GROUP_CREATED or ERROR arrives.
- On GROUP_CREATED: `store.openGroup(conv_id, name)` and set the chat's title
  to `name` (the chat may already exist as "Group 7" from a DELIVER).
- On ERROR 400/403/404 about a group: show the reason, and mark the group
  message failed.

## 7. Known limits

- Members are fixed at creation: no adding, removing or leaving.
- No group admin: every member can post.
- Usernames cannot contain commas.
- Tapping "create" twice quickly could make two groups (CREATE_GROUP has no
  uuid); the page prevents it by disabling the button.
- After a page reload, groups come back (R7) but messages that were already
  confirmed do not (HISTORY is not implemented yet).
- The server sends one DELIVER per online member, so the work grows with
  group size (fine for our 4 phones).
  