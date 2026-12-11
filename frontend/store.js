// Промените на записничарот: САМО во меморијата на страницата (ништо не се зачувува; по освежување/рестарт сè е од почеток), по седница. Со враќање назад.
//   zapisnichar:izmeni:<id>    -> izmeni (се праќа на серверот при преземање)
//   zapisnichar:proverki:<id>  -> {status: {<клуч>: "done"|"skipped"}, summary: {total, open}}

const K_IZM = (id) => `zapisnichar:izmeni:${id}`;
const K_PRO = (id) => `zapisnichar:proverki:${id}`;

const MEM = new Map();

function read(key, fallback) {
  return MEM.has(key) ? JSON.parse(MEM.get(key)) : fallback;
}
function write(key, value) {
  MEM.set(key, JSON.stringify(value)); return true;
}

export function summaryOf(id) {
  return read(K_PRO(id), {}).summary || null;
}

export function createStore(id) {
  let izmeni = read(K_IZM(id), {});
  let pro = read(K_PRO(id), {});
  pro.status = pro.status || {};
  const history = [];
  const subs = new Set();
  const emit = (why) => subs.forEach((f) => f(why));
  const persist = () => write(K_IZM(id), izmeni) & write(K_PRO(id), pro);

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
