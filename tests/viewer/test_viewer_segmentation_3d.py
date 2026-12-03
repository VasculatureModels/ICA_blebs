"""Tests des demandes de Romain et de F. Autrusseau (02/12/2026), dans Chrome :
  1. vue 3D : masquer l'anévrisme (ou un bleb) laisse une surface fermée, et le collet apparaît sur l'artère ;
  2. vue 3D : la rotation est libre, elle ne s'arrête plus au-dessus ou au-dessous de l'objet ;
  3. phase 2 : « Corriger l'anévrisme / les artères » corrige la segmentation initiale sans jamais toucher un bleb.

Auteurs : Fakhrielddine Bader, Florent Autrusseau.
Lancement (dossier du dépôt) : python tests/viewer/test_viewer_segmentation_3d.py
(sans internet : THREE_JS=<chemin de three.min.js r128>, voir banc.py)."""
import sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).parent))
from banc import Banc, volume_collet, args_phase2

lab, img = volume_collet()
OK = []


def check(nom, cond, detail=""):
    OK.append(bool(cond)); print(("OK   " if cond else "ECHEC"), nom, detail)


MAILLAGE = """() => {   // surface 3D affichée : triangles, arêtes de bord (trou = arête vue par un seul triangle), labels
    const g = S.three.mesh.geometry, idx = g.index.array, pos = g.getAttribute('position').array, vl = S.three.vlabels;
    const n = Math.min(idx.length, g.drawRange.count === Infinity ? idx.length : g.drawRange.count), e = new Map();
    for (let t = 0; t < n; t += 3) for (let k = 0; k < 3; k++) {
      const a = idx[t + k], b = idx[t + (k + 1) % 3], key = a < b ? a + ',' + b : b + ',' + a; e.set(key, (e.get(key) || 0) + 1); }
    let bord = 0; for (const c of e.values()) if (c === 1) bord++;
    const labels = [...new Set(vl)].sort((a, b) => a - b);
    let collet = 0;   // sommets d'artère sous l'anévrisme : dessus de l'artère, là où l'anévrisme la recouvrait
    for (let i = 0; i < vl.length; i++) if (vl[i] === 1 && Math.abs(pos[3*i] - 8) < 1 && Math.abs(pos[3*i+1] - 8) < 1 && pos[3*i+2] > 4.8 && pos[3*i+2] < 6.4) collet++;
    return { triangles: n / 3, bord, labels, collet };
}"""


def visibilite(b, nom, visible):
    b.fr.evaluate("""([nom, vis]) => { document.getElementById('dispBox').open = true;
        const row = [...document.querySelectorAll('#classes .cls')].find(r => r.textContent.trim() === nom);
        const cb = row.querySelector('input[type=checkbox]'); cb.checked = vis; cb.dispatchEvent(new Event('change')); }""", [nom, visible])
    b.page.wait_for_timeout(300)


def oeil(b):
    return b.fr.evaluate("(() => { const t = S.three; return t.camera.position.clone().sub(t.controls.target).toArray(); })()")


def glisser_3d(b, dx, dy, bouton="left", x0=0.5, y0=0.5):
    box = b.f.locator("#pane-3d canvas").bounding_box()
    x, y = box["x"] + box["width"] * x0, box["y"] + box["height"] * y0
    b.page.mouse.move(x, y); b.page.mouse.down(button=bouton)
    b.page.mouse.move(x + dx, y + dy, steps=8); b.page.mouse.up(button=bouton)
    b.page.wait_for_timeout(400)                   # au-delà du délai du double-clic (agrandissement de la vue)


def angle(u, v):
    import math
    nu, nv = math.sqrt(sum(a * a for a in u)), math.sqrt(sum(a * a for a in v))
    return math.degrees(math.acos(max(-1, min(1, sum(a * c for a, c in zip(u, v)) / (nu * nv)))))


def outil_segmentation(b):
    """Ouvre l'outil « Corriger l'anévrisme / les artères » (le bouton le ferme s'il est déjà ouvert)."""
    b.fr.evaluate("(() => { const x = document.getElementById('segEdit'); if (!x.classList.contains('on')) x.click(); })()")


