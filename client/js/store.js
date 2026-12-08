/*
 * store.js - every chat log the page knows about (Student 4: Omar).
 *
 * The "application" half of the page: it decides WHERE each message goes and
 * makes sure none is shown twice. It never touches the network or the screen.
 *
 * Rules (from the team handoff, the TA tests them):
 *  - One chat log per person:  other = (msg.from === me) ? msg.to : msg.from
 *    Group messages (to === "") go to the group's own log, keyed by conv_id,
 *    so they can never appear in a one-to-one chat.
 *  - Never show a message twice: every msg_id already shown is kept in `seen`.
 *    After a reconnect the server may send a message again (its ACK was lost);
 *    the copy is simply skipped.
 *  - Order: msg_id is given by the database in saving order, so each log is
 *    sorted by msg_id. My own messages that the server has not confirmed yet
 *    (no msg_id) stay at the bottom, in the order I typed them.
 */

let counter = 0;   // local order, used for unconfirmed messages and "last activity"

export class ChatStore {
  constructor() {
    this.me = null;            // my username, set after login
    this.chats = new Map();    // key -> chat (see newChat)
    this.seen = new Set();     // msg_ids already in some chat log
    this.mine = new Map();     // uuid -> my own message object
  }

  setMe(username) {
    this.me = username;
  }

  // ------------------------------------------------------------- chat logs

  /** "u:bob" for a one-to-one chat, "g:7" for the group with conv_id 7. */
  static dmKey(username) { return "u:" + username; }
  static groupKey(convId) { return "g:" + convId; }

  newChat(key, kind, title) {
    return { key, kind, title, convId: null, messages: [], unread: 0, lastSeq: 0 };
  }

  /** The chat with this person, created (empty) if it does not exist yet. */
  openDm(username) {
    const key = ChatStore.dmKey(username);
    if (!this.chats.has(key)) this.chats.set(key, this.newChat(key, "dm", username));
    return this.chats.get(key);
  }

  /** The chat of this group, created if needed. */
  openGroup(convId, name) {
    const key = ChatStore.groupKey(convId);
    if (!this.chats.has(key)) {
      const chat = this.newChat(key, "group", name || "Group " + convId);
      chat.convId = convId;
      chat.lastSeq = ++counter;   // a new group shows at the top of the list
      this.chats.set(key, chat);
    } else if (name) {
      // The group may already exist as "Group 7" (its first message arrived
      // before its GROUP_CREATED): give it its real name now.
      this.chats.get(key).title = name;
    }
    return this.chats.get(key);
  }

  /** GROUP_CREATED: "you are a member of this group" (at creation, and at every login). */
  addGroup(convId, name, members) {
    const chat = this.openGroup(convId, name);
    chat.members = members.split(",");
    return chat;
  }

  /** Which chat a DELIVER belongs to. */
  chatFor(msg) {
    if (msg.to === "") return this.openGroup(msg.conv_id);          // group message
    const other = msg.from === this.me ? msg.to : msg.from;        // the other person
    const chat = this.openDm(other);
    if (chat.convId === null && msg.conv_id) chat.convId = msg.conv_id;
    return chat;
  }

  // -------------------------------------------------------------- messages

  /** I just sent this SEND: show it right away, marked "sending". */
  addOwn(send, chat) {
    const message = {
      uuid: send.uuid, msgId: null, from: this.me, to: send.to,
      content: send.content, ts: send.ts, mine: true, state: "sending", seq: ++counter,
    };
    this.mine.set(send.uuid, message);
    chat.messages.push(message);
    chat.lastSeq = message.seq;
    return message;
  }

  /** The server's ACK for one of my messages: it is stored, now it has a msg_id. */
  confirmOwn(uuid, msgId) {
    const message = this.mine.get(uuid);
    if (!message) return null;
    message.msgId = msgId;
    message.state = "sent";
    this.seen.add(msgId);
    const chat = this.findChatOf(message);
    if (chat) sortMessages(chat);
    return chat;
  }

  /** The server refused one of my messages (e.g. no such user). */
  failOwn(uuid) {
    const message = this.mine.get(uuid);
    if (message) message.state = "failed";
    return message ? this.findChatOf(message) : null;
  }

  /**
   * A DELIVER arrived. Returns {chat, isNew}. isNew is false for a repeat,
   * which must NOT be shown again (but must still be ACKed by the caller).
   */
  addDelivered(msg, chatIsOpen) {
    const chat = this.chatFor(msg);

    // Repeat of something already shown -> skip it.
    if (this.seen.has(msg.msg_id)) return { chat, isNew: false };

    // One of MY messages coming back (e.g. history on another phone):
    // just confirm the copy we already show.
    if (this.mine.has(msg.uuid)) {
      this.confirmOwn(msg.uuid, msg.msg_id);
      return { chat, isNew: false };
    }

    this.seen.add(msg.msg_id);
    const message = {
      uuid: msg.uuid, msgId: msg.msg_id, from: msg.from, to: msg.to,
      content: msg.content, ts: msg.ts, mine: msg.from === this.me,
      state: "sent", seq: ++counter,
    };
    chat.messages.push(message);
    chat.lastSeq = message.seq;
    if (!chatIsOpen && !message.mine) chat.unread += 1;
    sortMessages(chat);
    return { chat, isNew: true };
  }

  findChatOf(message) {
    for (const chat of this.chats.values()) {
      if (chat.messages.includes(message)) return chat;
    }
    return null;
  }

  markRead(chat) {
    chat.unread = 0;
  }

  /** All chats, the most recently active first (for the chat list). */
  list() {
    return [...this.chats.values()].sort((a, b) => b.lastSeq - a.lastSeq);
  }
}

/** Sort by msg_id; messages without one yet go last, in typing order. */
function sortMessages(chat) {
  chat.messages.sort((a, b) => {
    if (a.msgId !== null && b.msgId !== null) return a.msgId - b.msgId;
    if (a.msgId !== null) return -1;
    if (b.msgId !== null) return 1;
    return a.seq - b.seq;
  });
}
