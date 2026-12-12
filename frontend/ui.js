// Мали помошни функции за DOM, време, икони, известувања и дијалози.

// append/replaceChildren(null) во прелистувачот пишуваат текст „null“: празните делови (null, undefined, false) се прескокнуваат секаде.
for (const P of [Element.prototype, DocumentFragment.prototype]) {
  for (const m of ["append", "prepend", "replaceChildren"]) {
    const orig = P[m];
    P[m] = function (...kids) { return orig.apply(this, kids.filter((k) => k != null && k !== false)); };
  }
}

export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === "html") el.innerHTML = v;
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

export const tsSec = (ts) => (ts ? ts.split(":").reduce((a, b) => a * 60 + Number(b), 0) : null);
export function secTs(s) {
  s = Math.max(0, Math.floor(s || 0));
  return [Math.floor(s / 3600), Math.floor((s % 3600) / 60), s % 60].map((n) => String(n).padStart(2, "0")).join(":");
}
export function fmtDate(iso) {
  if (!iso) return "";
  const [y, m, d] = iso.split("-");
  return `${d}.${m}.${y}`;
}
export function plural(n, one, many) { return n === 1 ? `${n} ${one}` : `${n} ${many}`; }

const ICONS = {
  back: '<path d="M15 5l-7 7 7 7"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
  play: '<path d="M8 5l12 7-12 7z" fill="currentColor" stroke="none"/>',
  warn: '<path d="M12 3.5l9.5 17h-19z"/><path d="M12 10v4.5M12 17.6v.4"/>',
  list: '<path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01"/>',
  doc: '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10 13h6M10 17h6"/>',
  text: '<path d="M4 6h16M4 10h16M4 14h11M4 18h8"/>',
  down: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
  undo: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 010 12h-3"/>',
  back10: '<path d="M11 7L6 12l5 5"/><path d="M18 7l-5 5 5 5"/>',
  fwd10: '<path d="M13 7l5 5-5 5"/><path d="M6 7l5 5-5 5"/>',
  chat: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.4-4.6A8 8 0 1 1 21 12z"/>',
  send: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  live: '<circle cx="12" cy="12" r="3.5" fill="currentColor" stroke="none"/><path d="M6.3 6.3a8 8 0 000 11.4M17.7 6.3a8 8 0 010 11.4"/>',
};
export function icon(name, size = 20, sw = 2) {
  const s = document.createElement("span");
  s.style.display = "inline-flex";
  s.setAttribute("aria-hidden", "true");
  s.innerHTML = `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ""}</svg>`;
  return s;
}
export const brandMark = (size = 26) => {
  const s = document.createElement("span");
  s.style.display = "inline-flex";
  s.setAttribute("aria-hidden", "true");
  s.innerHTML = `<svg width="${size}" height="${size}" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" fill="#fff"/><path d="M9 8h14M9 13h14M9 18h9" stroke="#163A70" stroke-width="2.4" stroke-linecap="round"/><path d="M17 24l3 3 6-7" stroke="#E0A100" stroke-width="2.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  return s;
};

let toastTimer;
export function toast(msg, action) {
  const el = document.getElementById("toast");
  el.replaceChildren(h("span", {}, msg), action ? h("button", { class: "btn", onClick: () => { el.hidden = true; action.run(); } }, action.label) : null);
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.hidden = true), action ? 5000 : 2500);
}

export const isPhone = () => window.matchMedia("(max-width: 899px)").matches;

/** Модален дијалог (на телефон: долен лист). Враќа функција за затворање. */
export function dialog(build, { label } = {}) {
  const prev = document.activeElement;
  const scrim = h("div", { class: "scrim sheet-host" });
  const box = h("div", { class: "dialog", role: "dialog", "aria-modal": "true", "aria-label": label || "" });
  const close = () => { scrim.remove(); document.removeEventListener("keydown", onKey); prev && prev.focus && prev.focus(); };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  box.append(...[build(close)].flat(Infinity).filter((x) => x != null && x !== false));
  scrim.append(box);
  scrim.addEventListener("click", (e) => { if (e.target === scrim) close(); });
  document.addEventListener("keydown", onKey);
  document.body.append(scrim);
  (box.querySelector("[autofocus]") || box.querySelector("button, input, select, textarea"))?.focus();
  return close;
}

/** Поп-овер покрај елемент (десктоп) или долен лист (телефон). */
export function popover(anchor, build) {
  document.querySelectorAll(".popover, .pop-scrim").forEach((n) => n.remove());
  const phone = isPhone();
  const scrim = h("div", { class: "pop-scrim", style: { position: "fixed", inset: "0", zIndex: 54, background: phone ? "rgba(20,33,61,0.5)" : "transparent" } });
  const pop = h("div", { class: "popover" + (phone ? " as-sheet" : ""), role: "dialog", "aria-modal": "true" });
  const close = () => { pop.remove(); scrim.remove(); document.removeEventListener("keydown", onKey); anchor.focus(); };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  pop.append(...[build(close)].flat(Infinity).filter((x) => x != null && x !== false));
  scrim.addEventListener("click", close);
  document.addEventListener("keydown", onKey);
  document.body.append(scrim, pop);
  if (!phone) {
    const r = anchor.getBoundingClientRect();
    const w = pop.offsetWidth || 300, hgt = pop.offsetHeight;
    let left = Math.min(Math.max(12, r.left + r.width / 2 - w / 2), window.innerWidth - w - 12);
    let top = r.bottom + 10;
    if (top + hgt > window.innerHeight - 12) top = Math.max(12, r.top - hgt - 10);
    pop.style.left = left + "px";
    pop.style.top = top + "px";
    pop.style.setProperty("--ox", `${r.left + r.width / 2 - left}px`);
    pop.style.setProperty("--oy", top > r.top ? "0%" : "100%");
  }
  (pop.querySelector("[autofocus]") || pop.querySelector("input, button"))?.focus();
  return close;
}