def pinceau_segmentation(b, nom):
    b.fr.evaluate("""(nom) => [...document.querySelectorAll('#segBrushes button')].find(x => x.textContent.trim() === nom).click()""", nom)


def mode(b, m):
    b.fr.evaluate(f"document.querySelector('#modes button[data-mode={m}]').click()")


def peindre(b, dx=0, dy=0):
    """Un clic dans la vue axiale, après le délai du double-clic : deux clics rapprochés au même endroit sont un
    double-clic (vue agrandie, et le premier clic est annulé), comme dans l'application."""
    b.page.wait_for_timeout(400); b.peindre_axial(dx, dy)


def coupe(b, k):
    b.fr.evaluate(f"S.cur[2] = {k}; S.api.drawAll()"); b.page.wait_for_timeout(100)


with Banc() as b:
    b.charger(args_phase2(lab, img, scene_id="collet|1", seg_edit=True, artery_label=1, center=[20, 20, 20]))
    try:
        b.fr.wait_for_function("S.three && S.three.mesh", timeout=20000)
        has3d = True
    except Exception:
        has3d = False
    check("vue 3D chargée (three.js accessible, ou THREE_JS)", has3d)

    # ---------------------------------------------------------------- 1. surface fermée quand une composante est masquée
    if has3d:
        m = b.fr.evaluate(MAILLAGE)
        check("1. tout visible : surface fermée", m["bord"] == 0 and m["labels"] == [1, 2, 3, 4], str(m))
        visibilite(b, "Anévrismes", False)
        m = b.fr.evaluate(MAILLAGE)
        check("1. anévrisme masqué : aucune arête de bord (pas de trou)", m["bord"] == 0, str(m))
        check("1. anévrisme masqué : plus aucun sommet d'anévrisme", 2 not in m["labels"], str(m["labels"]))
        check("1. anévrisme masqué : le collet est fermé par l'artère (sommets d'artère sous l'anévrisme)", m["collet"] > 0, str(m))
        visibilite(b, "Anévrismes", True); visibilite(b, "Bleb 1", False)
        m = b.fr.evaluate(MAILLAGE)
        check("1. bleb masqué : surface fermée, plus aucun sommet du bleb", m["bord"] == 0 and 3 not in m["labels"], str(m))
        visibilite(b, "Bleb 1", True)
        check("1. tout réaffiché : surface identique au départ", b.fr.evaluate(MAILLAGE)["labels"] == [1, 2, 3, 4])

    # ---------------------------------------------------------------- 2. rotation libre
    if has3d:
        e0 = oeil(b); prec = e0; pas = []
        for _ in range(4):                                     # glisser vers le haut, 4 fois : bien plus de 180°
            glisser_3d(b, 0, -150, x0=0.5, y0=0.75)
            e = oeil(b); pas.append(round(angle(prec, e), 1)); prec = e
        check("2. chaque glissé fait tourner la vue (aucun blocage)", min(pas) > 30, f"angles successifs : {pas}")
        h0, h = (e0[0], e0[1]), (prec[0], prec[1])
        check("2. la caméra est passée de l'autre côté (au-delà du pôle)", h0[0] * h[0] + h0[1] * h[1] < 0,
              f"projection horizontale {[round(x, 1) for x in h0]} -> {[round(x, 1) for x in h]}")
        b.fr.evaluate("document.getElementById('home').click()")
        e1 = oeil(b); glisser_3d(b, 120, 0)
        check("2. glissé horizontal : rotation autour de l'objet", angle(e1, oeil(b)) > 20, f"{angle(e1, oeil(b)):.1f}°")
        b.fr.evaluate("document.getElementById('home').click()")

    # ---------------------------------------------------------------- 3. correction de l'anévrisme et des artères
    check("3. bouton « Corriger l'anévrisme / les artères » affiché (phase 2, seg_edit)",
          b.fr.evaluate("document.getElementById('segBox').style.display") == "")
    n = {k: b.compte(k) for k in range(5)}
    outil_segmentation(b)
    check("3. outil ouvert : choix Anévrismes / Artères, titre",
          b.fr.evaluate("document.getElementById('segBrushes').style.display") == "" and
          b.fr.evaluate("document.getElementById('toolTitle').textContent") == "Correction : anévrisme et artères" and
          b.fr.evaluate("[...document.querySelectorAll('#segBrushes button')].map(x => x.textContent.trim())") == ["Anévrismes", "Artères"])
    check("3. l'outil s'ouvre en Navigation (03/12/2026 : rien n'est peint par erreur)",
          b.fr.evaluate("document.querySelector('#modes button.on').dataset.mode") == "navigate")
    mode(b, "paint")
    if has3d:   # en mode pinceau, clic gauche = pinceau, la rotation passe au clic droit
        e1 = oeil(b); glisser_3d(b, 100, 0, x0=0.08, y0=0.1)
        check("3. mode pinceau : glisser à gauche hors de l'objet ne tourne pas la vue", angle(e1, oeil(b)) < 0.5)
        glisser_3d(b, 100, 0, bouton="right")
        check("3. mode pinceau : le clic droit tourne la vue", angle(e1, oeil(b)) > 20)
        b.fr.evaluate("document.getElementById('home').click()")
    coupe(b, 12)                                            # coupe axiale passant par l'axe de l'artère
    pinceau_segmentation(b, "Anévrismes"); peindre(b)
    d1 = {k: b.compte(k) for k in range(5)}
    gagne = d1[2] - n[2]
    check("3. pinceau « Anévrismes » sur l'artère : voxels d'artère -> anévrisme", gagne > 0 and n[1] - d1[1] == gagne and d1[0] == n[0],
          f"artère {n[1]} -> {d1[1]}, anévrisme {n[2]} -> {d1[2]}, fond {n[0]} -> {d1[0]}")
    check("3. les blebs n'ont pas bougé", d1[3] == n[3] and d1[4] == n[4])
    info = b.fr.evaluate("document.getElementById('segInfo').textContent")
    check("3. bilan affiché dans le panneau, en clair", info.startswith("Segmentation modifiée — anévrisme : ") and
          f"anévrisme : {gagne} voxels ajoutés, 0 retiré" in info and f"artères : 0 voxel ajouté, {gagne} retirés" in info, info)
    mode(b, "erase"); peindre(b)
    d2 = {k: b.compte(k) for k in range(5)}
    check("3. gomme « Anévrismes » : seulement le label choisi, remis au fond", d2[2] == n[2] and d2[1] == d1[1] and d2[0] == n[0] + gagne,
          f"anévrisme {d1[2]} -> {d2[2]}, artère {d1[1]} -> {d2[1]}, fond {n[0]} -> {d2[0]}")
    taille = lambda mm: b.fr.evaluate(f"document.getElementById('size').value = {mm}; document.getElementById('size').dispatchEvent(new Event('input'))")
    taille(0.5)                                             # pinceau plus petit que le bleb : il ne couvre que le bleb
    mode(b, "paint"); pinceau_segmentation(b, "Artères"); coupe(b, 30); peindre(b)   # au centre du bleb 1
    check("3. pinceau sur un bleb : rien ne change", b.compte(3) == n[3] and b.compte(1) == d2[1] and b.compte(0) == d2[0],
          f"bleb 1 {n[3]} -> {b.compte(3)}, artère {d2[1]} -> {b.compte(1)}")
    check("3. message clair quand rien n'a changé", "jamais un bleb" in b.fr.evaluate("document.getElementById('stats').textContent"),
          b.fr.evaluate("document.getElementById('stats').textContent"))
    taille(1)
    avant = {k: b.compte(k) for k in range(5)}
    b.fr.evaluate("document.getElementById('reset').click()")
    check("3. « Réinitialiser anévrisme et artères » : segmentation d'origine",
          b.fr.evaluate("S.v.labels.every((x, i) => x === S.v.init[i])") and
          b.fr.evaluate("document.getElementById('segInfo').textContent") == "Segmentation initiale inchangée.")
    b.fr.evaluate("document.getElementById('undo').click()")
    check("3. « Annuler » défait la réinitialisation", {k: b.compte(k) for k in range(5)} == avant)
    b.fr.evaluate("document.getElementById('reset').click()")

    # outils exclusifs : ouvrir la retouche d'un bleb ferme l'outil de segmentation, et inversement
    b.bouton_bleb("Bleb 1", "Retoucher")
    check("3. « Retoucher » ferme l'outil de segmentation",
          b.fr.evaluate("document.getElementById('toolTitle').textContent") == "Retouche : Bleb 1" and
          b.fr.evaluate("document.getElementById('segBrushes').style.display") == "none" and
          not b.fr.evaluate("document.getElementById('segEdit').classList.contains('on')"))
    outil_segmentation(b)
    check("3. rouvrir l'outil de segmentation ferme la retouche du bleb",
          b.fr.evaluate("document.getElementById('toolTitle').textContent") == "Correction : anévrisme et artères")
    check("3. passer à l'outil de segmentation sans avoir retouché Bleb 1 annule son « Retoucher » (03/12/2026)",
          not b.fr.evaluate("[...document.querySelectorAll('#evalOpts .row button.on, #evalOpts .row button.done')].length"))
    outil_segmentation(b)

    # pinceau 3D : il réattribue des voxels entre artère et anévrisme, sans ajouter de fond
    if has3d:
        pinceau_segmentation(b, "Anévrismes"); mode(b, "paint")
        b.fr.evaluate("document.getElementById('size').value = 1.5; document.getElementById('size').dispatchEvent(new Event('input'))")
        av = {k: b.compte(k) for k in range(5)}
        pt = b.fr.evaluate("""(() => { const t = S.three, p = new THREE.Vector3(2.0, 9.6, 4.8).project(t.camera),
            r = t.renderer.domElement.getBoundingClientRect(); return [(p.x + 1) / 2 * r.width, (1 - p.y) / 2 * r.height]; })()""")
        box = b.f.locator("#pane-3d canvas").bounding_box()
        b.page.mouse.click(box["x"] + pt[0], box["y"] + pt[1])
        ap = {k: b.compte(k) for k in range(5)}
        check("3. pinceau 3D sur l'artère : artère -> anévrisme, fond inchangé", ap[2] > av[2] and av[1] - ap[1] == ap[2] - av[2] and ap[0] == av[0],
              f"artère {av[1]} -> {ap[1]}, anévrisme {av[2]} -> {ap[2]}, fond {av[0]} -> {ap[0]}")
        b.fr.evaluate("document.getElementById('reset').click()")

    # enregistrement : la correction part avec le masque, sans message bloquant
    coupe(b, 12); pinceau_segmentation(b, "Anévrismes"); mode(b, "paint"); peindre(b)
    attendu = b.compte(2)
    n0 = b.page.evaluate("window.values.length")
    b.fr.evaluate("document.getElementById('evalSave').click()")
    b.page.wait_for_function(f"window.values.length > {n0} && window.values[window.values.length-1].save")
    val = b.page.evaluate("window.values[window.values.length-1]")
    envoye = b.fr.evaluate("""async (gz) => { const u = await MPR.gunzip(gz); let n = 0; for (const x of u) if (x === 2) n++; return n; }""",
                           val["labels_gz"])
    check("3. enregistrement : masque corrigé envoyé, aucun avis bloquant", val["edited"] and envoye == attendu and val["verdicts"] == {}
          and b.message() == "", f"anévrisme envoyé {envoye} / {attendu}, message {b.message()!r}")

    # sans seg_edit (protocole de l'étude) : pas d'outil
    b.charger(args_phase2(lab, img, scene_id="sans_outil|1"))
    check("3. sans seg_edit : outil absent", b.fr.evaluate("document.getElementById('segBox').style.display") == "none")
    check("aucune erreur JavaScript", not b.errors, str(b.errors))
print(f"\n{sum(OK)}/{len(OK)} vérifications réussies")
raise SystemExit(0 if all(OK) else 1)
