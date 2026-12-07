/*
 * connection.js - the page's single WebSocket to the server (Student 4: Omar).
 *
 * This file is the "transport" half of the page. It makes 4 promises the TA tests:
 *
 * 1. RECONNECT BY ITSELF. When the socket closes, try again every 2 s.
 *    When the phone gets its network back ("online" event) or the tab is shown
 *    again, reconnect at once. Then log in again with the saved username and
 *    password, with no button press. The server then sends every missed message.
 *
 * 2. NO LOSS (sender side). Every SEND waits in the OUTBOX until the server's
 *    ACK with the same uuid says "stored safely". After a reconnect, everything
 *    still in the outbox is sent again with the SAME uuid, so the server can
 *    recognise and ignore copies it already stored.
 *
 * 3. DEAD SOCKETS ARE NOT TRUSTED. In airplane mode a WebSocket often stays
 *    "OPEN" for a long time even though nothing gets through. So if a SEND gets
 *    no ACK within ACK_TIMEOUT, or connecting takes longer than CONNECT_TIMEOUT,
 *    we throw the socket away and open a fresh one.
 *
 * 4. ONE PROTOCOL OBJECT. Every message goes through protocol.encode/decode,
 *    so this file works the same for JSON and CTP/1.
 */

const RETRY_DELAY = 2000;      // ms to wait before reconnecting after a close
const ACK_TIMEOUT = 5000;      // ms a SEND may wait for its ACK before we reconnect
const CONNECT_TIMEOUT = 5000;  // ms a connection attempt may take before we retry

