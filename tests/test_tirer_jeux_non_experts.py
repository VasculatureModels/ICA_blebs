"""Tests de outils/tirer_jeux_non_experts.py. Auteurs : Fakhrielddine Bader, Florent Autrusseau.
Lancement (dossier du dépôt) : python tests/test_tirer_jeux_non_experts.py

Cohorte fictive aux effectifs réels de décembre 2026 : 218 cas = 144 éligibles (dont 110 tirés pour JB, GG, VL) +
21 découpes A_VERIFIER + 51 exclusions de l'étude + 2 cas de cas_exclus.txt. Patients fictifs RCAN_99_…"""
import csv
import json
import sys
import tempfile
import traceback
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import tirer_jeux_non_experts as T   # noqa: E402

RAISONS = ([("contact anevrisme/arteres >= 0,65", 18), (">= 8 morceaux d'arteres", 8), ("7 morceaux d'arteres", 7),
            ("contraste des vaisseaux faible", 7), ("contact 0,60-0,65", 5), ("arteres > 8 % de la decoupe", 5),
            ("segmentation ne correspond pas a l'image (source CAS1)", 1)])
REMARQUES = ["DECOUPE_AGRANDIE:96"] * 6 + ["BORD_DU_VOLUME;DECOUPE_AGRANDIE:80"] * 2 + \
            ["SUPPORT_LABELLISATION_DIFFERENT"] * 6 + ["NOMBRE_DE_BLEBS_INCOHERENT"] * 3 + \
            ["AUTRE_ANEVRISME_DANS_LA_DECOUPE"] * 2 + ["AUTRE_ANEVRISME_DANS_LA_DECOUPE;SUPPORT_LABELLISATION_DIFFERENT"] * 2


def paire(c):
    return [f"images/{c}.nii.gz ; images/{c}.seg.nii.gz", f"images/{c}.nii.gz ; images/{c}_blebs.seg.nii.gz"]


def ecrire_playlist(p, cas, entete="# playlist"):
    lignes = [entete]
    for c in cas:
        lignes += paire(c)
    p.write_text("\n".join(lignes) + "\n", encoding="utf-8")


