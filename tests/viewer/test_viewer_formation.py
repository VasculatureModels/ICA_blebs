"""Tests du mode « formation » du viewer (03/12/2026), dans Chrome.

Formation actuelle (03/12/2026, après-midi) : une seule vue 3D par cas, anonyme, en lecture seule. Le mode accepte encore
deux vues côte à côte (cas commun : vues synchronisées ; cas différents : indépendantes), testées aussi.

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


def formation(b, scene, panes, sync, titre="Cas commun 1 / 20", texte="les deux experts ont annoté le même patient", prev=False, nxt=True):
    b.page.evaluate("a => window.render(a)", {"mode": "formation", "scene_id": scene, "height": 640, "classes": CLASSES,
                                              "panes": panes, "sync": sync, "case_title": titre, "case_text": texte,
                                              "has_prev": prev, "has_next": nxt})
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
    # ------------------------------------------------------------------ 0. formation actuelle : une vue, anonyme
    formation(b, "seul|1", [volet("", lab, "2 blebs")], False, titre="Cas 1 / 60", texte="", prev=False, nxt=True)
    check("0. une seule vue 3D, pleine largeur", b.fr.evaluate("document.querySelectorAll('#formation canvas').length") == 1 and
          b.fr.evaluate("Formation.state.panes[0].host.getBoundingClientRect().width") > 1200)
    check("0. ni nom d'expert ni bandeau de synchronisation", b.fr.evaluate("document.getElementById('fHead0').textContent") == "2 blebs"
          and not b.fr.evaluate("!!document.getElementById('fSync')"), b.fr.evaluate("document.getElementById('fHead0').textContent"))
    check("0. en-tête « Cas 1 / 60 », sans phrase d'explication", b.fr.evaluate("document.querySelector('#formation .fcase b').textContent") == "Cas 1 / 60"
          and b.fr.evaluate("document.getElementById('fCaseD').textContent") == "")
    check("0. l'annotation est affichée", b.fr.evaluate(MAILLAGES) == [[1, 2, 3, 4]], str(b.fr.evaluate(MAILLAGES)))
    c = b.fr.evaluate(CAM, 0); glisser(b, 0, 100, 30)
    check("0. on peut tourner la vue", not pareil(c, b.fr.evaluate(CAM, 0)))
    check("0. aucune valeur renvoyée sans clic de navigation", b.page.evaluate("window.values.length") == n0)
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
    check("1. en-tête du cas dans la fenêtre", b.fr.evaluate("document.querySelector('#formation .fcase').textContent").startswith(
          "Cas commun 1 / 20— les deux experts ont annoté le même patient"), b.fr.evaluate("document.querySelector('#formation .fcase').textContent"))
    check("1. boutons « Cas précédent » (inactif au premier cas) et « Cas suivant », en bas",
          b.fr.evaluate("document.getElementById('fPrev').disabled && !document.getElementById('fNext').disabled") and
          b.fr.evaluate("document.querySelector('#formation').lastElementChild.className") == "fnav")
    b.fr.evaluate("document.getElementById('fNext').click()")
    v = b.page.evaluate("window.values[window.values.length - 1]")
    check("1. « Cas suivant » envoie {nav: 1} à l'application, une seule fois", b.page.evaluate("window.values.length") == n0 + 1 and v["nav"] == 1
          and b.fr.evaluate("document.getElementById('fNext').disabled"), str(v))

    # ------------------------------------------------------------------ plein écran : bouton, puis double-clic
    plein = lambda: b.fr.evaluate("document.fullscreenElement === document.getElementById('formation')")
    b.f.locator("#fFull").click(); b.page.wait_for_timeout(500)
    check("P. bouton « ⛶ Plein écran » : la fenêtre passe en plein écran", plein() and "Quitter" in b.fr.evaluate("document.getElementById('fFull').textContent"),
          b.fr.evaluate("document.getElementById('fFull').textContent"))
    hp = b.fr.evaluate("Formation.state.panes[0].host.getBoundingClientRect().height")
    check("P. en plein écran, les vues 3D s'agrandissent", hp > 560, f"{hp:.0f} px")
    box = b.f.locator("#fView0 canvas").bounding_box()
    b.page.mouse.dblclick(box["x"] + 30, box["y"] + 30); b.page.wait_for_timeout(500)
    check("P. double-clic dans la fenêtre : retour à la taille initiale", not plein() and b.fr.evaluate("document.getElementById('formation').style.height") == "640px")
    box = b.f.locator("#fView1 canvas").bounding_box()
    b.page.mouse.dblclick(box["x"] + 30, box["y"] + 30); b.page.wait_for_timeout(500)
    check("P. double-clic : plein écran", plein())
    formation(b, "commun|1b", [volet("Expert A", lab, "2 blebs"), volet("Expert B", lab_b, "1 bleb")], True, titre="Cas commun 2 / 20", prev=True)
    check("P. changer de cas ne sort pas du plein écran", plein() and b.fr.evaluate("document.getElementById('fCaseT').textContent") == "Cas commun 2 / 20")
    b.fr.evaluate("document.exitFullscreen()"); b.page.wait_for_timeout(400)
    check("P. sortie du plein écran : hauteur initiale", not plein() and b.fr.evaluate("document.getElementById('formation').style.height") == "640px")

    # ------------------------------------------------------------------ 2. cas différents : vues indépendantes
    formation(b, "propre|2", [volet("Expert A", lab, "2 blebs"), volet("Expert B", lab_b[:, :, :34].copy(), "1 bleb")], False,
              titre="Cas différents 30 / 30", texte="chaque expert a annoté un patient différent", prev=True, nxt=False)
    check("2. dernier cas : « Cas suivant » inactif, « Cas précédent » actif",
          b.fr.evaluate("document.getElementById('fNext').disabled && !document.getElementById('fPrev').disabled"))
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
