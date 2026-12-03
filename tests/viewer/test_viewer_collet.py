"""Tests de « − Collet » / « + Collet » (blebs), du bouton « Retoucher » et du mode de départ (03/12/2026), dans Chrome.

Chaque clic déplace d'une couche de voxels le collet entre le bleb en cours (retouché ou nouveau) et l'anévrisme, en 3D
et sur toute sa surface. Seuls le bleb et l'anévrisme changent : jamais le fond ni une autre composante. La couche que
« + » ajouterait est en blanc ; le bleb garde toujours sa couleur. Les outils « Anévrismes » et « Artères » n'ont pas
ces boutons.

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


def mode_actif(b):
    return b.fr.evaluate("document.querySelector('#modes button.on').dataset.mode")


def boutons(b, classe):
    return b.fr.evaluate(f"[...document.querySelectorAll('#evalOpts .row button.{classe}')]"
                         ".map(x => x.closest('.row').previousElementSibling.textContent.trim() + ':' + x.textContent)")


COLLET = """(E) => {   // couche surlignée : labels présents ; sommets 3D blancs, en tout et sur le bleb
    const m = S.neck; if (!m) return { n: 0, labels: [], blancs: 0, blancsBleb: 0 };
    const labs = new Set(); let n = 0;
    for (let i = 0; i < m.length; i++) if (m[i]) { n++; labs.add(S.v.labels[i]); }
    let blancs = 0, blancsBleb = 0;
    if (S.three && S.three.mesh) { const c = S.three.mesh.geometry.getAttribute('color').array, vl = S.three.vlabels;
      for (let i = 0; i < vl.length; i++) if (c[3*i] > 0.99 && c[3*i+1] > 0.99 && c[3*i+2] > 0.99) { blancs++; if (vl[i] === E) blancsBleb++; } }
    return { n, labels: [...labs].sort((a, b) => a - b), blancs, blancsBleb };
}"""


with Banc() as b:
    b.charger(args_phase2(lab, img, scene_id="sans_collet|1", seg_edit=True, artery_label=1))
    b.bouton_bleb("Bleb 1", "Retoucher")
    check("0. par défaut (sans BLEB_COLLET=1) : pas de boutons collet", b.fr.evaluate("document.getElementById('neckBox').style.display") == "none")
    b.bouton_bleb("Bleb 1", "Retoucher")
    b.charger(args_phase2(lab, img, scene_id="collet_pm|1", seg_edit=True, artery_label=1, neck_tools=True))
    try:
        b.fr.wait_for_function("S.three && S.three.mesh", timeout=20000); has3d = True
    except Exception:
        has3d = False
    n0 = comptes(b)

    # ------------------------------------------------------------------ 1. retouche d'un bleb
    check("0. pas d'outil ouvert : bloc collet masqué", b.fr.evaluate("document.getElementById('neckBox').style.display") == "none")
    b.bouton_bleb("Bleb 1", "Retoucher")
    check("1. « Retoucher » : on commence en Navigation, pas au pinceau", mode_actif(b) == "navigate", mode_actif(b))
    blancs0 = b.fr.evaluate(COLLET, 3)
    check("1. à l'ouverture : rien en blanc, boutons collet actifs (03/12/2026)",
          blancs0["n"] == 0 and blancs0["blancs"] == 0 and not b.fr.evaluate("document.getElementById('neckPlus').disabled"), str(blancs0))
    cliquer(b, "neckPlus"); cliquer(b, "undo")                    # premier clic : la couche blanche apparaît
    c = b.fr.evaluate(COLLET, 3)
    check("1. après un clic sur « + » : surlignée, la couche de l'anévrisme qui touche Bleb 1 (celle que « + » ajouterait)",
          c["n"] > 0 and c["labels"] == [2] and "Collet de Bleb 1" in texte(b, "neckName"), f"{c} {texte(b, 'neckName')[:40]}")
    if has3d:
        check("1. vue 3D : couche à ajouter en blanc, le bleb garde toute sa couleur", c["blancs"] > 0 and c["blancsBleb"] == 0, str(c))
        pal = b.fr.evaluate("Object.values(S.classes).map(c => c.hex.toLowerCase())") + ["#ffd700", "#00e5ff", "#ff4dd2", "#7cfc00", "#ff8c00", "#b388ff", "#ff5252", "#40e0b0"]
        check("1. le blanc n'est la couleur d'aucune composante", "#ffffff" not in pal, str(pal))
    b.fr.evaluate("document.querySelector('#modes button[data-mode=paint]').click()")
    check("1. « Pinceau » après « + » : la couche blanche disparaît", b.fr.evaluate(COLLET, 3)["blancs"] == 0 and b.fr.evaluate(COLLET, 3)["n"] == 0)
    b.fr.evaluate("document.querySelector('#modes button[data-mode=navigate]').click()")
    check("1. retour en Navigation : toujours rien en blanc", b.fr.evaluate(COLLET, 3)["n"] == 0)
    cliquer(b, "neckMinus"); cliquer(b, "undo")
    b.fr.evaluate("document.querySelector('#modes button[data-mode=erase]').click()")
    check("1. « Gomme » après « − » : la couche blanche disparaît", b.fr.evaluate(COLLET, 3)["n"] == 0)
    b.fr.evaluate("document.querySelector('#modes button[data-mode=navigate]').click()")
    cliquer(b, "neckPlus"); d = ecart(n0, comptes(b))
    check("1. « + » : le bleb prend une couche à l'anévrisme, rien d'autre ne change", set(d) == {2, 3} and d[3] == -d[2] > 0, str(d))
    check("1. message du clic", "ajoutés au bleb" in texte(b, "neckMsg"), texte(b, "neckMsg"))
    cliquer(b, "undo")
    check("1. « Annuler » défait le clic", comptes(b) == n0)
    cliquer(b, "neckMinus"); d = ecart(n0, comptes(b))
    check("1. « − » : le bleb rend une couche à l'anévrisme (jamais au fond)", set(d) == {2, 3} and d[2] == -d[3] > 0, str(d))
    cliquer(b, "neckMinus"); cliquer(b, "neckMinus"); d2 = ecart(n0, comptes(b))
    check("1. trois « − » : trois couches, toujours vers l'anévrisme", set(d2) == {2, 3} and -d2[3] > -d[3], str(d2))
    for _ in range(3): cliquer(b, "undo")
    check("1. trois « Annuler » : bleb d'origine", comptes(b) == n0)

    # ------------------------------------------------------------------ 2. seulement autour du réticule
    b.fr.evaluate("S.cur[0] = 20; S.cur[1] = 20; S.cur[2] = 28; S.api.drawAll()")
    b.fr.evaluate("(() => { const s = document.getElementById('size'); s.value = '1'; s.dispatchEvent(new Event('input')); })()")
    tout = b.fr.evaluate(COLLET, 3)["n"]
    b.fr.evaluate("(() => { const c = document.getElementById('neckLocal'); c.checked = true; c.dispatchEvent(new Event('change')); })()")
    loc = b.fr.evaluate(COLLET, 3)["n"]
    check("2. « autour du réticule » : couche réduite à la sphère", 0 < loc < tout, f"{loc} / {tout}")
    avant = comptes(b); cliquer(b, "neckPlus"); d = ecart(avant, comptes(b))
    dmax = b.fr.evaluate("""() => { const v = S.v, out = []; for (let i = 0; i < v.n; i++) if (v.labels[i] !== v.init[i]) {
        const x = i % v.nx, y = Math.floor(i / v.nx) % v.ny, z = Math.floor(i / (v.nx * v.ny));
        out.push(Math.hypot(x - 20, y - 20, z - 28) * 0.4); } return Math.max(...out); }""")
    check("2. voxels ajoutés seulement dans la sphère", set(d) == {2, 3} and d[3] > 0 and dmax <= 1.0 + 1e-6, f"{d}, distance max {dmax:.2f} mm")
    b.fr.evaluate("(() => { const c = document.getElementById('neckLocal'); c.checked = false; c.dispatchEvent(new Event('change')); })()")
    a1 = b.compte(3)

    # ------------------------------------------------------------------ 3. bug « Retoucher » resté allumé, nouveau bleb
    b.fr.evaluate("document.getElementById('evalAdd').click()")
    check("3. « + Nouveau bleb » : Bleb 1 retouché marqué ✓, seul l'outil ouvert est allumé",
          boutons(b, "on") == ["Bleb 3(ajouté):Dessiner"] and boutons(b, "done") == ["Bleb 1:Retoucher"], f"{boutons(b, 'on')} {boutons(b, 'done')}")
    check("3. nouveau bleb : on commence en Navigation", mode_actif(b) == "navigate", mode_actif(b))
    check("3. nouveau bleb vide : pas de collet, boutons désactivés", b.fr.evaluate("document.getElementById('neckPlus').disabled && !S.neck"))
    b.page.wait_for_timeout(400); b.peindre_axial()                       # dessin sur l'anévrisme (coupe k = 28)
    avant = comptes(b); nouveau = 5
    check("3. nouveau bleb dessiné : toujours rien en blanc avant « + » / « − »", avant[nouveau] > 0 and b.fr.evaluate(COLLET, nouveau)["n"] == 0)
    cliquer(b, "neckPlus"); d = ecart(avant, comptes(b))
    check("3. après « + » : couche de l'anévrisme qui touche le nouveau bleb en blanc", b.fr.evaluate(COLLET, nouveau)["labels"] == [2])
    check("3. « + » sur le nouveau bleb : il grandit dans l'anévrisme seulement", set(d) == {2, nouveau} and d[nouveau] > 0, str(d))
    b.fr.evaluate("[...document.querySelectorAll('#evalOpts .row button')].find(x => x.textContent === 'Supprimer' && x.closest('.row').previousElementSibling.textContent.includes('ajouté')).click()")

    # ------------------------------------------------------------------ 4. outils Anévrismes / Artères : pas de collet
    b.fr.evaluate("(() => { const x = document.getElementById('segEdit'); if (!x.classList.contains('on')) x.click(); })()")
    check("4. outil anévrisme / artères : pas de boutons collet, rien de surligné",
          b.fr.evaluate("document.getElementById('neckBox').style.display") == "none" and not b.fr.evaluate("!!S.neck"))
    b.fr.evaluate("document.querySelector('#segBrushes button[data-label=\"1\"]').click()")
    check("4. outil Artères : pas de boutons collet", b.fr.evaluate("document.getElementById('neckBox').style.display") == "none")
    check("4. outil anévrisme / artères : s'ouvre en Navigation, choisir « Artères » ne passe pas au pinceau", mode_actif(b) == "navigate", mode_actif(b))
    b.fr.evaluate("document.getElementById('segEdit').click()")

    # ------------------------------------------------------------------ 5. enregistrement
    nv = b.page.evaluate("window.values.length")
    cliquer(b, "evalSave")
    b.page.wait_for_function(f"window.values.length > {nv} && window.values[window.values.length-1].save")
    val = b.page.evaluate("window.values[window.values.length-1]")
    check("5. enregistré : Bleb 1 « retouche » avec sa couche ajoutée", val["verdicts"] == {"3": "retouche"} and val["counts"]["3"] == a1 > n0[3],
          f"{val['verdicts']} {val['counts']}")
    check("aucune erreur JavaScript", not b.errors, str(b.errors))
print(f"\n{sum(OK)}/{len(OK)} vérifications réussies")
raise SystemExit(0 if all(OK) else 1)
