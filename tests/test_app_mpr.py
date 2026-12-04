"""
Tests de l'application app_mpr.py sur des volumes synthétiques : aucun fichier patient requis.

Auteurs : Fakhrielddine Bader, Florent Autrusseau.
Fichier ajouté le 16/11/2026 par Fakhrielddine Bader.

Lancement (dossier du dépôt) :
    python tests/test_app_mpr.py

Vérifie : enregistrement des réponses et colonnes du CSV ; ordre aléatoire des cas (propre à chaque passation,
phase 1 toujours avant phase 2, conservé à la reprise) ; « 0 bleb » : phase 2 ignorée et NIfTI sans bleb
enregistré ; reprise d'une passation interrompue ; refus de reprise si la playlist a changé ; aucune réponse
modifiable après coup ; bouton de démarrage masqué pendant le test ; évaluation dans le panneau du viewer
(rien sous le viewer), nom du patient jamais affiché ; verdict par bleb en phase 2 (« Supprimer » retiré du
masque enregistré, verdict incohérent avec les corrections refusé) ; pas d'aperçu final (phase 3) ;
correction de la segmentation initiale (02/12/2026) : colonnes du CSV, masque enregistré, option BLEB_EDIT_SEG ;
mode étude (19/11/2026) : chaque identifiant (JB, GG, VL) ouvre sa propre playlist ; identifiant libre
(20/11/2026) : tirage de cas parmi ceux de l'étude, résultats à part.
Formation (03/12/2026) : bouton sur l'écran d'accueil, seulement les cas annotés par un seul expert, une vue par cas,
ni le nom du patient ni celui de l'expert affichés, rien d'enregistré, bouton absent pendant un test.
« − / + Collet » : masqué sauf avec BLEB_COLLET=1. Identifiant FULL : tous les cas de playlist_FULL.txt, à part.
Imprime RESUME : X OK, Y FAIL ; code de sortie 1 si au moins un échec. Les lignes « missing ScriptRunContext »
affichées par Streamlit pendant les tests sont normales (application lancée sans serveur).
"""

import csv
import os
import sys
import tempfile
import traceback
from pathlib import Path

import nrrd
import numpy as np
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app_mpr.py")
HEADER = {"space": "left-posterior-superior", "space directions": np.eye(3), "space origin": np.zeros(3),
          "kinds": ["domain"] * 3, "encoding": "raw"}


