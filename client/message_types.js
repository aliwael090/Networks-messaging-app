/*
 * message_types.js - the message "contract" for the page (Student 3: Mahmoud).
 *
 * JavaScript twin of protocols/message_types.py. Both protocols, on the
 * server AND on the phone, turn every message into the same flat object.
 *
 * KEEP IN SYNC WITH PYTHON: same types, same fields, in the same order.
 * The order matters: CTP/1 sends the fields in exactly this order.
 */

// The fields each message type must carry, and the type of each value.
// "str" = text, "int" = whole number, "float" = number with decimals.
export const FIELDS = {
  REGISTER:      { username: "str", password: "str" },
  LOGIN:         { username: "str", password: "str" },
  LOGIN_OK:      { user_id: "int", username: "str" },
  SEND:          { uuid: "str", conv_id: "int", from: "str", to: "str",
                   content: "str", ts: "float" },
  ACK:           { uuid: "str", msg_id: "int" },
  DELIVER:       { uuid: "str", msg_id: "int", conv_id: "int", from: "str",
                   to: "str", content: "str", ts: "float" },
  HISTORY:       { conv_id: "int" },
  ERROR:         { code: "int", reason: "str" },
  CREATE_GROUP:  { name: "str", members: "str" },
  GROUP_CREATED: { conv_id: "int", name: "str", members: "str" },
};

/** True if `object` has `key` as its OWN property (not inherited, like "toString"). */
function has(object, key) {
  return Object.prototype.hasOwnProperty.call(object, key);
}

/** True if `type` is one of the message types above. */
export function isKnownType(type) {
  return typeof type === "string" && has(FIELDS, type);
}

/**
 * Check that msg follows the contract (same 4 rules as validate() in Python).
 * Returns msg unchanged if it is valid, throws an Error with a clear reason if not.
 */
export function validate(msg) {
  if (typeof msg !== "object" || msg === null || Array.isArray(msg)) {
    throw new Error("a message must be an object");
  }
  // Rule 1: every message must say what type it is.
  if (!has(msg, "type")) throw new Error("message has no 'type' field");

  // Rule 2: the type must be one we know.
  if (!isKnownType(msg.type)) throw new Error("unknown message type: " + msg.type);
  const expected = FIELDS[msg.type];

  // Rule 3: every required field must be there, with the right type.
  for (const [field, kind] of Object.entries(expected)) {
    if (!has(msg, field)) throw new Error(msg.type + " is missing field '" + field + "'");
    if (!isKind(msg[field], kind)) {
      throw new Error(msg.type + " field '" + field + "' must be " + kind);
    }
  }

  // Rule 4: no extra fields allowed.
  for (const field of Object.keys(msg)) {
    if (field !== "type" && !has(expected, field)) {
      throw new Error(msg.type + " has unexpected field '" + field + "'");
    }
  }
  return msg;
}

/** Does `value` have the kind "str", "int" or "float"? */
function isKind(value, kind) {
  if (kind === "str") return typeof value === "string";
  if (kind === "int") return Number.isInteger(value);
  return typeof value === "number" && Number.isFinite(value);   // "float"
}

/**
 * Write a float the way Python does.
 * JavaScript has one number type, so it writes 1733500000 where Python writes
 * 1733500000.0. Adding ".0" to whole numbers makes both sides send the same bytes.
 * (Python and JS only differ again for numbers above 1e16 or below 1e-4,
 * which a timestamp never is.)
 */
export function floatText(value) {
  const text = String(value);
  if (Number.isInteger(value) && !text.includes("e")) return text + ".0";
  return text;
}
