// „Прашај ја седницата“: лист од десно (на телефон од долу) со разговор за една седница.
// Одговорот е од серверот (POST /api/sednici/<id>/prasaj): факти од правилата + извадоци, проверено во код.
// Разговорот не се чува: при затворање се брише.
import { h, icon } from "./ui.js";
import { askSession } from "./api.js";

const SUGG = {
  bitola10: ["Која точка доби најмногу гласови ПРОТИВ?", "Што се одлучи за плановите за вработување?", "Сумаризирај ја седницата"],
  berovo12: ["Колку советници присуствуваа?", "Имаше ли воздржани гласови?", "Колку гласа доби енергетскиот план?"],
  aerodrom15: ["Колку советници присуствуваа?", "Што се одлучи за буџетот?", "Колку гласа ЗА доби секоја точка?"],
  aerodrom3: ["Што се одлучи за меѓуопштинската соработка со Град Скопје?", "Колку гласа ЗА доби буџетот?", "Кои точки беа на дневниот ред?"],
};
const DEFAULT_SUGG = ["Колку советници присуствуваа?", "Колку гласа ЗА доби секоја точка?"];

let open = null;  // {el, trigger, onKey}

function answerCard(a) {
  if (!a.pronajden) {
    return h("div", { class: "qa-card is-none" },
      h("span", { class: "qa-tag none" }, "Нема одговор"),
      h("p", { class: "qa-text" }, "Не го најдов ова во снимката на оваа седница, па не погодувам."),
      h("p", { class: "qa-hint" }, "Пробајте со прашање за гласање, присутни или некоја точка од дневниот ред, на пример „Колку гласа доби точка 2?“."));
  }
  const flag = a.ai !== false && /не е кажан|не се кажан/i.test(a.odgovor);
  const card = h("div", { class: "qa-card" + (flag ? " is-flag" : "") },
    h("span", { class: "qa-tag" }, a.ai === false ? "Преглед на седницата, без AI" : "AI одговор · проверете го изворот"),
    h("p", { class: "qa-text" }, a.odgovor));
  if (a.izvori && a.izvori.length) {
    const quotes = h("div", {});
    const chips = a.izvori.map((s) => {
      const q = h("blockquote", { class: "qa-quote", hidden: true },
        h("span", { class: "qts" }, s.ts), ` · „…${s.citat}${s.citat.length >= 220 ? "…" : ""}“`, h("br"),
        s.video ? h("a", { href: s.video, target: "_blank", rel: "noopener" }, `Пушти го видеото од ${s.ts}`) : null);
      quotes.append(q);
      const b = h("button", { type: "button", class: "ts", "aria-expanded": "false" }, s.ts);
      b.addEventListener("click", () => {
        const was = b.getAttribute("aria-expanded") === "true";
        card.querySelectorAll(".qa-src .ts").forEach((x) => x.setAttribute("aria-expanded", "false"));
        quotes.querySelectorAll(".qa-quote").forEach((x) => (x.hidden = true));
        if (!was) { b.setAttribute("aria-expanded", "true"); q.hidden = false; }
      });
      return b;
    });
    card.append(h("div", { class: "qa-src" },
      h("span", { class: "qa-src-label" }, "Извори: допрете за цитат од снимката"),
      h("div", { class: "qa-src-row" }, ...chips), quotes));
  }
  return card;
}

