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

/** „Пробај во живо“: плочка = еден клик до обработката. Општина + грб, краток наслов, траење. */
function liveTile(s) {
  const o = OPSTINI[s.opstina] || { ime: (s.ime.split(":")[0] || "").trim() };
  const t = (s.ime.split(":").slice(1).join(":") || s.ime).trim();
  return h("a", { class: "live-tile", href: `#/live/${s.id}`, "aria-label": `Обработи во живо: ${s.ime}, ${s.min || ""} минути` },
    h("span", { class: "lt-top" },
      o.grb ? h("img", { src: o.grb, alt: "", width: 22, height: 30, decoding: "async" }) : null,
      h("span", {}, o.ime), h("span", { class: "lt-min num" }, `${s.min || "?"} мин`)),
    h("b", { class: "lt-title" }, t.charAt(0).toUpperCase() + t.slice(1)),
    h("span", { class: "lt-go" }, icon("play", 16), "Обработи во живо"));
}

/** „Точност“: бројките од eval/ (споредба со официјалните записници), по седница; најпросто: точни · flag · погрешни. */
function accuracy(t) {
  const row = (s) => {
    const ok = s.za[0] + s.pv[0], flag = s.za[1] + s.pv[1], wrong = s.za[2] + s.pv[2] - ok - flag;
    return h("tr", {},
      h("th", { scope: "row" }, s.ime, s.nova ? h("span", { class: "acc-new" }, "нова") : null),
      h("td", { class: "num" }, h("b", {}, ok)), h("td", { class: "num acc-flag" }, flag), h("td", { class: "num" }, h("b", {}, wrong)));
  };
  return h("section", { "aria-labelledby": "h-acc" },
    h("h2", { id: "h-acc" }, "Точност"),
    h("p", { class: "acc-lede" }, "Секоја бројка ја споредивме со официјалниот записник."),
    h("div", { class: "acc-wrap" }, h("table", { class: "acc" },
      h("thead", {}, h("tr", {}, h("th", {}, "Седница"), h("th", {}, "Точни"), h("th", {}, "Flag"), h("th", {}, "Погрешни"))),
      h("tbody", {}, ...t.sednici.map(row)))),
    h("p", { class: "acc-note" }, h("b", {}, "Flag"), ": бројката не е изговорена на седницата, па апликацијата не ја погодува, туку ја прашува записничарот. ",
      h("b", {}, "Нова"), ": седница што апликацијата не ја видела при развојот (30 секунди од неа беа повторно транскрибирани)."));
}

async function home() {
  loading();
  let list, tocnost = null;
  try { list = await getList(); } catch (e) { return problem(e, home); }
  try { tocnost = await (await fetch("tocnost.json")).json(); } catch { /* без делот „Точност“ */ }
  const ready = list.filter((s) => (s.vid || "gotova") === "gotova");
  const novi = new Set(((tocnost && tocnost.sednici) || []).filter((x) => x.nova).map((x) => x.id));
  const clips = list.filter((s) => s.vid === "isecok");
  document.title = "Записничар";
  app.replaceChildren(h("div", { class: "home" },
    h("header", { class: "home-head" }, h("div", { class: "wrap" },
      h("div", { class: "home-lede" },
        h("h1", { class: "wordmark" }, "Записничар"),
        h("p", {}, "AI алатка за записници од седници на општински совети.")))),
    h("main", {}, h("div", { class: "wrap" },
      h("section", { "aria-labelledby": "h-sed" },
        h("h2", { id: "h-sed" }, "Обработени седници на општински совети"),
        h("p", { class: "sec-lede" }, "Отворете седница: видеото, записникот и проверките се на едно место."),
        h("div", { class: "folders" }, ...ready.map((s) => sessionRow(s, novi.has(s.id))))),
      clips.length ? h("section", { class: "live-band", "aria-labelledby": "h-live" },
        h("div", { class: "live-head" },
          h("h2", { id: "h-live" }, h("span", { class: "live-dot", "aria-hidden": "true" }), "Пробај во живо"),
          h("p", {}, "Изберете исечок. За околу 30 секунди AI го прави записникот за него пред вас.")),
        h("div", { class: "live-tiles" }, ...clips.map(liveTile))) : null,
      h("section", { "aria-labelledby": "h-how" },
        h("h2", { id: "h-how" }, "Како работи"),
        h("ol", { class: "steps" },
          h("li", {}, h("b", {}, "Снимка"), h("span", {}, "Видеото од седницата на советот, од YouTube.")),
          h("li", {}, h("b", {}, "Транскрипт"), h("span", {}, "Говорот станува текст со време на секој ред; грешките ги поправа AI, а секоја поправка ја проверува кодот.")),
          h("li", {}, h("b", {}, "Проверки"), h("span", {}, "Бројките се вадат по правила. Што не е кажано, програмата го прашува вас.")),
          h("li", {}, h("b", {}, "Записник"), h("span", {}, "Преземате Word документ: нацрт со бои или финален, чист.")))),
      tocnost ? accuracy(tocnost) : null)),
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
