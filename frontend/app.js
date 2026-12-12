// Влез: рутирање (#/ и #/s/<id>) и почетната страница „Седници“.
import { h, icon, fmtDate, plural } from "./ui.js";
import { getList, getSession, ERR_TEXT } from "./api.js";
import { summaryOf } from "./store.js";
import { openWorkspace } from "./workspace.js";
import { openAsk, closeAsk } from "./ask.js";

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
// ---------- картичка на седница ----------
/** Состојба на проверките, кратко: {kind: done|must|check, short, long, mini}. */
function checkState(s) {
  const sum = summaryOf(s.id);
  const total = sum ? sum.total : s.znaminja.visoka + s.znaminja.sredna + s.znaminja.niska;
  const open = sum ? sum.open : total;
  const red = sum ? 0 : s.znaminja.visoka;
  if (open === 0) return { kind: "done", short: total ? "Проверено" : "Нема за проверка", long: total ? "Проверено, спремно за преземање" : "Нема ништо за проверка" };
  if (red) return { kind: "must", short: `${red} за пополнување`, long: `${red} за пополнување, ${plural(open, "проверка", "проверки")} вкупно`, mini: red };
  return { kind: "check", short: plural(open, "проверка", "проверки"), long: `Остануваат ${plural(open, "проверка", "проверки")} од ${total}`, mini: open };
}