export class Connection {
  /**
   * @param protocol   {name, encode, decode} from protocol.js
   * @param handlers   onMessage(msg)   every message except LOGIN_OK / login errors
   *                   onLoggedIn(msg)  LOGIN_OK arrived (first login or re-login)
   *                   onAuthError(reason)  register/login was refused
   *                   onStatus(state)  "offline" | "connecting" | "connected" | "online"
   */
  constructor(protocol, handlers) {
    this.protocol = protocol;
    this.handlers = handlers;

    this.ws = null;
    this.loggedIn = false;
    this.account = null;      // {username, password} after a successful login
    this.pendingAuth = null;  // a REGISTER/LOGIN waiting for the socket to open
    this.outbox = new Map();  // uuid -> {msg, sentAt}  (Map keeps sending order)
    this.retryTimer = null;
    this.connectStartedAt = 0;

    // Network back, or the user came back to the tab: reconnect right away.
    window.addEventListener("online", () => this.reconnectNow());
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible" && !this.isOpen()) this.reconnectNow();
    });

    // Once a second, check for a stuck connection (promise 3).
    setInterval(() => this.watchdog(), 1000);
  }

  // ---------------------------------------------------------------- public

  start() {
    this.connect();
  }

  /** Register or log in from the login screen. type = "REGISTER" | "LOGIN". */
  authenticate(type, username, password) {
    this.pendingAuth = { type, username, password };
    if (this.isOpen()) this.transmit(this.pendingAuth);
    else this.reconnectNow();   // it is sent as soon as the socket opens
  }

  /** Send a chat message (a full SEND dict). It is kept until the server ACKs it. */
  send(msg) {
    this.outbox.set(msg.uuid, { msg, sentAt: Date.now() });
    if (this.loggedIn) this.transmit(msg);
    // Not logged in right now? It goes out automatically after the next login.
  }

  /** Tell the server we received message msg_id. Never queued: if this ACK is
   *  lost, the server simply sends the message again at our next login. */
  ack(uuid, msgId) {
    if (this.loggedIn) this.transmit({ type: "ACK", uuid, msg_id: msgId });
  }

  /** Stop resending a message the server refused (e.g. "no user bob"). */
  cancel(uuid) {
    this.outbox.delete(uuid);
  }

  /** Messages still waiting for the server's ACK (to show "sending..."). */
  pendingUuids() {
    return new Set(this.outbox.keys());
  }

  /** Use another protocol (JSON <-> CTP/1): reconnect with ?proto=<name>. */
  setProtocol(protocol) {
    this.protocol = protocol;
    this.reconnectNow();
  }

  /** Throw away the current socket (even if it looks open) and connect again. */
  reconnectNow() {
    this.connect();
  }

  // --------------------------------------------------------------- private

  isOpen() {
    return this.ws !== null && this.ws.readyState === WebSocket.OPEN;
  }

  connect() {
    clearTimeout(this.retryTimer);
    this.dropSocket();

    const scheme = location.protocol === "https:" ? "wss" : "ws";
    const url = scheme + "://" + location.host + "/ws?proto=" + this.protocol.name;
    const sock = new WebSocket(url);
    this.ws = sock;
    this.connectStartedAt = Date.now();
    this.setStatus("connecting");

    // Every handler first checks "is this still the current socket?", so events
    // from an old socket we already threw away can never disturb the new one.
    sock.onopen = () => {
      if (sock !== this.ws) return;
      this.setStatus("connected");
      if (this.pendingAuth) {
        this.transmit(this.pendingAuth);                 // button press waiting
      } else if (this.account) {
        this.transmit({ type: "LOGIN", ...this.account }); // automatic re-login
      }
    };

    sock.onmessage = (event) => {
      if (sock !== this.ws) return;
      this.receive(event.data);
    };

    sock.onclose = () => {
      if (sock !== this.ws) return;
      this.loggedIn = false;
      this.setStatus("offline");
      this.retryTimer = setTimeout(() => this.connect(), RETRY_DELAY);
    };

    sock.onerror = () => {};   // onclose always follows, it does the work
  }

  /** Close the current socket and ignore anything it does from now on. */
  dropSocket() {
    if (this.ws === null) return;
    const old = this.ws;
    this.ws = null;
    this.loggedIn = false;
    old.onopen = old.onmessage = old.onclose = old.onerror = null;
    try { old.close(); } catch (error) { /* already closed */ }
  }

  /** Encode with the current protocol and put it on the wire (if possible). */
  transmit(msg) {
    if (!this.isOpen()) return false;
    try {
      this.ws.send(this.protocol.encode(msg));
      return true;
    } catch (error) {
      console.error("could not encode", msg, error);
      return false;
    }
  }

  /** One frame arrived from the server. */
  receive(raw) {
    let msg;
    try {
      msg = this.protocol.decode(raw);
    } catch (error) {
      console.error("could not decode", raw, error);
      return;
    }

    // Login answers are handled here, everything else goes to the app.
    if (msg.type === "LOGIN_OK") {
      if (this.pendingAuth) {
        this.account = { username: this.pendingAuth.username, password: this.pendingAuth.password };
      }
      this.pendingAuth = null;
      this.loggedIn = true;
      this.setStatus("online");
      this.handlers.onLoggedIn(msg);
      this.flushOutbox();   // promise 2: resend everything not yet confirmed
      return;
    }

    if (msg.type === "ERROR" && !this.loggedIn) {
      // Register/login refused (wrong password, username taken...).
      const wasAutomatic = this.pendingAuth === null;
      this.pendingAuth = null;
      if (wasAutomatic) this.account = null;   // saved login no longer works
      this.handlers.onAuthError(msg.reason);
      return;
    }

    if (msg.type === "ACK") {
      this.outbox.delete(msg.uuid);   // "stored safely": stop resending it
    }

    this.handlers.onMessage(msg);
  }

  /** Send every unconfirmed SEND again, in the original order, same uuid. */
  flushOutbox() {
    const now = Date.now();
    for (const item of this.outbox.values()) {
      this.transmit(item.msg);
      item.sentAt = now;
    }
  }

  /** Promise 3: a socket that is "open" but silent is treated as dead. */
  watchdog() {
    const now = Date.now();
    const stuckConnecting = this.ws !== null
      && this.ws.readyState === WebSocket.CONNECTING
      && now - this.connectStartedAt > CONNECT_TIMEOUT;

    let ackOverdue = false;
    if (this.loggedIn) {
      for (const item of this.outbox.values()) {
        if (now - item.sentAt > ACK_TIMEOUT) { ackOverdue = true; break; }
      }
    }

    if (stuckConnecting || ackOverdue) this.reconnectNow();
  }

  setStatus(state) {
    this.handlers.onStatus(state);
  }
}
