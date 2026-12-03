/*
 * Mode « formation » du viewer (03/12/2026, Fakhrielddine Bader, Florent Autrusseau).
 *
 * Une vue 3D (ou deux côte à côte), en lecture seule : une annotation d'expert, anonyme, pour former des non-experts à
 * la segmentation des blebs (depuis le 03/12/2026 après-midi, l'application n'envoie qu'une vue par cas). On peut tourner (clic gauche), zoomer (molette ou clic milieu) et
 * déplacer (clic droit) ; rien ne peut être modifié : aucun pinceau, aucune gomme. La seule valeur renvoyée à Python
 * est la navigation : {nav: -1 | 1, t} quand on clique « Cas précédent » / « Cas suivant ».
 * Plein écran : bouton en haut à droite, ou double-clic dans la fenêtre (un second double-clic en sort).
 *
 * args (envoyés par app_mpr.py) :
 *   mode = "formation", scene_id, height, classes : [{id, name, color}],
 *   case_title, case_text : en-tête du cas (« Cas commun 3 / 20 » — explication), has_prev, has_next,
 *   panes : [ {title, subtitle, dims, spacing, labels_gz} | null, ... ]  (1 ou 2 vues ; null : colonne sans cas ;
 *           title vide : rien n'est affiché à la place du nom de l'expert),
 *   sync  : true pour un cas commun (même patient vu par les deux experts, même grille) : tourner, zoomer ou déplacer
 *           une vue fait le même geste dans l'autre ; false pour deux cas différents.
 *
 * Utilise MPR (mpr_core.js), createTrackball, loadLibs, ST et $ (index.html).
 */
"use strict";