function sessionRow(s, nova = false) {
  const st = checkState(s);
  const o = OPSTINI[s.opstina] || { ime: s.opstina };
  const naslov = s.ime.replace(/\s+на Општина\s+\S+$/, "");
  // статус горе десно, до јазичето (дискретно); на тесен екран само бројката
  const status = h("div", { class: `fs is-${st.kind}`, title: st.long, "aria-label": st.long },
    h("i", { "aria-hidden": "true" }), h("span", { class: "fs-l" }, st.short),
    h("span", { class: "fs-s num" }, st.kind === "done" ? icon("check", 14, 2.6) : String(st.mini)));
  return h("article", { class: "folder" + (nova ? " is-new" : "") },
    h("div", { class: "folder-tab" }, h("span", {}, `Општина ${o.ime}`), nova ? h("b", { class: "tag-new" }, "нова") : null),
    status,
    h("div", { class: "folder-body" },
      o.grb ? h("img", { class: "grb", src: o.grb, alt: `Грб на Општина ${o.ime}`, width: 44, height: 60, loading: "lazy", decoding: "async" }) : null,
      h("div", { class: "folder-main" },
        h("h3", {}, naslov),
        h("div", { class: "reg-meta num" },
          h("span", {}, fmtDate(s.datum)), h("span", {}, plural(s.tocki, "точка", "точки")), h("span", {}, plural(s.glasanja, "гласање", "гласања")),
          h("a", { class: "vid-link", href: s.video, target: "_blank", rel: "noopener", "aria-label": `Видео од ${s.ime} на YouTube` }, icon("play", 12), "Видео")),
        nova ? h("p", { class: "new-note" }, "Системот не ја видел оваа седница додека се развиваше, па е вистински тест.") : null),
      h("div", { class: "folder-acts" },
          h("a", { class: "btn btn-primary act-work", href: `#/s/${s.id}` }, "Обработи ја седницата", icon("back", 16, 2.4)),
          h("button", { class: "btn act-ask", type: "button", "aria-haspopup": "dialog", "aria-label": "Прашај ја седницата, AI разговор",
            onClick: (e) => openAsk({ ...s, grb: o.grb, opstinaIme: o.ime }, e.currentTarget) },
            icon("chat", 18), "Прашај ја седницата", h("span", { class: "ai-pill", "aria-hidden": "true" }, "AI")))));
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

/** „Како работи“: 6 чекори, секој со вистински пример од 10-та седница во Битола. */
function howItWorks() {
  const ex = (...kids) => h("div", { class: "how-ex" }, ...kids);
  const arrow = () => h("span", { class: "how-arrow", "aria-hidden": "true" }, "→");
  const ok = (t) => h("span", { class: "how-ok" }, icon("check", 14, 3), t);
  const STEPS = [
    { t: "Снимка", who: "Јавно видео", cls: "w-src", txt: "Процесот започнува со јавната снимка од седницата на YouTube.",
      ex: ex(h("span", { class: "how-chip" }, icon("play", 12), "10-та седница, Битола · 19 мин")) },
    { t: "Транскрипт", who: "Whisper", cls: "w-src", txt: "Говорот станува текст со временска ознака во секој ред. Можно е да има грешки при препознавањето на говорот.",
      ex: ex(h("q", {}, "[00:05:06] …ги ставам на ", h("u", {}, "условување за песниците"), " од осмата седница…")) },
    { t: "Поправка", who: "AI + проверка", cls: "w-ai", txt: "AI предлага поправки, а системот го проверува секој збор пред да го прифати.",
      ex: ex(h("span", { class: "how-col" }, h("s", {}, "условување за песниците"),
        h("span", {}, arrow(), " усвојување записниците"), ok("прифатено"))) },
    { t: "Гласања", who: "Правила, без AI", cls: "w-rule", txt: "Броевите се извлекуваат според правила од кажаното. AI не пишува ниту еден број.",
      ex: ex(h("q", {}, "…17 за, еден против, 11 воздржани…"), arrow(),
        h("span", { class: "how-tally num" }, h("b", {}, "ЗА 17"), " · ПРОТИВ 1 · ВОЗДРЖАНИ 11")) },
    { t: "Проверки", who: "Записничарот", cls: "w-you", txt: "Таму каде што бројот не е кажан, апликацијата не погодува – прашува и го позиционира видеото на тоа место.",
      ex: ex(h("q", {}, "…Молам да крене рака. Едногласно."), arrow(),
        h("span", { class: "how-flag" }, "Flag: Колку гласаа ЗА?"), h("span", { class: "how-chip" }, icon("play", 12), "00:05:36")) },
    { t: "Записник", who: "Word", cls: "w-doc", txt: "Се презема подготвениот .docx документ: нацрт со означени места за проверка или финален, чист документ.",
      ex: ex(h("span", { class: "how-paper" }, "Беше ставено на гласање и усвоено со 17 гласа ЗА, 1 ПРОТИВ и 11 ВОЗДРЖАНИ.")) },
  ];
  const go = (id) => () => document.getElementById(id)?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  return h("section", { class: "how", "aria-labelledby": "h-how" },
    h("h2", { id: "h-how" }, "Како работи"),
    h("p", { class: "sec-lede" }, "Од видеото до записникот во шест чекори. Пример: 10-та седница во Битола."),
    h("ol", { class: "how-steps" }, ...STEPS.map((s, i) => h("li", { class: "how-step " + s.cls },
      h("div", { class: "how-top" }, h("span", { class: "how-n num", "aria-hidden": "true" }, i + 1), h("b", {}, s.t), h("span", { class: "how-who" }, s.who)),
      h("p", {}, s.txt), s.ex))),
    h("div", { class: "how-cta" }, h("b", {}, "Пробајте сами:"),
      h("button", { class: "btn btn-primary", onClick: go("h-sed") }, "Отвори готова седница"),
      h("button", { class: "btn btn-outline", onClick: go("h-live") }, icon("play", 16), "Обработи исечок во живо")));
}

/** „Точност“: бројките од eval/ (споредба со официјалните записници), по седница; најпросто: точни · flag · погрешни. */
function accuracy(t) {
  // „Прстени“: голем прстен за сите седници (погрешни во средината) + мал прстен по седница
  const cnt = (x) => { const ok = x.za[0] + x.pv[0], flag = x.za[1] + x.pv[1], total = x.za[2] + x.pv[2]; return { ok, flag, total, wrong: total - ok - flag }; };
  const all = t.sednici.map(cnt).reduce((a, x) => ({ ok: a.ok + x.ok, flag: a.flag + x.flag, total: a.total + x.total, wrong: a.wrong + x.wrong }), { ok: 0, flag: 0, total: 0, wrong: 0 });
  const ring = (x) => {
    let start = 0;
    const segs = [["g", x.ok], ["a", x.flag], ["r", x.wrong]].filter((p) => p[1] > 0).map(([c, n], i) => {
      const len = (n / x.total) * 100;
      const el = `<circle class="seg ${c}" cx="60" cy="60" r="48" pathLength="100" style="stroke-dasharray:${(len - 1.2).toFixed(2)} ${(101.2 - len).toFixed(2)};stroke-dashoffset:${(-(start + 0.6)).toFixed(2)};animation-delay:${i * 90}ms"/>`;
      start += len;
      return el;
    }).join("");
    return `<svg viewBox="0 0 120 120" role="img" aria-label="Точни ${x.ok}, проверки ${x.flag}, погрешни ${x.wrong}"><circle class="track" cx="60" cy="60" r="48" pathLength="100"/><g transform="rotate(-90 60 60)">${segs}</g></svg>`;
  };
  const donut = (x, ...center) => h("div", { class: "donut" }, h("div", { class: "donut-svg", html: ring(x) }), h("div", { class: "donut-c" }, ...center));
  const mini = (s) => {
    const x = cnt(s);
    return h("article", { class: "mini" },
      donut(x, h("b", { class: "num" }, x.ok), h("small", {}, `од ${x.total}`)),
      h("h3", {}, s.ime, s.nova ? h("span", { class: "acc-new" }, "нова") : null),
      h("p", { class: "num" }, "проверки ", h("b", {}, x.flag), " · погрешни ", h("b", {}, x.wrong)));
  };
  return h("section", { "aria-labelledby": "h-acc" },
    h("h2", { id: "h-acc" }, "Точност"),
    h("p", { class: "acc-lede" }, "Секој број е спореден со официјалниот записник."),
    h("div", { class: "rings" },
      donut(all, h("b", { class: "num" }, all.wrong), h("span", {}, "погрешни"), h("small", {}, `од ${all.total} споредени`)),
      h("div", { class: "ring-side" },
        h("div", { class: "acc-leg num" },
          h("span", { class: "lg-g" }, h("b", {}, all.ok), " точни"),
          h("span", { class: "lg-a" }, h("b", {}, all.flag), " проверки (flags)"),
          h("span", { class: "lg-r" }, h("b", {}, all.wrong), " погрешни")),
        h("p", { class: "acc-plain" }, h("b", {}, "Проверки (flags)"), ": бројот не е кажан на седницата, па апликацијата не погодува, туку го прашува записничарот."))),
    h("div", { class: "minis" }, ...t.sednici.map(mini)),
    h("p", { class: "acc-note" }, h("b", {}, "Нова"), ": седница што не била користена при развојот на апликацијата. ",
      "Whisper испушти 30 секунди од нејзината снимка (00:45:21), па тој дел е транскрибиран уште еднаш."));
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
      howItWorks(),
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
  closeAsk(true);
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