export function openAsk(s, trigger) {
  closeAsk(true);
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const thread = h("div", { class: "qa-thread", "aria-live": "polite" });
  const input = h("input", { class: "qa-input", id: "qa-in", name: "q", autocomplete: "off", enterkeyhint: "send",
    maxlength: "300", placeholder: "Напишете прашање за седницата" });
  const send = h("button", { class: "btn btn-primary qa-send", "aria-label": "Испрати го прашањето" }, icon("send", 20));
  const istorija = [];  // претходни прашања и одговори (само најдените), за прашања што се надоврзуваат
  const scroll = () => thread.scrollTo({ top: thread.scrollHeight, behavior: reduce ? "auto" : "smooth" });

  async function ask(text) {
    text = text.trim();
    if (!text || send.disabled) return;
    send.disabled = true;
    input.value = "";
    thread.append(h("div", { class: "qa-q" }, text));
    const slot = h("div", { class: "qa-a" }, h("div", { class: "qa-think", role: "status" }, h("span", { class: "spinner small" }), "Барам во транскриптот…"));
    thread.append(slot);
    scroll();
    try {
      const a = await askSession(s.id, text, istorija.slice(-3));
      slot.replaceChildren(answerCard(a));
      if (a.pronajden) istorija.push({ prasanje: text, odgovor: a.odgovor });
    } catch (e) {
      slot.replaceChildren(h("div", { class: "qa-card is-none" }, h("span", { class: "qa-tag none" }, "Грешка"), h("p", { class: "qa-text" }, e.message)));
    }
    send.disabled = false;
    if (matchMedia("(hover: hover) and (pointer: fine)").matches) input.focus({ preventScroll: true });
    setTimeout(scroll, 30);
  }

  const sugg = (SUGG[s.id] || DEFAULT_SUGG).map((q) => h("button", { type: "button", class: "qa-sugg", onClick: () => ask(q) }, q));
  thread.append(h("div", { class: "qa-a" },
    h("p", { class: "qa-intro" }, "Прашајте за оваа седница: гласања, присутни, точки од дневниот ред. Одговарам само според снимката, а ако нешто не е кажано, ќе ви кажам."),
    h("div", { class: "qa-sugg-row" }, ...sugg)));

  const form = h("form", { class: "qa-form", novalidate: true }, h("label", { class: "sr", for: "qa-in" }, "Вашето прашање"), input, send);
  form.addEventListener("submit", (e) => { e.preventDefault(); ask(input.value); });

  const naslov = s.ime.replace(/\s+на Општина\s+\S+$/, "");
  const closeBtn = h("button", { class: "btn qa-close", type: "button", "aria-label": "Затвори", onClick: () => closeAsk() }, icon("close", 22));
  const panel = h("div", { class: "qa-panel" },
    h("div", { class: "qa-head" },
      s.grb ? h("img", { src: s.grb, alt: "", width: 28, height: 38 }) : null,
      h("div", {}, h("h2", { id: "qa-t" }, "Прашај ја седницата"), h("p", {}, `${s.opstinaIme ? s.opstinaIme + " · " : ""}${naslov}`)),
      closeBtn),
    thread,
    h("div", { class: "qa-composer" }, form, h("p", { class: "qa-scope" }, "Прашањата важат само за оваа седница. Одговорите ги пишува AI: проверете го изворот.")));
  const el = h("div", { class: "qa-sheet", role: "dialog", "aria-modal": "true", "aria-labelledby": "qa-t" },
    h("div", { class: "qa-scrim", onClick: () => closeAsk() }), panel);

  const onKey = (e) => {
    if (e.key === "Escape") { e.preventDefault(); closeAsk(); return; }
    if (e.key === "Tab") {
      const f = [...el.querySelectorAll("button, input, a[href]")].filter((x) => !x.disabled && x.offsetParent !== null);
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  };
  document.addEventListener("keydown", onKey);
  document.body.append(el);
  const app = document.getElementById("app");
  if (app) app.inert = true;
  document.documentElement.style.overflow = "hidden";
  open = { el, trigger, onKey };
  requestAnimationFrame(() => requestAnimationFrame(() => el.setAttribute("data-open", "")));
  const fine = matchMedia("(hover: hover) and (pointer: fine)").matches;
  setTimeout(() => (fine ? input : closeBtn).focus({ preventScroll: true }), 60);
}

export function closeAsk(instant = false) {
  if (!open) return;
  const { el, trigger, onKey } = open;
  open = null;
  document.removeEventListener("keydown", onKey);
  document.documentElement.style.overflow = "";
  const done = () => { el.remove(); const app = document.getElementById("app"); if (app) app.inert = false; if (!instant) trigger?.focus?.({ preventScroll: true }); };
  if (instant) return done();
  el.removeAttribute("data-open");
  setTimeout(done, 210);
}
