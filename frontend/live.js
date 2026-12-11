// „Пробај во живо“: обработка на краток исечок преку Server-Sent Events, со напредок и резервна порака.
//   GET /api/isecoci/{id}/obrabotka  ->  {"cekor","poraka","procent"} … {"gotovo":true,"rezultat":{…}} | {"greska":"…"}
import { h, icon } from "./ui.js";
import { openWorkspace } from "./workspace.js";

const STEPS = [
  ["whisper", "Транскрипт (Whisper, однапред)"],
  ["korekcija", "Поправка на текстот"],
  ["glasanja", "Гласања и проверки"],
  ["diskusija", "Резиме на дискусијата"],
];

export function openLive(root, id) {
  let es = null, timer = null, closeWs = null, closed = false;
  const list = h("ol", { class: "live-steps" });
  const status = h("p", { class: "q-sub" }, "Се поврзува со серверот…");
  const bar = h("div", { class: "segbar", "aria-hidden": "true" }, ...STEPS.map(() => h("span", {})));
  root.replaceChildren(h("div", { class: "problem live" },
    h("a", { class: "btn btn-ghost", href: "#/", style: { paddingLeft: 0 } }, icon("back", 18), "Седници"),
    h("h1", {}, "Обработка во живо"), status, bar, list));

  let reached = 0;
  const paint = () => {
    list.replaceChildren(...STEPS.map(([, label], k) => h("li", { class: k < reached ? "ok" : k === reached ? "now" : "" },
      k < reached ? icon("check", 18, 2.6) : k === reached ? h("span", { class: "spinner small", "aria-hidden": "true" }) : h("span", { class: "dot" }), label)));
    [...bar.children].forEach((s, k) => s.classList.toggle("on", k < reached));
  };
  reached = 1;
  paint();

  const fail = (poraka) => {
    if (closed) return;
    stop();
    root.replaceChildren(h("div", { class: "problem" },
      h("h1", {}, "Обработката во живо моментално не е достапна"),
      h("p", {}, typeof poraka === "string" && poraka ? poraka : "Погледнете ги готовите седници: истата обработка е веќе направена на цели седници."),
      h("div", { class: "reg-actions" }, h("a", { class: "btn btn-primary", href: "#/" }, "Кон готовите седници"))));
  };
  const stop = () => { clearTimeout(timer); if (es) { es.close(); es = null; } };

  try { es = new EventSource(`/api/isecoci/${encodeURIComponent(id)}/obrabotka`); } catch { fail(); }
  timer = setTimeout(() => fail(), 180_000);
  if (es) {
    es.onmessage = (e) => {
      let m;
      try { m = JSON.parse(e.data); } catch { return; }
      if (m.greska) return fail(m.greska);
      if (m.gotovo && m.rezultat) {
        stop();
        closeWs = openWorkspace(root, id, m.rezultat, { tab: "doc" });
        return;
      }
      const k = STEPS.findIndex(([key]) => key === m.cekor);
      if (k >= 0) { reached = Math.max(reached, k); paint(); }
      if (m.poraka) status.textContent = m.poraka;
    };
    es.onerror = () => fail();
  }

  return () => { closed = true; stop(); closeWs && closeWs(); };
}
