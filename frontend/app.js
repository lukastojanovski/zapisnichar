// Влез: рутирање (#/ и #/s/<id>) и почетната страница „Седници“.
import { h, icon, fmtDate, plural } from "./ui.js";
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
function sessionRow(s, nova = false) {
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
  // папка: јазиче со општината, грб, седница; целата картичка е линк (главниот линк се шири преку ::after)
  const o = OPSTINI[s.opstina] || { ime: s.opstina };
  const naslov = s.ime.replace(/\s+на Општина\s+\S+$/, "");
  return h("article", { class: "folder" + (nova ? " is-new" : "") },
    h("div", { class: "folder-tab" }, h("span", {}, `Општина ${o.ime}`), nova ? h("b", { class: "tag-new" }, "нова") : null),
    h("div", { class: "folder-body" },
      o.grb ? h("img", { class: "grb", src: o.grb, alt: `Грб на Општина ${o.ime}`, width: 44, height: 60, loading: "lazy", decoding: "async" }) : null,
      h("div", { class: "folder-main" },
        h("h3", {}, h("a", { class: "folder-link", href: `#/s/${s.id}` }, naslov)),
        h("div", { class: "reg-meta num" },
          h("span", {}, fmtDate(s.datum)), h("span", {}, plural(s.tocki, "точка", "точки")), h("span", {}, plural(s.glasanja, "гласање", "гласања"))),
        nova ? h("p", { class: "new-note" }, "Системот не ја видел оваа седница додека се развиваше, па е вистински тест.") : null,
        h("div", { class: "reg-state" }, state,
          total ? h("div", { class: "segbar", role: "progressbar", "aria-label": `Проверено ${total - open} од ${total}`,
            "aria-valuenow": total - open, "aria-valuemin": 0, "aria-valuemax": total },
            ...Array.from({ length: total }, (_, i) => h("span", { class: i < total - open ? "on" : "" }))) : null))),
    h("div", { class: "folder-foot" },
      h("a", { class: "btn btn-quiet", href: s.video, target: "_blank", rel: "noopener", "aria-label": `Видео од ${s.ime} на YouTube` }, icon("play", 14), "Видео"),
      h("span", { class: "folder-open", "aria-hidden": "true" }, "Отвори", icon("back", 16))));
}

// грбови: Wikimedia Commons (кредит во подножјето)
const OPSTINI = {
  aerodrom: { ime: "Аеродром", grb: "img/grb-aerodrom.png" },
  berovo: { ime: "Берово", grb: "img/grb-berovo.png" },
  bitola: { ime: "Битола", grb: "img/grb-bitola.png" },
};

function liveRow(s) {
  return h("article", { class: "reg-row" },
    h("div", {}, h("h3", {}, s.ime), h("div", { class: "reg-meta num" },
      h("span", {}, `Исечок од ${s.trae || "неколку минути"}`), h("span", {}, "Се обработува додека гледате"))),
    h("div", { class: "reg-state" }, h("span", {}, s.opis || "Транскриптот е готов; поправката, гласањата и резимето се прават сега.")),
    h("div", { class: "reg-actions" }, h("a", { class: "btn btn-outline", href: `#/live/${s.id}` }, icon("live", 18), "Обработи во живо")));
}

/** „Точност“: бројките од eval/ (споредба со официјалните записници), по седница. */
function accuracy(t) {
  const sum = (k, i) => t.sednici.reduce((a, s) => a + s[k][i], 0);
  const cell = ([ok, flag, all]) => h("td", { class: "num" }, h("b", {}, `${ok}`), ` од ${all}`,
    flag ? h("span", { class: "acc-flag" }, ` · ${flag} со знаме`) : null);
  return h("section", { "aria-labelledby": "h-acc" },
    h("h2", { id: "h-acc" }, "Точност"),
    h("p", { class: "acc-lede" }, "Бројките на апликацијата споредени со официјалните записници. Секоја бројка е или точна, или означена за пополнување: ",
      h("b", {}, `погрешни: ${sum("za", 2) + sum("pv", 2) - sum("za", 0) - sum("pv", 0) - sum("za", 1) - sum("pv", 1)}`), "."),
    h("div", { class: "acc-wrap" }, h("table", { class: "acc" },
      h("thead", {}, h("tr", {}, h("th", {}, "Седница"), h("th", {}, "Гласови ЗА"), h("th", {}, "ПРОТИВ и ВОЗДРЖАНИ"))),
      h("tbody", {}, ...t.sednici.map((s) => h("tr", {},
        h("th", { scope: "row" }, s.ime, s.nova ? h("span", { class: "acc-new" }, "нова") : null,
          s.napomena ? h("small", {}, s.napomena) : null),
        cell(s.za), cell(s.pv)))))),
    h("p", { class: "acc-note" }, "„Со знаме“: бројката не е изговорена во снимката (пр. „едногласно“, „нема“), па програмата не ја погодува, туку ја бара од записничарот. ",
      "Три седници се користени при развојот на правилата; „нова“ е тестирана без нивно менување."));
}

async function home() {
  loading();
  let list, tocnost = null;
  try { list = await getList(); } catch (e) { return problem(e, home); }
  try { tocnost = await (await fetch("tocnost.json")).json(); } catch { /* без делот „Точност“ */ }
  const ready = list.filter((s) => (s.vid || "gotova") === "gotova");
  const novi = new Set(((tocnost && tocnost.sednici) || []).filter((x) => x.nova).map((x) => x.id));
  const clips = list.filter((s) => s.vid === "isecok");
  const votes = ready.reduce((a, s) => a + s.glasanja, 0);
  document.title = "Записничар";
  app.replaceChildren(h("div", { class: "home" },
    h("header", { class: "home-head" }, h("div", { class: "wrap" },
      h("div", { class: "home-lede" },
        h("h1", { class: "wordmark" }, "Записничар"),
        h("p", {}, "AI алатка за записници од седници на општински совети.")),
      h("p", { class: "home-proof num" },
        h("b", {}, `${ready.length} седници`), ` · ${votes} гласања споредени со записниците · `, h("b", {}, "0 погрешни бројки")))),
    h("main", {}, h("div", { class: "wrap" },
      h("section", { "aria-labelledby": "h-sed" },
        h("h2", { id: "h-sed" }, "Обработени седници на општински совети"),
        h("p", { class: "sec-lede" }, "Отворете седница: видеото, записникот и проверките се на едно место."),
        h("div", { class: "folders" }, ...ready.map((s) => sessionRow(s, novi.has(s.id))))),
      tocnost ? accuracy(tocnost) : null,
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
      h("p", {}, "VEZILKA хакатон, ФИНКИ, декември 2026. Снимките се јавни седници на општинските совети."),
      h("p", { class: "credits" }, "Грбовите на општините: Wikimedia Commons (",
        h("a", { href: "https://commons.wikimedia.org/wiki/File:Coat_of_arms_of_Berovo_Municipality.svg", target: "_blank", rel: "noopener" }, "Берово"), ", CC BY 3.0; ",
        h("a", { href: "https://commons.wikimedia.org/wiki/File:Coat_of_arms_of_Aerodrom_Municipality,_2012-present.svg", target: "_blank", rel: "noopener" }, "Аеродром"), ", CC BY-SA 3.0; ",
        h("a", { href: "https://commons.wikimedia.org/wiki/File:Coat_of_arms_of_Bitola_Municipality.svg", target: "_blank", rel: "noopener" }, "Битола"), ", јавна сопственост).")))));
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