const Formation = (() => {
  let F = null;                                   // état de la scène affichée
  let normalHeight = 720;                         // hauteur hors plein écran (la dernière reçue)
  const STYLE = `
    #formation { display: flex; flex-direction: column; width: 100%; background: #000; color: #eee; }
    #formation .fbar { display: flex; flex-wrap: wrap; align-items: center; gap: 14px; padding: 6px 10px; background: #1c1c1e; font-size: 13px; }
    #formation .fbar label { display: flex; align-items: center; gap: 5px; cursor: pointer; }
    #formation .fbar .sw { width: 12px; height: 12px; border-radius: 2px; display: inline-block; }
    #formation .fbar button { background: #3a3a3e; color: #eee; border: 1px solid #666; border-radius: 4px; padding: 3px 9px; cursor: pointer; }
    #formation .fhint { color: #9ab; font-size: 12px; }
    #formation .fsync { margin-left: auto; font-size: 12px; padding: 2px 8px; border-radius: 10px; }
    #formation .fsync.on { background: #1e4d2b; color: #b9f6ca; }
    #formation .fsync.off { background: #3a3a3e; color: #bbb; }
    #formation .fcols { flex: 1; display: grid; grid-template-columns: 1fr 1fr; gap: 3px; min-height: 0; background: #333; }
    #formation .fcol { position: relative; display: flex; flex-direction: column; background: #000; min-width: 0; min-height: 0; }
    #formation .fhead { padding: 5px 9px; background: #151517; font-size: 13px; }
    #formation .fhead b { color: #ffd24d; font-size: 14px; }
    #formation .fhead span { color: #bbb; }
    #formation .fhead b + span { margin-left: 8px; }
    #formation .fview { position: relative; flex: 1; min-height: 0; overflow: hidden; }
    #formation .fview canvas { position: absolute; inset: 0; width: 100%; height: 100%; outline: none; }
    #formation .fempty { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; color: #888; }
    #formation .fcase { display: flex; align-items: center; gap: 8px; padding: 7px 10px; background: #26262a; font-size: 14px; }
    #formation .fcase b { color: #fff; white-space: nowrap; }
    #formation .fcase span { color: #ccc; }
    #formation .fcase button, #formation .fnav button { background: #3a3a3e; color: #eee; border: 1px solid #666; border-radius: 4px; padding: 4px 12px; cursor: pointer; font-size: 13px; }
    #formation .fcase button { margin-left: auto; white-space: nowrap; }
    #formation .fnav { display: flex; justify-content: center; gap: 12px; padding: 7px; background: #1c1c1e; }
    #formation .fnav button { min-width: 150px; }
    #formation button:disabled { opacity: 0.4; cursor: default; }
    #formation:fullscreen { width: 100vw; height: 100vh !important; }
  `;
  const GROUPS = [                                // cases « Afficher » : communes aux deux vues
    { key: "art", name: "Artères", test: (lab) => lab === 1 },
    { key: "anv", name: "Anévrisme", test: (lab) => lab === 2 },
    { key: "bleb", name: "Blebs", test: (lab) => lab >= 3 },
  ];

  function ensureStyle() {
    if (document.getElementById("formationStyle")) return;
    const s = document.createElement("style"); s.id = "formationStyle"; s.textContent = STYLE; document.head.appendChild(s);
  }
  const hexToRgb = (h) => [parseInt(h.slice(1, 3), 16) / 255, parseInt(h.slice(3, 5), 16) / 255, parseInt(h.slice(5, 7), 16) / 255];

  async function render(args) {
    if (F) F.teardown();
    F = null;
    ensureStyle();
    $("wrap").style.display = "none";
    const H = args.height || 720;
    normalHeight = H;
    ST.height(H);
    let root = $("formation");
    if (!root) {
      root = document.createElement("div"); root.id = "formation"; document.body.appendChild(root);
      // Plein écran : le cadre garde sa taille, la fenêtre de formation occupe l'écran ; changer de cas n'en sort pas
      // (seul le contenu de #formation est remplacé).
      document.addEventListener("fullscreenchange", () => {
        const full = document.fullscreenElement === root;
        root.style.height = full ? "100vh" : normalHeight + "px";
        const b = $("fFull"); if (b) b.textContent = full ? "✕ Quitter le plein écran" : "⛶ Plein écran";
      });
      root.addEventListener("dblclick", (ev) => {
        if (ev.target.closest("button, input, label")) return;      // double-clic sur un bouton ou une case : rien
        toggleFull(root);
      });
    }
    root.style.height = document.fullscreenElement === root ? "100vh" : H + "px";
    const colors = {};
    for (const c of args.classes || []) colors[c.id] = { hex: c.color, name: c.name };
    const nPanes = Math.max(1, Math.min(2, (args.panes || []).length || 1));
    const sync = !!args.sync && nPanes === 2;
    const full = document.fullscreenElement === root;
    root.innerHTML = `
      <div class="fcase"><b id="fCaseT"></b><span id="fCaseD"></span>
        <button id="fFull" title="Double-clic dans la fenêtre : plein écran / taille normale">${full ? "✕ Quitter le plein écran" : "⛶ Plein écran"}</button></div>
      <div class="fbar">
        <span>Afficher :</span>
        ${GROUPS.map((g) => `<label><input type="checkbox" data-g="${g.key}" checked> ${g.name}</label>`).join("")}
        <button id="fHome">Réinitialiser les vues</button>
        <span class="fhint">Clic gauche : tourner · molette : zoomer · clic droit : déplacer</span>
        ${nPanes === 2 ? `<span class="fsync ${sync ? "on" : "off"}" id="fSync">${sync ? "Vues synchronisées" : "Vues indépendantes"}</span>` : ""}
      </div>
      <div class="fcols" style="grid-template-columns: repeat(${nPanes}, 1fr)">
        ${[...Array(nPanes).keys()].map((k) => `<div class="fcol"><div class="fhead" id="fHead${k}"></div><div class="fview" id="fView${k}"></div></div>`).join("")}
      </div>
      <div class="fnav"><button id="fPrev">◀ Cas précédent</button><button id="fNext">Cas suivant ▶</button></div>`;
    $("fCaseT").textContent = args.case_title || "";
    $("fCaseD").textContent = args.case_text ? "— " + args.case_text : "";
    $("fPrev").disabled = !args.has_prev; $("fNext").disabled = !args.has_next;
    const visible = { art: true, anv: true, bleb: true };
    const cleanups = [];
    const on = (el, ev, fn, opt) => { el.addEventListener(ev, fn, opt); cleanups.push(() => el.removeEventListener(ev, fn, opt)); };
    const panes = Array(nPanes).fill(null);
    F = {
      sceneId: args.scene_id, sync, panes, visible,
      teardown() {
        cleanups.forEach((f) => f());
        for (const p of panes) if (p) { p.controls.dispose(); if (p.mesh) p.mesh.geometry.dispose(); p.renderer.dispose(); p.renderer.domElement.remove(); }
      },
    };
    const state = F;
    on($("fFull"), "click", () => toggleFull(root));
    const nav = (d) => {                          // un clic = un envoi ; les boutons attendent le cas suivant
      $("fPrev").disabled = $("fNext").disabled = true;
      ST.value({ nav: d, t: Date.now() + Math.random() });
    };
    on($("fPrev"), "click", () => nav(-1));
    on($("fNext"), "click", () => nav(1));

    try { await loadLibs(); } catch (e) {
      root.querySelector(".fcols").innerHTML = '<div class="fempty">three.js est introuvable : la vue 3D ne peut pas être affichée.</div>';
      return;
    }
    if (state !== F) return;                      // une autre scène est arrivée pendant le chargement

    const draw = (p) => { if (p && !p.pending) { p.pending = true; requestAnimationFrame(() => { p.pending = false; p.renderer.render(p.scene, p.camera); }); } };
    // Synchronisation : la caméra de l'autre vue reçoit la même position et la même orientation, comptées depuis le
    // centre de chaque volume (identiques pour un cas commun, recadré sur la même grille). Pas de boucle : seule une
    // action de l'utilisateur appelle moved().
    const moved = (k) => {
      const a = panes[k];
      draw(a);
      const b = nPanes === 2 ? panes[1 - k] : null;
      if (!sync || !a || !b) return;
      b.camera.position.copy(a.camera.position).sub(a.center).add(b.center);
      b.controls.target.copy(a.controls.target).sub(a.center).add(b.center);
      b.camera.up.copy(a.camera.up);
      b.camera.quaternion.copy(a.camera.quaternion);
      draw(b);
    };

    for (let k = 0; k < nPanes; k++) {
      const d = (args.panes || [])[k], head = $("fHead" + k), host = $("fView" + k);
      if (!d) { head.innerHTML = "<b>—</b>"; host.innerHTML = '<div class="fempty">Pas de cas dans cette colonne.</div>'; continue; }
      head.innerHTML = d.title ? "<b></b><span></span>" : "<span></span>";
      if (d.title) head.querySelector("b").textContent = d.title;
      head.querySelector("span").textContent = d.subtitle || "";
      const labels = await MPR.gunzip(d.labels_gz);
      if (state !== F) return;
      const [nx, ny, nz] = d.dims, [sx, sy, sz] = d.spacing;
      if (labels.length !== nx * ny * nz) { host.innerHTML = '<div class="fempty">Volume incohérent.</div>'; continue; }
      const scene = new THREE.Scene(); scene.background = new THREE.Color(0x111111);
      const center = new THREE.Vector3((nx * sx) / 2, (ny * sy) / 2, (nz * sz) / 2), diag = Math.hypot(nx * sx, ny * sy, nz * sz);
      const camera = new THREE.PerspectiveCamera(40, 1, diag / 1000, diag * 30);
      camera.up.set(0, 0, 1);
      scene.add(camera); camera.add(new THREE.PointLight(0xffffff, 0.85)); scene.add(new THREE.AmbientLight(0xffffff, 0.45));
      const renderer = new THREE.WebGLRenderer({ antialias: true });
      renderer.setPixelRatio(window.devicePixelRatio || 1);
      host.appendChild(renderer.domElement);
      const controls = createTrackball(camera, renderer.domElement, () => moved(k));
      controls.minDistance = diag * 0.02; controls.maxDistance = diag * 20;
      const material = new THREE.MeshPhongMaterial({ vertexColors: true, shininess: 40, specular: 0x222222, side: THREE.DoubleSide });
      panes[k] = { labels, nx, ny, nz, sx, sy, sz, scene, camera, renderer, controls, material, center, diag, mesh: null, host, pending: false };
    }

    // Surface des composantes visibles seulement (comme le viewer principal) : masquer l'anévrisme montre le collet
    // fermé sur l'artère, masquer un bleb montre sa base.
    const rebuild = (p) => {
      if (!p) return;
      const vis = new Uint8Array(256);
      for (let lab = 1; lab < 256; lab++) vis[lab] = GROUPS.some((g) => g.test(lab) && visible[g.key]) ? 1 : 0;
      const src = MPR.visibleLabels(p.labels, vis);
      const m = MPR.surfaceNets(src, p.nx, p.ny, p.nz, p.sx, p.sy, p.sz);
      MPR.smooth(m.positions, m.indices, 4, 0.5, -0.53);
      if (p.mesh) { p.scene.remove(p.mesh); p.mesh.geometry.dispose(); p.mesh = null; }
      if (m.positions.length) {
        const g = new THREE.BufferGeometry();
        g.setAttribute("position", new THREE.BufferAttribute(m.positions, 3));
        g.setIndex(new THREE.BufferAttribute(m.indices, 1)); g.computeVertexNormals();
        const col = new Float32Array(m.positions.length);
        for (let i = 0; i < m.vlabels.length; i++) {
          const c = colors[m.vlabels[i]], rgb = c ? hexToRgb(c.hex) : [0.6, 0.6, 0.6];
          col[3 * i] = rgb[0]; col[3 * i + 1] = rgb[1]; col[3 * i + 2] = rgb[2];
        }
        g.setAttribute("color", new THREE.BufferAttribute(col, 3));
        p.mesh = new THREE.Mesh(g, p.material); p.scene.add(p.mesh);
        p.vlabels = m.vlabels;
      }
      draw(p);
    };
    const home = (p) => {     // vue de face, comme le viewer principal
      if (!p) return;
      p.camera.up.set(0, 0, 1);
      p.camera.position.set(p.center.x + p.diag * 0.35, p.center.y + p.diag * 1.1, p.center.z + p.diag * 0.35);
      p.controls.target.copy(p.center); p.camera.lookAt(p.center); draw(p);
    };
    const resize = () => {
      for (const p of panes) if (p) {
        const r = p.host.getBoundingClientRect(), w = Math.max(50, r.width), h = Math.max(50, r.height);
        p.renderer.setSize(w, h, false); p.camera.aspect = w / h; p.camera.updateProjectionMatrix(); draw(p);
      }
    };
    panes.forEach((p) => { rebuild(p); home(p); });
    resize();
    const ro = new ResizeObserver(resize); for (const p of panes) if (p) ro.observe(p.host);
    cleanups.push(() => ro.disconnect());
    on($("fHome"), "click", () => panes.forEach(home));
    root.querySelectorAll("input[data-g]").forEach((cb) => on(cb, "change", () => { visible[cb.dataset.g] = cb.checked; panes.forEach(rebuild); }));
    state.ready = true;
  }
  function toggleFull(root) {
    if (document.fullscreenElement === root) { document.exitFullscreen().catch(() => {}); return; }
    if (root.requestFullscreen) root.requestFullscreen().catch((e) => console.warn("Plein écran refusé :", e));
  }
  return { render, get state() { return F; } };
})();
