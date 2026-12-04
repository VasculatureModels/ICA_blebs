#!/usr/bin/env python3
"""Tirage des jeux des lecteurs non experts (FA, LP, FB, AM), après l'étude des trois experts (JB, GG, VL).

Auteurs : Fakhrielddine Bader, Florent Autrusseau.
Historique : 04/12/2026, v1.0.0 (décision de F. Bader) : LP, FB, AM, 30 cas propres chacun, même mélange de niveaux.
            04/12/2026, v1.1.0 (décision de F. Bader, après le premier tirage) : FB prend les 34 éligibles jamais tirés
            (34 cas propres) ; LP et AM se partagent les suivants (30 chacun, même mélange de niveaux) ; noms complets
            de LP (Louise Piecuch) et AM (Adrien Marque).
            04/12/2026, v1.2.0 (décision de F. Bader) : tous les lecteurs ont 50 cas. FB prend 30 des 34 éligibles
            jamais tirés (tirés au hasard, graine) ; LP et AM se partagent le reste (les 4 éligibles restants d'abord).

Jeux (50 cas chacun, au format de l'application) :
  - FA : exactement le jeu de GG (20 cas communs + les 30 cas propres de GG) ;
  - LP, FB, AM : les 20 cas COMMUNS de l'étude (ceux de JB, GG et VL, comparés entre experts et non-experts) + des cas
    PROPRES, jamais vus par aucun autre lecteur (ni JB, GG, VL, ni les deux autres non-experts) : 30 chacun
    (PROPRES) ; ces cas propres servent à l'entraînement du réseau de neurones, pas à la comparaison.

Les 90 cas propres viennent de toute la cohorte (playlist_globale.txt, 218 cas), hors des 110 cas déjà tirés pour JB,
GG et VL (donc hors des cas montrés en formation), en prenant les cas les plus « propres » d'abord (NIVEAUX) :
  0  éligible jamais tiré (34 cas en décembre 2026) ;
  1  découpe à vérifier pour une raison de forme seulement (découpe agrandie, bord du volume) ;
  2  exclusion légère de l'étude (contact 0,60-0,65, artères > 8 % de la découpe, 7 morceaux d'artères) ;
  3  découpe à vérifier pour une pré-segmentation des blebs incohérente (le lecteur corrige justement les blebs) ;
  4  exclusion forte (contact >= 0,65, >= 8 morceaux d'artères, contraste faible, autre anévrisme dans la découpe).
Jamais tirés : segmentation qui ne correspond pas à l'image ; cas_exclus.txt (segmentation de l'anévrisme médiocre).
Un cas a le niveau de son pire motif. Un motif inconnu arrête le tirage (à classer d'abord dans NIVEAUX).
Dans un même niveau, l'ordre est tiré au hasard (graine). Les groupes de lecteurs (GROUPES) se servent l'un après
l'autre : FB d'abord (30 des 34 éligibles jamais tirés, au hasard), puis LP et AM (les 4 éligibles restants, puis
les niveaux suivants) ; dans
un groupe, les cas sont distribués à tour de rôle (chaque cas au lecteur qui a le moins de cas de son niveau), pour
que LP et AM aient le même mélange de niveaux.

Entrées (lecture seule) :
  --dossier      dossier de l'application : playlist_globale.txt, playlist_eligibles.txt, playlist_JB/GG/VL.txt,
                 cas_exclus.txt ;
  --manifeste    crops_manifest.csv des découpes (analysis_id, statut, remarques) ; JAMAIS donné aux lecteurs ;
  --exclusions   exclusions_etude_20261117.csv (dépôt CAS1, configs/) : analysis_id, groupe, raison.
Sorties (dossier NEUF) : playlist_FA/LP/FB/AM.txt ; tirage_non_experts.csv (groupe, niveau et motif de chaque cas) et
tirage_non_experts.json (graine, effectifs, empreintes). Les deux fichiers de tirage restent HORS du dépôt public.

Exemple :
    uv run python outils/tirer_jeux_non_experts.py --dossier . \\
        --manifeste ~/crops_mpr_cohorte_V3regle_nii_04mm_20261121/crops_manifest.csv \\
        --exclusions ~/Téléchargements/cas1_blebs_project/configs/exclusions_etude_20261117.csv \\
        --sortie ~/tirage_non_experts_20261204
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tirer_jeux import TirageError, lire_paires  # noqa: E402

VERSION = "tirer_jeux_non_experts_v1.2.0"
GRAINE = 20261204
EXPERTS = ("JB", "GG", "VL")
LECTEURS = (("LP", "Louise Piecuch"), ("FB", "Fakhrielddine Bader"), ("AM", "Adrien Marque"))   # 20 communs + propres
PROPRES = {"FB": 30, "LP": 30, "AM": 30}
GROUPES = (("FB",), ("LP", "AM"))                                        # ordre de service, du plus propre au moins
COPIES = (("FA", "Florent Autrusseau", "GG"),)                           # même jeu qu'un expert
JAMAIS = None
NIVEAUX = {
    # remarques des découpes A_VERIFIER (crops_manifest.csv, colonne remarks)
    "DECOUPE_AGRANDIE": 1,
    "BORD_DU_VOLUME": 1,
    "SUPPORT_LABELLISATION_DIFFERENT": 3,
    "NOMBRE_DE_BLEBS_INCOHERENT": 3,
    "AUTRE_ANEVRISME_DANS_LA_DECOUPE": 4,
    # raisons d'exclusion de l'étude (exclusions_etude_20261117.csv, colonne raison)
    "contact 0,60-0,65": 2,
    "arteres > 8 % de la decoupe": 2,
    "7 morceaux d'arteres": 2,
    ">= 8 morceaux d'arteres": 4,
    "contraste des vaisseaux faible": 4,
    "contact anevrisme/arteres >= 0,65": 4,
    "segmentation ne correspond pas a l'image (source CAS1)": JAMAIS,
    # cas_exclus.txt
    "cas_exclus.txt": JAMAIS,
}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def nom_cas(paire) -> str:
    """« RCAN_99_001_S_0.4__ICA_1 » : nom du fichier image de la paire, sans extension."""
    return Path(paire[0].split(";")[0].strip()).name.split(".nii")[0].split(".nrrd")[0]


def cas_de(playlist: Path) -> dict:
    return {nom_cas(p): p for p in lire_paires(playlist)}


def niveau(motifs: list[str]):
    """Niveau du pire motif ; None = jamais tiré ; erreur si un motif est inconnu."""
    inconnus = [m for m in motifs if m not in NIVEAUX]
    if inconnus:
        raise TirageError(f"motif(s) inconnu(s), à classer dans NIVEAUX : {sorted(set(inconnus))}")
    if any(NIVEAUX[m] is JAMAIS for m in motifs):
        return None
    return max(NIVEAUX[m] for m in motifs)


def tirer(dossier: Path, manifeste: Path, exclusions: Path, sortie: Path, graine: int = GRAINE,
          propres_par_lecteur: dict | None = None, out=print) -> dict:
    dossier, manifeste, exclusions, sortie = (p.expanduser() for p in (dossier, manifeste, exclusions, sortie))
    if sortie.exists():
        raise TirageError(f"--sortie existe déjà (aucun écrasement) : {sortie}")
    entrees = {n: dossier / n for n in ("playlist_globale.txt", "playlist_eligibles.txt", "cas_exclus.txt",
                                        *(f"playlist_{e}.txt" for e in EXPERTS))}
    for p in [*entrees.values(), manifeste, exclusions]:
        if not p.is_file():
            raise TirageError(f"fichier introuvable : {p}")

    globale = cas_de(entrees["playlist_globale.txt"])
    eligibles = set(cas_de(entrees["playlist_eligibles.txt"]))
    jeux = {e: cas_de(entrees[f"playlist_{e}.txt"]) for e in EXPERTS}
    communs = set.intersection(*(set(j) for j in jeux.values()))
    deja = set().union(*(set(j) for j in jeux.values()))
    if len(communs) != 20:
        raise TirageError(f"{len(communs)} cas communs à {', '.join(EXPERTS)} (20 attendus)")
    for nom, ens in (("éligibles", eligibles), *((f"jeu {e}", set(j)) for e, j in jeux.items())):
        if not ens <= set(globale):
            raise TirageError(f"{nom} : cas absents de playlist_globale.txt : {sorted(ens - set(globale))[:5]}")
    for e, j in jeux.items():                       # mêmes lignes que la playlist globale (mêmes fichiers)
        for c, paire in j.items():
            if paire != globale[c]:
                raise TirageError(f"jeu {e}, {c} : lignes différentes de playlist_globale.txt")

    # analysis_id <-> cas (fichier des blebs), statut et remarques des découpes
    lignes_m = list(csv.DictReader(open(manifeste, encoding="utf-8")))
    aid_de = {}
    remarques = {}
    for r in lignes_m:
        c = Path(r["file_blebs"]).name.replace("_blebs", "").split(".seg")[0]
        aid_de[c] = r["analysis_id"]
        if r.get("status") == "A_VERIFIER":
            remarques[c] = [x.split(":")[0] for x in (r.get("remarks") or "").split(";") if x]
    cas_par_aid = {a: c for c, a in aid_de.items()}
    manquants = set(globale) - set(aid_de)
    if manquants:
        raise TirageError(f"cas absents de {manifeste.name} : {sorted(manquants)[:5]}")

    motifs = {c: [] for c in globale}
    for c, rem in remarques.items():
        if c in motifs:
            motifs[c] += rem or ["A_VERIFIER sans remarque"]
    for r in csv.DictReader(open(exclusions, encoding="utf-8")):
        c = cas_par_aid.get(r["analysis_id"])
        if c is None:
            raise TirageError(f"{exclusions.name} : analysis_id inconnu du manifeste : {r['analysis_id']}")
        motifs[c].append(r["raison"].strip())
    for ln in entrees["cas_exclus.txt"].read_text(encoding="utf-8").splitlines():
        if ln.strip() and not ln.lstrip().startswith("#"):
            c = ln.split(";")[0].strip()
            if c not in motifs:
                raise TirageError(f"cas_exclus.txt : cas inconnu {c}")
            motifs[c].append("cas_exclus.txt")

    niv = {}
    for c in globale:
        if c in eligibles:
            if motifs[c]:
                raise TirageError(f"{c} est éligible mais a un motif d'exclusion : {motifs[c]}")
            niv[c] = 0
        elif not motifs[c]:
            raise TirageError(f"{c} n'est pas éligible et n'a aucun motif connu (incohérence des entrées)")
        else:
            niv[c] = niveau(motifs[c])

    candidats = [c for c in sorted(globale) if c not in deja and niv[c] is not None]
    n_propres = dict(propres_par_lecteur or PROPRES)
    if set(n_propres) != {code for code, _ in LECTEURS} or {c for g in GROUPES for c in g} != set(n_propres):
        raise TirageError(f"PROPRES et GROUPES doivent couvrir exactement {[c for c, _ in LECTEURS]}")
    besoin = sum(n_propres.values())
    if len(candidats) < besoin:
        raise TirageError(f"{len(candidats)} cas disponibles, {besoin} nécessaires")
    rng = random.Random(graine)
    cle = {c: rng.random() for c in candidats}
    retenus = sorted(candidats, key=lambda c: (niv[c], cle[c]))[:besoin]
    propres = {code: [] for code, _ in LECTEURS}
    par_niv = {code: Counter() for code in propres}
    reste = iter(retenus)
    for groupe_l in GROUPES:                        # groupe après groupe, dans l'ordre des niveaux
        for i in range(sum(n_propres[k] for k in groupe_l)):
            c = next(reste)                         # au lecteur du groupe qui a le moins de cas de ce niveau
            libres = [k for k in groupe_l if len(propres[k]) < n_propres[k]]
            code = min(libres, key=lambda k: (par_niv[k][niv[c]], len(propres[k]),
                                              (groupe_l.index(k) - i) % len(groupe_l)))
            propres[code].append(c)
            par_niv[code][niv[c]] += 1

    sortie.mkdir(parents=True)
    date = datetime.now()
    fichiers = {}

    def ecrire(code, nom, cas, entete):
        p = sortie / f"playlist_{code}.txt"
        lignes = [f"# Étude des observateurs, lecteurs non experts : jeu {code} ({nom}), {entete}",
                  f"# Tirage {VERSION}, graine {graine}, {date:%d/%m/%Y %H:%M}. Ne pas modifier : refaire le tirage.",
                  "# L'application mélange l'ordre des cas pour chaque passation."]
        for c in sorted(cas):
            lignes += list(globale[c])
        p.write_text("\n".join(lignes) + "\n", encoding="utf-8")
        fichiers[p.name] = sha256(p)

    for code, nom, source in COPIES:
        ecrire(code, nom, jeux[source], f"{len(jeux[source])} cas = exactement le jeu de {source}.")
    for code, nom in LECTEURS:
        ecrire(code, nom, sorted(communs) + propres[code],
               f"{len(communs) + n_propres[code]} cas = {len(communs)} communs (ceux de {', '.join(EXPERTS)}) + "
               f"{n_propres[code]} propres.")

    groupe = {c: "commun" for c in communs}
    for e in EXPERTS:
        groupe.update({c: f"propre_{e}" for c in set(jeux[e]) - communs})
    for code, lst in propres.items():
        groupe.update({c: code for c in lst})
    with open(sortie / "tirage_non_experts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["cas", "analysis_id", "groupe", "niveau", "motifs"])
        w.writeheader()
        for c in sorted(globale):
            w.writerow({"cas": c, "analysis_id": aid_de[c],
                        "groupe": groupe.get(c, "non_tire" if niv[c] is not None else "jamais"),
                        "niveau": "" if niv[c] is None else niv[c], "motifs": " | ".join(motifs[c])})
    par_niveau = {code: dict(sorted(Counter(niv[c] for c in lst).items())) for code, lst in propres.items()}
    info = {
        "version": VERSION, "date": date.isoformat(timespec="seconds"), "graine": graine, "n_propres": n_propres,
        "n_cohorte": len(globale), "n_eligibles": len(eligibles), "n_deja_tires": len(deja),
        "disponibles_par_niveau": dict(sorted(Counter(niv[c] for c in candidats).items())),
        "jamais": sorted(c for c in globale if niv[c] is None),
        "copies": {code: source for code, _, source in COPIES},
        "communs": sorted(communs), "propres": propres, "propres_par_niveau": par_niveau,
        "entrees": {str(p): sha256(p) for p in [*entrees.values(), manifeste, exclusions]},
        "playlists_sha256": fichiers,
    }
    (sortie / "tirage_non_experts.json").write_text(json.dumps(info, indent=2, ensure_ascii=False) + "\n",
                                                    encoding="utf-8")
    out(f"Cohorte {len(globale)} cas ; déjà tirés pour {', '.join(EXPERTS)} : {len(deja)} ; disponibles par niveau "
        f"(0 = le plus propre) : {info['disponibles_par_niveau']} ; jamais tirés : {len(info['jamais'])}")
    for code, nom, source in COPIES:
        out(f"  playlist_{code}.txt ({nom}) : jeu de {source}, {len(jeux[source])} cas")
    for code, nom in LECTEURS:
        out(f"  playlist_{code}.txt ({nom}) : {len(communs)} communs + {n_propres[code]} propres ; niveaux des propres "
            f"{par_niveau[code]}")
    out(f"Sorties : {sortie}")
    return info


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Tirage des jeux des lecteurs non experts (FA, LP, FB, AM).")
    ap.add_argument("--dossier", type=Path, default=Path("."), help="dossier de l'application (playlists)")
    ap.add_argument("--manifeste", required=True, type=Path, help="crops_manifest.csv (jamais donné aux lecteurs)")
    ap.add_argument("--exclusions", required=True, type=Path, help="exclusions_etude_20261117.csv (dépôt CAS1)")
    ap.add_argument("--graine", type=int, default=GRAINE)
    ap.add_argument("--sortie", required=True, type=Path)
    a = ap.parse_args(argv)
    try:
        tirer(a.dossier, a.manifeste, a.exclusions, a.sortie, a.graine)
    except (TirageError, KeyError) as e:
        print(f"ERREUR : {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
