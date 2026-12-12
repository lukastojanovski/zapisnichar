// Работен простор на една седница: заглавие, лента на седницата, видео, табови (Проверки, Записник, Транскрипт).
import { h, icon, tsSec, secTs, fmtDate, plural, toast, dialog, popover, isPhone } from "./ui.js";
import { createStore } from "./store.js";
import { mountPlayer } from "./player.js";
import { downloadDocx, ERR_TEXT } from "./api.js";
import {
  assignVotes, vote, setVote, presentCount, totalCouncil, buildChecks, checkState,
  shortQuote, bounds, contextAt, predmetOptions, youtubeId,
} from "./model.js";

export function openWorkspace(root, id, rez, opts = {}) {
  const store = createStore(id, { trajno: !rez.isecok });  // седниците се паметат во прелистувачот; исечоците не
  const checks = buildChecks(rez);
  const assign = assignVotes(rez);
  const B = bounds(rez);
  const offset = rez.meta.video_start || 0;
  const ui = { tab: null, step: null, follow: true, now: B.start, query: "", enterAnim: false, showRej: false };
  document.title = `${rez.meta.ime}, Записничар`;

  // ---------- скелет (видеото се создава еднаш) ----------
  const head = h("header", { class: "ws-head" });
  const tape = h("nav", { class: "tape", "aria-label": "Лента на седницата" });
  const playerBox = h("div", { class: "player" });
  const now = h("div", { class: "now" });
  const clipBox = rez.isecok ? h("div", { class: "clip-range" }) : null;  // исечок: од-до, се пополнува подолу
  const video = h("section", { class: "video", "aria-label": "Видео од седницата" }, playerBox, clipBox, now,
    h("div", { class: "seek-row" },
      h("button", { class: "btn", onClick: () => player.nudge(-10), "aria-label": "10 секунди назад" }, "−10 с"),
      h("button", { class: "btn btn-outline grow", onClick: () => player.seek(ui.now) }, icon("play", 16), "Пушти од тука"),
      h("button", { class: "btn", onClick: () => player.nudge(10), "aria-label": "10 секунди напред" }, "+10 с")));
  const tabs = h("div", { class: "tabs", role: "tablist", "aria-label": "Делови" });
  const main = h("main", { class: "main" });
  const ws = h("div", { class: "ws" }, head, tape, video, tabs, main);
  root.replaceChildren(ws);

  const player = mountPlayer(playerBox, youtubeId(rez.meta.video), offset, (t) => {
    if (t == null || Math.abs(t - ui.now) < 0.2) return;
    ui.now = t;
    paintNow();
  });
  const seek = (ts) => { const s = typeof ts === "number" ? ts : tsSec(ts); if (s == null) return; ui.now = s; player.seek(s); paintNow(); };
  const tsBtn = (ts, label) => h("button", { class: "ts", onClick: () => seek(ts), "aria-label": `Пушти го видеото од ${ts}${label ? ", " + label : ""}` }, ts);
  // гласање: ознаката е кога е кажан резултатот; видеото почнува 15 с порано, за да се слушне и повикот за гласање
  const VOTE_LEAD = 15;
  const voteSeek = (ts) => { const s = tsSec(ts); if (s != null) seek(Math.max(B.start, s - VOTE_LEAD)); };
  const voteBtn = (ts) => h("button", { class: "ts", onClick: () => voteSeek(ts), "aria-label": `Пушти го гласањето од ${ts} (видеото почнува ${VOTE_LEAD} секунди порано)` }, ts);
  if (clipBox && rez.linii.length) {
    const L = rez.linii;
    clipBox.append(h("span", {}, "Исечок за преглед:"), tsBtn(L[0].ts, "почеток на исечокот"), "–", tsBtn(L[L.length - 1].ts, "крај на исечокот"));
  }

  // ---------- пресметки ----------
  const stateOf = (c) => checkState(c, rez, store.izmeni, store.status);
  const openChecks = () => checks.filter((c) => stateOf(c) !== "done");
  const redOpen = () => checks.filter((c) => c.vaznost === "visoka" && stateOf(c) !== "done");
  const summary = () => store.setSummary(checks.length, openChecks().length);
  // дали има зачувани промени (од ова или од претходно отворање во овој прелистувач)
  const hasChanges = () => Object.keys(store.izmeni).length > 0 || Object.keys(store.status).length > 0;
  const fromBefore = !rez.isecok && hasChanges();

  // ---------- заглавие ----------
  function paintHead() {
    // replaceChildren(null) пишува „null“, затоа празните делови се филтрираат
    head.replaceChildren(...[
      h("a", { class: "back", href: "#/", "aria-label": "Назад кон седниците" }, icon("back", 20), h("span", {}, "Седници")),
      h("div", { class: "ws-title" }, h("b", {}, rez.meta.ime), h("span", { class: "num" }, `${fmtDate(rez.meta.datum)}, ${plural(rez.tocki.length, "точка", "точки")}`)),
      rez.isecok || !hasChanges() ? null : h("span", { class: "saved" }, icon("check", 16, 2.4), "Зачувано во прелистувачот"),
      h("button", { class: "btn undo", disabled: !store.canUndo(), onClick: () => store.undo() }, icon("undo", 18), "Врати"),
      h("button", { class: "btn dl", onClick: openDownload }, icon("down", 18), h("span", {}, isPhone() ? "Преземи" : "Преземи записник"))].filter(Boolean));
  }

  // ---------- лента на седницата ----------
  const pct = (s) => ((s - B.start) / B.len) * 100;
  function paintTape() {
    const items = rez.tocki.filter((t) => t.ts).map((t) => ({ ...t, s: tsSec(t.ts) })).sort((a, b) => a.s - b.s);
    const segs = [];
    const first = items.length ? items[0].s : B.end;
    if (first > B.start) segs.push({ label: "Пред точките", from: B.start, to: first, pre: true });
    items.forEach((t, k) => segs.push({ label: `Точка ${t.n}`, n: t.n, from: t.s, to: k + 1 < items.length ? Math.max(items[k + 1].s, t.s + 1) : B.end }));
    const track = h("div", { class: "tape-track" });
    const curItem = contextAt(rez, ui.now).item;
    const tw = (tape.clientWidth || 600) - (isPhone() ? 32 : 48);
    for (const sg of segs) {
      if (sg.to <= sg.from) continue;
      const px = ((pct(sg.to) - pct(sg.from)) / 100) * tw;
      // тесен сегмент: краток натпис („3“ наместо „Точка 3“), уште потесен: без натпис
      const text = px >= 64 ? sg.label : px >= 18 ? (sg.pre ? "" : String(sg.n)) : "";
      track.append(h("button", {
        class: "tape-seg" + (sg.pre ? " pre" : "") + (sg.n && sg.n === curItem ? " cur" : ""),
        style: { left: pct(sg.from) + "%", width: `calc(${pct(sg.to) - pct(sg.from)}% - 2px)` },
        onClick: () => seek(sg.from), "aria-label": `${sg.label}, од ${secTs(sg.from)}`, title: `${sg.label}, ${secTs(sg.from)}`,
        "data-n": sg.n || "",
      }, text));
    }
    // пинови на проверките (поблиску од 44px -> еден со број)
    const width = track.getBoundingClientRect().width || tape.clientWidth || 600;
    const pins = checks.filter((c) => c.ts).map((c) => ({ c, s: tsSec(c.ts), st: stateOf(c) })).sort((a, b) => a.s - b.s);
    const groups = [];
    for (const p of pins) {
      const x = (pct(p.s) / 100) * width;
      const g = groups[groups.length - 1];
      if (g && x - g.x < 44) g.list.push(p); else groups.push({ x, s: p.s, list: [p] });
    }
    track.append(h("span", { class: "tape-head", style: { left: pct(ui.now) + "%" } }));
    for (const g of groups) {
      const open = g.list.filter((p) => p.st !== "done");
      const worst = open.some((p) => p.c.vaznost === "visoka") ? "red" : open.length ? "amber" : "green";
      track.append(h("button", {
        class: `pin ${worst}`, style: { left: pct(g.s) + "%" },
        "aria-label": open.length ? `${plural(open.length, "отворена проверка", "отворени проверки")} кај ${secTs(g.s)}` : `Проверено кај ${secTs(g.s)}`,
        onClick: () => { seek(g.s); const target = open[0] || g.list[0]; ui.step = target.c.key; ui.enterAnim = true; setTab("checks"); },
      }, open.length ? String(open.length) : icon("check", 16, 3)));
    }
    const n = openChecks().length;
    tape.replaceChildren(h("div", { class: "tape-top" }, h("b", {}, "Лента на седницата"),
      h("span", {}, n ? (n === 1 ? "Останува 1 проверка" : `Остануваат ${n} проверки`) : "Сè е проверено")), track);
    tape.querySelector(".tape-head").dataset.live = "1";
  }
  function paintNow() {
    const headEl = tape.querySelector(".tape-head");
    if (headEl) headEl.style.left = pct(ui.now) + "%";
    const ctx = contextAt(rez, ui.now);
    now.replaceChildren(h("b", { class: "num" }, `${ctx.where}`), h("span", {}, "Временските ознаки во записникот и проверките го мотаат видеото на точното место."));
    tape.querySelectorAll(".tape-seg").forEach((b) => b.classList.toggle("cur", ctx.item != null && b.dataset.n === String(ctx.item)));
    if (ui.tab === "log" && ui.follow) highlightLine();
  }

  // ---------- табови ----------
  const TABS = [["checks", "Проверки", "list"], ["doc", "Записник", "doc"], ["log", "Транскрипт", "text"]];
  function paintTabs() {
    const open = openChecks();
    const red = redOpen().length;
    tabs.replaceChildren(...TABS.map(([idt, label, ic]) => h("button", {
      class: "tab", role: "tab", id: `tab-${idt}`, "aria-selected": String(ui.tab === idt), "aria-controls": "pane",
      onClick: () => setTab(idt),
    }, icon(ic, 22), h("span", {}, label),
      idt === "checks" && open.length ? h("span", { class: "badge" + (red ? "" : " amber"), "aria-label": `${open.length} отворени` }, String(open.length)) : null)));
  }
  function setTab(t) {
    if (ui.tab !== t) { ui.tab = t; }
    paintTabs();
    paintPane(true);
  }

  // ---------- содржина ----------
  function paintPane(resetScroll) {
    const prev = main.querySelector(".pane, .wiz-body");
    const keep = !resetScroll && prev ? prev.scrollTop : 0;
    let node;
    if (ui.tab === "checks") node = paneChecks();
    else if (ui.tab === "doc") node = paneDoc();
    else node = paneLog();
    node.id = "pane";
    node.setAttribute("role", "tabpanel");
    node.setAttribute("aria-labelledby", `tab-${ui.tab}`);
    main.replaceChildren(node);
    const sc = main.querySelector(".pane, .wiz-body");
    if (sc) sc.scrollTop = keep;
    if (ui.tab === "log") highlightLine(true);
  }

  // ===== Проверки =====
  const draft = {}; // недовршени внесувања по проверка (пред „Потврди“)
  function paneChecks() {
    const list = checks;
    if (!list.length) {
      return h("div", { class: "pane" }, h("div", { class: "wiz-body" }, h("div", { class: "wiz-inner done-state" },
        icon("check", 48, 2), h("h1", { class: "q" }, "Нема ништо за проверка"),
        h("p", { class: "q-sub" }, "Сите бројки се кажани во снимката. Прегледајте го записникот и преземете го."),
        h("button", { class: "btn btn-primary btn-lg", onClick: () => setTab("doc") }, "Отвори го записникот"))));
    }
    let idx = list.findIndex((c) => c.key === ui.step);
    if (idx < 0 || ui.step === "__done") idx = ui.step === "__done" ? list.length : list.findIndex((c) => stateOf(c) !== "done");
    if (idx < 0) idx = list.length;
    const c = list[idx];
    const progress = h("div", { class: "wiz-progress" },
      h("span", { class: "num" }, c ? `Проверка ${idx + 1} од ${list.length}` : `${list.length} од ${list.length}`),
      h("span", { class: "segbar", "aria-hidden": "true" }, ...list.map((x, k) => {
        const st = stateOf(x);
        return h("span", { class: st === "done" ? "on" : k === idx ? "cur" : st === "skipped" ? "skip" : "" });
      })));
    const inner = h("div", { class: "wiz-inner" + (ui.enterAnim ? " enter" : "") }, progress);
    ui.enterAnim = false;
    const bar = h("div", { class: "wiz-bar" });
    const go = (k, anim = true) => { ui.step = k >= list.length ? "__done" : list[k].key; ui.enterAnim = anim; paintPane(true); };
    const body = h("div", { class: "wiz-body" }, inner);
    const wrap = h("div", { class: "wizard" }, body, bar);

    if (!c) {
      const skipped = list.filter((x) => stateOf(x) !== "done").length;
      inner.append(h("div", { class: "done-state" },
        icon(skipped ? "warn" : "check", 48, 2),
        h("h1", { class: "q" }, skipped ? "Стигнавте до крајот" : "Проверките се готови"),
        h("p", { class: "q-sub" }, skipped ? `Останаа ${plural(skipped, "прескокната проверка", "прескокнати проверки")}. Можете да се вратите од лентата на седницата.` : "Прегледајте го записникот и преземете го."),
        h("div", { class: "choice" },
          h("button", { class: "btn btn-primary btn-lg", onClick: () => setTab("doc") }, "Отвори го записникот"),
          skipped ? h("button", { class: "btn btn-lg", onClick: () => { ui.step = null; paintPane(true); } }, "Оди до прескокнатите") : null)));
      bar.remove();
      return wrap;
    }

    let confirm = { label: "Потврди", ok: false, run: () => {} };
    const d = (draft[c.key] = draft[c.key] || {});
    const refreshConfirm = () => { const b = bar.querySelector(".confirm"); if (b) b.disabled = !confirm.ok(); };

    if (c.kind === "attendance") {
      const N = totalCouncil(rez) || 0;
      const said = rez.prisutni.broj;
      const names = rez.sovetnici || [];
      if (!d.checked) d.checked = new Set(store.izmeni.prisutni_iminja || names);
      const unknown = c.flags.some((f) => f.tip === "prisutni_nepoznato");
      inner.append(
        h("h1", { class: "q" }, unknown ? `Дали сите ${N} советници беа присутни?` : `Кој од ${N}-те советници отсуствуваше?`),
        h("p", { class: "q-sub" }, unknown ? "Во снимката не е кажан бројот на присутни." : `Во снимката е кажано: присутни ${said}. Означете кој не беше на седницата.`),
        c.ts ? h("div", {}, tsBtn(c.ts, "присуство")) : null);
      const listBox = h("div", { class: "people" });
      const countEl = h("span", { class: "num" });
      const paintPeople = () => {
        countEl.textContent = `Присутни: ${d.checked.size} од ${names.length}`;
        listBox.replaceChildren(h("div", { class: "people-head" }, countEl,
          h("button", { class: "btn btn-ghost", onClick: () => { d.checked = new Set(names); paintPeople(); refreshConfirm(); } }, "Сите се присутни")),
          ...names.map((n) => h("label", { class: d.checked.has(n) ? "" : "off" },
            h("input", { type: "checkbox", checked: d.checked.has(n), onChange: (e) => { e.target.checked ? d.checked.add(n) : d.checked.delete(n); paintPeople(); refreshConfirm(); } }), n)));
      };
      const saveAtt = () => store.update((iz, st) => {
        iz.prisutni = d.checked.size;
        iz.prisutni_iminja = names.filter((n) => d.checked.has(n));
        iz.otsutni_iminja = names.filter((n) => !d.checked.has(n));
        st[c.key] = "done";
      });
      if (unknown && !d.open) {
        inner.append(h("div", { class: "choice" },
          h("button", { class: "btn btn-primary btn-lg", onClick: () => { d.checked = new Set(names); saveAtt(); go(idx + 1); } }, `Да, сите ${N}`),
          h("button", { class: "btn btn-outline btn-lg", onClick: () => { d.open = true; paintPane(); } }, "Некој отсуствуваше")));
        confirm = { label: "Потврди", ok: () => false, run: () => {} };
      } else {
        paintPeople();
        inner.append(listBox);
        confirm = { label: isPhone() ? "Потврди" : "Потврди присутни", ok: () => d.checked.size > 0, run: () => { saveAtt(); go(idx + 1); } };
      }
    }

    if (c.kind === "za") {
      const v = vote(rez, store.izmeni, c.vote);
      const P = presentCount(rez, store.izmeni);
      const prev = assignVotesFlat().slice(0, assignVotesFlat().indexOf(c.vote)).map((i) => vote(rez, store.izmeni, i)).reverse().find((x) => x.za != null);
      if (d.za === undefined) d.za = v.za != null ? String(v.za) : "";
      if (d.pr === undefined) d.pr = v.protiv != null ? String(v.protiv) : "";
      if (d.vz === undefined) d.vz = v.vozdrzani != null ? String(v.vozdrzani) : "";
      inner.append(
        h("h1", { class: "q" }, "Колку советници гласаа ЗА?"),
        h("p", { class: "q-sub about" }, voteAbout(c.vote)),
        h("div", { class: "quote" }, h("p", {}, shortQuote(v.citat, isPhone())),
          h("button", { class: "btn", onClick: () => voteSeek(c.ts) }, icon("play", 14), `Слушни го гласањето, ${c.ts}`)));
      const za = numInput(d, "za", "ЗА", true, P);
      const pr = numInput(d, "pr", "ПРОТИВ", false, P);
      const vz = numInput(d, "vz", "ВОЗДРЖАНИ", false, P);
      const warnBox = h("div");
      const check = () => {
        const sum = [d.za, d.pr, d.vz].map((x) => Number(x || 0)).reduce((a, b) => a + b, 0);
        warnBox.replaceChildren(P && sum > P ? h("div", { class: "warn" }, icon("warn", 18), `Вкупно ${sum}, а присутни се ${P}. Проверете ги бројките.`) : "");
        refreshConfirm();
      };
      [za, pr, vz].forEach((x) => x.input.addEventListener("input", check));
      inner.append(h("div", { class: "tally" }, za.cell, pr.cell, vz.cell), warnBox,
        h("div", { class: "quick" },
          P ? h("button", { class: "btn", onClick: () => { d.za = String(P); d.pr = d.pr || "0"; d.vz = d.vz || "0"; paintPane(); } }, `Сите присутни: ${P}`) : null,
          prev ? h("button", { class: "btn", onClick: () => { d.za = String(prev.za); paintPane(); } }, `Како претходното: ${prev.za}`) : null));
      check();
      confirm = {
        label: "Потврди", ok: () => d.za !== "" && Number(d.za) >= 0,
        run: () => {
          store.update((iz, st) => {
            setVote(iz, c.vote, { za: Number(d.za), protiv: d.pr === "" ? 0 : Number(d.pr), vozdrzani: d.vz === "" ? 0 : Number(d.vz) });
            st[c.key] = "done";
          });
          go(idx + 1);
        },
      };
    }

    if (c.kind === "nema") {
      inner.append(
        h("h1", { class: "q" }, "Да пишува „нема“ за ПРОТИВ и ВОЗДРЖАНИ?"),
        h("p", { class: "q-sub" }, `Кај ${plural(c.votes.length, "гласање", "гласања")} тоа не е кажано во снимката. Слушнете ако не сте сигурни.`),
        h("div", { class: "vote-list" }, ...c.votes.map((i) => {
          const v = vote(rez, store.izmeni, i);
          return h("div", {}, voteBtn(v.ts), h("div", {}, h("b", { class: "vote-about" }, voteAbout(i, true)), h("p", {}, shortQuote(v.citat, true))));
        })));
      confirm = {
        label: "Потврди „нема“", ok: () => true,
        run: () => {
          store.update((iz, st) => {
            for (const i of c.votes) {
              const v = vote(rez, iz, i);
              setVote(iz, i, { protiv: v.protiv == null ? 0 : v.protiv, vozdrzani: v.vozdrzani == null ? 0 : v.vozdrzani });
            }
            st[c.key] = "done";
          });
          go(idx + 1);
        },
      };
    }

    if (c.kind === "sum") {
      const times = (c.flag.site_ts || []);
      inner.append(
        h("h1", { class: "q" }, "Гласале помалку советници отколку што беа присутни"),
        h("p", { class: "q-sub" }, c.flag.poraka),
        h("div", { class: "vote-list" }, ...[...new Set(times)].map((ts) => {
          const gi = rez.glasanja.findIndex((x) => x.ts === ts);
          const g = rez.glasanja[gi];
          return h("div", {}, gi >= 0 ? voteBtn(ts) : tsBtn(ts), h("div", {}, gi >= 0 ? h("b", { class: "vote-about" }, voteAbout(gi, true)) : null, h("p", {}, g ? shortQuote(g.citat, true) : "")));
        })),
        h("p", { class: "q-sub" }, "Ако во цитатот се кажани отсутни или изземени, сè е во ред."));
      confirm = { label: "Во ред", ok: () => true, run: () => { store.update((iz, st) => { st[c.key] = "done"; }); go(idx + 1); } };
    }

    if (c.kind === "info") {
      const title = c.flag.tip === "moguce_glasanje" ? "Можно гласање што програмата не го препозна" : "Провери го ова место во снимката";
      inner.append(h("h1", { class: "q" }, title), h("p", { class: "q-sub" }, c.flag.poraka),
        c.flag.citat ? h("div", { class: "quote" }, h("p", {}, `„…${c.flag.citat}…“`),
          c.ts ? h("button", { class: "btn", onClick: () => seek(c.ts) }, icon("play", 14), `Слушни од ${c.ts}`) : null) : (c.ts ? h("div", {}, tsBtn(c.ts)) : null),
        c.flag.tip === "moguce_glasanje" ? h("p", { class: "q-sub" }, "Ако има гласање, запишете го во дискусијата на точката во табот Записник.") : null);
      confirm = { label: "Во ред", ok: () => true, run: () => { store.update((iz, st) => { st[c.key] = "done"; }); go(idx + 1); } };
    }

    if (c.kind === "item") {
      inner.append(h("h1", { class: "q" }, c.flag.tip === "tocka_ne_e_najdena" ? `Точка ${c.n} не е пронајдена во снимката` : `По точка ${c.n} нема гласање во снимката`),
        h("p", { class: "q-sub" }, c.flag.poraka), c.ts ? h("div", {}, tsBtn(c.ts)) : null,
        h("p", { class: "q-sub" }, "Дискусијата можете да ја напишете во записникот. Ако точката е одложена или затворена, потврдете."));
      confirm = { label: "Во ред", ok: () => true, run: () => { store.update((iz, st) => { st[c.key] = "done"; }); go(idx + 1); } };
    }

    bar.append(
      h("button", { class: "btn btn-ghost", disabled: idx === 0, onClick: () => go(idx - 1) }, "Назад"),
      // Присутните и бројот ЗА што не е кажан се задолжителни за записникот: тие не се прескокнуваат.
      mandatory(c)
        ? h("span", { class: "must-note" }, "Задолжително за записникот")
        : h("button", { class: "btn btn-ghost", onClick: () => { store.update((iz, st) => { if (stateOf(c) !== "done") st[c.key] = "skipped"; }, "skip"); go(idx + 1); } }, "Прескокни"),
      h("button", { class: "btn btn-primary confirm", onClick: () => confirm.ok() && confirm.run() }, confirm.label));
    refreshConfirm();
    wrap.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && e.target.tagName !== "BUTTON" && confirm.ok()) { e.preventDefault(); ui.enterAnim = false; confirm.run(); }
    });
    return wrap;
  }
  function mandatory(c) {
    return c.kind === "attendance" || (c.kind === "za" && (rez.glasanja[c.vote] || {}).za == null);
  }
  /** За што е гласањето i: точка со наслов, или гласање пред точките (со избраниот предмет). */
  function voteAbout(i, short = false) {
    const t = rez.tocki.find((x) => (assign.perItem[x.n] || []).includes(i));
    if (t) return short ? `Точка ${t.n}` : `Точка ${t.n}: ${t.naslov}`;
    const p = vote(rez, store.izmeni, i).predmet;
    if (short) return "Пред точките";
    const k = assign.pre.indexOf(i) + 1;
    return p ? `Гласање пред точките: ${p}` : `Гласање пред точките (${k}. од ${assign.pre.length}): дневен ред, записник или дополнување`;
  }
  function assignVotesFlat() { return [...assign.pre, ...rez.tocki.flatMap((t) => assign.perItem[t.n] || [])].sort((a, b) => a - b); }

  function numInput(d, key, label, big, max) {
    const input = h("input", { class: "num-in" + (big ? " big" : "") + (big && d[key] === "" ? " missing" : ""), id: `in-${key}`, inputmode: "numeric",
      autocomplete: "off", value: d[key], placeholder: big ? "?" : "нема", "aria-label": label });
    input.addEventListener("input", () => {
      input.value = input.value.replace(/\D/g, "").slice(0, 3);
      d[key] = input.value;
      if (big) input.classList.toggle("missing", input.value === "");
    });
    input.addEventListener("focus", () => ws.classList.add("typing"));
    input.addEventListener("blur", () => setTimeout(() => ws.classList.remove("typing"), 100));
    const bump = (k) => () => { const n = Math.max(0, Math.min(max || 999, Number(input.value || 0) + k)); input.value = String(n); d[key] = input.value; input.dispatchEvent(new Event("input")); };
    const cell = big
      ? h("div", {}, h("label", { class: "za-label", for: input.id }, label),
          h("div", { class: "stepper" }, h("button", { type: "button", "aria-label": "Еден помалку", onClick: bump(-1) }, "−"), input,
            h("button", { type: "button", "aria-label": "Еден повеќе", onClick: bump(1) }, "+")))
      : h("div", {}, h("label", { for: input.id }, label), input);
    return { cell, input };
  }

  // ===== Записник =====
  function voteSentence(i) {
    const v = vote(rez, store.izmeni, i);
    const chip = (field, text, cls) => h("button", { class: "v " + cls, onClick: (e) => editNumber(e.currentTarget, i, field),
      "aria-label": `${{ za: "ЗА", protiv: "ПРОТИВ", vozdrzani: "ВОЗДРЖАНИ" }[field]}: ${text}, промени` }, text);
    const part = (field, ime) => {
      const n = v[field];
      if (n == null) return [chip(field, "нема", "unsaid"), " " + ime];
      if (n === 0) return [chip(field, "нема", v.manual.has(field) ? "manual" : "plain"), " " + ime];
      const word = field === "vozdrzani" && n === 1 ? "ВОЗДРЖАН" : ime;
      return [chip(field, String(n), v.manual.has(field) ? "manual" : ""), " " + word];
    };
    const za = v.za == null ? Object.assign(chip("za", "___", "missing"), { id: `need-za-${i}` }) : chip("za", String(v.za), v.manual.has("za") ? "manual" : "");
    return h("p", {}, "Беше ставено на гласање и усвоено со ", za, ` ${v.za === 1 ? "глас" : "гласа"} ЗА, `,
      ...part("protiv", "ПРОТИВ"), " и ", ...part("vozdrzani", "ВОЗДРЖАНИ"), ". ",
      v.manual.size ? h("span", { class: "mark-manual" }, "рачно") : null, " ", voteBtn(v.ts));
  }

  function editNumber(anchor, i, field) {
    const v = vote(rez, store.izmeni, i);
    const P = presentCount(rez, store.izmeni);
    const name = { za: "Гласови ЗА", protiv: "Гласови ПРОТИВ", vozdrzani: "ВОЗДРЖАНИ" }[field];
    const d = { x: v[field] == null ? "" : String(v[field]) };
    popover(anchor, (close) => {
      const inp = h("input", { class: "num-in big", inputmode: "numeric", autocomplete: "off", value: d.x, placeholder: "?", "aria-label": name, autofocus: true });
      const warn = h("div");
      const sumOk = () => {
        const n = Number(inp.value || 0);
        const others = ["za", "protiv", "vozdrzani"].filter((f) => f !== field).reduce((a, f) => a + (v[f] || 0), 0);
        warn.replaceChildren(P && n + others > P ? h("div", { class: "warn" }, icon("warn", 18), `Вкупно ${n + others}, а присутни се ${P}.`) : "");
      };
      inp.addEventListener("input", () => { inp.value = inp.value.replace(/\D/g, "").slice(0, 3); sumOk(); });
      const save = () => {
        if (inp.value === "" && field === "za") { inp.focus(); return; }
        store.update((iz, st) => {
          setVote(iz, i, { [field]: inp.value === "" ? 0 : Number(inp.value) });
          if (field === "za") st[`za:${i}`] = "done";
        });
        close();
      };
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); save(); } });
      const bump = (k) => () => { inp.value = String(Math.max(0, Number(inp.value || 0) + k)); sumOk(); };
      sumOk();
      return [h("h3", {}, `${name}, ${v.ts}`),
        h("div", { class: "stepper" }, h("button", { type: "button", "aria-label": "Еден помалку", onClick: bump(-1) }, "−"), inp,
          h("button", { type: "button", "aria-label": "Еден повеќе", onClick: bump(1) }, "+")),
        field !== "za" ? h("button", { class: "btn", onClick: () => { inp.value = "0"; save(); } }, "Нема (0)") : null,
        warn,
        h("div", { class: "pop-actions" }, h("button", { class: "btn btn-ghost", onClick: close }, "Откажи"), h("button", { class: "btn btn-primary", onClick: save }, "Зачувај"))];
    });
  }

  /** „Друго…“ кај гласање пред точките: сопствен опис, во popover наместо прозорецот на прелистувачот. */
  function askPredmet(anchor, i, v) {
    popover(anchor, (close) => {
      const inp = h("input", { class: "text-in", type: "text", autocomplete: "off", value: v.predmet || "", maxlength: 200,
        placeholder: "пр. Измена на редоследот на точките", "aria-label": "За што беше гласањето", autofocus: true });
      const save = () => {
        const val = inp.value.trim();
        if (!val) { inp.focus(); return; }
        store.update((iz) => setVote(iz, i, { predmet: val }));
        close();
      };
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); save(); } });
      return [h("h3", {}, `За што беше гласањето, ${v.ts}`), inp,
        h("div", { class: "pop-actions" }, h("button", { class: "btn btn-ghost", onClick: close }, "Откажи"), h("button", { class: "btn btn-primary", onClick: save }, "Зачувај"))];
    });
  }

  function timeField(key, label) {
    const val = store.izmeni[key] || "";
    // обично текстуално поле (чч:мм), не type="time": изборникот на прелистувачот сам става тековен час
    const inp = h("input", { type: "text", inputmode: "numeric", maxlength: "5", placeholder: "чч:мм", autocomplete: "off",
      class: "time-in" + (val ? " filled" : ""), value: val, "aria-label": `${label} (чч:мм)`, "data-need": key });
    inp.addEventListener("change", () => {
      const raw = inp.value.trim();
      if (!raw) { store.update((iz) => { delete iz[key]; }); return; }
      const m = raw.match(/^(\d{1,2})\s*[:.,\s]?\s*(\d{2})$/);
      const hh = m && +m[1], mm = m && +m[2];
      if (!m || hh > 23 || mm > 59) { inp.setAttribute("aria-invalid", "true"); toast("Внесете час како 18:30"); return; }
      inp.removeAttribute("aria-invalid");
      const v = `${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")}`;
      store.update((iz) => { iz[key] = v; });
    });
    return inp;
  }

  const AI_NOTE = "Ова резиме го напиша вештачка интелигенција и е само ориентационо. Записничарот задолжително треба да го провери со снимката и да го измени пред да го одобри.";
  const aiNote = () => h("p", { class: "ai-note" }, AI_NOTE);
  function discussion(t) {
    const d = (rez.diskusii || []).find((x) => x.n === t.n);
    const edited = (store.izmeni.diskusii || {})[String(t.n)];
    const box = h("div", { class: "ai", "data-need": `disk-${t.n}` });
    const state = edited !== undefined ? (edited === "" ? "none" : "accepted") : "draft";
    const setText = (txt) => store.update((iz) => { iz.diskusii = iz.diskusii || {}; iz.diskusii[String(t.n)] = txt; });
    const editMode = (start) => {
      const ta = h("textarea", { "aria-label": `Дискусија за точка ${t.n}` }, start);
      ta.addEventListener("focus", () => ws.classList.add("typing"));
      ta.addEventListener("blur", () => setTimeout(() => ws.classList.remove("typing"), 100));
      box.className = "ai";
      box.replaceChildren(h("div", { class: "ai-head" }, h("b", {}, "Уредување на дискусијата"), d && d.od ? tsBtn(d.od, "почеток на точката") : null), ta,
        h("div", { class: "ai-actions" },
          h("button", { class: "btn btn-primary", onClick: () => setText(ta.value.trim()) }, "Зачувај"),
          h("button", { class: "btn", onClick: () => paintPane() }, "Откажи")));
      ta.focus();
    };
    if (!d && edited === undefined) {
      box.className = "gap-box";
      if (t.ts) {
        const next = rez.tocki.find((x) => x.ts && tsSec(x.ts) > tsSec(t.ts));
        box.append(`Дискусијата не е генерирана. Напишете ја или слушнете го делот од ${t.ts} до ${next ? next.ts : "крајот"}. `, tsBtn(t.ts), " ");
      } else box.append("Дискусијата не е генерирана. ");
      box.append(h("button", { class: "btn btn-ghost", onClick: () => { box.className = "ai"; editMode(""); } }, "Напиши"));
      return box;
    }
    if (state === "draft" && d.nema) {
      box.classList.add("none");
      box.append(h("div", { class: "ai-head" }, h("b", {}, "Нацрт од AI: немаше дискусија"), tsBtn(d.od, "почеток на точката")), aiNote(),
        h("p", {}, "Немаше дискусија по оваа точка."),
        h("div", { class: "ai-actions" },
          h("button", { class: "btn btn-primary", onClick: () => setText("") }, "Прифати"),
          h("button", { class: "btn", onClick: () => editMode("") }, "Напиши дискусија")));
      return box;
    }
    if (state === "draft") {
      box.append(h("div", { class: "ai-head" }, h("span", {}, h("b", {}, "Нацрт од AI, провери"), ` (${d.model})`), tsBtn(d.od, "почеток на точката")), aiNote(),
        h("p", {}, d.tekst),
        ...(d.proverka || []).map((p) => h("div", { class: "ai-warn" }, "Провери: ", p)),
        h("div", { class: "ai-actions" },
          h("button", { class: "btn btn-primary", onClick: () => setText(d.tekst) }, "Прифати"),
          h("button", { class: "btn", onClick: () => editMode(d.tekst) }, "Уреди"),
          h("button", { class: "btn", onClick: () => setText("") }, "Немаше дискусија")));
      return box;
    }
    box.classList.add(state === "none" ? "none" : "accepted");
    box.append(h("p", {}, state === "none" ? "Немаше дискусија по оваа точка." : edited),
      h("div", { class: "ai-actions" },
        h("button", { class: "btn btn-ghost", onClick: () => editMode(edited) }, "Уреди"),
        d ? h("button", { class: "btn btn-ghost", onClick: () => store.update((iz) => { delete iz.diskusii[String(t.n)]; }) }, "Врати го нацртот од AI") : null));
    return box;
  }

  function paneDoc() {
    const iz = store.izmeni;
    const P = presentCount(rez, iz);
    const names = rez.sovetnici || [];
    const absent = iz.otsutni_iminja;
    const attBtn = h("button", { class: "v " + (P == null ? "missing" : iz.prisutni != null ? "manual" : ""),
      onClick: () => { const c = checks.find((x) => x.kind === "attendance"); if (c) { ui.step = c.key; ui.enterAnim = true; setTab("checks"); } else editAttendance(); },
      "aria-label": "Број на присутни, промени", "data-need": "prisutni" }, P == null ? "___" : String(P));
    const ise = !!rez.isecok;  // исечок: само делот од записникот за точките во него
    const L = rez.linii;
    const paper = ise
      ? h("article", { class: "paper", "aria-label": "Дел од нацрт-записник" },
          h("header", {}, h("h1", {}, "ДЕЛ ОД НАЦРТ-ЗАПИСНИК"),
            h("span", {}, `од ${rez.meta.izvor}, одржана на ${fmtDate(rez.meta.datum)} година; исечок ${L[0].ts}–${L[L.length - 1].ts}`)))
      : h("article", { class: "paper", "aria-label": "Нацрт-записник" },
      h("header", {}, h("h1", {}, "НАЦРТ-ЗАПИСНИК"), h("span", {}, `од ${rez.meta.ime}, одржана на ${fmtDate(rez.meta.datum)} година`)),
      h("p", {}, "Седницата започна во ", timeField("pocetok", "Почеток на седницата"), " часот. На седницата присуствуваа ", attBtn, " советници.",
        rez.prisutni.ts ? [" ", tsBtn(rez.prisutni.ts, "присутни")] : null),
      iz.prisutni_iminja ? h("p", { class: "att-names" }, "Присутни: ", iz.prisutni_iminja.join(", "), ". Отсутни: ", absent && absent.length ? absent.join(", ") : "нема", ".") : null);

    if ((rez.diskusii || []).some((x) => x.n === 0))
      paper.append(h("section", {}, h("h2", {}, "Дискусија по дневниот ред"), discussion({ n: 0, ts: rez.linii[0] && rez.linii[0].ts })));

    if (assign.pre.length) {
      const sec = h("section", {}, h("h2", {}, "Гласања пред точките"));
      for (const i of assign.pre) {
        const v = vote(rez, iz, i);
        const opts = predmetOptions(rez);
        // сопствена листа наместо <select>: долгите наслови на точките се гледаат цели
        const sel = h("button", { type: "button", "data-need": `predmet-${i}`, class: "predmet" + (v.predmet ? "" : " empty"),
          "aria-haspopup": "listbox", "aria-label": `За што беше гласањето во ${v.ts}: ${v.predmet || "не е избрано"}` },
          h("span", {}, v.predmet || "Изберете за што беше гласањето…"), h("span", { class: "chev", "aria-hidden": "true" }));
        sel.addEventListener("click", () => popover(sel, (close) => {
          const pick = (val) => { close(); store.update((iz2) => setVote(iz2, i, { predmet: val })); };
          const all = v.predmet && !opts.includes(v.predmet) ? [...opts, v.predmet] : opts;
          return [h("h3", {}, `За што беше гласањето, ${v.ts}`),
            h("div", { class: "pick-list", role: "listbox", "aria-label": "За што беше гласањето" },
              ...all.map((o) => h("button", { type: "button", role: "option", class: "pick" + (v.predmet === o ? " on" : ""),
                "aria-selected": v.predmet === o ? "true" : "false", onClick: () => pick(o) }, o)),
              h("button", { type: "button", role: "option", class: "pick other", "aria-selected": "false",
                onClick: () => { close(); askPredmet(sel, i, v); } }, "Друго… (впишете сами)"))];
        }));
        sec.append(h("div", { class: "ui" }, sel), voteSentence(i));
      }
      paper.append(sec);
    }

    if (!ise) paper.append(h("section", {}, h("h2", { class: "center spaced" }, "Дневен ред"),
      h("ol", { class: "agenda" }, ...rez.tocki.map((t) => h("li", {}, t.naslov)))));

    for (const t of rez.tocki) {
      const sec = h("section", {}, h("h2", {}, `Точка ${t.n}. ${t.naslov}`));
      if (!t.ts) sec.append(h("div", { class: "gap-box" }, "Точката не е пронајдена во снимката. Напишете што беше решено."), discussion({ ...t, ts: null }));
      else sec.append(discussion(t));
      const vs = assign.perItem[t.n] || [];
      if (!vs.length) sec.append(h("p", { class: "no-vote" }, "Во снимката нема гласање по оваа точка."));
      for (const i of vs) sec.append(voteSentence(i));
      paper.append(sec);
    }
    if (!ise) paper.append(h("p", {}, "Седницата заврши во ", timeField("kraj", "Крај на седницата"), " часот."),
      h("div", { class: "sign" }, h("span", {}, "Записничар"), h("span", {}, "Претседател на Советот")));

    // краток преглед над листот: што е изградено и што уште треба, со преземање
    const red = redOpen().length, rest = openChecks().length - red;
    const bits = [plural(rez.glasanja.length, "гласање", "гласања"), plural(rez.tocki.length, "точка", "точки")];
    const sumBar = h("div", { class: "doc-sum" },
      fromBefore && hasChanges() ? h("p", { class: "from-before" }, "Ова се вашите промени од претходно, зачувани во овој прелистувач. ",
        h("button", { class: "sum-link", onClick: confirmReset }, "Почни од почеток")) : null,
      h("p", { class: "num" }, bits.join(" · "),
        red ? [" · ", h("button", { class: "sum-link must", onClick: () => setTab("checks") }, `${red} за пополнување`)] : null,
        rest ? [" · ", h("button", { class: "sum-link check", onClick: () => setTab("checks") }, `${rest} за проверка`)] : null,
        !red && !rest ? [" · ", h("span", { class: "done" }, "сè е проверено")] : null),
      h("button", { class: "btn btn-primary", onClick: openDownload }, icon("down", 18), "Преземи"));
    return h("div", { class: "pane desk" }, sumBar, paper,
      h("div", { class: "doc-tools" }, h("button", { class: "btn btn-ghost", onClick: confirmReset }, "Врати на почетно")));
  }

  function editAttendance() {
    const names = rez.sovetnici || [];
    const checked = new Set(store.izmeni.prisutni_iminja || names);
    dialog((close) => {
      const list = h("div", { class: "people", style: { maxHeight: "50vh", overflow: "auto" } });
      const paint = () => list.replaceChildren(...names.map((n) => h("label", { class: checked.has(n) ? "" : "off" },
        h("input", { type: "checkbox", checked: checked.has(n), onChange: (e) => { e.target.checked ? checked.add(n) : checked.delete(n); paint(); } }), n)));
      paint();
      return [h("div", { class: "dlg-head" }, h("h2", {}, "Присутни советници"), h("button", { class: "btn btn-ghost", onClick: close }, "Затвори")), list,
        h("button", { class: "btn btn-primary btn-lg", onClick: () => { store.update((iz) => { iz.prisutni = checked.size; iz.prisutni_iminja = names.filter((n) => checked.has(n)); iz.otsutni_iminja = names.filter((n) => !checked.has(n)); }); close(); } }, "Потврди")];
    }, { label: "Присутни советници" });
  }

  function confirmReset() {
    dialog((close) => [h("h2", {}, "Да се избришат сите ваши промени?"),
      h("p", {}, "Бројките, присутните, уредените дискусии и проверките за оваа седница ќе се вратат како што ги дала програмата. Ова може да се врати со „Врати“."),
      h("div", { class: "pop-actions" }, h("button", { class: "btn", onClick: close }, "Откажи"),
        h("button", { class: "btn btn-primary", onClick: () => { store.reset(); Object.keys(draft).forEach((k) => delete draft[k]); close(); toast("Промените се избришани", { label: "Врати", run: () => store.undo() }); } }, "Избриши ги промените"))],
    { label: "Врати на почетно" });
  }

  // ===== Транскрипт =====
  function paneLog() {
    const q = ui.query.trim().toLowerCase();
    const search = h("input", { type: "search", placeholder: "Пребарај во транскриптот", "aria-label": "Пребарај во транскриптот", value: ui.query });
    const lines = h("div", { class: "lines" });
    const paintLines = () => {
      const qq = ui.query.trim().toLowerCase();
      const rows = rez.linii.filter((l) => !qq || l.text.toLowerCase().includes(qq));
      lines.replaceChildren(...(rows.length ? rows.map(lineRow(qq)) : [h("p", { class: "empty-note" }, `Нема ред со „${ui.query}“.`)]));
    };
    search.addEventListener("input", () => { ui.query = search.value; paintLines(); });
    const follow = h("input", { type: "checkbox", checked: ui.follow, onChange: (e) => { ui.follow = e.target.checked; if (ui.follow) highlightLine(true); } });
    const nRej = rez.linii.reduce((a, l) => a + rejOf(l).length, 0);
    const showRej = h("input", { type: "checkbox", checked: ui.showRej, onChange: (e) => { ui.showRej = e.target.checked; paintLines(); } });
    const pane = h("div", { class: "pane" }, h("div", { class: "log" },
      h("div", { class: "log-tools" }, search, h("label", { class: "switch" }, follow, "Следи го видеото"),
        nRej ? h("label", { class: "switch" }, showRej, `Одбиени AI предлози (${nRej})`) : null), lines));
    pane.addEventListener("wheel", () => { if (ui.follow) { ui.follow = false; follow.checked = false; } }, { passive: true });
    pane.addEventListener("touchmove", () => { if (ui.follow) { ui.follow = false; follow.checked = false; } }, { passive: true });
    paintLines();
    void q;
    return pane;
  }
  const rejOf = (l) => (l.rejected || []).filter((r) => r.reason !== "додава зборови");
  function lineRow(q) {
    return (l) => {
      const p = h("p", {});
      let text = l.text;
      // поправките на AI се подвлечени (наслов: што пишувало Whisper)
      const marks = [];
      for (const a of l.accepted || []) {
        if (!a.new) continue;
        const at = text.indexOf(a.new);
        if (at >= 0) marks.push({ at, len: a.new.length, title: `Whisper: ${a.old || "(ништо)"}` });
      }
      marks.sort((x, y) => x.at - y.at);
      let pos = 0;
      for (const m of marks) {
        if (m.at < pos) continue;
        p.append(hl(text.slice(pos, m.at), q), h("span", { class: "fix", title: m.title, tabindex: "0" }, hl(text.slice(m.at, m.at + m.len), q)));
        pos = m.at + m.len;
      }
      p.append(hl(text.slice(pos), q));
      const rej = ui.showRej ? rejOf(l) : [];
      return h("div", { class: "line", "data-sec": tsSec(l.ts) }, tsBtn(l.ts),
        h("div", {}, p, ...rej.map((r) => h("span", { class: "rej-note" },
          r.new ? `AI предложи „${r.new}“ наместо „${r.old}“; одбиено од проверката во кодот, текстот останува како во снимката.`
                : `AI предложи бришење на „${r.old}“; одбиено од проверката во кодот, текстот останува како во снимката.`))));
    };
  }
  function hl(s, q) {
    if (!q) return s;
    const out = []; const low = s.toLowerCase(); let i = 0, k;
    while ((k = low.indexOf(q, i)) >= 0) { out.push(s.slice(i, k), h("mark", {}, s.slice(k, k + q.length))); i = k + q.length; }
    out.push(s.slice(i));
    return out;
  }
  function highlightLine(scroll) {
    const rows = [...main.querySelectorAll(".line")];
    let cur = null;
    for (const r of rows) if (Number(r.dataset.sec) <= ui.now + 0.5) cur = r;
    rows.forEach((r) => r.classList.toggle("cur", r === cur));
    if (cur && (scroll || ui.follow)) cur.scrollIntoView({ block: "center", behavior: scroll ? "auto" : "smooth" });
  }

  // ===== Преземање =====
  /** Што уште не е пополнето/одобрено во записникот. Финалниот записник не се презема додека ова не е празно. */
  function missing() {
    const iz = store.izmeni, out = [];
    const add = (text, need) => out.push({ text, need });
    const ise = !!rez.isecok;
    if (!ise && !iz.pocetok) add("Почеток на седницата (час)", "pocetok");
    if (!ise && presentCount(rez, iz) == null) add("Број на присутни советници", "prisutni");
    const disk = (n, ime) => {
      const d = (rez.diskusii || []).find((x) => x.n === n);
      if ((iz.diskusii || {})[String(n)] === undefined && (d || n > 0)) add(`${ime}: дискусијата не е одобрена`, `disk-${n}`);
    };
    if ((rez.diskusii || []).some((x) => x.n === 0)) disk(0, "Дискусија по дневниот ред");
    for (const i of assign.pre) {
      const v = vote(rez, iz, i);
      if (!v.predmet) add(`Гласање ${v.ts}: за што беше гласањето`, `predmet-${i}`);
      if (v.za == null) add(`Гласање ${v.ts}: бројот ЗА`, `za-${i}`);
    }
    for (const t of rez.tocki) {
      disk(t.n, `Точка ${t.n}`);
      for (const i of assign.perItem[t.n] || []) {
        const v = vote(rez, iz, i);
        if (v.za == null) add(`Точка ${t.n}, гласање ${v.ts}: бројот ЗА`, `za-${i}`);
      }
    }
    if (!ise && !iz.kraj) add("Крај на седницата (час)", "kraj");
    return out;
  }
  function goToNeed(need) {
    setTab("doc");
    const el = main.querySelector(`[data-need="${need}"], #need-${need}`);
    if (!el) return;
    el.scrollIntoView({ block: "center" });
    el.classList.add("need-flash");
    setTimeout(() => el.classList.remove("need-flash"), 1600);
    if (el.matches("input, select")) el.focus({ preventScroll: true });
  }

  function openDownload() {
    const miss = missing();
    dialog((close) => {
      const msg = h("div");
      const get = (finalno) => async (e) => {
        const b = e.currentTarget;
        b.disabled = true;
        msg.replaceChildren(h("p", { class: "q-sub" }, "Се подготвува документот…"));
        try { const name = await downloadDocx(id, store.izmeni, finalno, rez.isecok ? rez : null); close(); toast(`Преземено: ${name}`); }
        catch (err) { b.disabled = false; msg.replaceChildren(h("p", { class: "err-line" }, ERR_TEXT[err.message] || ERR_TEXT.server)); }
      };
      return [h("div", { class: "dlg-head" }, h("h2", {}, "Преземи записник"), h("button", { class: "btn btn-ghost", onClick: close }, "Затвори")),
        miss.length ? h("div", { class: "red-box", role: "alert" }, icon("warn", 22),
          h("div", {}, h("b", {}, miss.length === 1 ? "Финалниот записник е заклучен: остана 1 непополнето поле"
              : `Финалниот записник е заклучен: останаа ${miss.length} непополнети полиња`),
            h("ul", { class: "miss-list" }, ...miss.map((m) => h("li", {},
              h("button", { class: "miss-link", onClick: () => { close(); goToNeed(m.need); } }, m.text)))))) : null,
        h("button", { class: "dl-choice", onClick: get(false) }, h("b", {}, "Нацрт"),
          h("span", {}, miss.length ? "За работа: празните места се обележани со бои" : "Со бои на местата за проверка и ознаки за AI")),
        h("button", { class: "dl-choice final", disabled: miss.length > 0, onClick: get(true) }, h("b", {}, "Финален записник"),
          h("span", {}, miss.length ? "Се отклучува кога сè погоре ќе биде пополнето" : "Чист документ, без бои и ознаки")),
        msg];
    }, { label: "Преземи записник" });
  }

  // ---------- освежување ----------
  const repaint = (why) => {
    summary();
    paintHead();
    paintTape();
    paintTabs();
    paintPane(false);
    if (isPhone() && (why === "edit") ) toast("Зачувано", { label: "Врати", run: () => store.undo() });
  };
  const off = store.on(repaint);
  const onResize = () => { paintTape(); paintHead(); };
  window.addEventListener("resize", onResize);

  ui.tab = opts.tab || "doc";  // прво се гледа резултатот (записникот), проверките се на таб
  summary();
  paintHead();
  paintTabs();
  paintPane(true);
  requestAnimationFrame(() => { paintTape(); paintNow(); });

  return () => { off(); window.removeEventListener("resize", onResize); player.destroy(); document.querySelectorAll(".scrim, .popover, .pop-scrim").forEach((n) => n.remove()); };
}
