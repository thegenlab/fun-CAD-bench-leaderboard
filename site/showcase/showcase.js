// Case comparison on the leaderboard page: the same task, the passing design next to failing ones,
// rendered with three.js. Every part is translucent; the parts the evaluation blames are red.
// Data: showcase/showcase.json (built by scripts/showcase/build.py), meshes showcase/glb/*.glb,
// motion showcase/anim/*.json (body poses of the evaluated trial).
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const ROOT = document.getElementById("cases");
if (ROOT) start();
clips();

// Tasks view: a small looping clip of one passing design per task (scripts/showcase/clips.py), a larger one when the
// row is opened. The table is redrawn by the page script; the clips are put back after each redraw.
function clips() {
  const table = document.getElementById("matrix");
  if (!table) return;
  const BASE = (document.getElementById("cases") || table).getAttribute("data-base") || "showcase/";
  const CAP = {
    en: (name, s) => "Passing design by " + name + ", moving as in its evaluated trial (" + s + " s, looped).",
    zh: (name, s) => "通过设计来自 " + name + "，播放的是它在评测中的运动（" + s + " 秒试验，循环）。",
  };
  const lang = () => (document.documentElement.lang || "en").startsWith("zh") ? "zh" : "en";
  Promise.all([fetch(BASE + "clips.json").then((r) => r.json()), fetch(BASE + "showcase.json").then((r) => r.json())])
    .then(([index, show]) => {
      const names = {}; for (const e of show.entries) names[e.key] = e.name;
      const decorate = () => {
        table.querySelectorAll("tr.row[data-task]").forEach((tr) => {
          const id = tr.getAttribute("data-task"), c = index[id], cell = tr.querySelector("td.name");
          if (!cell || cell.querySelector(".clip-s")) return;
          const img = document.createElement(c ? "img" : "span");
          img.className = "clip-s";
          if (c) { img.src = BASE + c.small; img.loading = "lazy"; img.alt = ""; img.width = 72; img.height = 54; }
          cell.prepend(img);
          const more = document.getElementById("tp-" + id);
          if (c && more && !more.querySelector(".clip-b")) {
            const td = more.querySelector("td[colspan]");
            const fig = document.createElement("figure");
            fig.className = "clip-b";
            fig.innerHTML = '<img loading="lazy" alt="" width="320" height="240" src="' + BASE + c.big + '"><figcaption class="muted small"></figcaption>';
            fig.querySelector("figcaption").textContent = CAP[lang()](names[c.entry] || c.entry, c.trial_s);
            td.prepend(fig);
          }
        });
      };
      decorate();
      new MutationObserver(decorate).observe(table, { childList: true, subtree: true });
    }).catch(() => {});
}

