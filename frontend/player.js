// YouTube плеер (IFrame Player API). Се создава ЕДНАШ по работен простор; распоредот го менува само CSS,
// за iframe-от никогаш да не се преместува (би се вчитал одново).
import { h, secTs } from "./ui.js";

let apiPromise;
function loadApi() {
  if (window.YT && window.YT.Player) return Promise.resolve(window.YT);
  if (!apiPromise) {
    apiPromise = new Promise((resolve, reject) => {
      const prev = window.onYouTubeIframeAPIReady;
      window.onYouTubeIframeAPIReady = () => { prev && prev(); resolve(window.YT); };
      const s = document.createElement("script");
      s.src = "https://www.youtube.com/iframe_api";
      s.onerror = () => reject(new Error("yt"));
      document.head.append(s);
      setTimeout(() => reject(new Error("yt-timeout")), 12_000);
    });
  }
  return apiPromise;
}

/** box: празен елемент .player. Враќа {seek(sec), time(), destroy()}. offset = meta.video_start (исечоци). */
export function mountPlayer(box, videoId, offset = 0, onTime = () => {}) {
  const host = h("div", { id: "yt-" + Math.random().toString(36).slice(2) });
  const hint = h("span", { class: "tap-hint", hidden: true }, "Допрете го видеото за да се пушти");
  box.replaceChildren(host, hint);
  let player = null, ready = false, pending = null, timer = null, failed = false;

  const fallback = () => {
    failed = true;
    box.replaceChildren(h("div", { class: "player-fallback" },
      h("p", {}, "Видеото не може да се вчита овде."),
      h("a", { href: `https://www.youtube.com/watch?v=${videoId}`, target: "_blank", rel: "noopener" }, "Отвори го на YouTube")));
  };

  loadApi().then((YT) => {
    player = new YT.Player(host.id, {
      videoId,
      playerVars: { playsinline: 1, rel: 0, modestbranding: 1, start: Math.floor(offset) },
      events: {
        onReady: () => { ready = true; if (pending != null) { doSeek(pending); pending = null; } },
        onError: () => {},
      },
    });
    timer = setInterval(() => {
      if (ready && player.getCurrentTime) onTime(player.getCurrentTime() - offset);
    }, 300);
  }).catch(fallback);

  function doSeek(sec) {
    player.seekTo(offset + sec, true);
    player.playVideo();
    setTimeout(() => {
      const st = player.getPlayerState ? player.getPlayerState() : 1;
      hint.hidden = st === 1 || st === 3; // 1 = игра, 3 = се вчитува
      if (!hint.hidden) setTimeout(() => (hint.hidden = true), 4000);
    }, 1000);
  }

  return {
    seek(sec) {
      if (failed) { window.open(`https://www.youtube.com/watch?v=${videoId}&t=${Math.floor(offset + sec)}s`, "_blank", "noopener"); return; }
      if (ready) doSeek(sec); else pending = sec;
      onTime(sec);
    },
    nudge(d) { if (ready) { const t = player.getCurrentTime() + d; player.seekTo(Math.max(0, t), true); } },
    time() { return ready && player.getCurrentTime ? player.getCurrentTime() - offset : null; },
    label() { const t = this.time(); return t == null ? "" : secTs(t); },
    destroy() { clearInterval(timer); try { player && player.destroy(); } catch {} },
  };
}
