// Промените на записничарот, по седница, со враќање назад. Седниците: во прелистувачот (localStorage),
// остануваат по освежување („Врати на почетно“ ги брише). Исечоците: само во меморија (секое пуштање е ново).
//   zapisnichar:izmeni:<id>    -> izmeni (се праќа на серверот при преземање)
//   zapisnichar:proverki:<id>  -> {status: {<клуч>: "done"|"skipped"}, summary: {total, open}}

const K_IZM = (id) => `zapisnichar:izmeni:${id}`;
const K_PRO = (id) => `zapisnichar:proverki:${id}`;

const MEM = new Map();

function read(key, fallback, trajno = true) {
  try {
    const v = trajno ? localStorage.getItem(key) : MEM.get(key);
    return v ? JSON.parse(v) : fallback;
  } catch { return fallback; }
}
function write(key, value, trajno = true) {
  const s = JSON.stringify(value);
  if (!trajno) { MEM.set(key, s); return true; }
  try { localStorage.setItem(key, s); return true; } catch { MEM.set(key, s); return false; }
}

export function summaryOf(id) {
  return read(K_PRO(id), {}).summary || null;
}

export function createStore(id, { trajno = true } = {}) {
  let izmeni = read(K_IZM(id), {}, trajno);
  let pro = read(K_PRO(id), {}, trajno);
  pro.status = pro.status || {};
  const history = [];
  const subs = new Set();
  const emit = (why) => subs.forEach((f) => f(why));
  const persist = () => write(K_IZM(id), izmeni, trajno) & write(K_PRO(id), pro, trajno);

  return {
    get izmeni() { return izmeni; },
    get status() { return pro.status; },
    canUndo: () => history.length > 0,
    on(f) { subs.add(f); return () => subs.delete(f); },
    /** fn(izmeni, status) менува на место; се памти за враќање назад. */
    update(fn, why = "edit") {
      history.push(JSON.stringify({ izmeni, status: pro.status }));
      if (history.length > 40) history.shift();
      fn(izmeni, pro.status);
      const ok = persist();
      emit(why);
      return ok;
    },
    undo() {
      const prev = history.pop();
      if (!prev) return;
      const p = JSON.parse(prev);
      izmeni = p.izmeni;
      pro.status = p.status;
      persist();
      emit("undo");
    },
    reset() {
      history.push(JSON.stringify({ izmeni, status: pro.status }));
      izmeni = {};
      pro.status = {};
      persist();
      emit("reset");
    },
    setSummary(total, open) {
      const s = pro.summary || {};
      if (s.total === total && s.open === open) return;
      pro.summary = { total, open };
      persist();
    },
  };
}
