"""Tests de « − Collet » / « + Collet » et du bouton « Retoucher » (03/12/2026), dans Chrome.

Chaque clic déplace d'une couche de voxels le collet entre l'élément corrigé et son voisin, en 3D et sur toute sa surface :
bleb / anévrisme (retouche d'un bleb, nouveau bleb), artères / anévrisme (outil Artères), anévrisme / artères ou
anévrisme / un bleb (outil Anévrismes). Seuls ces deux labels changent : jamais le fond ni une autre composante.

Auteurs : Fakhrielddine Bader, Florent Autrusseau.
Lancement (dossier du dépôt) : python tests/viewer/test_viewer_collet.py
(sans internet : THREE_JS=<chemin de three.min.js r128>, voir banc.py)."""
import sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).parent))
from banc import Banc, volume_collet, args_phase2

lab, img = volume_collet()
OK = []


def check(nom, cond, detail=""):
    OK.append(bool(cond)); print(("OK   " if cond else "ECHEC"), nom, detail)


def cliquer(b, ident):
    b.fr.evaluate(f"document.getElementById('{ident}').click()")


def comptes(b):
    return {k: b.compte(k) for k in range(6)}


def ecart(avant, apres):
    return {k: apres[k] - avant[k] for k in avant if apres[k] != avant[k]}


def texte(b, ident):
    return b.fr.evaluate(f"document.getElementById('{ident}').textContent")


def boutons(b, classe):
    return b.fr.evaluate(f"[...document.querySelectorAll('#evalOpts .row button.{classe}')]"
                         ".map(x => x.closest('.row').previousElementSibling.textContent.trim() + ':' + x.textContent)")


COLLET = """() => {   // voxels du collet surligné : labels présents ; sommets 3D blancs
    const m = S.neck; if (!m) return { n: 0, labels: [], blancs: 0 };
    const labs = new Set(); let n = 0;
    for (let i = 0; i < m.length; i++) if (m[i]) { n++; labs.add(S.v.labels[i]); }
    let blancs = 0;
    if (S.three && S.three.mesh) { const c = S.three.mesh.geometry.getAttribute('color').array;
      for (let i = 0; i < c.length; i += 3) if (c[i] > 0.99 && c[i+1] > 0.99 && c[i+2] > 0.99) blancs++; }
    return { n, labels: [...labs].sort((a, b) => a - b), blancs };
}"""


