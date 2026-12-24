// up: the button and the screen that give any app a local model. One file, nothing else needed.
//
//   <script src="up.js"></script>
//   <up-button></up-button>      a small button that shows the state and opens the screen
//   <up-panel></up-panel>        the screen itself, to place in a page
//
//   element.bridge = { plan, status, install, start, stop, check, replace, later, skip }
//
// Each bridge function runs `up` with that word and gives back its last line, as text or as an object.
// `replace`, `later` and `skip` are given the id of a model, to pass on. `install`, `start` and `replace`
// should not wait for `up` to finish: the screen asks `status` for the news.
// Black on white, or white on black where the system is dark, with one lime section. To change that set
// --up-ground, --up-ink, --up-soft and --up-accent. The font is the page's own.
// The element sends "up-ready" with the status, base_url included, each time the model becomes ready.
(() => {
  const GB = 1e9;
  const WORDS_PER_TOKEN = 0.75;
  const BUSY = new Set(["downloading", "starting"]);
  const DAY = 24 * 60 * 60 * 1000;
  const PAUSE = [{ text: "Pause", act: "stop" }], TURN_OFF = { text: "Turn off", act: "stop" };
  const calm = matchMedia("(prefers-reduced-motion: reduce)");

  // --- words ---

  const gb = (bytes) => { const n = bytes / GB; return `${n >= 10 ? Math.round(n) : n.toFixed(1)} GB`; };
  const plain = (name) => name.replace(/\s*\(.*\)$/, "");
  const timeLeft = (seconds) => {
    if (!isFinite(seconds)) return "";
    if (seconds < 60) return "less than a minute left";
    const minutes = Math.round(seconds / 60);
    if (minutes < 90) return minutes === 1 ? "1 minute left" : `${minutes} minutes left`;
    return `${Math.round(minutes / 60)} hours left`;
  };
  const wordsPerSecond = (s) => Math.max(1, Math.round(s.tokens_per_sec * WORDS_PER_TOKEN));

  // A person needs to know what to do; the exact error stays one hover away.
  const friendly = (error) => /^Could not (download|get)/.test(error) ? "The download stopped. Check the internet and try again."
    : error.replace(/ \([^)]*-bit\)/g, "");

  // What is new under a model that is on: a better one on offer or on its way, or nothing.
  function news(s, offer, secondsLeft) {
    const up = s.upgrade || {};
    if (BUSY.has(up.state)) {
      const part = up.step === "model" && up.total_bytes ? `${Math.floor(100 * up.done_bytes / up.total_bytes)}%` : "";
      return { foot: [`Getting a better model${part && `: ${part}`}`, part && timeLeft(secondsLeft)].filter(Boolean).join(" · "), quiets: [TURN_OFF] };
    }
    const trouble = up.state === "failed" ? `${friendly(up.error)}${/[.!]$/.test(friendly(up.error)) ? "" : "."} ` : "";
    if (offer?.state !== "better") return trouble && { foot: `${trouble}You still have ${plain(s.name)}.`, quiets: [TURN_OFF] };
    const size = `${gb(offer.download_bytes)} to download`, at = offer.better_at ? `, better at ${offer.better_at}` : "";
    return {
      foot: trouble || `A better model is out: ${plain(offer.name)}${at}, ${size}${offer.enough_disk ? ". This one stays on until it is ready." : ", but the disk is too full."}`,
      button: offer.enough_disk && (trouble ? "Try again" : "Get it"), act: "replace",
      quiets: [{ text: "Not now", act: "later" }, { text: "Skip this one", act: "skip" }, TURN_OFF],
    };
  }

  // A model that is on. A resting one has given its memory back, and loads again at the next question.
  function on(s, here, more) {
    const name = plain(s.name || "The model");
    const now = s.asleep ? { tone: "rest", big: "Resting", line: "Its memory is free. It wakes when an app asks." }
      : { tone: "ready", rate: s.tokens_per_sec, big: String(wordsPerSecond(s)), line: "words a second" };
    const foot = s.slow ? `${name} is the best that runs on ${here}, but it will feel slow.` : `${name} is on, for every app on ${here}.`;
    return { fill: 1, foot, quiets: [TURN_OFF], ...now, ...more };
  }

  // What the screen says for a status. `fill` is how much of the ring is drawn; `act` is what the button does.
  function view(s, plan, secondsLeft, offer) {
    const here = plan?.machine?.apple === false ? "this computer" : "this Mac";
    const name = plan?.choice ? plain(plan.choice.name) : "The model";
    if (s.state === "downloading") {
      const part = s.total_bytes ? s.done_bytes / s.total_bytes : 0;
      if (s.step === "checking") return { tone: "busy", fill: part, big: "Checking", line: "Making sure every byte is right" };
      if (s.step === "engine") return { tone: "busy", fill: 0, big: "Setting up", line: "Getting the small parts first", quiets: PAUSE };
      return {
        tone: "busy", fill: part, big: `${Math.floor(part * 100)}%`,
        line: [`${gb(s.done_bytes)} of ${gb(s.total_bytes)}`, timeLeft(secondsLeft)].filter(Boolean).join(" · "),
        foot: "You can close this. It carries on by itself.", quiets: PAUSE,
      };
    }
    if (s.state === "starting") return { tone: "think", fill: 1, big: "Waking up", line: `Seeing how fast it runs on ${here}` };
    if (s.state === "ready") return on(s, here, news(s, offer, secondsLeft));
    if (s.state === "stopped") {
      return { tone: "off", fill: 1, big: "Off", line: s.why || "Turn it on when you need it", foot: s.name && plain(s.name), button: "Turn on", act: "start" };
    }
    if (s.state === "failed") return { tone: "warn", fill: 0, big: "Not yet", line: friendly(s.error), detail: s.error, button: "Try again", act: "install" };
    if (!plan) return { tone: "think", fill: 0, big: "", line: `Looking at ${here}` };
    if (plan.state === "failed") return { tone: "warn", fill: 0, big: "Not yet", line: friendly(plan.error), detail: plan.error, button: "Try again", act: "plan" };
    const need = plan.choice.download_bytes;
    if (!plan.enough_disk) {
      return { tone: "warn", fill: Math.min(1, plan.free_bytes / (need + 5 * GB)), big: gb(need + 5 * GB - plan.free_bytes),
        line: `more free space needed for ${name}`, button: "Check again", act: "plan" };
    }
    const begun = s.downloaded_bytes || 0;
    return {
      tone: "rest", fill: begun / (begun + need), big: name,
      line: begun ? `${gb(need)} still to come` : `${gb(need)} to download · ${gb(plan.free_bytes)} free`,
      foot: `The best model for your ${plan.machine.chip.replace("Apple ", "")}. ${plan.choice.vision ? "It reads words and pictures" : "It reads words"}, works offline, and what you ask it stays on ${here}.`,
      button: begun ? "Carry on" : "Get it", act: "install",
    };
  }

  // --- the mark: the Odokai ring in dots, which the download draws ---

  // The logo's own shape, in turns clockwise from the top: one small arc, with a hairline break at each end.
  const INNER = 43.5 / 52.5, ARC = 42.5 / 360, BREAK = 3.5 / 360, HOME = 4 / 360;
  const ROWS = 6, AROUND = 196;
  const wrap = (turn) => turn - Math.floor(turn);
  const dots = Array.from({ length: ROWS * AROUND }, (_, i) => {
    const row = i % ROWS, seed = wrap(Math.sin(i * 12.9898) * 43758.5453);
    const turn = wrap((Math.floor(i / ROWS) + (row % 2) / 2 + (seed - 0.5) * 0.3) / AROUND);
    return { r: INNER + (1 - INNER) * (row + 0.5) / ROWS, turn, seed };
  });

  class Mark {
    constructor(canvas) {
      this.canvas = canvas;
      this.pen = canvas.getContext("2d");
      this.lit = new Float32Array(dots.length);
      this.spark = new Float32Array(dots.length);
      this.fill = 0;
      this.arc = 0;          // how bright the green arc is
      this.spin = 0;
      this.goal = { tone: "think", fill: 0 };
      this.owed = 0;
      this.last = 0;
      this.frame = this.frame.bind(this);
    }

    show(goal) { this.goal = goal; if (calm.matches) this.settle(); }
    start() { this.on = true; this.last = 0; requestAnimationFrame(this.frame); }
    stop() { this.on = false; }

    // Held still for people who ask for less motion.
    settle() { this.fill = this.goal.fill; this.spin = 0; this.step(10); this.draw(0); }

    frame(now) {
      if (!this.on) return;
      requestAnimationFrame(this.frame);
      if (now - this.last < 30) return;                    // the graphics chip is busy with the model
      const dt = Math.min(0.1, (now - (this.last || now)) / 1000);
      this.last = now;
      if (calm.matches) { this.settle(); return; }
      this.fill += (this.goal.fill - this.fill) * Math.min(1, dt * 2.5);
      const turning = this.goal.tone === "think";
      if (turning) this.spin = wrap(this.spin + dt * 0.12);
      else if (this.spin) this.spin = this.spin > 0.998 ? 0 : this.spin + (1 - this.spin) * Math.min(1, dt * 2.5);   // on round to its place
      this.owed += (this.goal.rate || 0) * dt;             // one spark for each token, at its real speed
      for (; this.owed >= 1; this.owed--) this.spark[Math.floor(Math.random() * dots.length)] = 1;
      this.step(dt);
      this.draw(now / 1000);
    }

    // The arc leads the way round from beside its home, the ring filling in behind it, and lands there at 1.
    step(dt) {
      this.head = HOME + (ARC + BREAK) * (1 - this.fill) + this.fill;
      const ease = Math.min(1, dt * 6), begin = HOME + ARC + BREAK;
      this.arc += ({ warn: 0, off: 0.4 }[this.goal.tone] ?? 1) * ease - this.arc * ease;
      dots.forEach((d, i) => {
        const behind = wrap(d.turn - begin) < this.head - BREAK - begin;
        this.lit[i] += ((behind ? 1 : 0) - this.lit[i]) * ease;
        this.spark[i] *= Math.exp(-dt * 2.4);
      });
    }

    draw(t) {
      const { canvas, pen, arc } = this;
      const size = canvas.clientWidth, sharp = devicePixelRatio || 1;
      if (!size) return;
      if (canvas.width !== Math.round(size * sharp)) canvas.width = canvas.height = Math.round(size * sharp);
      const css = getComputedStyle(canvas);
      const ink = css.getPropertyValue("--own-ink"), accent = css.getPropertyValue("--own-accent");
      const mid = canvas.width / 2, reach = mid * 0.93, dot = canvas.width / 380 * 1.7;
      const full = this.goal.tone === "off" ? 0.3 : 0.92;
      pen.clearRect(0, 0, canvas.width, canvas.height);
      dots.forEach((d, i) => {
        const past = wrap(d.turn - this.head), green = past < ARC && arc > 0.02;
        const hairline = arc > 0.5 && (past > 1 - BREAK || (past >= ARC && past < ARC + BREAK));
        if (hairline) return;
        const wave = 0.5 + 0.5 * Math.sin(t * 1.25 + d.turn * 12 + d.seed * 2);
        const spark = this.spark[i];
        const front = this.goal.tone === "busy" && this.fill < 1 && green ? wrap(past) / ARC : 0;
        pen.globalAlpha = green ? arc : 0.13 + 0.05 * wave + this.lit[i] * (full - 0.13) * (this.goal.rate ? 0.5 + 0.1 * wave + 0.4 * spark : 1);
        pen.fillStyle = green ? accent : ink;
        const out = reach * (d.r + 0.05 * spark + 0.035 * front * d.seed * (1 + wave));
        const angle = 2 * Math.PI * (d.turn + this.spin);
        pen.beginPath();
        pen.arc(mid + Math.sin(angle) * out, mid - Math.cos(angle) * out, dot * (0.72 + 0.28 * d.seed + 0.9 * spark), 0, 7);
        pen.fill();
      });
      pen.globalAlpha = 1;
    }
  }

  // --- talking to up ---

  const read = (answer) => typeof answer === "string" ? JSON.parse(answer.trim().split("\n").pop()) : answer;

  // One watcher for each bridge, so a button and its screen ask once between them.
  class Watch extends EventTarget {
    constructor(bridge) {
      super();
      this.bridge = bridge;
      this.status = null;
      this.plan = null;
      this.seen = [];
      this.users = 0;
    }

    join() { if (this.users++ === 0) this.look(); }
    leave() { if (--this.users === 0) clearTimeout(this.timer); }

    async look() {
      clearTimeout(this.timer);
      const turn = this.turn = (this.turn || 0) + 1;
      let status = this.status;
      try {
        status = read(await this.bridge.status());
        if (status.state === "ready") this.getOffer(status); else if (!this.plan) this.getPlan();
      } catch (e) {
        status = { state: "failed", error: `up did not answer: ${e.message || e}` };
      }
      if (turn !== this.turn) return;
      this.take(status);
      if (this.users > 0) this.timer = setTimeout(() => this.look(), BUSY.has(this.work.state) || this.expecting ? 600 : 4000);
    }

    take(status) {
      const was = this.status;
      this.status = status;
      const work = this.work;
      if (work.state === "downloading" && work.step === "model") {
        const now = performance.now();
        this.seen = this.seen.filter((s) => now - s.at < 20000 && s.done <= work.done_bytes);
        this.seen.push({ at: now, done: work.done_bytes });
      } else {
        this.seen = [];
      }
      if (this.expecting && BUSY.has(work.state)) this.expecting = false;
      this.dispatchEvent(new Event("change"));
      if (status.state === "ready" && (was?.state !== "ready" || was.base_url !== status.base_url)) this.dispatchEvent(new Event("ready"));
    }

    // The download or start to follow: a better model's, while the one there is stays on.
    get work() { return this.status.upgrade?.state ? this.status.upgrade : this.status; }

    get secondsLeft() {
      const first = this.seen[0], last = this.seen[this.seen.length - 1];
      if (this.seen.length < 4 || last.done <= first.done) return Infinity;
      return (this.work.total_bytes - last.done) / ((last.done - first.done) / ((last.at - first.at) / 1000));
    }

    get view() { return view(this.status || { state: "" }, this.plan, this.secondsLeft, this.offer); }

    async getPlan() {
      if (this.planning) return;
      this.planning = true;
      try { this.plan = read(await this.bridge.plan()); } catch (e) { this.plan = { state: "failed", error: String(e.message || e) }; }
      this.planning = false;
      this.dispatchEvent(new Event("change"));
    }

    // Asked once a day, and again when a replacement ends. No answer, such as when offline, is no offer.
    async getOffer(status) {
      const upgrade = status.upgrade?.state || "";
      if (BUSY.has(upgrade) || (this.asked && Date.now() - this.asked < DAY && this.after === upgrade)) return;
      this.asked = Date.now();
      this.after = upgrade;
      try { this.offer = read(await this.bridge.check()); } catch { this.offer = null; }
      this.dispatchEvent(new Event("change"));
    }

    // The answer to an offer. The model there is stays on whatever it is.
    async answer(what) {
      const { model } = this.offer;
      this.offer = null;
      this.after = null;
      this.expecting = what === "replace";
      setTimeout(() => { this.expecting = false; }, 8000);
      this.dispatchEvent(new Event("change"));
      try { await this.bridge[what](model); } catch (e) { this.take({ ...this.status, upgrade: { state: "failed", error: String(e.message || e) } }); }
      this.look();
    }

    async act(what) {
      if (["replace", "later", "skip"].includes(what)) return this.answer(what);
      if (what === "plan") { this.plan = null; this.dispatchEvent(new Event("change")); return this.getPlan(); }
      if (what === "stop") { this.plan = null; }          // what is left to download has changed
      else {
        this.expecting = true;
        setTimeout(() => { this.expecting = false; }, 8000);
        this.take({ state: what === "start" ? "starting" : "downloading", step: "engine", done_bytes: 0, total_bytes: 0 });
      }
      try { await this.bridge[what](); } catch (e) { this.take({ state: "failed", error: String(e.message || e) }); return; }
      this.look();
    }
  }

  const watches = new WeakMap();
  const watchOf = (bridge) => {
    if (!watches.has(bridge)) watches.set(bridge, new Watch(bridge));
    return watches.get(bridge);
  };

  const COLOURS = `
    :host { --own-ink: var(--up-ink, #000); --own-soft: var(--up-soft, #6b6b6b); --own-ground: var(--up-ground, #fff); --own-accent: var(--up-accent, #32cd32); }
    @media (prefers-color-scheme: dark) {
      :host { --own-ink: var(--up-ink, #fff); --own-soft: var(--up-soft, #949494); --own-ground: var(--up-ground, #000); }
    }
    :host { letter-spacing: normal; }
    button { font: inherit; border: 0; background: none; color: inherit; cursor: pointer; }
    button:focus-visible { outline: 2px solid var(--own-ink); outline-offset: 3px; }`;

  // Shared by both elements: set `bridge` before or after the element is on the page.
  class Element extends HTMLElement {
    set bridge(bridge) { this.disconnect(); this.own = bridge; if (this.isConnected) this.connect(); }
    get bridge() { return this.own; }

    connect() {
      if (!this.own || this.watch) return;
      this.watch = watchOf(this.own);
      this.heard = () => this.paint(this.watch.view);
      this.told = () => this.dispatchEvent(new CustomEvent("up-ready", { detail: this.watch.status, bubbles: true, composed: true }));
      this.watch.addEventListener("change", this.heard);
      this.watch.addEventListener("ready", this.told);
      this.watch.join();
      this.heard();
    }

    disconnect() {
      if (!this.watch) return;
      this.watch.removeEventListener("change", this.heard);
      this.watch.removeEventListener("ready", this.told);
      this.watch.leave();
      this.watch = null;
    }

    connectedCallback() { this.connect(); }
    disconnectedCallback() { this.disconnect(); }
  }

  // --- the screen ---

  class Panel extends Element {
    constructor() {
      super();
      const root = this.attachShadow({ mode: "open" });
      root.innerHTML = `<style>${COLOURS}
        :host { display: grid; justify-items: center; align-content: center; gap: 26px; color: var(--own-ink); text-align: center;
          font-size: 13px; line-height: 1.5; -webkit-font-smoothing: antialiased; }
        .mark { position: relative; width: min(100%, 380px); aspect-ratio: 1; container-type: inline-size; }
        canvas { position: absolute; inset: 0; width: 100%; height: 100%; }
        .words { position: absolute; inset: 14%; display: grid; place-content: center; justify-items: center; gap: 6px; }
        .big { font-size: 13cqw; font-weight: 300; letter-spacing: -.025em; line-height: 1.05; font-variant-numeric: tabular-nums; }
        .big.name { font-size: 11.5cqw; font-weight: 300; }
        .big.count { font-size: 25cqw; font-weight: 200; }
        .line { color: var(--own-soft); max-width: 30ch; text-wrap: balance; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
        .below { display: grid; justify-items: center; align-content: start; gap: 14px; min-height: 104px; }
        .go { background: var(--own-ink); color: var(--own-ground); font-weight: 600; font-size: 14px; padding: 10px 26px; border-radius: 999px;
          transition: transform 160ms cubic-bezier(.22, 1, .36, 1), opacity 160ms; }
        .go:hover { opacity: .86; } .go:active { transform: scale(.97); }
        .foot { color: var(--own-soft); max-width: 40ch; margin: 0; text-wrap: balance; }
        .quiets { display: flex; flex-wrap: wrap; justify-content: center; gap: 4px; }
        .quiet { color: var(--own-soft); padding: 4px 10px; border-radius: 6px; } .quiet:hover { color: var(--own-ink); }
        .quiet:only-child { color: var(--own-ink); font-weight: 600; font-size: 14px; padding: 9px 25px; border-radius: 999px;
          box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--own-ink) 30%, transparent); }
        .quiet:only-child:hover { box-shadow: inset 0 0 0 1px var(--own-ink); }
        [hidden] { display: none; }
      </style>
      <div class="mark"><canvas aria-hidden="true"></canvas>
        <div class="words" role="status"><div class="big"></div><div class="line"></div></div></div>
      <div class="below"><button class="go"></button><p class="foot"></p><div class="quiets"></div></div>`;
      const find = (name) => root.querySelector(`.${name}`);
      this.parts = { big: find("big"), line: find("line"), go: find("go"), foot: find("foot"), quiets: find("quiets") };
      this.mark = new Mark(root.querySelector("canvas"));
      this.parts.go.onclick = () => this.watch.act(this.shown.act);
      this.sight = new IntersectionObserver(([e]) => e.isIntersecting ? this.mark.start() : this.mark.stop());
    }

    connectedCallback() { super.connectedCallback(); this.sight.observe(this); }
    disconnectedCallback() { super.disconnectedCallback(); this.sight.disconnect(); this.mark.stop(); }

    paint(v) {
      const { big, line, go, foot, quiets } = this.parts;
      this.shown = v;
      this.setAttribute("tone", v.tone);
      const put = (part, text) => { part.hidden = !text; if (part.textContent !== (text || "")) part.textContent = text || ""; };
      put(big, v.big); put(line, v.line); put(go, v.button); put(foot, v.foot); this.offerQuiets(quiets, v.quiets || []);
      line.title = v.detail || "";
      big.classList.toggle("name", v.act === "install" && v.tone === "rest");
      big.classList.toggle("count", Boolean(v.rate));
      this.mark.show(v);
    }

    // The small buttons, made again only when they change, so one never moves under a finger.
    offerQuiets(row, quiets) {
      const words = quiets.map((q) => q.text).join();
      if (row.dataset.words === words) return;
      row.dataset.words = words;
      row.replaceChildren(...quiets.map(({ text, act }) => {
        const button = Object.assign(document.createElement("button"), { className: "quiet", textContent: text });
        button.onclick = () => this.watch.act(act);
        return button;
      }));
    }
  }

  // --- the button ---

  class Button extends Element {
    constructor() {
      super();
      const root = this.attachShadow({ mode: "open" });
      root.innerHTML = `<style>${COLOURS}
        :host { display: inline-block; }
        .open { display: inline-flex; align-items: center; gap: 8px; color: var(--own-soft); padding: 5px 10px; border-radius: 999px;
          font-variant-numeric: tabular-nums; transition: color 160ms; }
        .open:hover { color: var(--own-ink); }
        svg { width: 13px; height: 13px; transform: rotate(-90deg); }
        circle { fill: none; stroke-width: 2.5; stroke: currentColor; opacity: .3; }
        .part { stroke: var(--own-ink); opacity: 1; transition: stroke-dashoffset 500ms; }
        .arc { stroke: var(--own-accent); opacity: 1; stroke-dasharray: 11.8 100; transform-origin: 8px 8px; transition: transform 500ms, opacity 500ms; }
        :host([tone="off"]) .arc { opacity: .4; }
        :host([tone="warn"]) .arc { opacity: 0; }
        dialog { border: 0; padding: 36px 40px 22px; width: min(460px, calc(100vw - 32px)); max-height: calc(100vh - 32px); border-radius: 20px;
          background: var(--own-ground); color: var(--own-ink); box-shadow: 0 0 0 .5px color-mix(in srgb, var(--own-ink) 18%, transparent), 0 30px 90px rgba(0, 0, 0, .45); }
        dialog::backdrop { background: color-mix(in srgb, var(--own-ground) 62%, transparent); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px); }
        dialog[open] { animation: rise 320ms cubic-bezier(.22, 1, .36, 1); }
        @keyframes rise { from { opacity: 0; transform: translateY(10px) scale(.985); } }
        @media (prefers-reduced-motion: reduce) { dialog[open] { animation: none; } }
        .shut { position: absolute; top: 12px; right: 14px; width: 28px; height: 28px; border-radius: 50%; color: var(--own-soft); font-size: 17px; line-height: 1; }
        .shut:hover { color: var(--own-ink); }
      </style>
      <button class="open" aria-haspopup="dialog"><svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6"/>
        <circle class="part" cx="8" cy="8" r="6" pathLength="100" stroke-dasharray="100" stroke-dashoffset="100"/>
        <circle class="arc" cx="8" cy="8" r="6" pathLength="100"/></svg><span></span></button>
      <dialog aria-label="Local model"><button class="shut" aria-label="Close">×</button></dialog>`;
      this.label = root.querySelector("span");
      this.progress = root.querySelector(".part");
      this.arc = root.querySelector(".arc");
      this.dialog = root.querySelector("dialog");
      root.querySelector(".open").onclick = () => this.open();
      root.querySelector(".shut").onclick = () => this.dialog.close();
      this.dialog.onclick = (e) => { if (e.target === this.dialog) this.dialog.close(); };
      this.dialog.onkeydown = (e) => e.stopPropagation();   // the page behind may have shortcuts
      this.dialog.onclose = () => this.dialog.querySelector("up-panel")?.remove();
    }

    open() {
      if (this.dialog.open) return;
      const panel = document.createElement("up-panel");
      panel.bridge = this.bridge;
      this.dialog.append(panel);
      this.dialog.showModal();
    }

    paint(v) {
      const s = this.watch.status?.state || "";
      this.setAttribute("tone", v.tone);
      this.label.textContent = s === "ready" ? (this.watch.offer?.state === "better" ? "Better model out" : "Local model on") : s === "stopped" ? "Local model off"
        : BUSY.has(s) ? `Local model · ${v.big.toLowerCase()}` : "Get a local model";
      this.progress.style.strokeDashoffset = 100 - 100 * (s === "stopped" ? 0 : v.fill);
      this.arc.style.transform = `rotate(${(v.fill % 1) * 360}deg)`;
    }
  }

  customElements.define("up-panel", Panel);
  customElements.define("up-button", Button);
})();
