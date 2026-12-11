// Модел: гласања по точка, ефективни вредности (резултат + промени), проверки од знамињата, временска линија.
import { tsSec } from "./ui.js";

const RANK = { visoka: 0, sredna: 1, niska: 2 };

/** Индекси на гласањата по точка; останатите се „пред точките“. Ист ts може да има две гласања: се трошат по ред. */
export function assignVotes(rez) {
  const free = rez.glasanja.map((_, i) => i);
  const perItem = {};
  for (const t of rez.tocki) {
    perItem[t.n] = [];
    for (const ts of t.glasanja) {
      const k = free.findIndex((i) => rez.glasanja[i].ts === ts);
      if (k >= 0) perItem[t.n].push(free.splice(k, 1)[0]);
    }
  }
  return { pre: free, perItem };
}

/** Гласање со промените на записничарот. manual = кои полиња се рачно внесени. */
export function vote(rez, izmeni, i) {
  const g = rez.glasanja[i];
  const e = (izmeni.glasanja || {})[String(i)] || {};
  const pick = (f) => (e[f] !== undefined && e[f] !== null ? e[f] : g[f]);
  return {
    i, ts: g.ts, citat: g.citat,
    za: pick("za"), protiv: pick("protiv"), vozdrzani: pick("vozdrzani"), predmet: e.predmet || "",
    manual: new Set(["za", "protiv", "vozdrzani"].filter((f) => e[f] !== undefined && e[f] !== null)),
    original: g,
  };
}

export function setVote(izmeni, i, fields) {
  izmeni.glasanja = izmeni.glasanja || {};
  const cur = izmeni.glasanja[String(i)] || {};
  izmeni.glasanja[String(i)] = { ...cur, ...fields };
}

export const presentCount = (rez, izmeni) => (izmeni.prisutni != null ? izmeni.prisutni : rez.prisutni.broj);
export const totalCouncil = (rez) => rez.broj_sovetnici || (rez.sovetnici || []).length || null;

/** Индекс на гласање по ts (првото што одговара на условот). */
function voteIndexAt(rez, ts, cond = () => true, used = new Set()) {
  return rez.glasanja.findIndex((g, i) => g.ts === ts && !used.has(i) && cond(g));
}

/** Проверки од знамињата (без „Предлог од AI“). Присуството е прво. */
export function buildChecks(rez) {
  const out = [];
  const flags = rez.oznaki.filter((o) => o.tip !== "odbiena_popravka");
  const att = flags.filter((o) => o.tip === "prisutni_nepoznato" || o.tip === "otsutni");
  if (att.length) {
    const unknown = att.some((o) => o.tip === "prisutni_nepoznato");
    out.push({ key: "prisutni", kind: "attendance", vaznost: unknown ? "sredna" : "niska",
      ts: (att.find((o) => o.ts) || {}).ts || rez.prisutni.ts || null, flags: att });
  }
  const usedZa = new Set();
  for (const o of flags) {
    if (o.tip === "broj_ne_e_izgovoren") {
      const i = voteIndexAt(rez, o.ts, (g) => g.za == null, usedZa);
      if (i < 0) continue;
      usedZa.add(i);
      out.push({ key: `za:${i}`, kind: "za", vaznost: o.vaznost, ts: o.ts, vote: i, flag: o });
    } else if (o.tip === "nepoln_rezultat") {
      const used = new Set();
      const idx = (o.site_ts || [o.ts]).map((ts) => {
        const i = voteIndexAt(rez, ts, (g) => g.protiv == null || g.vozdrzani == null, used);
        if (i >= 0) used.add(i);
        return i;
      }).filter((i) => i >= 0);
      out.push({ key: "nema", kind: "nema", vaznost: o.vaznost, ts: o.ts, votes: idx, flag: o });
    } else if (o.tip === "zbir_ne_se_sovpaga") {
      out.push({ key: "zbir", kind: "sum", vaznost: o.vaznost, ts: o.ts, flag: o });
    } else if (o.tip === "tocka_ne_e_najdena" || o.tip === "tocka_bez_glasanje") {
      const n = Number((o.poraka.match(/Точка (\d+)/) || [])[1]);
      out.push({ key: `${o.tip}:${n}`, kind: "item", vaznost: o.vaznost, ts: o.ts, n, flag: o });
    } else if (!["prisutni_nepoznato", "otsutni"].includes(o.tip)) {
      // секое друго знаме (пр. „moguce_glasanje“, или ново во иднина): прикажи го, не го губи
      out.push({ key: `${o.tip}:${o.ts || ""}`, kind: "info", vaznost: o.vaznost, ts: o.ts, flag: o });
    }
  }
  return out.sort((a, b) => (a.kind === "attendance" ? -1 : b.kind === "attendance" ? 1 : 0)
    || RANK[a.vaznost] - RANK[b.vaznost] || (tsSec(a.ts) ?? 1e9) - (tsSec(b.ts) ?? 1e9));
}