def monde(root: Path):
    """Écrit les entrées ; renvoie les ensembles attendus."""
    cas = [f"RCAN_99_{i:03d}_S_0.4__ICA_1" for i in range(1, 219)]
    aid = {c: c.split("__")[0] for c in cas}
    cas[5] = "RCAN_99_005_S_0.4__ICA_2"; aid[cas[5]] = "RCAN_99_005_S_0.4_A3"   # second anévrisme d'un patient
    elig, averif, excl, exclus2 = cas[:144], cas[144:165], cas[165:216], cas[216:]
    communs, jb, gg, vl = elig[:20], elig[20:50], elig[50:80], elig[80:110]
    ecrire_playlist(root / "playlist_globale.txt", list(reversed(cas)))
    ecrire_playlist(root / "playlist_eligibles.txt", elig)
    for code, propres in (("JB", jb), ("GG", gg), ("VL", vl)):
        ecrire_playlist(root / f"playlist_{code}.txt", sorted(communs + propres))
    (root / "cas_exclus.txt").write_text("# Cas exclus\n" + "".join(f"{c} ; segmentation médiocre ; ok\n" for c in exclus2),
                                         encoding="utf-8")
    with open(root / "crops_manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["analysis_id", "status", "remarks", "file_blebs"]); w.writeheader()
        for c in cas:
            st, rem = ("A_VERIFIER", REMARQUES[averif.index(c)]) if c in averif else ("OK", "")
            w.writerow({"analysis_id": aid[c], "status": st, "remarks": rem, "file_blebs": f"{c}_blebs.seg.nii.gz"})
    raisons = [r for r, n in RAISONS for _ in range(n)]
    with open(root / "exclusions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["analysis_id", "groupe", "raison"]); w.writeheader()
        for c, r in zip(excl, raisons):
            w.writerow({"analysis_id": aid[c], "groupe": "X", "raison": r})
    return dict(cas=cas, elig=elig, communs=communs, gg=gg, deja=set(elig[:110]), libres=set(elig[110:]),
                jamais={excl[-1], *exclus2})


def run(root, out="out", **kw):
    return T.tirer(root, root / "crops_manifest.csv", root / "exclusions.csv", root / out, out=lambda *a: None, **kw)


def lire(p):
    return [ln.strip() for ln in Path(p).read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]


def cas_du_jeu(p):
    return {Path(ln.split(";")[0].strip()).name.split(".nii")[0] for ln in lire(p)}


def test_jeux_fa_copie_gg_et_trois_jeux_disjoints():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); m = monde(t)
        info = run(t)
        o = t / "out"
        assert cas_du_jeu(o / "playlist_FA.txt") == set(m["communs"]) | set(m["gg"])
        assert lire(o / "playlist_FA.txt") == lire(t / "playlist_GG.txt")              # mêmes lignes, même ordre
        propres = {k: set(v) for k, v in info["propres"].items()}
        assert {k: len(v) for k, v in propres.items()} == {"LP": 30, "FB": 30, "AM": 30}
        assert propres["FB"] < m["libres"]                                           # FB : 30 des 34 éligibles
        reste = m["libres"] - propres["FB"]                                          # les 4 autres : LP et AM, 2 et 2
        assert len(reste & propres["LP"]) == 2 and len(reste & propres["AM"]) == 2
        assert not (propres["LP"] & propres["FB"] or propres["LP"] & propres["AM"] or propres["FB"] & propres["AM"])
        tous = set().union(*propres.values())
        assert not tous & m["deja"] and not tous & m["jamais"]                       # ni experts/formation, ni exclus
        for k in ("LP", "FB", "AM"):
            entries = lire(o / f"playlist_{k}.txt")
            assert len(entries) == 2 * (20 + len(propres[k])) and all(";" in e for e in entries)
            assert cas_du_jeu(o / f"playlist_{k}.txt") == set(m["communs"]) | propres[k]
            assert [e for e in entries[1::2] if "_blebs" not in e] == []             # paires phase 1 / phase 2


def test_les_plus_propres_d_abord_et_meme_melange_pour_chacun():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); monde(t)
        info = run(t)
        rows = {r["cas"]: r for r in csv.DictReader(open(t / "out" / "tirage_non_experts.csv", encoding="utf-8"))}
        pris = [int(r["niveau"]) for r in rows.values() if r["groupe"] in ("LP", "FB", "AM")]
        restants = [int(r["niveau"]) for r in rows.values() if r["groupe"] == "non_tire"]
        assert max(pris) <= min(restants), (max(pris), min(restants))
        assert info["disponibles_par_niveau"] == {0: 34, 1: 8, 2: 17, 3: 9, 4: 37}, info["disponibles_par_niveau"]
        assert sum(r["groupe"] == "jamais" for r in rows.values()) == 3
        assert rows["RCAN_99_164_S_0.4__ICA_1"]["niveau"] == "4"           # pire motif : autre anévrisme
        assert info["propres_par_niveau"]["FB"] == {0: 30}
        for niv in range(5):                                               # LP et AM : même mélange de niveaux
            n = [info["propres_par_niveau"][k].get(niv, 0) for k in ("LP", "AM")]
            assert max(n) - min(n) <= 1, (niv, n)
        assert {r["groupe"] for r in rows.values()} >= {"commun", "propre_JB", "propre_GG", "propre_VL"}


def test_reproductible_et_aucun_ecrasement():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); monde(t)
        a, b = run(t, "a"), run(t, "b")
        assert a["propres"] == b["propres"]
        assert run(t, "c", graine=1)["propres"] != a["propres"]
        try:
            run(t, "a")
            raise AssertionError("écrasement accepté")
        except T.TirageError as e:
            assert "existe déjà" in str(e)
        assert json.loads((t / "a" / "tirage_non_experts.json").read_text())["graine"] == T.GRAINE


def test_motif_inconnu_ou_entrees_incoherentes_refuses():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); monde(t)
        p = t / "exclusions.csv"
        p.write_text(p.read_text(encoding="utf-8").replace("contraste des vaisseaux faible", "motif nouveau", 1),
                     encoding="utf-8")
        for out, attendu in (("x", "motif nouveau"),):
            try:
                run(t, out)
                raise AssertionError("motif inconnu accepté")
            except T.TirageError as e:
                assert attendu in str(e) and not (t / out).exists()
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); m = monde(t)
        ecrire_playlist(t / "playlist_VL.txt", sorted(m["communs"][1:] + m["elig"][80:110]))   # 19 communs
        try:
            run(t)
            raise AssertionError("19 cas communs acceptés")
        except T.TirageError as e:
            assert "cas communs" in str(e)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); monde(t)
        try:
            run(t, propres_par_lecteur={"FB": 30, "LP": 60, "AM": 30})
            raise AssertionError("trop de cas demandés acceptés")
        except T.TirageError as e:
            assert "nécessaires" in str(e)


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t(); ok += 1; print(f"OK    {t.__name__}")
        except Exception:
            print(f"FAIL  {t.__name__}"); traceback.print_exc()
    print(f"RESUME : {ok} OK, {len(tests) - ok} FAIL")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
