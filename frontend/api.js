// Повици до серверот (ист извор). Бесплатниот Render може да се буди до една минута.

const TIMEOUT = 75_000;

async function req(path, opts = {}) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), opts.timeout || TIMEOUT);
  try {
    const r = await fetch(path, { ...opts, signal: ctl.signal });
    if (!r.ok) throw new Error(r.status === 404 ? "not-found" : "server");
    return r;
  } catch (e) {
    throw new Error(e.name === "AbortError" ? "timeout" : e.message === "not-found" ? "not-found" : "network");
  } finally {
    clearTimeout(t);
  }
}

export const getList = async () => (await req("/api/sednici")).json();
export const getSession = async (id) => (await req(`/api/sednici/${encodeURIComponent(id)}`)).json();

export async function downloadDocx(id, izmeni, finalno, rezultat = null) {
  const r = await req(`/api/sednici/${encodeURIComponent(id)}/docx`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(rezultat ? { izmeni, finalno, rezultat } : { izmeni, finalno }),
  });
  const cd = r.headers.get("Content-Disposition") || "";
  const m = cd.match(/filename\*=UTF-8''([^;]+)/i) || cd.match(/filename="?([^";]+)"?/i);
  const name = m ? decodeURIComponent(m[1]) : `zapisnik_${id}.docx`;
  const blob = await r.blob();
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
  return name;
}

/** „Прашај ја седницата“: {odgovor, izvori:[{ts, citat, video}], ai, pronajden}. Грешка -> Error со порака на македонски. */
export async function askSession(id, prasanje, istorija = []) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), 90_000);
  let r;
  try {
    r = await fetch(`/api/sednici/${encodeURIComponent(id)}/prasaj`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prasanje, istorija }), signal: ctl.signal });
  } catch (e) {
    throw new Error(e.name === "AbortError" ? ERR_TEXT.timeout : ERR_TEXT.network);
  } finally {
    clearTimeout(t);
  }
  if (!r.ok) {
    let msg = ERR_TEXT.server;
    try { const d = await r.json(); if (typeof d.detail === "string") msg = d.detail; } catch { /* нема тело */ }
    throw new Error(msg);
  }
  return r.json();
}

export const ERR_TEXT = {
  timeout: "Серверот не одговори навреме. Ако е првото отворање, обидете се пак за неколку секунди.",
  network: "Нема врска со серверот. Проверете ја интернет врската и обидете се повторно.",
  "not-found": "Оваа седница не постои.",
  server: "Нешто тргна наопаку на серверот. Обидете се повторно.",
};