with Banc() as b:
    b.charger(args_phase2(lab, img, scene_id="collet_pm|1", seg_edit=True, artery_label=1))
    try:
        b.fr.wait_for_function("S.three && S.three.mesh", timeout=20000); has3d = True
    except Exception:
        has3d = False
    n0 = comptes(b)

    # ------------------------------------------------------------------ 1. retouche d'un bleb : collet bleb / anévrisme
    check("0. pas d'outil ouvert : bloc collet masqué", b.fr.evaluate("document.getElementById('neckBox').style.display") == "none")
    b.bouton_bleb("Bleb 1", "Retoucher")
    c = b.fr.evaluate(COLLET)
    check("1. Bleb 1 : collet bleb / anévrisme surligné", c["n"] > 0 and c["labels"] == [2, 3] and "Bleb 1 / Anévrismes" in texte(b, "neckName"),
          f"{c} {texte(b, 'neckName')[:40]}")
    if has3d:
        check("1. collet blanc dans la vue 3D", c["blancs"] > 0, str(c["blancs"]))
        # 03/12/2026 (F. Bader) : le collet était en jaune, comme le Bleb 1, et couvrait le bleb et une large bande autour.
        pal = b.fr.evaluate("Object.values(S.classes).map(c => c.hex.toLowerCase())") + ["#ffd700", "#00e5ff", "#ff4dd2", "#7cfc00", "#ff8c00", "#b388ff", "#ff5252", "#40e0b0"]
        check("1. couleur du collet distincte de toutes les couleurs de composantes", "#ffffff" not in pal, str(pal))
        reste = b.fr.evaluate("""() => { const c = S.three.mesh.geometry.getAttribute('color').array, vl = S.three.vlabels; let n = 0, k = 0;
            for (let i = 0; i < vl.length; i++) if (vl[i] === 3) { n++; if (!(c[3*i] > 0.99 && c[3*i+1] > 0.99 && c[3*i+2] > 0.99)) k++; } return k / n; }""")
        check("1. le collet ne recouvre pas le bleb (au moins la moitié du bleb garde sa couleur)", reste > 0.5, f"{reste:.2f}")
    cliquer(b, "neckPlus"); d = ecart(n0, comptes(b))
    check("1. « + » : le bleb prend une couche à l'anévrisme, rien d'autre ne change", set(d) == {2, 3} and d[3] == -d[2] > 0, str(d))
    check("1. message du clic", "passés de Anévrismes à Bleb 1" in texte(b, "neckMsg"), texte(b, "neckMsg"))
    cliquer(b, "undo")
    check("1. « Annuler » défait le clic", comptes(b) == n0)
    cliquer(b, "neckMinus"); d = ecart(n0, comptes(b))
    check("1. « − » : le bleb rend une couche à l'anévrisme (jamais au fond)", set(d) == {2, 3} and d[2] == -d[3] > 0, str(d))
    cliquer(b, "neckMinus"); cliquer(b, "neckMinus"); d2 = ecart(n0, comptes(b))
    check("1. trois « − » : trois couches, toujours vers l'anévrisme", set(d2) == {2, 3} and -d2[3] > -d[3], str(d2))
    for _ in range(3): cliquer(b, "undo")
    check("1. trois « Annuler » : bleb d'origine", comptes(b) == n0)
    cliquer(b, "neckPlus")

    # ------------------------------------------------------------------ 2. bug « Retoucher » resté allumé
    b.fr.evaluate("document.getElementById('evalAdd').click()")
    check("2. « + Nouveau bleb » : Bleb 1 retouché marqué ✓, seul l'outil ouvert est allumé",
          boutons(b, "on") == ["Bleb 3(ajouté):Dessiner"] and boutons(b, "done") == ["Bleb 1:Retoucher"], f"{boutons(b, 'on')} {boutons(b, 'done')}")
    check("2. nouveau bleb vide : pas de collet, boutons désactivés",
          b.fr.evaluate("document.getElementById('neckPlus').disabled && !S.neck"))
    b.page.wait_for_timeout(400); b.peindre_axial()                       # dessin sur l'anévrisme (coupe k = 20)
    avant = comptes(b); nouveau = 5
    check("2. nouveau bleb dessiné : collet nouveau bleb / anévrisme", avant[nouveau] > 0 and b.fr.evaluate(COLLET)["labels"] == [2, nouveau])
    cliquer(b, "neckPlus"); d = ecart(avant, comptes(b))
    check("2. « + » sur le nouveau bleb : il grandit dans l'anévrisme seulement", set(d) == {2, nouveau} and d[nouveau] > 0, str(d))
    b.fr.evaluate("[...document.querySelectorAll('#evalOpts .row button')].find(x => x.textContent === 'Supprimer' && x.closest('.row').previousElementSibling.textContent.includes('ajouté')).click()")

    # ------------------------------------------------------------------ 3. outil Artères : collet artères / anévrisme
    b.fr.evaluate("(() => { const x = document.getElementById('segEdit'); if (!x.classList.contains('on')) x.click(); })()")
    b.fr.evaluate("document.querySelector('#segBrushes button[data-label=\"1\"]').click()")
    c = b.fr.evaluate(COLLET)
    check("3. outil Artères : collet artères / anévrisme", c["labels"] == [1, 2] and "Artères / Anévrismes" in texte(b, "neckName"), str(c))
    check("3. pas de choix de collet pour les artères", b.fr.evaluate("document.getElementById('neckTarget').style.display") == "none")
    avant = comptes(b); cliquer(b, "neckPlus"); d = ecart(avant, comptes(b))
    check("3. « + » artères : l'artère reprend une couche de l'anévrisme", set(d) == {1, 2} and d[1] == -d[2] > 0, str(d))
    info = texte(b, "segInfo")
    check("3. bilan en clair", info.startswith("Segmentation modifiée — anévrisme : 0 voxel ajouté, ") and "retirés ; artères : " in info, info)
    cliquer(b, "undo")

    # ------------------------------------------------------------------ 4. outil Anévrismes : collet artères ou bleb
    b.fr.evaluate("document.querySelector('#segBrushes button[data-label=\"2\"]').click()")
    opts = b.fr.evaluate("[...document.getElementById('neckTarget').options].map(o => o.textContent)")
    check("4. outil Anévrismes : choix du collet (artères, Bleb 1, Bleb 2)", opts == ["Collet avec les artères", "Collet avec Bleb 1", "Collet avec Bleb 2"], str(opts))
    avant = comptes(b); cliquer(b, "neckMinus"); d = ecart(avant, comptes(b))
    check("4. « − » anévrisme / artères : l'anévrisme rend une couche à l'artère", set(d) == {1, 2} and d[1] == -d[2] > 0, str(d))
    cliquer(b, "undo")
    b.fr.evaluate("(() => { const s = document.getElementById('neckTarget'); s.value = '4'; s.dispatchEvent(new Event('change')); })()")
    check("4. collet anévrisme / Bleb 2 surligné", b.fr.evaluate(COLLET)["labels"] == [2, 4])
    avant = comptes(b); cliquer(b, "neckPlus"); d = ecart(avant, comptes(b))
    check("4. « + » anévrisme / Bleb 2 : l'anévrisme reprend une couche du bleb", set(d) == {2, 4} and d[2] == -d[4] > 0, str(d))
    check("4. Bleb 2 passé à « Retoucher » (✓), Bleb 1 inchangé", sorted(boutons(b, "done")) == ["Bleb 1:Retoucher", "Bleb 2:Retoucher"] and
          "avis passé à « Retoucher »" in texte(b, "neckMsg"), f"{boutons(b, 'done')} {texte(b, 'neckMsg')}")
    check("4. Bleb 1 non touché par le collet de Bleb 2", b.compte(3) == avant[3])

    # ------------------------------------------------------------------ 5. clic sur un bleb dans la vue 3D
    if has3d:
        b.fr.evaluate("document.querySelector('#modes button[data-mode=navigate]').click()")
        b.page.wait_for_timeout(400)
        pt = b.fr.evaluate("""() => { const t = S.three, p = new THREE.Vector3(8, 8, 12).project(t.camera),
            r = t.renderer.domElement.getBoundingClientRect(); return [r.left + (p.x + 1) / 2 * r.width, r.top + (1 - p.y) / 2 * r.height]; }""")
        box = b.f.locator("#pane-3d canvas").bounding_box(), b.fr.evaluate("(() => { const r = S.three.renderer.domElement.getBoundingClientRect(); return [r.left, r.top]; })()")
        x, y = box[0]["x"] + pt[0] - box[1][0], box[0]["y"] + pt[1] - box[1][1]
        b.page.mouse.click(x, y)
        b.page.wait_for_timeout(200)
        check("5. clic sur Bleb 1 dans la 3D : son collet est choisi", b.fr.evaluate("document.getElementById('neckTarget').value") == "3" and
              b.fr.evaluate(COLLET)["labels"] == [2, 3], texte(b, "neckMsg"))

    # ------------------------------------------------------------------ 6. seulement autour du réticule
    b.fr.evaluate("(() => { const s = document.getElementById('neckTarget'); s.value = '1'; s.dispatchEvent(new Event('change')); })()")
    tout = b.fr.evaluate(COLLET)["n"]
    b.fr.evaluate("S.cur[0] = 20; S.cur[1] = 20; S.cur[2] = 15; S.api.drawAll()")
    b.fr.evaluate("(() => { const s = document.getElementById('size'); s.value = '1.5'; s.dispatchEvent(new Event('input')); })()")
    b.fr.evaluate("(() => { const c = document.getElementById('neckLocal'); c.checked = true; c.dispatchEvent(new Event('change')); })()")
    loc = b.fr.evaluate(COLLET)["n"]
    check("6. « autour du réticule » : collet réduit à la sphère", 0 < loc < tout, f"{loc} / {tout}")
    avant = comptes(b); cliquer(b, "neckPlus"); d = ecart(avant, comptes(b))
    idx = b.fr.evaluate("""() => { const v = S.v, out = []; for (let i = 0; i < v.n; i++) if (v.labels[i] !== S.v.init[i] && v.init[i] === 1) {
        const x = i % v.nx, y = Math.floor(i / v.nx) % v.ny, z = Math.floor(i / (v.nx * v.ny));
        out.push(Math.hypot(x - 20, y - 20, z - 15) * 0.4); } return Math.max(...out); }""")
    check("6. voxels déplacés seulement dans la sphère", set(d) == {1, 2} and d[2] > 0 and idx <= 1.5 + 1e-6, f"{d}, distance max {idx:.2f} mm")
    cliquer(b, "undo")
    b.fr.evaluate("(() => { const c = document.getElementById('neckLocal'); c.checked = false; c.dispatchEvent(new Event('change')); })()")

    # ------------------------------------------------------------------ 7. enregistrement
    b.fr.evaluate("(() => { const x = document.getElementById('segEdit'); if (x.classList.contains('on')) x.click(); })()")
    nv = b.page.evaluate("window.values.length")
    cliquer(b, "evalSave")
    b.page.wait_for_function(f"window.values.length > {nv} && window.values[window.values.length-1].save")
    val = b.page.evaluate("window.values[window.values.length-1]")
    check("7. enregistré : Bleb 1 et Bleb 2 « retouche », masques modifiés envoyés",
          val["verdicts"] == {"3": "retouche", "4": "retouche"} and val["counts"]["4"] < n0[4] and val["counts"]["3"] > n0[3],
          f"{val['verdicts']} {val['counts']}")
    check("aucune erreur JavaScript", not b.errors, str(b.errors))
print(f"\n{sum(OK)}/{len(OK)} vérifications réussies")
raise SystemExit(0 if all(OK) else 1)
