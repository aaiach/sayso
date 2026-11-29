// Cards on the computer, managed from the phone: list, add, choose the preferred card, remove.
// Each command is one Noise KK exchange the phone starts with the keys pinned at pairing, so only
// this phone can send it and only the paired computer can read it (card details included).
import { build } from "./ask.js";
import { Handshake } from "./noise.js";
import * as relay from "./relay.js";

const te = new TextEncoder(), td = new TextDecoder();
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const OFFLINE = "Your computer didn't answer. Card settings work while sayso runs there " +
  "(an agent session, or: python -m broker.cli serve-phone).";

// Sends one command, returns the computer's answer ({ok, cards, message | error}).
export async function command(pairing, op, extra = {}) {
  const id = relay.b64u(crypto.getRandomValues(new Uint8Array(12)));
  const hs = await new Handshake({ pattern: "KK", initiator: true, s: pairing.P, rs: pairing.b }).init();
  const m1 = await hs.write(te.encode(JSON.stringify({ v: 1, id, ts: Date.now() / 1000, op, ...extra })));
  extra = null;
  const last = await relay.next(pairing.box, "cmdans", 0, 0);
  let after = last ? last.seq : 0;
  await relay.put(pairing.box, "cmd", relay.envelope(id, m1));
  const end = Date.now() + 30000;
  while (Date.now() < end) {
    const r = await relay.next(pairing.box, "cmdans", after, Math.max(1, Math.round((end - Date.now()) / 1000)));
    if (!r) continue;
    after = r.seq;
    if (r.env.id !== id || !r.env.noise) continue;
    const answer = JSON.parse(td.decode(await hs.read(relay.unb64u(r.env.noise))));
    if (answer.id !== id) throw new Error("the computer answered a different command");
    return answer;
  }
  throw new Error(OFFLINE);
}

function render(pairing, cards, say) {
  $("c-list").replaceChildren(...cards.map((c) => {
    const pick = el("input", { type: "radio", name: "preferred", checked: c.preferred });
    pick.onchange = () => run(pairing, say, "prefer", { card_id: c.id });
    const remove = el("button", { type: "button", className: "link", textContent: "Remove" });
    remove.onclick = () => confirm(`Remove ${c.card} ••${c.last4} from your computer?`) &&
      run(pairing, say, "remove", { card_id: c.id });
    return el("li", {}, el("label", {}, pick, ` ${c.card} ••${c.last4}`,
      el("span", { className: "small" }, ` ${c.network}${c.preferred ? " · preferred" : ""}`)), remove);
  }));
  $("c-empty").classList.toggle("hidden", cards.length > 0);
}

async function run(pairing, say, op, extra) {
  say("Asking your computer…");
  try {
    const a = await command(pairing, op, extra);
    if (a.cards) render(pairing, a.cards, say);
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
  let typed = null;
  const form = (on) => {
    $("c-form").classList.toggle("hidden", !on);
    $("c-add").classList.toggle("hidden", on);
    if (!on) { typed?.clear(); typed = null; $("c-name").value = $("c-holder").value = ""; }
  };
  const ready = () => { $("c-save").disabled = !(typed && typed.valid() && $("c-name").value.trim()); };
  $("cards").classList.remove("hidden");
  $("c-refresh").onclick = () => run(pairing, say, "list");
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
    const ok = await run(pairing, say, "add", { card });
    if (ok) form(false); else ready();
  };
  run(pairing, say, "list");
}