def write_case(folder: Path, name: str, n: int = 24, two_blebs: bool = False, no_bleb: bool = False) -> list[str]:
    """Un cas synthétique : image, segmentation (artère 1, anévrisme 2) et segmentation avec blebs (3, 4).
    Renvoie les deux lignes de playlist du cas."""
    x, y, z = np.mgrid[:n, :n, :n]
    seg = np.zeros((n, n, n), np.uint16)
    seg[(y - n // 2) ** 2 + (z - n // 2) ** 2 <= 4] = 1
    seg[(x - n // 2) ** 2 + (y - n // 2 - 5) ** 2 + (z - n // 2) ** 2 <= 16] = 2
    blebs = seg.copy()
    if not no_bleb:
        blebs[((x - n // 2) ** 2 + (y - n // 2 - 9) ** 2 + (z - n // 2) ** 2 <= 4) & (seg == 2)] = 3
    if two_blebs:
        blebs[((x - n // 2 - 4) ** 2 + (y - n // 2 - 5) ** 2 + (z - n // 2) ** 2 <= 4) & (seg == 2)] = 4
    nrrd.write(str(folder / f"{name}.nrrd"), (100.0 * (seg > 0) + x).astype(np.float32), HEADER)
    nrrd.write(str(folder / f"{name}.seg.nrrd"), seg, HEADER)
    nrrd.write(str(folder / f"{name}_blebs.seg.nrrd"), blebs, HEADER)
    return [f"images/{name}.nrrd ; images/{name}.seg.nrrd", f"images/{name}.nrrd ; images/{name}_blebs.seg.nrrd"]


class Workdir:
    """Dossier temporaire : images/, playlist.txt et sorties de l'application (BLEB_OUTPUT_DIR)."""

    def __init__(self, cases, **kw):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "images").mkdir()
        self.lines = []
        for c in cases:
            self.add(c, **kw)
        self._old = (list(sys.argv), os.environ.get("BLEB_OUTPUT_DIR"), os.environ.get("BLEB_PLAYLIST_DIR"))

    def add(self, name, **kw):
        self.lines += write_case(self.root / "images", name, **kw)
        (self.root / "playlist.txt").write_text("\n".join(self.lines) + "\n", encoding="utf-8")

    def remove(self, name):
        self.lines = [ln for ln in self.lines if f"/{name}." not in ln and f"/{name}_blebs." not in ln]
        (self.root / "playlist.txt").write_text("\n".join(self.lines) + "\n", encoding="utf-8")

    def __enter__(self):
        sys.argv = ["app_mpr.py", str(self.root / "playlist.txt")]
        os.environ["BLEB_OUTPUT_DIR"] = str(self.root / "sorties")
        return self

    def __exit__(self, *exc):
        sys.argv = self._old[0]
        for k, v in (("BLEB_OUTPUT_DIR", self._old[1]), ("BLEB_PLAYLIST_DIR", self._old[2])):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def rows(self):
        with open(self.root / "sorties" / "notes_observateurs.csv", newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))


def new_app(observer="obs"):
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    at.sidebar.text_input[0].set_value(observer).run()
    return at


def button(at, text):
    found = [b for b in at.button if text in b.label]
    assert len(found) == 1, f"bouton « {text} » : {[b.label for b in at.button]}"
    return found[0]


def started_app(observer="obs"):
    at = new_app(observer)
    button(at, "Démarrer le test").click().run()
    assert not at.exception, at.exception
    return at


_CLICK = [0]


def viewer_sends(at, **value):
    """Simule ce que le viewer renvoie (les tests ne pilotent pas le navigateur) : réponses du panneau
    « Évaluation » et, avec save=True, un clic sur son bouton « Enregistrer »."""
    if value.pop("save", False):
        _CLICK[0] += 1
        value["save"] = _CLICK[0]
    at.session_state["_test_viewer_value"] = value
    at.run()
    assert not at.exception, at.exception
    at.session_state["_test_viewer_value"] = None      # le viewer de l'image suivante n'a encore rien renvoyé
    at.run()


def current_case(at, w, observer="obs"):
    """Nom du cas affiché (le nom du patient n'est plus à l'écran) : position courante de la session et ordre
    aléatoire recalculé comme dans app_mpr.ordered_cases (graine « observateur|session »)."""
    import random
    run_id = at.session_state["run_id"]
    idx = at.session_state[f"idx_{observer}_{run_id}_{(w.root / 'playlist.txt').resolve()}"]
    order = list(range(len(w.lines) // 2))
    random.Random(f"{observer}|{run_id}").shuffle(order)
    seg = w.lines[2 * order[idx // 2] + idx % 2].split(";")[1].strip()
    return Path(seg).name.split("__")[0]


def phase(at):
    return at.subheader[0].value


def answer(at, n_blebs):
    """Phase 1 : choisit un nombre de blebs dans le panneau et enregistre."""
    assert "Phase 1/2" in phase(at), phase(at)
    viewer_sends(at, n_blebs=n_blebs, save=True)


def save(at, verdicts=None):
    """Phase 2 : enregistre ; verdicts = choix de l'observateur ({label: "retouche" | "supprime"}), les autres
    blebs sont gardés tels quels."""
    assert "Phase 2/2" in phase(at), phase(at)
    viewer_sends(at, verdicts={str(k): v for k, v in (verdicts or {}).items()}, save=True)


def corrected(w):
    import nibabel as nib
    files = sorted((w.root / "sorties" / "resultats").glob("corrections_*/*.nii.gz"))
    return {f.name: np.asarray(nib.load(str(f)).dataobj) for f in files}


def test_full_case_and_csv_columns_unchanged():
    with Workdir(["P1__ICA_1"], two_blebs=True) as w:
        at = started_app()
        assert "Cas 1 / 1" in phase(at) and "Phase 1/2" in phase(at)
        answer(at, 2)
        assert "Phase 2/2" in phase(at)
        save(at)                                                  # pré-segmentation validée sans modification
        assert any("Merci" in t.value for t in at.title)
        rows = w.rows()
        assert [r["phase"] for r in rows] == ["comptage", "segmentation"] and rows[0]["nb_blebs"] == "2"
        assert rows[1]["segmentation"].endswith("P1__ICA_1_blebs.seg.nrrd") and rows[1]["irm"].endswith("P1__ICA_1.nrrd")
        assert rows[1]["voxels_blebs_initial"] == rows[1]["voxels_blebs_corrige"] and rows[1]["phase2_ignoree"] == ""
        out = corrected(w)[Path(rows[1]["fichier_correction_nifti"]).name]          # rien de modifié : NIfTI quand même
        assert rows[1]["export_nifti"] == "ok"
        assert np.array_equal(out, nrrd.read(str(w.root / "images" / "P1__ICA_1_blebs.seg.nrrd"))[0])   # = la pré-segmentation
        assert list(rows[0]) == [
            "horodatage", "observateur", "session", "position", "cas_playlist", "phase", "irm", "segmentation",
            "nb_blebs", "voxels_blebs_initial", "voxels_blebs_corrige", "fichier_correction_nifti", "export_nifti",
            "phase2_ignoree", "verdict_blebs", "nb_blebs_final",   # colonnes d'origine + 2 colonnes à la fin
            "segmentation_modifiee", "voxels_anevrisme_ajoutes", "voxels_anevrisme_retires",   # + 5 colonnes (02/12/2026)
            "voxels_arteres_ajoutes", "voxels_arteres_retires"]
        assert rows[0]["verdict_blebs"] == "" and rows[1]["verdict_blebs"] == "3:garde; 4:garde"
        assert rows[0]["nb_blebs_final"] == "" and rows[1]["nb_blebs_final"] == "2"
        assert rows[0]["segmentation_modifiee"] == "" and rows[1]["segmentation_modifiee"] == "non"
        assert [rows[1][k] for k in ("voxels_anevrisme_ajoutes", "voxels_anevrisme_retires", "voxels_arteres_ajoutes",
                                     "voxels_arteres_retires")] == ["0", "0", "0", "0"]


def test_zero_bleb_skips_phase_2_and_saves_bleb_free_mask():
    with Workdir([]) as w:
        w.add("A__ICA_1", two_blebs=True)                         # pré-segmentation avec 2 blebs
        w.add("B__ICA_1", no_bleb=True)                           # pré-segmentation sans bleb
        at = started_app()
        answer(at, 0)
        answer(at, 0)                                             # phase 2 ignorée : on est passé au cas suivant
        assert any("Merci" in t.value for t in at.title)
        rows = {(Path(r["segmentation"]).name, r["phase"]): r for r in w.rows()}
        assert len(rows) == 4
        for name in ("A__ICA_1", "B__ICA_1"):
            r = rows[(f"{name}_blebs.seg.nrrd", "segmentation")]
            base = nrrd.read(str(w.root / "images" / f"{name}.seg.nrrd"))[0]
            assert r["phase2_ignoree"] == "oui" and r["export_nifti"] == "ok" and r["voxels_blebs_corrige"] == ""
            assert r["nb_blebs_final"] == "0"
            out = corrected(w)[Path(r["fichier_correction_nifti"]).name]
            assert out.max() == 2                                 # plus aucun bleb
            assert np.array_equal(out, base)                      # = la segmentation d'origine, sans bleb
        assert rows[("A__ICA_1_blebs.seg.nrrd", "segmentation")]["voxels_blebs_initial"].count(":") == 2
        assert rows[("B__ICA_1_blebs.seg.nrrd", "segmentation")]["voxels_blebs_initial"] == ""


def test_phase2_shown_after_zero_when_skip_disabled():
    import os
    os.environ["BLEB_SKIP_PHASE2"] = "0"
    try:
        with Workdir(["A__ICA_1"], two_blebs=True) as w:
            at = started_app()
            answer(at, 0)                                         # « 0 bleb »… mais la phase 2 est montrée
            assert "Phase 2/2" in phase(at), phase(at)
            save(at, {4: "supprime"})
            r = w.rows()[1]
            assert r["phase2_ignoree"] == "" and r["verdict_blebs"] == "3:garde; 4:supprime"
    finally:
        del os.environ["BLEB_SKIP_PHASE2"]


def test_nothing_under_the_viewer_and_patient_name_is_hidden():
    with Workdir(["RCAN_01_311_S_0.4__ICA_2"], two_blebs=True) as w:
        at = started_app()
        assert not at.sidebar.checkbox                              # plus d'option « Masquer le nom du patient »
        for where in ("Phase 1/2", "Phase 2/2"):
            assert where in phase(at)
            assert not at.radio and not at.main.button           # ni question ni bouton sous le viewer
            assert not any("valuation" in m.value for m in at.markdown)
            assert "RCAN" not in phase(at) and "anévrisme" not in phase(at)    # nom du patient jamais affiché
            if where == "Phase 1/2":
                answer(at, 2)
        assert w.rows()[0]["nb_blebs"] == "2"


def test_save_needs_an_answer_and_one_click_saves_once():
    with Workdir(["A__ICA_1", "B__ICA_1"]) as w:
        at = started_app()
        csv_file = w.root / "sorties" / "notes_observateurs.csv"
        viewer_sends(at, save=True)                               # « Enregistrer » sans réponse : ignoré
        assert not csv_file.exists() and "Cas 1 / 2" in phase(at)
        viewer_sends(at, n_blebs=7, save=True)                    # réponse hors des choix proposés : ignorée
        assert not csv_file.exists()
        _CLICK[0] += 1
        at.session_state["_test_viewer_value"] = {"n_blebs": 1, "save": _CLICK[0]}
        at.run()
        at.run()                                                  # le même clic revient à la relance suivante
        at.run()
        assert len(w.rows()) == 1, w.rows()                       # enregistré une seule fois


def test_without_choice_blebs_are_kept_and_unknown_choices_ignored():
    with Workdir(["P1__ICA_1", "P2__ICA_1"], two_blebs=True) as w:
        at = started_app()
        answer(at, 2)
        viewer_sends(at, verdicts={}, save=True)                  # aucun choix : enregistré, blebs gardés
        assert len(w.rows()) == 2 and w.rows()[1]["verdict_blebs"] == "3:garde; 4:garde"
        assert w.rows()[1]["voxels_blebs_initial"] == w.rows()[1]["voxels_blebs_corrige"]
        answer(at, 2)
        viewer_sends(at, verdicts={"3": "correct", "4": "bof"}, save=True)   # anciens codes / codes inconnus : ignorés
        assert w.rows()[3]["verdict_blebs"] == "3:garde; 4:garde"


def test_deleted_bleb_is_removed_from_saved_mask():
    with Workdir(["P1__ICA_1"], two_blebs=True) as w:
        at = started_app()
        answer(at, 1)
        save(at, {4: "supprime"})
        row = w.rows()[1]
        assert row["verdict_blebs"] == "3:garde; 4:supprime" and row["export_nifti"] == "ok"
        assert w.rows()[0]["nb_blebs"] == "1" and row["nb_blebs_final"] == "1"   # phase 1 et masque final concordent
        assert row["voxels_blebs_initial"].count(":") == 2 and row["voxels_blebs_corrige"].startswith("3:")
        assert "4:" not in row["voxels_blebs_corrige"]
        pre = nrrd.read(str(w.root / "images" / "P1__ICA_1_blebs.seg.nrrd"))[0]
        out = corrected(w)[Path(row["fichier_correction_nifti"]).name]
        assert int((out == 4).sum()) == 0 and int((out == 3).sum()) == int((pre == 3).sum())   # bleb 1 intact
        assert int((out == 2).sum()) == int((pre == 2).sum()) + int((pre == 4).sum())          # bleb 2 rendu à l'anévrisme


def _case_labels(w, name):
    """Labels de la pré-segmentation (phase 2) tels que le viewer les reçoit : recadrés, en RAS+."""
    from mpr_utils import load_case
    root = w.root / "images"
    return load_case(str(root / f"{name}.nrrd"), str(root / f"{name}_blebs.seg.nrrd"), margin=12)["labels"].copy()


def test_segmentation_correction_is_recorded():
    """02/12/2026 : correction de l'anévrisme et des artères (outil « Corriger l'anévrisme / les artères »)."""
    from mpr_utils import pack
    with Workdir(["P1__ICA_1"], two_blebs=True) as w:
        at = started_app()
        answer(at, 2)
        lab = _case_labels(w, "P1__ICA_1")
        a2 = lab == 2
        near = np.zeros_like(a2)
        for ax in range(3):
            near |= np.roll(a2, 1, axis=ax) | np.roll(a2, -1, axis=ax)
        neck = (lab == 1) & near                                      # artère au contact de l'anévrisme : le collet
        lab[neck] = 2                                                 # pinceau « Anévrismes »
        erased = np.argwhere((lab == 2) & ~neck)[-3:]                 # 3 voxels de l'anévrisme d'origine (pas du collet)
        lab[tuple(erased.T)] = 0                                      # gomme « Anévrismes » : remis au fond
        viewer_sends(at, verdicts={}, edited=True, labels_gz=pack(lab), save=True)
        row = w.rows()[1]
        assert row["verdict_blebs"] == "3:garde; 4:garde"                # blebs intacts : gardés
        assert row["segmentation_modifiee"] == "oui"
        assert row["voxels_arteres_retires"] == str(int(neck.sum())) and row["voxels_arteres_ajoutes"] == "0"
        assert row["voxels_anevrisme_ajoutes"] == str(int(neck.sum())) and row["voxels_anevrisme_retires"] == "3"
        pre = nrrd.read(str(w.root / "images" / "P1__ICA_1_blebs.seg.nrrd"))[0]
        out = corrected(w)[Path(row["fichier_correction_nifti"]).name]
        assert int((out == 1).sum()) == int((pre == 1).sum()) - int(neck.sum())
        assert int((out >= 2).sum()) == int((pre >= 2).sum()) + int(neck.sum()) - 3
        assert int((out == 3).sum()) == int((pre == 3).sum()) and int((out == 4).sum()) == int((pre == 4).sum())


def test_neck_tools_only_with_bleb_collet_1():
    old = os.environ.get("BLEB_COLLET")
    os.environ["BLEB_COLLET"] = "1"
    try:
        with Workdir(["P1__ICA_1"], two_blebs=True):
            at = started_app()
            at.session_state["_test_viewer_value"] = None
            at.run()
            assert at.session_state["_test_viewer_args"]["neck_tools"] is False     # phase 1 : rien à corriger
            answer(at, 2)
            at.run()
            assert at.session_state["_test_viewer_args"]["neck_tools"] is True
    finally:
        os.environ.pop("BLEB_COLLET", None)
        if old is not None:
            os.environ["BLEB_COLLET"] = old


def test_viewer_gets_the_segmentation_tool_in_phase_2_only_unless_disabled():
    for env, expected in ((None, True), ("0", False)):
        old = os.environ.pop("BLEB_EDIT_SEG", None)
        if env is not None:
            os.environ["BLEB_EDIT_SEG"] = env
        try:
            with Workdir(["P1__ICA_1"], two_blebs=True):
                at = started_app()
                at.session_state["_test_viewer_value"] = None
                at.run()
                args1 = at.session_state["_test_viewer_args"]
                assert args1["seg_edit"] is False and args1["editable"] is False   # phase 1 : rien à corriger
                answer(at, 2)
                at.run()
                args2 = at.session_state["_test_viewer_args"]
                assert args2["seg_edit"] is expected and args2["artery_label"] == 1, (env, args2["seg_edit"])
                ids = {c["id"] for c in args2["classes"]}
                assert {1, 2, 3, 4} <= ids, ids                               # pinceaux « Artères » et « Anévrismes »
                assert args2["neck_tools"] is False                           # « − / + Collet » masqué par défaut
        finally:
            os.environ.pop("BLEB_EDIT_SEG", None)
            if old is not None:
                os.environ["BLEB_EDIT_SEG"] = old


def test_counted_one_bleb_but_none_in_final_mask_is_visible_in_csv():
    with Workdir([]) as w:
        w.add("A__ICA_1", no_bleb=True)                           # aucun bleb pré-segmenté
        at = started_app()
        answer(at, 1)                                             # l'observateur en compte 1 en phase 1
        save(at)                                                  # puis n'en dessine aucun en phase 2
        rows = w.rows()
        assert rows[0]["nb_blebs"] == "1" and rows[1]["nb_blebs_final"] == "0"   # l'écart se lit dans le tableau
        assert rows[1]["voxels_blebs_corrige"] == "" and rows[1]["verdict_blebs"] == ""


def test_no_final_preview_next_case_directly():
    """Phase 3 retirée : après la phase 2, le cas suivant s'affiche directement (phase 1)."""
    with Workdir(["A__ICA_1", "B__ICA_1"], two_blebs=True) as w:
        at = started_app()
        answer(at, 2)
        save(at, {4: "supprime"})
        assert "Cas 2 / 2" in phase(at) and "Phase 1/2" in phase(at), phase(at)
        assert not any("Aperçu" in s.value or "phase 3" in s.value.lower() for s in at.subheader)
        assert not at.dataframe and not at.button and len(w.rows()) == 2
        answer(at, 0)                                              # « 0 bleb » : fin du test
        assert any("Merci" in t.value for t in at.title) and w.rows()[-1]["phase2_ignoree"] == "oui"


def test_retouch_without_change_is_refused():
    with Workdir(["P1__ICA_1"], two_blebs=True) as w:
        at = started_app()
        answer(at, 2)
        _CLICK[0] += 1
        at.session_state["_test_viewer_value"] = {"verdicts": {"3": "retouche"}, "save": _CLICK[0]}
        at.run()
        assert any("aucune retouche" in e.value for e in at.error), [e.value for e in at.error]   # message en haut de page
        assert len(w.rows()) == 1 and "Phase 2/2" in phase(at)     # rien d'enregistré, on reste sur le cas
        save(at)
        assert len(w.rows()) == 2 and w.rows()[1]["verdict_blebs"] == "3:garde; 4:garde"


def run_all_with_zero(at, n_cases):
    for _ in range(n_cases):
        answer(at, 0)


def test_random_order_per_session_phase_1_first():
    names = [f"N{i}__ICA_1" for i in range(6)]
    with Workdir(names) as w:
        orders = []
        for obs in ("obs_a", "obs_b", "obs_c"):
            at = started_app(obs)
            run_all_with_zero(at, 6)
            rows = [r for r in w.rows() if r["observateur"] == obs]
            assert [int(r["position"]) for r in rows] == list(range(12))              # on avance toujours
            assert [r["phase"] for r in rows] == ["comptage", "segmentation"] * 6    # phase 1 avant phase 2
            seq = [int(r["cas_playlist"]) for r in rows]
            assert seq[0::2] == seq[1::2] and sorted(seq[0::2]) == [1, 2, 3, 4, 5, 6]   # chaque cas une fois
            orders.append(seq[0::2])
        assert any(o != [1, 2, 3, 4, 5, 6] for o in orders), orders   # l'ordre de la playlist n'est pas suivi
        assert len({tuple(o) for o in orders}) > 1, orders             # et il diffère d'une passation à l'autre


def test_resume_keeps_the_same_random_order():
    names = [f"N{i}__ICA_1" for i in range(5)]
    with Workdir(names) as w:
        at = started_app()
        answer(at, 1)
        save(at)                                                  # 1er cas terminé
        answer(at, 2)                                             # 2e cas : phase 1 seulement
        session = w.rows()[0]["session"]
        shown = at.subheader[0].value

        at2 = new_app()                                           # page rechargée / navigateur rouvert
        assert not [b for b in at2.button if "Démarrer" in b.label]
        resume = button(at2, "Reprendre le test")
        assert "3 / 10" in resume.label, resume.label
        resume.click().run()
        assert at2.subheader[0].value == shown                    # même cas, même phase qu'avant l'interruption
        save(at2)
        run_all_with_zero(at2, 3)
        assert any("Merci" in t.value for t in at2.title)
        rows = w.rows()
        assert {r["session"] for r in rows} == {session}          # même passation, pas une nouvelle
        assert [int(r["position"]) for r in rows] == list(range(10))
        cases = [int(r["cas_playlist"]) for r in rows]
        assert cases[0::2] == cases[1::2] and sorted(cases[0::2]) == [1, 2, 3, 4, 5]   # ordre tiré au départ conservé
        assert not [b for b in new_app("autre").button if "Reprendre" in b.label]     # autre observateur : rien à reprendre


def test_new_run_instead_of_resume():
    with Workdir(["A__ICA_1", "B__ICA_1"]) as w:
        at = started_app()
        answer(at, 1)
        at2 = new_app()
        button(at2, "Nouveau test").click().run()
        assert "Cas 1 / 2" in phase(at2) and "Phase 1/2" in phase(at2)
        answer(at2, 1)
        assert len({r["session"] for r in w.rows()}) == 2         # deux passations distinctes, rien d'écrasé


def test_resume_refused_when_playlist_changed():
    with Workdir(["A__ICA_1", "B__ICA_1"]) as w:
        at = started_app()
        answer(at, 1)
        rated = Path(w.rows()[0]["segmentation"]).name.replace(".seg.nrrd", "")
        w.remove(rated)                                           # le cas déjà noté sort de la playlist
        w.add("D__ICA_1")
        at2 = new_app()
        assert not [b for b in at2.button if "Reprendre" in b.label], [b.label for b in at2.button]
        button(at2, "Démarrer le test").click().run()
        assert "Cas 1 / 2" in phase(at2) and "Phase 1/2" in phase(at2)


def test_no_way_back_and_no_start_button_during_test():
    with Workdir(["A__ICA_1", "B__ICA_1"]) as w:
        at = started_app()
        assert not at.button                                       # test en cours : ni démarrage, ni navigation
        answer(at, 1)
        assert not at.button and "Phase 2/2" in phase(at)          # impossible de revenir à la phase 1
        save(at)
        assert "Cas 2 / 2" in phase(at) and not at.button          # impossible de revenir au cas 1
        assert len(w.rows()) == 2


class StudyWorkdir(Workdir):
    """Mode étude : lancement sans playlist en argument ; playlist_JB/GG/VL.txt dans BLEB_PLAYLIST_DIR."""

    def __init__(self, sets):
        super().__init__([])
        for obs, cases in sets.items():
            lines = []
            for c in cases:
                lines += write_case(self.root / "images", c)
            (self.root / f"playlist_{obs}.txt").write_text("# jeu " + obs + "\n" + "\n".join(lines) + "\n",
                                                           encoding="utf-8")

    def __enter__(self):
        sys.argv = ["app_mpr.py"]
        os.environ["BLEB_OUTPUT_DIR"] = str(self.root / "sorties")
        os.environ["BLEB_PLAYLIST_DIR"] = str(self.root)
        return self


def test_study_mode_each_identifier_opens_its_own_playlist():
    sets = {"JB": ["C1__ICA_1", "J1__ICA_1"], "GG": ["C1__ICA_1", "G1__ICA_1"], "VL": ["C1__ICA_1", "V1__ICA_1"]}
    with StudyWorkdir(sets) as w:
        for typed, obs in (("jb", "JB"), (" GG ", "GG"), ("VL", "VL")):
            at = started_app(typed)
            assert any(OBS_NAMES[obs] in c.value for c in at.sidebar.caption), [c.value for c in at.sidebar.caption]
            assert "Cas 1 / 2" in phase(at)
            answer(at, 0)
            answer(at, 0)
            assert any("Merci" in t.value for t in at.title)
        rows = w.rows()
        assert {r["observateur"] for r in rows} == {"JB", "GG", "VL"}
        for obs, cases in sets.items():
            seen = {Path(r["segmentation"]).name.split(".")[0].replace("_blebs", "") for r in rows if r["observateur"] == obs}
            assert seen == set(cases), (obs, seen)                 # uniquement les cas de son jeu


def test_non_expert_identifiers_open_their_playlists_in_the_study_files():
    """04/12/2026 : FA, LP, FB, AM sont des identifiants de l'étude (pas des identifiants libres) ; FA a le jeu de GG."""
    sets = {"GG": ["C1__ICA_1", "G1__ICA_1"], "FA": ["C1__ICA_1", "G1__ICA_1"], "LP": ["C1__ICA_1", "L1__ICA_1"]}
    with StudyWorkdir(sets) as w:
        for typed, obs in (("fa", "FA"), ("LP", "LP")):
            at = started_app(typed)
            assert not any("hors étude" in x.value for x in at.sidebar.warning), [x.value for x in at.sidebar.warning]
            assert "Cas 1 / 2" in phase(at)
            answer(at, 0)
            answer(at, 0)
            assert any("Merci" in t.value for t in at.title)
        rows = w.rows()                                            # journal de l'étude, pas notes_libres.csv
        assert {r["observateur"] for r in rows} == {"FA", "LP"}
        for obs in ("FA", "LP"):
            seen = {Path(r["segmentation"]).name.split(".")[0].replace("_blebs", "") for r in rows if r["observateur"] == obs}
            assert seen == set(sets[obs]), (obs, seen)
        assert not (w.root / "sorties" / "notes_libres.csv").exists()
        at = started_app("AM")                                     # jeu pas encore copié : message clair
        assert any("introuvable" in e.value for e in at.error), [e.value for e in at.error]


def test_reread_identifier_gg_r_keeps_gg_session_intact():
    """Relecture du 30/11/2026 : GG_R ouvre son propre jeu (un cas) ; la passation complète de GG reste intacte."""
    sets = {"JB": ["C1__ICA_1", "J1__ICA_1"], "GG": ["C1__ICA_1", "G1__ICA_1"], "VL": ["C1__ICA_1", "V1__ICA_1"],
            "GG_R": ["C1__ICA_1"]}
    with StudyWorkdir(sets) as w:
        at = started_app("GG")
        answer(at, 0)
        answer(at, 0)
        assert any("Merci" in t.value for t in at.title)
        gg_before = [r for r in w.rows() if r["observateur"] == "GG"]
        at = started_app("gg_r")                                   # casse ignorée
        assert any("relecture" in c.value for c in at.sidebar.caption), [c.value for c in at.sidebar.caption]
        assert "Cas 1 / 1" in phase(at)
        answer(at, 0)
        assert any("Merci" in t.value for t in at.title)
        rows = w.rows()
        assert [r for r in rows if r["observateur"] == "GG"] == gg_before          # GG inchangé
        seen = {Path(r["segmentation"]).name.split(".")[0].replace("_blebs", "") for r in rows
                if r["observateur"] == "GG_R"}
        assert seen == {"C1__ICA_1"}, seen
        res = w.root / "sorties" / "resultats"
        assert len(list(res.glob("resultats_GG_R_*.csv"))) == 1 and len(list(res.glob("resultats_GG_2*.csv"))) == 1


def test_free_identifier_gets_random_cases_stored_apart():
    """Identifiant libre (20/11/2026), sans playlist des éligibles : tirage parmi les cas de l'étude, résultats à part."""
    sets = {"JB": ["C1__ICA_1", "J1__ICA_1"], "GG": ["C1__ICA_1", "G1__ICA_1"], "VL": ["C1__ICA_1", "V1__ICA_1"]}
    all_cases = {"C1__ICA_1", "J1__ICA_1", "G1__ICA_1", "V1__ICA_1"}
    os.environ["BLEB_FREE_N_CASES"] = "2"
    try:
        with StudyWorkdir(sets) as w:
            out = w.root / "sorties"
            drawn = []
            for typed in ("test", "TEST"):                      # même identifiant (casse ignorée) : mêmes cas
                at = started_app(typed)
                assert any("hors étude" in x.value for x in at.sidebar.warning), [x.value for x in at.sidebar.warning]
                assert "Cas 1 / 2" in phase(at)
                answer(at, 0)
                answer(at, 0)
                assert any("Merci" in t.value for t in at.title)
                with open(out / "notes_libres.csv", newline="", encoding="utf-8") as f:
                    rows = list(csv.DictReader(f))
                last = rows[-1]["session"]
                drawn.append({Path(r["segmentation"]).name.split(".")[0].replace("_blebs", "")
                              for r in rows if r["session"] == last})
            assert {r["observateur"] for r in rows} == {"TEST"}
            assert len(drawn[0]) == 2 and drawn[0] <= all_cases and drawn[0] == drawn[1], drawn
            assert not (out / "notes_observateurs.csv").exists()          # rien dans le journal de l'étude
            assert len(list((out / "resultats" / "libres").glob("resultats_TEST_*.csv"))) == 2
            assert not list((out / "resultats").glob("resultats_*.csv"))  # rien à côté des passations de l'étude
    finally:
        del os.environ["BLEB_FREE_N_CASES"]


def test_full_identifier_gets_all_cases_of_its_playlist_stored_apart():
    """Identifiant FULL (03/12/2026) : tous les cas de playlist_FULL.txt (pas de tirage), résultats à part."""
    sets = {"JB": ["C1__ICA_1"], "GG": ["G1__ICA_1"], "VL": ["V1__ICA_1"]}
    with StudyWorkdir(sets) as w:
        (w.root / "images_full").mkdir()
        lines = []
        for c in ("F1__ICA_1", "F2__ICA_1", "F3__ICA_1"):
            lines += [ln.replace("images/", "images_full/") for ln in write_case(w.root / "images_full", c)]
        (w.root / "playlist_FULL.txt").write_text("# images complètes\n" + "\n".join(lines) + "\n", encoding="utf-8")
        out = w.root / "sorties"
        at = started_app("full")                                   # casse ignorée
        warn = " ".join(x.value for x in at.sidebar.warning)
        assert "hors étude" in warn and "images complètes" in warn and "tirés au hasard" not in warn, warn
        assert "Cas 1 / 3" in phase(at)
        for _ in range(3):
            answer(at, 0)
        assert any("Merci" in t.value for t in at.title)
        with open(out / "notes_libres.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        assert {r["observateur"] for r in rows} == {"FULL"}
        seen = {Path(r["segmentation"]).name.split(".")[0].replace("_blebs", "") for r in rows}
        assert seen == {"F1__ICA_1", "F2__ICA_1", "F3__ICA_1"}, seen     # tous les cas, sans tirage
        assert all("images_full" in r["segmentation"] for r in rows)
        assert not (out / "notes_observateurs.csv").exists()               # rien dans le journal de l'étude
        assert len(list((out / "resultats" / "libres").glob("resultats_FULL_*.csv"))) == 1


def test_full_identifier_without_its_playlist_is_blocked():
    with StudyWorkdir({"JB": ["C1__ICA_1"], "GG": ["G1__ICA_1"], "VL": ["V1__ICA_1"]}) as w:
        at = new_app("FULL")
        assert any("playlist_FULL.txt" in e.value and "pas encore disponible" in e.value for e in at.sidebar.error), \
            [e.value for e in at.sidebar.error]
        assert not (w.root / "sorties" / "notes_libres.csv").exists()


def _free_session(w, typed, n):
    """Passation complète d'un identifiant hors étude (« 0 bleb » partout) ; renvoie les cas vus et le bandeau."""
    at = started_app(typed)
    banner = " ".join(x.value for x in at.sidebar.warning)
    assert f"Cas 1 / {n}" in phase(at), phase(at)
    for _ in range(n):
        answer(at, 0)
    with open(w.root / "sorties" / "notes_libres.csv", newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["observateur"] == typed.strip().upper()]
    last = rows[-1]["session"]
    return {Path(r["segmentation"]).name.split(".")[0].replace("_blebs", "") for r in rows if r["session"] == last}, banner


def _write_playlist(w, name, cases):
    lines = []
    for c in cases:
        lines += write_case(w.root / "images", c)
    (w.root / name).write_text("# " + name + "\n" + "\n".join(lines) + "\n", encoding="utf-8")


def test_free_and_glob_identifiers_draw_from_eligibles_and_whole_cohort():
    """Identifiant libre : cas éligibles (playlist_eligibles.txt). GLOB… : toute la cohorte (playlist_globale.txt)."""
    sets = {"JB": ["E1__ICA_1"], "GG": ["E2__ICA_1"], "VL": ["E3__ICA_1"]}
    eligibles = ["E1__ICA_1", "E2__ICA_1", "E3__ICA_1", "E4__ICA_1"]
    cohorte = eligibles + ["N1__ICA_1", "N2__ICA_1", "N3__ICA_1", "N4__ICA_1", "N5__ICA_1", "N6__ICA_1"]
    os.environ["BLEB_FREE_N_CASES"] = "3"
    try:
        with StudyWorkdir(sets) as w:
            _write_playlist(w, "playlist_eligibles.txt", eligibles)
            _write_playlist(w, "playlist_globale.txt", cohorte)
            os.environ["BLEB_FREE_N_CASES"] = "4"                     # les 4 éligibles, dont E4 (dans aucun jeu de l'étude)
            seen, banner = _free_session(w, "autre", 4)
            assert "cas éligibles" in banner and seen == set(eligibles), (seen, banner)
            os.environ["BLEB_FREE_N_CASES"] = "3"
            glob_seen = set()
            for typed in ("glob", "GLOB-2", "GLOB-3", "GLOB-4"):       # « glob » = « GLOB » ; chaque identifiant : son tirage
                seen, banner = _free_session(w, typed, 3)
                assert "toute la cohorte" in banner and len(seen) == 3 and seen <= set(cohorte), (typed, seen, banner)
                glob_seen |= seen
            assert glob_seen - set(eligibles), glob_seen               # des cas non éligibles sont bien tirés
            assert not (w.root / "sorties" / "notes_observateurs.csv").exists()
    finally:
        del os.environ["BLEB_FREE_N_CASES"]


def test_glob_identifier_without_global_playlist_is_blocked():
    with StudyWorkdir({"JB": ["C1__ICA_1"], "GG": ["G1__ICA_1"], "VL": ["V1__ICA_1"]}) as w:
        at = new_app("GLOB")
        assert any("pas encore disponible" in e.value for e in at.sidebar.error), [e.value for e in at.sidebar.error]
        assert not (w.root / "sorties" / "notes_libres.csv").exists()


def _backup_targets(observer):
    """Passation d'un cas « 0 bleb » avec une sauvegarde UNCloud injoignable : renvoie le message d'échec,
    qui nomme chaque fichier par son chemin distant (relatif au dossier des résultats de l'étude)."""
    at = AppTest.from_file(APP, default_timeout=120)
    at.secrets["nextcloud"] = {"url": "http://127.0.0.1:9", "share_token": "jeton_de_test"}   # port fermé : échec immédiat
    at.run()                                                  # (les secrets doivent être posés avant le premier run)
    at.sidebar.text_input[0].set_value(observer).run()
    button(at, "Démarrer le test").click().run()
    _CLICK[0] += 1                                            # comme answer(at, 0), mais on lit la page juste après
    at.session_state["_test_viewer_value"] = {"n_blebs": 0, "save": _CLICK[0]}
    at.run()                                                  # (le message s'affiche au rechargement qui suit l'enregistrement)
    return " ".join(w.value for w in at.warning if "Sauvegarde distante" in w.value)


def test_remote_backup_puts_free_identifiers_under_libres():
    """Sauvegarde distante (21/11/2026) : CSV et masque final de chaque cas, y compris un cas « 0 bleb » (phase 2 ignorée) ;
    un identifiant hors étude arrive sous libres/, un observateur de l'étude à la racine."""
    sets = {"JB": ["C1__ICA_1", "J1__ICA_1"], "GG": ["C1__ICA_1", "G1__ICA_1"], "VL": ["C1__ICA_1", "V1__ICA_1"]}
    with StudyWorkdir(sets):
        msg = _backup_targets("TEST")
        assert "libres/resultats_TEST_" in msg, msg
        assert "libres/corrections_TEST_" in msg and "_blebs_corrige.nii.gz" in msg, msg   # masque du cas « 0 bleb »
        msg = _backup_targets("JB")
        assert "resultats_JB_" in msg and "corrections_JB_" in msg and "libres/" not in msg, msg


def test_study_identifier_is_not_a_free_identifier():
    with StudyWorkdir({"JB": ["C1__ICA_1"], "GG": ["G1__ICA_1"], "VL": ["V1__ICA_1"]}):
        at = new_app("jb")
        assert not at.sidebar.warning and any("Julien Boucherit" in c.value for c in at.sidebar.caption)


OBS_NAMES = {"JB": "Julien Boucherit", "GG": "Guillaume Geffroy", "VL": "Vincent L'Allinec"}


# --------------------------------------------------------------------------- #
# Formation (03/12/2026) : cas annotés par un seul expert, un par écran, anonymes, en lecture seule, sans identifiant
# --------------------------------------------------------------------------- #
def write_formation(root: Path) -> Path:
    """Dossier de formation fictif : experts EXA et EXB (jamais les identifiants de l'étude), deux cas communs (retirés
    de la formation), un cas propre à EXA et deux à EXB. Noms comme les sorties de l'application (« casNNN_<cas>_corrige.nii.gz »)."""
    import nibabel as nib
    n = 24
    x, y, z = np.mgrid[:n, :n, :n]

    def seg(blebs):
        s = np.zeros((n, n, n), np.uint8)
        s[(y - 12) ** 2 + (z - 12) ** 2 <= 4] = 1
        s[(x - 12) ** 2 + (y - 17) ** 2 + (z - 12) ** 2 <= 16] = 2
        for k, cx in enumerate(blebs):
            s[((x - cx) ** 2 + (y - 21) ** 2 + (z - 12) ** 2 <= 4)] = 3 + k
        return s

    files = {"EXA": {"cas003_RCAN_99_900_blebs_corrige": [12], "cas010_RCAN_99_901_blebs_corrige": [10, 14],
                     "cas004_RCAN_99_902_blebs_corrige": []},
             "EXB": {"cas021_RCAN_99_900_blebs_corrige": [12, 16], "cas002_RCAN_99_901_blebs_corrige": [10],
                     "cas005_RCAN_99_903_blebs_corrige": [12], "cas006_RCAN_99_904_blebs_corrige": [11]}}
    base = root / "formation"
    for expert, cases in files.items():
        (base / expert).mkdir(parents=True)
        for name, blebs in cases.items():
            nib.save(nib.Nifti1Image(seg(blebs), np.diag([0.4, 0.4, 0.4, 1])), str(base / expert / f"{name}.nii.gz"))
    return base


class Formation:
    """BLEB_FORMATION_DIR pointe vers un dossier de formation fictif pendant le test."""

    def __init__(self, root: Path, missing=False):
        self.dir = root / "rien" if missing else write_formation(root)

    def __enter__(self):
        self._old = os.environ.get("BLEB_FORMATION_DIR")
        os.environ["BLEB_FORMATION_DIR"] = str(self.dir)
        return self

    def __exit__(self, *exc):
        if self._old is None:
            os.environ.pop("BLEB_FORMATION_DIR", None)
        else:
            os.environ["BLEB_FORMATION_DIR"] = self._old


def all_text(at) -> str:
    parts = [e.value for kind in ("markdown", "caption", "subheader", "info", "warning", "error") for e in getattr(at, kind)]
    return "\n".join(str(p) for p in parts) + "\n".join(b.label for b in at.button)


def test_formation_shows_only_single_expert_cases_one_view_anonymous():
    with Workdir(["A__ICA_1"]) as w, Formation(w.root):
        at = AppTest.from_file(APP, default_timeout=120)
        at.run()
        assert not at.exception, at.exception
        button(at, "Formation").click().run()                    # sans identifiant
        at.session_state["_test_viewer_value"] = None             # les tests lisent les arguments envoyés au viewer
        at.run()
        assert "Formation" in at.subheader[0].value

        def go(d):                                               # clic « Cas suivant » / « Cas précédent » du viewer
            _CLICK[0] += 1
            at.session_state["_test_viewer_value"] = {"nav": d, "t": _CLICK[0]}
            at.run()
            assert not at.exception, at.exception
            at.run()                                             # valeur gardée par Streamlit : pas de second saut

        assert not [b for b in at.button if "Suivant" in b.label or "Précédent" in b.label]   # dans le viewer
        seen = []
        for step in range(3):
            args = at.session_state["_test_viewer_args"]
            text = all_text(at)
            for hidden in ("RCAN", "corrige", "EXA", "EXB"):                     # ni patient ni expert affichés
                assert hidden not in text, (hidden, text)
            assert args["mode"] == "formation" and args["sync"] is False and args["case_text"] == ""
            assert len(args["panes"]) == 1 and args["panes"][0]["title"] == "", args["panes"]
            seen.append((args["case_title"], args["has_prev"], args["has_next"], args["panes"][0]["subtitle"]))
            if step < 2:
                go(1)
        # cas communs (RCAN_99_900 et 901, annotés par EXA et EXB) retirés ; restent 902 (EXA), 903 et 904 (EXB)
        assert seen == [("Cas 1 / 3", False, True, "0 bleb"), ("Cas 2 / 3", True, True, "1 bleb"),
                        ("Cas 3 / 3", True, False, "1 bleb")], seen
        go(1)                                                    # déjà au dernier cas : on y reste
        assert at.session_state["_test_viewer_args"]["case_title"] == "Cas 3 / 3"
        go(-1)
        assert at.session_state["_test_viewer_args"]["case_title"] == "Cas 2 / 3"
        button(at, "Quitter la formation").click().run()
        assert any("Saisissez votre identifiant" in i.value for i in at.info) and button(at, "Formation")
        assert not (w.root / "sorties").exists()                  # lecture seule : rien n'est écrit


def test_formation_is_not_offered_during_a_test_and_missing_folder_is_explained():
    with Workdir(["A__ICA_1"]) as w, Formation(w.root):
        at = new_app()
        assert button(at, "Formation")                            # identifiant saisi, test pas encore démarré
        at = started_app()
        assert not [b for b in at.button if "Formation" in b.label]
        assert "Phase 1/2" in phase(at)
    with Workdir(["A__ICA_1"]) as w, Formation(w.root, missing=True):
        at = AppTest.from_file(APP, default_timeout=120)
        at.run()
        button(at, "Formation").click().run()
        assert not at.exception, at.exception
        assert any("sous-dossier par expert" in m.value for m in at.warning), [m.value for m in at.warning]


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    ok = fail = 0
    for t in tests:
        try:
            t()
            ok += 1
            print(f"OK    {t.__name__}")
        except Exception:
            fail += 1
            print(f"FAIL  {t.__name__}")
            traceback.print_exc()
    print(f"RESUME : {ok} OK, {fail} FAIL")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
