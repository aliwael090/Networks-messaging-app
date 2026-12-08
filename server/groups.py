"""
groups.py - group chat on the server (Student 2: Anas).
Feature 2 (owner: Mahmoud). The rules R1-R12 are in docs/GROUP_CHAT.md.

Three jobs:
  - create a group            (CREATE_GROUP -> GROUP_CREATED to every member)
  - tell a user their groups  (one GROUP_CREATED per group, at every login)
  - send a message to a group (save -> DELIVER to every other member -> ACK)

A group message uses the same safety rules as a one-to-one message:
save first (never lost), deliver before ACKing the sender, a repeated uuid is
not delivered twice, and a member who is offline gets it at their next login.
"""

from protocols.message_types import GROUP_CREATED, DELIVER, ACK, ERROR
from server import storage

MIN_MEMBERS = 3        # R4: at least 3 different members, creator included
MAX_NAME_LENGTH = 50   # R5


def parse_members(text, creator):
    """R2: "ali, anas,,omar,ali" -> ["anas", "ali", "omar"] (creator first).
    Spaces around names are removed, empty items and repeats are ignored,
    and the creator is added if missing."""
    members = [creator]
    for name in text.split(","):
        name = name.strip()
        if name and name not in members:
            members.append(name)
    return members


async def handle_create_group(user, msg, reply, manager):
    """CREATE_GROUP {name, members}: check R2-R5, create it, announce it (R6)."""
    name = msg["name"]
    # R5: 1-50 characters and not only spaces. Any characters are allowed.
    if not name.strip() or len(name) > MAX_NAME_LENGTH:
        await reply({"type": ERROR, "code": 400,
                     "reason": "group name must be 1-50 characters"})
        return

    # R2 + R4: the member list, and its size.
    members = parse_members(msg["members"], user["username"])
    if len(members) < MIN_MEMBERS:
        await reply({"type": ERROR, "code": 400,
                     "reason": "a group needs at least 3 members"})
        return

    # R3: every member must exist. Nothing is created if one does not.
    member_ids = []
    for member in members:
        member_id = await storage.user_id_of(member)
        if member_id is None:
            await reply({"type": ERROR, "code": 404, "reason": "no user " + member})
            return
        member_ids.append(member_id)

    # R6: create it, then tell every member who is online (the creator too:
    # that is the creator's confirmation). Offline members learn about it at
    # their next login (R7).
    conv_id = await storage.create_group(name, member_ids)
    announcement = {"type": GROUP_CREATED, "conv_id": conv_id, "name": name,
                    "members": ",".join(members)}
    for member in members:
        await manager.send_to(member, announcement)
    print("  group", conv_id, repr(name), "created by", user["username"],
          "with", ", ".join(members))


async def send_user_groups(user, reply):
    """R7: at login, one GROUP_CREATED per group the user is in.
    Sent before the missed messages, so the page knows each group's name
    before any of its messages arrive."""
    groups = await storage.user_groups(user["user_id"])
    for group in groups:
        await reply({"type": GROUP_CREATED, "conv_id": group["conv_id"],
                     "name": group["name"], "members": ",".join(group["members"])})


async def handle_group_send(user, msg, protocol, reply, manager, metrics, ws):
    """SEND with to = "" and conv_id = the group (R8-R10). ws = the sender's socket."""
    conv_id = msg["conv_id"]

    # R9: conv_id must be a group, and the sender must be in it.
    members = await storage.group_members(conv_id)
    if members is None or user["username"] not in [m["username"] for m in members]:
        await reply({"type": ERROR, "code": 403,
                     "reason": "not a member of group " + str(conv_id)})
        return

    # R10, same order as one-to-one. 1. SAVE FIRST: save_message marks it
    # "undelivered" for every member except the sender.
    saved = await storage.save_message(msg["uuid"], conv_id, user["user_id"],
                                       protocol.NAME, msg["content"])

    # 2. A repeated uuid is ACKed but not delivered again.
    if saved["duplicate"]:
        print("  duplicate", msg["uuid"], "ignored")
        await reply({"type": ACK, "uuid": msg["uuid"], "msg_id": saved["msg_id"]})
        return

    # 3. DELIVER to every other member who is online. to = "" marks it as a
    #    group message (R12: the page files it under the group, never in a
    #    one-to-one chat). Offline members get it at their next login (R11).
    deliver = {"type": DELIVER, "uuid": msg["uuid"], "msg_id": saved["msg_id"],
               "conv_id": conv_id, "from": user["username"], "to": "",
               "content": msg["content"], "ts": msg["ts"]}
    offline = []
    for member in members:
        name = member["username"]
        if name == user["username"]:
            continue
        metrics.delivery_started(saved["msg_id"], name)
        if not await manager.send_to(name, deliver):
            metrics.delivery_cancelled(saved["msg_id"], name)
            offline.append(name)
    if offline:
        print("   group", conv_id, "message", saved["msg_id"], "kept for",
              ", ".join(offline))
    # The sender's OTHER devices show it too.
    await manager.send_to(user["username"], deliver, exclude=ws)

    # 4. Tell the sender "stored safely".
    await reply({"type": ACK, "uuid": msg["uuid"], "msg_id": saved["msg_id"]})
