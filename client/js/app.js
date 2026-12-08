/*
 * app.js - wires the chat page together (Student 4: Omar).
 *
 *   connection.js  <-- network: socket, reconnect, outbox, ACKs
 *        |
 *     app.js       <-- this file: reacts to messages and button presses
 *     /     \
 * store.js  ui.js  <-- data (chat logs) and drawing (the screen)
 *
 * Message flow (see the team handoff):
 *   LOGIN/REGISTER -> LOGIN_OK -> server sends my groups and every missed message
 *   We then send HISTORY {conv_id: 0} -> server sends all old messages as DELIVER
 *   SEND -> server ACK (uuid, msg_id) = "stored safely"
 *   DELIVER -> we ACK it back (always, even a repeat), and show it once.
 */

import { Connection } from "./connection.js";
import { ChatStore } from "./store.js";
import { loadProtocol, protocolFromUrl } from "./protocol.js";
import * as ui from "./ui.js";
import { initBench, benchOnAck } from "./bench.js";

const $ = (id) => document.getElementById(id);

const store = new ChatStore();
let connection = null;
let openChat = null;   // the chat on screen, or null when the list is shown

// ------------------------------------------------------------- start up

async function main() {
  // The protocol comes from the address (?proto=text), JSON by default.
  let protocol;
  try {
    protocol = await loadProtocol(protocolFromUrl());
  } catch (error) {
    ui.toast(error.message + " - using JSON");
    protocol = await loadProtocol("json");
  }
  showProtocol(protocol.name);
  connection = new Connection(protocol, {
    onStatus: ui.setStatus,
    onLoggedIn: handleLoggedIn,
    onAuthError: handleAuthError,
    onMessage: handleMessage,
  });
  bindButtons();
  initBench(sendText);   // latency test panel, only with ?bench=1
  ui.showScreen("login-screen");
  connection.start();
}

// ------------------------------------------------------ server messages

function handleLoggedIn(msg) {
  store.setMe(msg.username);
  ui.showLoginError("");
  // Ask for the full history of all my chats (conv_id 0 = all). This is what
  // makes a second device, or a reloaded page, show the old messages. The
  // store skips every msg_id it already shows, so nothing appears twice.
  connection.transmit({ type: "HISTORY", conv_id: 0 });
  // First login: go to the chat list. A re-login after a reconnect keeps
  // whatever screen the user was on.
  if (!$("login-screen").classList.contains("hidden")) showList();
}

function handleAuthError(reason) {
  ui.showLoginError(reason);
  openChat = null;
  ui.setTitle("Chat");
  ui.showScreen("login-screen");
}

function handleMessage(msg) {
  switch (msg.type) {
    case "DELIVER": {
      // ACK first, ALWAYS, even for a message we already show. Otherwise the
      // server thinks it never arrived and sends it again at every login.
      connection.ack(msg.uuid, msg.msg_id);
      const chatIsOpen = openChat !== null && store.chatFor(msg) === openChat;
      store.addDelivered(msg, chatIsOpen);
      refresh();
      break;
    }
    case "ACK":
      // The server stored one of my messages: ⏳ becomes ✓.
      store.confirmOwn(msg.uuid, msg.msg_id);
      benchOnAck(msg.uuid);
      refresh();
      break;
    case "GROUP_CREATED": {
      // Sent when a group is made, and again for every group at each login.
      // Safe to receive twice: it just opens (or renames) the same chat.
      const chat = store.addGroup(msg.conv_id, msg.name, msg.members);
      const mine = pendingGroup !== null && msg.name === pendingGroup
                   && chat.members[0] === store.me;   // the creator is listed first
      if (mine) {
        groupCreateDone();
        $("group-name").value = "";
        $("group-members").value = "";
        $("new-group").open = false;
        showChat(chat);        // open the group I just created
      } else {
        refresh();
      }
      break;
    }
    case "ERROR":
      handleServerError(msg);
      break;
    default:
      console.log("unhandled message", msg);
  }
}

/**
 * An ERROR carries no uuid, so we find the refused message(s) by reading the
 * reason, then stop resending them (otherwise the outbox would retry forever).
 */
function handleServerError(msg) {
  ui.toast("Error " + msg.code + ": " + msg.reason);

  // A refused CREATE_GROUP (bad name, too few members, unknown member):
  // let the user fix it and try again.
  const groupProblem = msg.reason.includes("group name")
    || msg.reason.includes("at least 3 members") || msg.code === 404;
  if (pendingGroup !== null && groupProblem) groupCreateDone();

  let refused = null;   // which outbox messages this error is about
  const noUser = /^no user (.*)$/.exec(msg.reason);
  const notMember = /^not a member of group (\d+)$/.exec(msg.reason);
  if (msg.code === 404 && noUser) refused = (m) => m.to === noUser[1];
  else if (msg.code === 403 && notMember) {
    const convId = Number(notMember[1]);
    refused = (m) => m.to === "" && m.conv_id === convId;
  }
  else if (msg.reason.includes("message yourself")) refused = (m) => m.to === store.me;
  if (!refused) return;

  for (const item of [...connection.outbox.values()]) {
    if (refused(item.msg)) {
      connection.cancel(item.msg.uuid);
      store.failOwn(item.msg.uuid);
    }
  }
  refresh();
}

// ----------------------------------------------------------- user input

