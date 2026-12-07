/*
 * ui.js - everything that draws on the screen (Student 4: Omar).
 *
 * Only this file touches the HTML. It gets plain data (chats, messages,
 * states) from app.js and shows it; it holds no state of its own.
 *
 * SECURITY / CORRECTNESS RULE: message text is ALWAYS put on the page with
 * textContent, never innerHTML. With innerHTML, a message like "<b>hi</b>"
 * would turn into bold text (or worse, run a script). With textContent every
 * character, including < > " \ { } | and Arabic, appears exactly as typed.
 * CSS white-space: pre-wrap (style.css) keeps line breaks and spaces.
 */

const $ = (id) => document.getElementById(id);

const SCREENS = ["login-screen", "list-screen", "chat-screen"];

const STATUS_TEXT = {
  offline: "Offline",
  connecting: "Connecting...",
  connected: "Connected",
  online: "Online",
};

// ------------------------------------------------------------- screens

export function showScreen(id) {
  for (const screen of SCREENS) $(screen).classList.toggle("hidden", screen !== id);
  $("back-btn").classList.toggle("hidden", id !== "chat-screen");
}

export function setTitle(text) {
  $("title").textContent = text;
}

export function setStatus(state) {
  const box = $("status");
  box.className = "status " + (state === "online" ? "online"
                               : state === "offline" ? "offline" : "connecting");
  $("status-text").textContent = STATUS_TEXT[state] || state;
}

export function showLoginError(text) {
  $("login-error").textContent = text || "";
}

let toastTimer = null;
export function toast(text) {
  const box = $("toast");
  box.textContent = text;
  box.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.classList.add("hidden"), 3500);
}

// ------------------------------------------------------------ chat list

/** Draw the list of chats. onOpen(chat) is called when one is tapped. */
export function renderList(chats, onOpen) {
  const list = $("chat-list");
  list.replaceChildren();
  $("list-empty").classList.toggle("hidden", chats.length > 0);

  for (const chat of chats) {
    const item = document.createElement("li");

    const text = document.createElement("div");
    text.className = "text";
    const name = document.createElement("div");
    name.className = "name";
    name.textContent = (chat.kind === "group" ? "# " : "") + chat.title;
    const preview = document.createElement("div");
    preview.className = "preview";
    const last = chat.messages[chat.messages.length - 1];
    preview.textContent = last ? (last.mine ? "You: " : "") + firstLine(last.content) : "No messages yet";
    text.append(name, preview);
    item.append(text);

    if (chat.unread > 0) {
      const badge = document.createElement("span");
      badge.className = "badge";
      badge.textContent = chat.unread;
      item.append(badge);
    }

    item.addEventListener("click", () => onOpen(chat));
    list.append(item);
  }
}

// ------------------------------------------------------------- one chat

/** Draw all messages of one chat, and keep the newest one in view. */
export function renderChat(chat) {
  const box = $("messages");
  const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
  box.replaceChildren();

  for (const message of chat.messages) {
    const bubble = document.createElement("div");
    bubble.className = "msg" + (message.mine ? " mine" : "");

    // In a group, show who wrote each message.
    if (chat.kind === "group" && !message.mine) {
      const sender = document.createElement("span");
      sender.className = "sender";
      sender.textContent = message.from;
      bubble.append(sender);
    }

    bubble.append(document.createTextNode(message.content));   // exact text

    const meta = document.createElement("span");
    meta.className = "meta";
    meta.textContent = timeOf(message.ts) + (message.mine ? " " + stateMark(message.state) : "");
    bubble.append(meta);

    box.append(bubble);
  }

  if (nearBottom || chat.messages.at(-1)?.mine) box.scrollTop = box.scrollHeight;
}

export function scrollChatToBottom() {
  const box = $("messages");
  box.scrollTop = box.scrollHeight;
}

// -------------------------------------------------------------- helpers

function stateMark(state) {
  if (state === "sending") return "⏳";     // waiting for the server's ACK
  if (state === "failed") return "✗ not sent";
  return "✓";                               // stored on the server
}

function timeOf(ts) {
  const date = new Date(ts * 1000);
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function firstLine(text) {
  return text.split("\n")[0];
}
