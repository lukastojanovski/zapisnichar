// Влез: рутирање (#/ и #/s/<id>) и почетната страница „Седници“.
import { h, icon, brandMark, fmtDate, plural } from "./ui.js";
import { getList, getSession, ERR_TEXT } from "./api.js";
import { summaryOf } from "./store.js";
import { openWorkspace } from "./workspace.js";

const app = document.getElementById("app");
let closeWs = null;

function loading(text = "Се вчитува… првото отворање може да трае до една минута.") {
  app.replaceChildren(h("div", { class: "boot" }, h("span", { class: "spinner", "aria-hidden": "true" }), h("p", {}, text)));
}

function problem(err, retry) {
  app.replaceChildren(h("div", { class: "problem" },
    h("h1", {}, "Не успеавме да ги вчитаме податоците"),
    h("p", {}, ERR_TEXT[err.message] || ERR_TEXT.server),
    h("div", { class: "reg-actions" },
      h("button", { class: "btn btn-primary", onClick: retry }, "Обиди се повторно"),
      location.hash.startsWith("#/s/") ? h("a", { class: "btn", href: "#/" }, "Кон седниците") : null)));
}

// ---------- почетна ----------
function sessionRow(s) {
  const sum = summaryOf(s.id);
  const total = sum ? sum.total : s.znaminja.visoka + s.znaminja.sredna + s.znaminja.niska;
  const open = sum ? sum.open : total;
  const red = sum ? null : s.znaminja.visoka;
  let state;
  if (open === 0) {
    state = h("span", { class: "done" }, icon("check", 18, 2.6), total ? "Проверено, спремно за преземање" : "Нема ништо за проверка");
  } else {
    const parts = sum
      ? [h("span", { class: "check" }, `Остануваат ${plural(open, "проверка", "проверки")} од ${total}`)]
      : [red ? h("span", { class: "must" }, `${red} за пополнување`) : null,
         red && total - red ? ", " : null,
         total - red ? h("span", { class: "check" }, `${total - red} за проверка`) : null];
    state = h("span", {}, ...parts);
  }
  return h("article", { class: "reg-row" },
    h("div", {},
      h("h3", {}, s.ime),
      h("div", { class: "reg-meta num" },
        h("span", {}, fmtDate(s.datum)), h("span", {}, plural(s.tocki, "точка", "точки")), h("span", {}, plural(s.glasanja, "гласање", "гласања")))),
    h("div", { class: "reg-state" }, state,
      total ? h("div", { class: "segbar", role: "progressbar", "aria-label": `Проверено ${total - open} од ${total}`,
        "aria-valuenow": total - open, "aria-valuemin": 0, "aria-valuemax": total },
        ...Array.from({ length: total }, (_, i) => h("span", { class: i < total - open ? "on" : "" }))) : null),
    h("div", { class: "reg-actions" },
      h("a", { class: "btn", href: s.video, target: "_blank", rel: "noopener", "aria-label": `Видео од ${s.ime} на YouTube` }, "Видео"),
      h("a", { class: "btn " + (open === 0 ? "btn-outline" : "btn-primary"), href: `#/s/${s.id}` }, "Отвори")));
}

function liveRow(s) {
  return h("article", { class: "reg-row" },
    h("div", {}, h("h3", {}, s.ime), h("div", { class: "reg-meta num" },
      h("span", {}, `Исечок од ${s.trae || "неколку минути"}`), h("span", {}, s.obraboteno ? "Веќе обработен" : "Се обработува додека гледате"))),
    h("div", { class: "reg-state" }, h("span", {}, "Транскриптот е готов; поправката, гласањата и резимето се прават сега.")),
    h("div", { class: "reg-actions" }, h("a", { class: "btn btn-outline", href: `#/live/${s.id}` }, icon("live", 18), "Обработи во живо")));
}

async function home() {
  loading();
  let list;
  try { list = await getList(); } catch (e) { return problem(e, home); }
  const ready = list.filter((s) => (s.vid || "gotova") === "gotova");
  const clips = list.filter((s) => s.vid === "isecok");
  const votes = ready.reduce((a, s) => a + s.glasanja, 0);
  document.title = "Записничар";
  app.replaceChildren(h("div", { class: "home" },
    h("header", { class: "home-head" }, h("div", { class: "wrap" },
      h("div", { class: "brand" }, brandMark(28), "Записничар"),
      h("div", { class: "home-lede" },
        h("h1", {}, "Од снимка на седница до нацрт-записник за минути, не часови."),
        h("p", {}, "Гласањата и присутните ги вади програмата по правила, а не вештачка интелигенција. Вие ги потврдувате само местата што не се слушнале јасно, а видеото ве носи точно таму.")),
      h("div", { class: "home-proof num" },
        h("span", {}, h("b", {}, `${ready.length} седници`), " од три општини"),
        h("span", {}, h("b", {}, `${votes} гласања`), " споредени со официјалните записници"),
        h("span", {}, h("b", {}, "0 погрешни бројки"), "; каде бројката не е кажана, програмата прашува")))),
    h("main", {}, h("div", { class: "wrap" },
      h("section", { "aria-labelledby": "h-sed" },
        h("h2", { id: "h-sed" }, "Седници"),
        h("div", { class: "register" }, ...ready.map(sessionRow))),
      clips.length ? h("section", { "aria-labelledby": "h-live" },
        h("h2", { id: "h-live" }, "Пробај во живо"),
        h("div", { class: "register live-list" }, ...clips.map(liveRow))) : null,
      h("section", { "aria-labelledby": "h-how" },
        h("h2", { id: "h-how" }, "Како работи"),
        h("ol", { class: "steps" },
          h("li", {}, h("b", {}, "Снимка"), h("span", {}, "Видеото од седницата на советот, од YouTube.")),
          h("li", {}, h("b", {}, "Транскрипт"), h("span", {}, "Говорот станува текст со време на секој ред; грешките ги поправа AI, а секоја поправка ја проверува кодот.")),
          h("li", {}, h("b", {}, "Проверки"), h("span", {}, "Бројките се вадат по правила. Што не е кажано, програмата го прашува вас.")),
          h("li", {}, h("b", {}, "Записник"), h("span", {}, "Преземате Word документ: нацрт со бои или финален, чист.")))))),
    h("footer", { class: "home-foot" }, h("div", { class: "wrap" },
      "VEZILKA хакатон, ФИНКИ, декември 2026. Снимките се јавни седници на општинските совети."))));
}

// ---------- рутер ----------
async function route() {
  if (closeWs) { closeWs(); closeWs = null; }
  const hash = location.hash || "#/";
  const m = hash.match(/^#\/s\/([\w-]+)/);
  const live = hash.match(/^#\/live\/([\w-]+)/);
  if (m) {
    loading();
    try {
      const rez = await getSession(m[1]);
      closeWs = openWorkspace(app, m[1], rez);
    } catch (e) { problem(e, route); }
  } else if (live) {
    const { openLive } = await import("./live.js");
    closeWs = openLive(app, live[1]);
  } else {
    home();
  }
  window.scrollTo(0, 0);
}

window.addEventListener("hashchange", route);
route();