function start() {
  const BASE = ROOT.getAttribute("data-base") || "showcase/";
  const TXT = {
    en: {
      h: "Where the models differ",
      sub: "Same task, side by side. The parts the evaluation blames for the failure are red; X-ray draws every part translucent, Solid shows the design as built. Drag a view to turn the whole row.",
      view: "View", xray: "X-ray", solid: "Solid",
      models: "Models", add: "+ Model", cases: "Cases", more: "More cases",
      task: "Task", only: "Only {name} passed", passedBy: "{n} of {m} passed",
      pass: "Passed", fail: "Not passed", none: "No design",
      play: "Play motion", pause: "Pause", reset: "Reset view",
      legendRed: "blamed part", legendGlass: "rest of the design",
      loading: "Loading…", noWebgl: "3D view needs WebGL.",
      tsec: "t = {t} s", heur: "estimated",
      src: "Failure reasons come from re-running the official evaluator (funcadbench eval) on each delivered design and binding.",
    },
    zh: {
      h: "模型差在哪",
      sub: "同一道题横向对比。评测判定出问题的零件标成红色；X 光视角让所有零件半透明，实体视角显示设计本来的样子。拖动任一视图，整行一起转。",
      view: "视角", xray: "X 光", solid: "实体",
      models: "模型", add: "+ 模型", cases: "题目", more: "更多题目",
      task: "第 {id} 题", only: "只有 {name} 通过", passedBy: "{m} 个模型中 {n} 个通过",
      pass: "通过", fail: "未通过", none: "没有设计",
      play: "播放运动", pause: "暂停", reset: "重置视角",
      legendRed: "出问题的零件", legendGlass: "设计其余部分",
      loading: "加载中…", noWebgl: "3D 视图需要 WebGL。",
      tsec: "t = {t} 秒", heur: "推断",
      src: "失败原因来自对每个交付设计和绑定重跑官方评测程序（funcadbench eval）。",
    },
  };
  const lang = () => (document.documentElement.lang || "en").startsWith("zh") ? "zh" : "en";
  const t = (k, vars) => (TXT[lang()][k] || k).replace(/\{(\w+)\}/g, (_, v) => (vars && vars[v] != null ? vars[v] : ""));
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  let DATA = null;
  let selected = [];        // entry keys, in display order (passing reference first)
  let shownCases = [];      // task ids
  const loader = new GLTFLoader();
  const glbCache = new Map();
  const animCache = new Map();
  const views = [];         // {el, row, scene, camera, controls, design, root, bodies, anim, fit}
  const rows = new Map();   // task id -> {dir, dist, playing, phase, views:[]}
  let dirty = true;
  const MODE_KEY = "funcadbench.caseView";
  let mode = "xray";        // "xray": every part translucent; "solid": the design's own colours, opaque
  try { if (localStorage.getItem(MODE_KEY) === "solid") mode = "solid"; } catch (e) { /* storage blocked */ }

  // ---------- renderer: one canvas behind the page, one scissor box per view ----------
  const canvas = document.createElement("canvas");
  canvas.className = "cases-canvas";
  document.body.appendChild(canvas);
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  } catch (e) {
    ROOT.insertAdjacentHTML("beforeend", '<p class="muted">' + esc(t("noWebgl")) + "</p>");
    return;
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setScissorTest(true);
  renderer.setClearColor(0x000000, 0);
  if ("outputColorSpace" in renderer) renderer.outputColorSpace = THREE.SRGBColorSpace;

  const dark = () => window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  const RED = new THREE.Color("#e5484d");

  fetch(BASE + "showcase.json").then((r) => r.json()).then((d) => {
    DATA = d;
    selected = d.default_entries.slice();
    shownCases = d.cases.filter((c) => c.default).map((c) => c.task);
    ROOT.classList.toggle("solid", mode === "solid");
    renderChrome();
    renderRows();
  }).catch(() => { ROOT.hidden = true; });

  new MutationObserver(() => { if (DATA) { renderChrome(); relabel(); } })
    .observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });

  function entry(key) { return DATA.entries.find((e) => e.key === key); }
  function caseOf(task) { return DATA.cases.find((c) => c.task === task); }

  // ---------- chrome: heading, model chips, case chips ----------
  function renderChrome() {
    const head = ROOT.querySelector(".cases-head");
    head.innerHTML =
      "<div><h2>" + esc(t("h")) + '</h2><p class="muted">' + esc(t("sub")) + "</p></div>" +
      '<div class="cases-legend"><span class="sw sw-red"></span>' + esc(t("legendRed")) +
      '<span class="sw sw-glass"></span>' + esc(t("legendGlass")) + "</div>";
    const src = ROOT.querySelector(".cases-src"); if (src) src.textContent = t("src");
    const pick = ROOT.querySelector(".cases-pick");
    const chip = (on, label, attrs, title) =>
      '<button type="button" class="chip' + (on ? " on" : "") + '" aria-pressed="' + on + '" ' + attrs +
      (title ? ' title="' + esc(title) + '"' : "") + ">" + label + "</button>";
    let html = '<div class="pick-row"><span class="pick-label">' + esc(t("cases")) + "</span>";
    for (const c of DATA.cases) {
      const on = shownCases.includes(c.task);
      html += chip(on, esc(caseTitle(c)), 'data-case="' + c.task + '"');
    }
    html += '</div><div class="pick-row"><span class="pick-label">' + esc(t("models")) + "</span>";
    for (const e of DATA.entries) {
      const on = selected.includes(e.key);
      html += chip(on, '<i class="dot" style="background:' + e.color + '"></i>' + esc(e.name) +
        ' <span class="muted">' + e.passed + "/" + DATA.task_count + "</span>", 'data-entry="' + e.key + '"');
    }
    html += '</div><div class="pick-row"><span class="pick-label">' + esc(t("view")) + "</span>";
    for (const m of ["xray", "solid"]) html += chip(mode === m, esc(t(m)), 'data-mode="' + m + '"');
    html += "</div>";
    pick.innerHTML = html;
    pick.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => {
      mode = b.getAttribute("data-mode");
      try { localStorage.setItem(MODE_KEY, mode); } catch (e) { /* storage blocked */ }
      ROOT.classList.toggle("solid", mode === "solid");
      renderChrome();
      for (const v of views) if (v.root) applyMode(v);
      dirty = true;
    }));
    pick.querySelectorAll("[data-entry]").forEach((b) => b.addEventListener("click", () => {
      const k = b.getAttribute("data-entry");
      if (selected.includes(k)) { if (selected.length > 1) selected = selected.filter((x) => x !== k); }
      else selected.push(k);
      selected = DATA.entries.map((e) => e.key).filter((x) => selected.includes(x));
      const ref = DATA.reference;
      if (selected.includes(ref)) selected = [ref].concat(selected.filter((x) => x !== ref));
      renderChrome(); renderRows();
    }));
    pick.querySelectorAll("[data-case]").forEach((b) => b.addEventListener("click", () => {
      const k = +b.getAttribute("data-case");
      if (shownCases.includes(k)) { if (shownCases.length > 1) shownCases = shownCases.filter((x) => x !== k); }
      else shownCases.push(k);
      shownCases = DATA.cases.map((c) => c.task).filter((x) => shownCases.includes(x));
      renderChrome(); renderRows();
    }));
  }

  function caseTitle(c) {
    return (lang() === "zh" ? "第 " + c.task + " 题 " + c.name_zh : "Task " + c.task + " · " + c.name);
  }

  // ---------- rows and views ----------
  function renderRows() {
    for (const v of views) { v.controls.dispose(); lazy.unobserve(v.el); }
    views.length = 0;
    const host = ROOT.querySelector(".cases-rows");
    host.innerHTML = "";
    for (const task of shownCases) {
      const c = caseOf(task);
      const old = rows.get(task);
      const row = { task, dir: old ? old.dir : new THREE.Vector3(1, -1.25, 0.85).normalize(), dist: old ? old.dist : 2.6,
                    playing: false, phase: 0, last: 0, views: [] };
      rows.set(task, row);
      const el = document.createElement("div");
      el.className = "case-row";
      el.innerHTML =
        '<div class="case-title"><h3></h3><span class="muted case-stat"></span>' +
        '<span class="case-tools"><button type="button" class="btn-play"></button>' +
        '<input type="range" class="scrub" min="0" max="1000" value="0" aria-label="time">' +
        '<button type="button" class="btn-reset"></button></span></div>' +
        '<div class="case-grid"></div>';
      host.appendChild(el);
      row.el = el;
      const grid = el.querySelector(".case-grid");
      grid.style.setProperty("--n", Math.min(selected.length, 4));
      for (const key of selected) {
        const d = (DATA.designs[task] || {})[key] || { status: "missing" };
        const cell = document.createElement("figure");
        cell.className = "case-cell " + d.status;
        cell.innerHTML = '<div class="v3d" tabindex="0"><span class="v3d-msg muted"></span><span class="v3d-t muted"></span><span class="v3d-ring" hidden></span></div>' +
          "<figcaption></figcaption>";
        grid.appendChild(cell);
        const view = { key, task, row, cell, el: cell.querySelector(".v3d"), design: d };
        row.views.push(view);
        if (d.glb) setupView(view);
        else view.el.querySelector(".v3d-msg").textContent = t("none");
      }
      el.querySelector(".btn-play").addEventListener("click", () => {
        row.playing = !row.playing;
        if (row.playing && row.phase >= 1) row.phase = 0;
        row.last = performance.now();
        relabelRow(row); dirty = true;
      });
      el.querySelector(".scrub").addEventListener("input", (ev) => {
        row.playing = false; row.phase = ev.target.value / 1000; applyPhase(row); relabelRow(row); dirty = true;
      });
      el.querySelector(".btn-reset").addEventListener("click", () => {
        row.dir.set(1, -1.25, 0.85).normalize(); row.dist = 2.6; syncRow(row, null); dirty = true;
      });
      void c;
    }
    relabel();
    dirty = true;
  }

  function relabel() { for (const row of rows.values()) if (row.el && row.el.isConnected) relabelRow(row); }

  function relabelRow(row) {
    const c = caseOf(row.task);
    const passers = DATA.entries.filter((e) => ((DATA.designs[row.task] || {})[e.key] || {}).status === "passed");
    row.el.querySelector("h3").textContent = caseTitle(c);
    row.el.querySelector(".case-stat").textContent = passers.length === 1
      ? t("only", { name: passers[0].name }) + " · " + t("passedBy", { n: c.passed, m: DATA.entries.length })
      : t("passedBy", { n: c.passed, m: DATA.entries.length });
    const anyAnim = row.views.some((v) => v.design.anim);
    const play = row.el.querySelector(".btn-play");
    play.hidden = !anyAnim; row.el.querySelector(".scrub").hidden = !anyAnim;
    play.textContent = row.playing ? "❚❚ " + t("pause") : "▶ " + t("play");
    row.el.querySelector(".scrub").value = Math.round(row.phase * 1000);
    row.el.querySelector(".btn-reset").textContent = t("reset");
    for (const v of row.views) {
      const e = entry(v.key), d = v.design;
      const badge = d.status === "passed" ? '<b class="b-pass">' + esc(t("pass")) + "</b>"
        : d.status === "missing" ? '<b class="b-none">' + esc(t("none")) + "</b>"
        : '<b class="b-fail">' + esc(t("fail")) + "</b>";
      const msg = d[lang() === "zh" ? "msg_zh" : "msg_en"] || "";
      v.cell.querySelector("figcaption").innerHTML =
        '<div class="cap-top"><i class="dot" style="background:' + e.color + '"></i><span class="cap-name">' + esc(e.name) +
        "</span>" + badge + "</div>" + (msg ? '<p class="cap-msg">' + esc(msg) +
        (d.heuristic ? ' <span class="muted">(' + esc(t("heur")) + ")</span>" : "") + "</p>" : "");
      if (!v.ready && v.started && d.glb) v.el.querySelector(".v3d-msg").textContent = t("loading");
      updateTimeLabel(v);
    }
  }

  function setupView(v) {
    v.scene = new THREE.Scene();
    v.camera = new THREE.PerspectiveCamera(30, 4 / 3, 0.1, 1e6);
    const up = new THREE.Vector3().fromArray(v.design.up || [0, 0, 1]).normalize();
    v.camera.up.copy(up);
    v.q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 0, 1), up);
    v.qi = v.q.clone().invert();
    v.scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8f99, 2.2));
    const sun = new THREE.DirectionalLight(0xffffff, 1.6); sun.position.set(1, -1, 2); v.scene.add(sun);
    const sun2 = new THREE.DirectionalLight(0xffffff, 0.6); sun2.position.set(-1, 1.5, -0.5); v.scene.add(sun2);
    v.controls = new OrbitControls(v.camera, v.el);
    v.controls.enablePan = false;
    v.controls.enableDamping = false;
    v.controls.addEventListener("change", () => {
      if (v.syncing) return;
      const off = v.camera.position.clone().sub(v.controls.target);
      v.row.dist = off.length() / v.fit.r;
      v.row.dir.copy(off.normalize().applyQuaternion(v.qi));
      syncRow(v.row, v); dirty = true;
    });
    views.push(v);
    // fetch the mesh only when the view comes near the screen: the block sits below the table
    v.el.querySelector(".v3d-msg").textContent = "";
    lazy.observe(v.el);
    v.start = () => load(v.design.glb).then((gltf) => {
      v.root = gltf.scene.clone(true);
      styleModel(v);
      v.scene.add(v.root);
      v.root.updateMatrixWorld(true);
      const all = new THREE.Box3().setFromObject(v.root);
      const moving = new THREE.Box3();
      for (const [id, b] of v.bodies) if (!(v.design.fixed || []).includes(id)) moving.expandByObject(b.node);
      let box = all;
      if (!moving.isEmpty()) {
        const sa = all.getSize(new THREE.Vector3()).length(), sm = moving.getSize(new THREE.Vector3()).length();
        if (sa > 1.8 * sm) box = moving.clone().expandByScalar(sm * 0.08);
        // a floor or table far larger than the mechanism: fade it further (and keep it see-through when solid)
        for (const id of v.design.fixed || []) {
          const b = v.bodies.get(id); if (!b) continue;
          if (new THREE.Box3().setFromObject(b.node).getSize(new THREE.Vector3()).length() > 1.8 * sm)
            b.node.traverse((o) => {
              const m = o.isMesh && o.userData.mats; if (!m || m.hit) return;
              m.xray.opacity = 0.05;
              Object.assign(m.solid, { transparent: true, opacity: 0.35, depthWrite: false });
            });
        }
      }
      applyMode(v);
      const sphere = box.getBoundingSphere(new THREE.Sphere());
      v.fit = { c: sphere.center, r: sphere.radius || 1 };
      v.camera.near = v.fit.r / 100; v.camera.far = v.fit.r * 100; v.camera.updateProjectionMatrix();
      v.controls.target.copy(v.fit.c);
      v.controls.minDistance = v.fit.r * 0.8; v.controls.maxDistance = v.fit.r * 8;
      syncOne(v);
      v.ready = true;
      v.el.querySelector(".v3d-msg").textContent = "";
      if (v.design.anim) loadAnim(v.design.anim).then((a) => { v.anim = prepAnim(v, a); applyPhase(v.row); dirty = true; });
      dirty = true;
    }).catch(() => { v.el.querySelector(".v3d-msg").textContent = "×"; });
  }

  const lazy = new IntersectionObserver((items) => {
    for (const it of items) {
      if (!it.isIntersecting) continue;
      lazy.unobserve(it.target);
      const v = views.find((x) => x.el === it.target);
      if (v && v.start && !v.started) { v.started = true; v.el.querySelector(".v3d-msg").textContent = t("loading"); v.start(); }
    }
  }, { rootMargin: "400px 0px" });

  function load(url) {
    if (!glbCache.has(url)) glbCache.set(url, new Promise((ok, no) => loader.load(BASE + url, ok, undefined, no)));
    return glbCache.get(url);
  }
  function loadAnim(url) {
    if (!animCache.has(url)) animCache.set(url, fetch(BASE + url).then((r) => r.json()));
    return animCache.get(url);
  }

  // Blame: [{body, solids?}] — solids are 1-based indices inside the body's STEP (the evaluator's solid_N).
  function styleModel(v) {
    const blame = new Map();
    for (const b of v.design.red || []) blame.set(b.body, b.solids && b.solids.length ? new Set(b.solids) : null);
    const isDark = dark();
    const edgeGlass = new THREE.LineBasicMaterial({ color: isDark ? 0xc8ccd2 : 0x4a525c, transparent: true, opacity: isDark ? 0.3 : 0.38, depthWrite: false });
    const edgeRed = new THREE.LineBasicMaterial({ color: 0x8a1116, transparent: true, opacity: 0.7 });
    v.bodies = new Map();
    v.redMeshes = [];
    v.root.traverse((o) => {
      if (!o.isMesh || o.userData.ghost) return;
      if (!o.geometry.getAttribute("normal")) o.geometry.computeVertexNormals();
      const [body, solid] = o.name.split("#");
      const sol = solid ? +solid : 0;
      const hit = blame.has(body) && (blame.get(body) === null || blame.get(body).has(sol));
      // the design's own colour: step2glb writes one colour per solid as COLOR_0 (sRGB)
      const glass = o.material && o.material.color ? o.material.color.clone() : new THREE.Color(0.7, 0.7, 0.7);
      const ca = o.geometry.getAttribute("color");
      const src = glass.clone();
      if (ca) src.setRGB(ca.getX(0), ca.getY(0), ca.getZ(0), THREE.SRGBColorSpace);
      const m = { hit };
      if (hit) {
        v.redMeshes.push(o);
        m.xray = new THREE.MeshStandardMaterial({ color: RED, emissive: new THREE.Color("#4a0a0d"), roughness: 0.55, metalness: 0.05,
                                                  transparent: true, opacity: 0.94, side: THREE.DoubleSide });
        m.solid = new THREE.MeshStandardMaterial({ color: RED, emissive: new THREE.Color("#4a0a0d"), roughness: 0.5, metalness: 0.05,
                                                   side: THREE.DoubleSide });
        // when solid, a blamed part hidden behind others still shows through faintly
        const ghost = new THREE.Mesh(o.geometry, new THREE.MeshBasicMaterial({ color: RED, transparent: true, opacity: 0.3,
                                                                                depthTest: false, depthWrite: false }));
        ghost.renderOrder = 4; ghost.userData.ghost = true; o.add(ghost);
        m.order = { xray: 2, solid: 0 };
      } else {
        const tint = glass.clone().lerp(new THREE.Color(isDark ? 0x8d96a1 : 0xc3ccd6), isDark ? 0.6 : 0.7);
        m.xray = new THREE.MeshLambertMaterial({ color: tint, transparent: true, opacity: isDark ? 0.13 : 0.16,
                                                 depthWrite: false, side: THREE.DoubleSide });
        m.solid = new THREE.MeshStandardMaterial({ color: src, roughness: 0.55, metalness: 0.1, side: THREE.DoubleSide });
        m.order = { xray: 1, solid: 0 };
      }
      o.userData.mats = m;
      const edges = new THREE.LineSegments(new THREE.EdgesGeometry(o.geometry, 28), hit ? edgeRed : edgeGlass);
      edges.userData.mats = { xray: hit ? edgeRed : edgeGlass,
                              solid: hit ? edgeRed : new THREE.LineBasicMaterial({ color: src.clone().multiplyScalar(0.45), transparent: true, opacity: 0.55 }),
                              order: { xray: hit ? 3 : 1, solid: 0 } };
      o.add(edges);
    });
    // body nodes are the parents of the solid meshes; remember their rest matrices for motion
    v.root.traverse((o) => {
      if (!o.isMesh && o.name && !o.name.includes("#") && o.children.some((c) => c.isMesh && c.name.startsWith(o.name + "#")))
        v.bodies.set(o.name, { node: o, rest: o.matrix.clone() });
    });
  }

  // X-ray or solid: swap each mesh's material and draw order; the ghost of a blamed part shows only when solid
  function applyMode(v) {
    v.root.traverse((o) => {
      if (o.userData.ghost) { o.visible = mode === "solid"; return; }
      const m = o.userData.mats; if (!m) return;
      o.material = m[mode]; o.renderOrder = m.order[mode];
    });
  }

  // anim: {bodies:[ids], t:[...], f:[[px,py,pz,qw,qx,qy,qz]*bodies per frame] (metres, world), mark: time of failure or null}
  function prepAnim(v, a) {
    const n = a.bodies.length;
    const inv0 = [];
    for (let i = 0; i < n; i++) inv0.push(poseMatrix(a.f[0], i).invert());
    return { a, n, inv0, dur: a.t[a.t.length - 1] - a.t[0], t0: a.t[0], full: a.full || a.t[a.t.length - 1] };
  }
  function poseMatrix(frame, i) {
    const o = i * 7;
    const m = new THREE.Matrix4();
    m.compose(new THREE.Vector3(frame[o] * 1000, frame[o + 1] * 1000, frame[o + 2] * 1000),
              new THREE.Quaternion(frame[o + 4], frame[o + 5], frame[o + 6], frame[o + 3]), new THREE.Vector3(1, 1, 1));
    return m;
  }

  // phase in [0,1] of the row's longest planned trial; a trial that stopped early holds its last frame.
  function applyPhase(row) {
    const longest = Math.max(1e-9, ...row.views.filter((v) => v.anim).map((v) => v.anim.full));
    for (const v of row.views) {
      if (!v.anim || !v.root) continue;
      const time = v.anim.t0 + row.phase * longest;
      const ts = v.anim.a.t;
      let k = 0;
      while (k + 1 < ts.length && ts[k + 1] <= time) k++;
      const k2 = Math.min(k + 1, ts.length - 1);
      const w = k2 === k ? 0 : Math.min(1, Math.max(0, (time - ts[k]) / (ts[k2] - ts[k])));
      v.curT = Math.min(time, ts[ts.length - 1]);
      const follow = new THREE.Vector3(); let movers = 0;
      for (let i = 0; i < v.anim.n; i++) {
        const b = v.bodies.get(v.anim.a.bodies[i]);
        if (!b) continue;
        const ma = poseMatrix(v.anim.a.f[k], i), mb = poseMatrix(v.anim.a.f[k2], i);
        const pa = new THREE.Vector3(), qa = new THREE.Quaternion(), sa = new THREE.Vector3();
        const pb = new THREE.Vector3(), qb = new THREE.Quaternion(), sb = new THREE.Vector3();
        ma.decompose(pa, qa, sa); mb.decompose(pb, qb, sb);
        pa.lerp(pb, w); qa.slerp(qb, w);
        if (!(v.design.fixed || []).includes(v.anim.a.bodies[i])) {
          const o = i * 7, f0 = v.anim.a.f[0];
          follow.add(pa.clone().sub(new THREE.Vector3(f0[o] * 1000, f0[o + 1] * 1000, f0[o + 2] * 1000))); movers++;
        }
        const m = new THREE.Matrix4().compose(pa, qa, sa).multiply(v.anim.inv0[i]).multiply(b.rest);
        b.node.matrixAutoUpdate = false; b.node.matrix.copy(m); b.node.matrixWorldNeedsUpdate = true;
      }
      v.follow = movers ? follow.divideScalar(movers) : null;
      syncOne(v);
      updateTimeLabel(v);
    }
  }

  function updateTimeLabel(v) {
    const lab = v.el && v.el.querySelector(".v3d-t");
    if (!lab) return;
    lab.textContent = v.anim && v.curT != null ? t("tsec", { t: (v.curT - v.anim.t0).toFixed(2) }) +
      (v.anim.a.mark != null && v.curT >= v.anim.a.mark - 1e-9 ? " ⚠" : "") : "";
  }

  // a ring around the blamed parts on screen, so that a small red solid is still found at a glance
  const _box = new THREE.Box3(), _p = new THREE.Vector3();
  function placeRing(v, rect) {
    const ring = v.el.querySelector(".v3d-ring");
    if (!v.redMeshes || !v.redMeshes.length) { ring.hidden = true; return; }
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const m of v.redMeshes) {
      _box.setFromObject(m);
      for (let i = 0; i < 8; i++) {
        _p.set(i & 1 ? _box.max.x : _box.min.x, i & 2 ? _box.max.y : _box.min.y, i & 4 ? _box.max.z : _box.min.z).project(v.camera);
        const sx = (_p.x + 1) / 2 * rect.width, sy = (1 - _p.y) / 2 * rect.height;
        x0 = Math.min(x0, sx); x1 = Math.max(x1, sx); y0 = Math.min(y0, sy); y1 = Math.max(y1, sy);
      }
    }
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, rad = Math.max(16, Math.hypot(x1 - x0, y1 - y0) / 2 + 8);
    if (rad > Math.min(rect.width, rect.height) * 0.42) { ring.hidden = true; return; }
    ring.hidden = false;
    ring.style.left = (cx - rad) + "px"; ring.style.top = (cy - rad) + "px";
    ring.style.width = ring.style.height = (2 * rad) + "px";
  }

  function syncOne(v) {
    if (!v.fit) return;
    v.syncing = true;
    const c = v.follow ? v.fit.c.clone().add(v.follow) : v.fit.c;
    v.controls.target.copy(c);
    v.camera.position.copy(c).addScaledVector(v.row.dir.clone().applyQuaternion(v.q), v.row.dist * v.fit.r);
    v.camera.lookAt(c);
    v.controls.update();
    v.syncing = false;
  }
  function syncRow(row, except) { for (const v of row.views) if (v !== except && v.fit) syncOne(v); }

  // ---------- frame loop ----------
  function frame(now) {
    requestAnimationFrame(frame);
    for (const row of rows.values()) {
      if (!row.playing) continue;
      const longest = Math.max(1e-9, ...row.views.filter((v) => v.anim).map((v) => v.anim.full));
      row.phase += (now - row.last) / 1000 / Math.max(longest * 1.0, 2.5);   // real time, at least 2.5 s
      row.last = now;
      if (row.phase >= 1) { row.phase = 1; row.playing = false; relabelRow(row); }
      applyPhase(row);
      row.el.querySelector(".scrub").value = Math.round(row.phase * 1000);
      dirty = true;
    }
    if (!dirty) return;
    dirty = false;
    const w = window.innerWidth, h = window.innerHeight;
    if (canvas.width !== Math.floor(w * renderer.getPixelRatio()) || canvas.height !== Math.floor(h * renderer.getPixelRatio()))
      renderer.setSize(w, h, false);
    renderer.setScissor(0, 0, w, h); renderer.setViewport(0, 0, w, h); renderer.clear();
    for (const v of views) {
      if (!v.ready || !v.el.isConnected) continue;
      const r = v.el.getBoundingClientRect();
      if (r.bottom < 0 || r.top > h || r.right < 0 || r.left > w || r.width < 2) continue;
      const y = h - r.bottom;
      renderer.setViewport(r.left, y, r.width, r.height);
      renderer.setScissor(r.left, y, r.width, r.height);
      if (Math.abs(v.camera.aspect - r.width / r.height) > 1e-3) { v.camera.aspect = r.width / r.height; v.camera.updateProjectionMatrix(); }
      renderer.render(v.scene, v.camera);
      placeRing(v, r);
    }
  }
  requestAnimationFrame(frame);
  const poke = () => { dirty = true; };
  window.addEventListener("scroll", poke, { passive: true });
  window.addEventListener("resize", poke);
  window.addEventListener("hashchange", () => setTimeout(poke, 30));
  if (window.matchMedia) window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    for (const v of views) if (v.root) { v.scene.remove(v.root); v.root = null; v.ready = false; }
    renderRows();
  });
  new ResizeObserver(poke).observe(ROOT);
}
