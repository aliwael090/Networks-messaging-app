/*
 * protocol.js - picks the application-layer protocol for the page (Student 4: Omar).
 *
 * The rest of the page only ever calls  protocol.encode(msg)  and
 * protocol.decode(text). It never calls JSON.stringify itself, so switching
 * between JSON and CTP/1 changes nothing outside this file.
 *
 * The real encoders are Mahmoud's JavaScript twins of his Python files:
 *     client/json_protocol.js   and   client/text_protocol.js
 * Each one must be an ES module that exports  encode(msg) -> string  and
 * decode(text) -> object, with exactly the same results as the Python side.
 *
 * Until those files exist, JSON uses a small built-in fallback (below), and
 * CTP/1 is reported as "not available".
 */

// Where each protocol's code lives, by the name the server uses in /ws?proto=...
const FILES = {
  json: "../json_protocol.js",
  text: "../text_protocol.js",
};

// Temporary JSON encoder, used only if Mahmoud's json_protocol.js is missing.
const jsonFallback = {
  encode: (msg) => JSON.stringify(msg),
  decode: (text) => {
    const msg = JSON.parse(text);
    if (typeof msg !== "object" || msg === null || Array.isArray(msg)) {
      throw new Error("a JSON message must be an object {...}");
    }
    return msg;
  },
};

/**
 * Load the protocol called `name` ("json" or "text").
 * Returns {name, encode, decode}, or throws if it cannot be loaded.
 */
export async function loadProtocol(name) {
  if (!(name in FILES)) throw new Error("unknown protocol: " + name);
  try {
    const module = await import(FILES[name]);
    return { name, encode: module.encode, decode: module.decode };
  } catch (error) {
    if (name === "json") return { name, ...jsonFallback };
    throw new Error("protocol '" + name + "' is not available yet (" + FILES[name] + " missing)");
  }
}

/** The protocol asked for in the address (?proto=text), or "json" by default. */
export function protocolFromUrl() {
  const asked = new URLSearchParams(location.search).get("proto");
  return asked in FILES ? asked : "json";
}