function bindButtons() {
  $("login-btn").addEventListener("click", () => submitLogin("LOGIN"));
  $("register-btn").addEventListener("click", () => submitLogin("REGISTER"));
  $("password").addEventListener("keydown", (e) => { if (e.key === "Enter") submitLogin("LOGIN"); });

  $("new-chat-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const name = $("new-chat-name").value.trim();
    if (!name) return;
    if (name === store.me) { ui.toast("You cannot message yourself"); return; }
    $("new-chat-name").value = "";
    showChat(store.openDm(name));
  });

  $("new-group-form").addEventListener("submit", (event) => {
    event.preventDefault();
    createGroup();
  });

  $("send-form").addEventListener("submit", (event) => {
    event.preventDefault();
    sendCurrentMessage();
  });

  // Enter = new line (multi-line messages). Ctrl/Cmd+Enter sends on a laptop.
  $("message-box").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      sendCurrentMessage();
    }
  });

  $("back-btn").addEventListener("click", showList);

  for (const select of document.querySelectorAll(".proto-select")) {
    select.addEventListener("change", () => switchProtocol(select.value));
  }
}

// ------------------------------------------------------- protocol switch

/**
 * Switch between JSON and CTP/1 without reloading the page: load the other
 * encoder, then reconnect with /ws?proto=<name>. The saved login is sent
 * again automatically, so the chat simply continues on the new protocol.
 * Messages still in the outbox are re-encoded with the new protocol.
 */
async function switchProtocol(name) {
  if (name === connection.protocol.name) return;
  try {
    const protocol = await loadProtocol(name);
    connection.setProtocol(protocol);
    showProtocol(name);
    // Keep it in the address, so a reload stays on the same protocol.
    const url = new URL(location.href);
    url.searchParams.set("proto", name);
    history.replaceState(null, "", url);
    ui.toast("Now using " + (name === "json" ? "JSON" : "CTP/1"));
  } catch (error) {
    ui.toast(error.message);
    showProtocol(connection.protocol.name);   // put the dropdown back
  }
}

/** Make every protocol dropdown show the protocol in use. */
function showProtocol(name) {
  for (const select of document.querySelectorAll(".proto-select")) select.value = name;
}

function submitLogin(type) {
  const username = $("username").value.trim();
  const password = $("password").value;
  if (!username || !password) {
    ui.showLoginError("Enter a username and a password");
    return;
  }
  ui.showLoginError("");
  connection.authenticate(type, username, password);
}

function sendCurrentMessage() {
  const box = $("message-box");
  const content = box.value;          // exactly as typed: never trimmed
  if (content.length === 0 || openChat === null) return;
  sendToChat(openChat, content);
  box.value = "";
  box.focus();
  ui.scrollChatToBottom();
}

/** Send `content` to a one-to-one chat by username. Returns the message uuid. */
function sendText(username, content) {
  return sendToChat(store.openDm(username), content);
}

/** Build the SEND, show it with ⏳, and hand it to the connection's outbox. */
function sendToChat(chat, content) {
  const isGroup = chat.kind === "group";
  const send = {
    type: "SEND",
    uuid: makeId(),
    conv_id: isGroup ? chat.convId : 0,   // 0 = server finds the 1-to-1 chat
    from: store.me,                        // server overwrites it anyway
    to: isGroup ? "" : chat.title,         // "" = group message
    content,
    ts: Date.now() / 1000,
  };
  store.addOwn(send, chat);   // show it now with ⏳
  connection.send(send);      // kept in the outbox until the server ACKs
  refresh();
  return send.uuid;
}

// ------------------------------------------------------------ group chat

let pendingGroup = null;   // name of the group I asked to create, until the answer
let groupTimer = null;

/**
 * Send CREATE_GROUP once. It goes through transmit(), NOT send(): the outbox
 * is for SENDs (keyed by uuid, waiting for an ACK), and CREATE_GROUP has no
 * uuid and gets no ACK. Its answer is GROUP_CREATED or an ERROR. The button
 * stays disabled until then, so a double tap cannot create two groups.
 */
function createGroup() {
  const name = $("group-name").value;
  const members = $("group-members").value;
  if (!name.trim()) { ui.toast("Enter a group name"); return; }
  if (!members.trim()) { ui.toast("Enter the members, e.g. ali,omar"); return; }
  if (!connection.loggedIn || !connection.transmit({ type: "CREATE_GROUP", name, members })) {
    ui.toast("Not connected - try again in a moment");
    return;
  }
  pendingGroup = name;
  $("group-create-btn").disabled = true;
  // No answer (connection dropped): let the user try again after 5 s.
  groupTimer = setTimeout(groupCreateDone, 5000);
}

/** The CREATE_GROUP got its answer (or timed out): allow creating again. */
function groupCreateDone() {
  clearTimeout(groupTimer);
  pendingGroup = null;
  $("group-create-btn").disabled = false;
}

// ------------------------------------------------------------ navigation

function showList() {
  openChat = null;
  ui.setTitle(store.me ? "Chats · " + store.me : "Chats");
  ui.showScreen("list-screen");
  refresh();
}

function showChat(chat) {
  openChat = chat;
  store.markRead(chat);
  ui.setTitle((chat.kind === "group" ? "# " : "") + chat.title);
  ui.showScreen("chat-screen");
  refresh();
  ui.scrollChatToBottom();
}

/** Redraw whatever is on screen. */
function refresh() {
  if (openChat) {
    store.markRead(openChat);
    ui.renderChat(openChat);
  } else if (store.me) {
    ui.renderList(store.list(), showChat);
  }
}

/** A unique id for each message. crypto.randomUUID() needs https, so: */
function makeId() {
  return Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
}

main();