/** Дали проверката е решена (од податоците или од потврда). */
export function isDone(c, rez, izmeni, status) {
  if (status[c.key] === "done") return true;
  if (c.kind === "za") return vote(rez, izmeni, c.vote).za != null;
  if (c.kind === "nema") return c.votes.every((i) => { const v = vote(rez, izmeni, i); return v.protiv != null && v.vozdrzani != null; });
  if (c.kind === "attendance") return izmeni.prisutni != null && Array.isArray(izmeni.otsutni_iminja);
  return false;
}

export function checkState(c, rez, izmeni, status) {
  if (isDone(c, rez, izmeni, status)) return "done";
  return status[c.key] === "skipped" ? "skipped" : "open";
}

/** Цитатот скратен околу „Констатирам…“. */
export function shortQuote(citat, phone) {
  const c = citat || "";
  const i = c.toLowerCase().lastIndexOf("констатир");
  const before = phone ? 40 : 90, after = phone ? 80 : 110;
  const s = i >= 0 ? c.slice(Math.max(0, i - before), i + after) : c.slice(-(before + after));
  return "„…" + s.trim().replace(/^\S*\s/, "") + "…“";
}

/** Граници на снимката (секунди) за лентата. */
export function bounds(rez) {
  const xs = [...rez.linii.map((l) => tsSec(l.ts)), ...rez.tocki.map((t) => tsSec(t.ts)), ...rez.glasanja.map((g) => tsSec(g.ts))]
    .filter((x) => x != null);
  const start = Math.min(...xs);
  const end = Math.max(...xs) + 30;
  return { start, end, len: Math.max(1, end - start) };
}

/** Каде сме во седницата: „Пред точките“, „Точка 2“, „Точка 2, гласање 00:39:09“. */
export function contextAt(rez, sec) {
  const items = rez.tocki.filter((t) => t.ts).map((t) => ({ ...t, s: tsSec(t.ts) }));
  let cur = null;
  for (const t of items) if (t.s <= sec) cur = t;
  const vote = rez.glasanja.filter((g) => { const s = tsSec(g.ts); return sec >= s && sec < s + 30; })
    .sort((a, b) => tsSec(b.ts) - tsSec(a.ts))[0];  // најблиското претходно гласање
  const where = cur ? `Точка ${cur.n}` : "Пред точките";
  return { where: vote ? `${where}, гласање ${vote.ts}` : where, item: cur ? cur.n : null };
}

export function predmetOptions(rez) {
  return [
    "Записник од претходната седница",
    "Дневен ред",
    "Дневен ред со дополнувањето",
    "Дополнување на дневниот ред",
    ...rez.tocki.map((t) => `Дополнување: точка ${t.n}, ${t.naslov.length > 60 ? t.naslov.slice(0, 58).trim() + "…" : t.naslov}`),
  ];
}

export function youtubeId(url) {
  try { const u = new URL(url); return u.searchParams.get("v") || u.pathname.split("/").pop(); } catch { return null; }
}
