"""Tests du mode « formation » du viewer (03/12/2026), dans Chrome.

Deux vues 3D côte à côte, en lecture seule (une colonne par expert). Cas commun : tourner, zoomer ou déplacer une vue
fait le même geste dans l'autre. Cas différents : vues indépendantes.

Auteurs : Fakhrielddine Bader, Florent Autrusseau.
Lancement (dossier du dépôt) : python tests/viewer/test_viewer_formation.py
(sans internet : THREE_JS=<chemin de three.min.js r128>, voir banc.py)."""
import math
import sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).parent))
from banc import Banc, volume_collet, args_phase2, pack

lab, img = volume_collet()
lab_b = lab.copy(); lab_b[lab_b == 4] = 2                 # l'autre expert n'a pas vu Bleb 2
OK = []
CLASSES = [{"id": 1, "name": "Artères", "color": "#d62728"}, {"id": 2, "name": "Anévrismes", "color": "#1f77b4"},
           {"id": 3, "name": "Bleb 1", "color": "#ffd700"}, {"id": 4, "name": "Bleb 2", "color": "#00e5ff"}]


def check(nom, cond, detail=""):
    OK.append(bool(cond)); print(("OK   " if cond else "ECHEC"), nom, detail)


def volet(titre, l, sous=""):
    return {"title": titre, "subtitle": sous, "dims": list(l.shape), "spacing": [0.4, 0.4, 0.4],
            "labels_gz": pack(l)}


def formation(b, scene, panes, sync):
    b.page.evaluate("a => window.render(a)", {"mode": "formation", "scene_id": scene, "height": 640, "classes": CLASSES,
                                              "panes": panes, "sync": sync})
    b.fr.wait_for_function(f"Formation.state && Formation.state.sceneId === {scene!r} && Formation.state.ready === true", timeout=20000)
    b.page.wait_for_timeout(300)


CAM = """(k) => { const p = Formation.state.panes[k]; if (!p) return null;
    const e = p.camera.position.clone().sub(p.center), t = p.controls.target.clone().sub(p.center);
    return { e: e.toArray(), t: t.toArray(), up: p.camera.up.toArray() }; }"""


def pareil(a, b, tol=1e-4):
    return all(abs(x - y) < tol for k in ("e", "t", "up") for x, y in zip(a[k], b[k]))


def glisser(b, k, dx, dy, bouton="left"):
    box = b.f.locator(f"#fView{k} canvas").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    b.page.mouse.move(x, y); b.page.mouse.down(button=bouton); b.page.mouse.move(x + dx, y + dy, steps=6); b.page.mouse.up(button=bouton)
    b.page.wait_for_timeout(200)


def molette(b, k, dy):
    box = b.f.locator(f"#fView{k} canvas").bounding_box()
    b.page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2); b.page.mouse.wheel(0, dy)
    b.page.wait_for_timeout(200)


MAILLAGES = """() => Formation.state.panes.map(p => p && p.mesh ? [...new Set(p.vlabels)].sort((a, b) => a - b) : null)"""

