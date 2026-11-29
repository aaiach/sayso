// Cards on the computer, managed from the phone: list, add, choose the preferred card, remove.
// The phone only nudges the computer (an id, no content); the computer then starts a normal
// exchange carrying the card list, and the phone answers it with the pending command. So card
// details travel like typed approval secrets: in the authenticated, replay-proof answer.
import { build } from "./ask.js";
import * as relay from "./relay.js";

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const OFFLINE = "Your computer didn't answer. Card settings work while sayso runs there " +
  "(an agent session, or: python -m broker.cli serve-phone).";
const pending = new Map();      // nudge id -> {command, resolve}: waiting for the computer's request
const results = new Map();      // nudge id -> resolve: command sent, waiting for its result
let shown = null;               // renders a card list on screen

// Called for every "cards" request from the computer; returns the answer's content.
export function onCards(R) {
  if (R.cards) shown?.(R.cards);
  if (R.for && results.has(R.for)) {
    results.get(R.for)({ ...R.result, cards: R.cards });
    results.delete(R.for);
    return {};
  }
  const p = pending.get(R.id);
  if (!p) return {};                                   // nothing asked (or already answered)
  pending.delete(R.id);
  if (!p.command) { p.resolve({ ok: true, cards: R.cards }); return {}; }
  results.set(R.id, p.resolve);
  const command = p.command;
  p.command = null;
  return { command };
}

// Sends one command (or a list request: command null); resolves with {ok, cards, message | error}.
function send(pairing, command) {
  const id = relay.b64u(crypto.getRandomValues(new Uint8Array(12)));
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => { pending.delete(id); results.delete(id); reject(new Error(OFFLINE)); }, 30000);
    const done = (a) => { clearTimeout(timer); resolve(a); };
    pending.set(id, { command, resolve: done });
    relay.put(pairing.box, "cmd", relay.envelope(id)).catch((e) => { clearTimeout(timer); reject(e); });
  });
}

function render(pairing, cards, say) {
  $("c-list").replaceChildren(...cards.map((c) => {
    const pick = el("input", { type: "radio", name: "preferred", checked: c.preferred });
    pick.onchange = () => run(pairing, say, { op: "prefer", card_id: c.id });
    const remove = el("button", { type: "button", className: "link", textContent: "Remove" });
    remove.onclick = () => confirm(`Remove ${c.card} ••${c.last4} from your computer?`) &&
      run(pairing, say, { op: "remove", card_id: c.id });
    return el("li", {}, el("label", {}, pick, ` ${c.card} ••${c.last4}`,
      el("span", { className: "small" }, ` ${c.network}${c.preferred ? " · preferred" : ""}`)), remove);
  }));
  $("c-empty").classList.toggle("hidden", cards.length > 0);
}

async function run(pairing, say, command) {
  say("Asking your computer…");
  try {
    const a = await send(pairing, command);
    say(a.ok ? a.message || "" : `Not done: ${a.error}`);
    return a.ok;
  } catch (e) {
    say(e.message);
    return false;
  }
}

// Wires the Cards section for a paired phone.
export function setup(pairing) {
  const say = (t) => { $("c-msg").textContent = t; };
  shown = (cards) => render(pairing, cards, say);
  let typed = null;
  const form = (on) => {
    $("c-form").classList.toggle("hidden", !on);
    $("c-add").classList.toggle("hidden", on);
    if (!on) { typed?.clear(); typed = null; $("c-name").value = $("c-holder").value = ""; }
  };
  const ready = () => { $("c-save").disabled = !(typed && typed.valid() && $("c-name").value.trim()); };
  $("cards").classList.remove("hidden");
  $("c-refresh").onclick = () => run(pairing, say, null);
  $("c-add").onclick = () => {
    form(true);
    typed = build($("c-ask"), [{ what: "card_number" }, { what: "expiry" }, { what: "cvc" }], ready);
    $("c-name").oninput = ready;
    ready();
    $("c-name").focus();
  };
  $("c-cancel").onclick = () => form(false);
  $("c-save").onclick = async () => {
    const v = typed.values();
    const card = { name: $("c-name").value.trim(), holder: $("c-holder").value.trim(),
                   number: v.card_number, expiry: v.expiry, cvc: v.cvc };
    $("c-save").disabled = true;
    const ok = await run(pairing, say, { op: "add", card });
    if (ok) form(false); else ready();
  };
  run(pairing, say, null);
}