with Banc() as b:
    n0 = b.page.evaluate("window.values.length")
    # ------------------------------------------------------------------ 1. cas commun : vues synchronisées
    formation(b, "commun|1", [volet("Expert A", lab, "2 blebs"), volet("Expert B", lab_b, "1 bleb")], True)
    check("1. deux vues 3D, rien d'autre (ni coupes ni outils)",
          b.fr.evaluate("document.querySelectorAll('#formation canvas').length") == 2 and
          b.fr.evaluate("document.getElementById('wrap').style.display") == "none")
    check("1. titres des colonnes", b.fr.evaluate("[0,1].map(k => document.getElementById('fHead' + k).textContent)") == ["Expert A2 blebs", "Expert B1 bleb"],
          str(b.fr.evaluate("[0,1].map(k => document.getElementById('fHead' + k).textContent)")))
    check("1. chaque vue montre l'annotation de son expert", b.fr.evaluate(MAILLAGES) == [[1, 2, 3, 4], [1, 2, 3]], str(b.fr.evaluate(MAILLAGES)))
    check("1. bandeau « Vues synchronisées »", b.fr.evaluate("document.getElementById('fSync').textContent") == "Vues synchronisées")
    c0 = b.fr.evaluate(CAM, 0)
    glisser(b, 0, 120, 40)
    c0b, c1b = b.fr.evaluate(CAM, 0), b.fr.evaluate(CAM, 1)
    check("1. tourner à gauche : la vue de gauche tourne", not pareil(c0, c0b))
    check("1. tourner à gauche : la vue de droite fait la même rotation", pareil(c0b, c1b), f"{c0b} / {c1b}")
    molette(b, 1, 400)
    c0c, c1c = b.fr.evaluate(CAM, 0), b.fr.evaluate(CAM, 1)
    d = lambda c: math.sqrt(sum((x - y) ** 2 for x, y in zip(c["e"], c["t"])))
    check("1. zoomer à droite : la vue de gauche zoome pareil", d(c1c) > d(c1b) * 1.3 and pareil(c0c, c1c), f"{d(c1b):.1f} -> {d(c1c):.1f}")
    glisser(b, 1, 60, -30, bouton="right")
    c0d, c1d = b.fr.evaluate(CAM, 0), b.fr.evaluate(CAM, 1)
    check("1. déplacer à droite (clic droit) : la vue de gauche suit", not pareil(c1c, c1d) and pareil(c0d, c1d))
    b.fr.evaluate("""(() => { const cb = document.querySelector('#formation input[data-g="anv"]'); cb.checked = false; cb.dispatchEvent(new Event('change')); })()""")
    check("1. « Anévrisme » décoché : masqué dans les deux vues", b.fr.evaluate(MAILLAGES) == [[1, 3, 4], [1, 3]], str(b.fr.evaluate(MAILLAGES)))
    b.fr.evaluate("document.getElementById('fHome').click()"); b.page.wait_for_timeout(200)
    check("1. « Réinitialiser les vues » : les deux vues reviennent à la vue de face", pareil(b.fr.evaluate(CAM, 0), c0) and pareil(b.fr.evaluate(CAM, 1), c0))
    check("1. lecture seule : aucune valeur renvoyée à l'application", b.page.evaluate("window.values.length") == n0)

    # ------------------------------------------------------------------ 2. cas différents : vues indépendantes
    formation(b, "propre|2", [volet("Expert A", lab, "2 blebs"), volet("Expert B", lab_b[:, :, :34].copy(), "1 bleb")], False)
    check("2. bandeau « Vues indépendantes »", b.fr.evaluate("document.getElementById('fSync').textContent") == "Vues indépendantes")
    check("2. cases « Afficher » remises à zéro", b.fr.evaluate("[...document.querySelectorAll('#formation input[data-g]')].every(c => c.checked)"))
    c1 = b.fr.evaluate(CAM, 1)
    glisser(b, 0, 120, 40); molette(b, 0, 300)
    check("2. tourner et zoomer à gauche ne change pas la vue de droite", pareil(b.fr.evaluate(CAM, 1), c1) and not pareil(b.fr.evaluate(CAM, 0), c1))

    # ------------------------------------------------------------------ 3. une colonne vide
    formation(b, "propre|3", [volet("Expert A", lab, "2 blebs"), None], False)
    check("3. colonne sans cas : message, pas d'erreur", "Pas de cas" in b.fr.evaluate("document.getElementById('fView1').textContent"))

    # ------------------------------------------------------------------ 4. retour au viewer complet
    b.charger(args_phase2(lab, img, scene_id="retour|1"))
    check("4. retour au viewer complet : coupes et outils réaffichés, formation masquée",
          b.fr.evaluate("document.getElementById('wrap').style.display") == "" and
          b.fr.evaluate("document.getElementById('formation').style.display") == "none")
    check("aucune erreur JavaScript", not b.errors, str(b.errors))
print(f"\n{sum(OK)}/{len(OK)} vérifications réussies")
raise SystemExit(0 if all(OK) else 1)
