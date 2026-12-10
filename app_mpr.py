"""
Évaluation de segmentations d'anévrismes cérébraux avec un viewer de type PACS :
coupes axiale / coronale / sagittale (défilement, zoom, fenêtrage), vue 3D, et pinceau / gomme sur les voxels
dans les trois plans pour corriger la segmentation des blebs.

Fichiers (dans le même dossier) :
    app_mpr.py   mpr_utils.py   mpr_viewer/index.html   mpr_viewer/mpr_core.js   playlist.txt

Installation :  pip install streamlit numpy nibabel pynrrd      (pynrrd : seulement pour les .nrrd)
Lancement    :  streamlit run app_mpr.py                        (étude : identifiant JB, GG ou VL -> sa playlist)
                streamlit run app_mpr.py -- ma_playlist.txt     (mode libre : tout identifiant, playlist donnée)

Playlist (.txt) : une entrée par ligne, au format « image ; segmentation » (la segmentation seule est acceptée).
Les entrées vont PAR PAIRES consécutives pour un même cas :
    1re entrée (phase 1) : segmentation artères (1) + anévrismes (2)            -> comptage des blebs
    2e  entrée (phase 2) : segmentation artères (1) + anévrismes (2) + blebs (3, 4, 5...) -> correction possible
Exemple :
    data/p01_mra.nii.gz ; data/p01_sans_blebs.seg.nrrd
    data/p01_mra.nii.gz ; data/p01_avec_blebs.seg.nrrd
    data/p02_mra.nii.gz ; data/p02_sans_blebs.seg.nrrd
    data/p02_mra.nii.gz ; data/p02_avec_blebs.seg.nrrd

Image et segmentation doivent avoir la même grille (mêmes dimensions et même géométrie). Formats : .nii, .nii.gz, .nrrd.
Chaque bleb a son propre label (3, 4, 5...) et sa couleur ; le pinceau peint avec le bleb choisi.
Ordre : les cas (paires) sont mélangés pour chaque passation (SHUFFLE_CASES), phase 1 toujours avant phase 2.
Si la phase 1 répond « 0 bleb », la phase 2 du cas est ignorée (SKIP_PHASE2_IF_ZERO_BLEBS) et notée comme telle dans le CSV.
Sortie : un NIfTI (labels, orientation et espace du fichier d'origine) par segmentation corrigée.

Reprise : une passation interrompue (page rechargée, navigateur fermé) est reprise là où elle s'était arrêtée, avec le
même identifiant d'observateur (« Reprendre le test »). L'ordre aléatoire des cas est celui tiré au début de la
passation. Une réponse enregistrée n'est plus modifiable : on avance toujours, sans retour en arrière.

« 0 bleb » en phase 1 : la phase 2 est ignorée, et un NIfTI sans aucun bleb (la pré-segmentation dont les blebs
sont rendus à l'anévrisme) est enregistré comme résultat du cas.

Auteurs : Fakhrielddine Bader, Florent Autrusseau.
Historique :
    Version d'origine (viewer MPR, pinceau / gomme sur les voxels, export NIfTI, ordre aléatoire) : Florent Autrusseau.
    Modifications du 16/11/2026, Fakhrielddine Bader : reprise d'une passation interrompue, identifiant de
    passation unique, bouton de démarrage masqué pendant le test, NIfTI sans bleb enregistré après « 0 bleb ».
    Décision par bleb pré-segmenté en phase 2 et nouvelle colonne verdict_blebs à la fin du CSV. Les autres colonnes et les noms des fichiers de sortie
    sont inchangés.
    Toute l'évaluation est dans le panneau gauche du viewer, à côté des images : nombre de blebs (phase 1), avis
    par bleb (phase 2) et bouton « Enregistrer ». Il n'y a plus rien sous le viewer. (Nom du patient affiché
    jusqu'au 19/11/2026, avec une option d'aveugle ; il n'est plus affiché depuis.)
    Phase 2 guidée : les outils (pinceau, gomme) n'apparaissent que pour le bleb à retoucher ou pour un
    bleb ajouté avec « + Nouveau bleb » ; seuls les blebs réellement pré-segmentés sont listés ; la partie
    « Affichage » du panneau est repliée. « Réinitialiser ce bleb » ne touche que le bleb en cours.
    Contrôles avant l'enregistrement de la phase 2, affichés dans le panneau : « Retoucher » sans retouche
    (bloquant) ; nombre de blebs différent de celui de la phase 1 (un second clic confirme).
    Nouvelle colonne nb_blebs_final : nombre de blebs de la segmentation enregistrée en phase 2.
    Aperçu final (« phase 3 ») après la phase 2 : ajouté le 17/11/2026, retiré le 19/11/2026.
    Un NIfTI résultat est écrit pour chaque phase 2, même sans modification (c'est alors la pré-segmentation).
    Pinceau sphérique (3D) retiré du panneau : le pinceau peint uniquement dans la coupe affichée.
    17/11/2026, demandes de F. Autrusseau : plus de bouton « Correct » (sans choix, le bleb est gardé) ;
    « À corriger » devient « Retoucher », « Pas un bleb » devient « Supprimer » ; pinceau et gomme à 1 mm par
    défaut ; un bleb ajouté a « Dessiner » et « Supprimer » (supprimé en entier) ; double-clic sur le panneau
    gauche = plein écran (et retour). Colonne verdict_blebs : garde / retouche / supprime / ajoute.
    « Supprimer » un bleb pré-segmenté le retire tout de suite à l'écran (rendu à l'anévrisme, nom barré) ;
    un second clic le rétablit.
    19/11/2026, Fakhrielddine Bader, version de l'étude des observateurs :
    - chaque identifiant ouvre sa propre playlist (OBSERVERS : JB, GG, VL ; jeux de 60 cas, dont 20 communs) ;
      un identifiant inconnu est refusé (remplacé le 20/11/2026 par les identifiants libres). Avec une playlist en argument, mode libre (calibration, démonstration) ;
    - le nom du patient n'est plus affiché, dans aucune phase (option « Masquer le nom du patient » retirée) ;
    - phase 1 : la rangée d'outils (« Navigation », seul outil sans correction) n'est plus affichée ;
    - l'aperçu final (« phase 3 ») est retiré : après la phase 2, on passe directement au cas suivant.
    20/11/2026, Fakhrielddine Bader, retours des tests (Louise, Laurence, Adrien, F. Autrusseau) :
    - viewer : retouches d'un bleb conservées quand on y revient (bug) ; choix qui efface des retouches confirmé par
      un second clic ; réticule blanc en tirets ; progression visible en plein écran ; Shift + souris synchronise les vues ;
    - identifiant FULL (03/12/2026) : les 4 patients de playlist_FULL.txt, en images complètes, résultats à part ;
    - identifiant hors OBSERVERS (mode étude) : FREE_N_CASES cas tirés au hasard parmi les éligibles ; GLOB… : parmi
      toute la cohorte ; résultats à part (resultats/libres/) ;
    - jeux de l'étude : 50 cas (20 communs + 30 propres).
    02/12/2026, Fakhrielddine Bader, demandes de Romain et de F. Autrusseau :
    - phase 2 : « Corriger l'anévrisme / les artères » corrige la segmentation initiale (pinceau « Anévrismes » ou
      « Artères », gomme), sans jamais toucher un bleb. Nouvelles colonnes à la fin du CSV : segmentation_modifiee et
      voxels ajoutés / retirés à l'anévrisme et aux artères. BLEB_EDIT_SEG=0 retire l'outil (protocole de l'étude) ;
    - vue 3D : masquer une composante (anévrisme, bleb) laisse une surface fermée (le collet reste visible sur
      l'artère, comme dans Slicer) au lieu d'un trou ; rotation libre, sans blocage au-dessus ou au-dessous de l'objet.
    03/12/2026, Fakhrielddine Bader :
    - phase 2 : « − Collet » / « + Collet » pour un bleb (retouché ou nouveau) : chaque clic déplace d'une couche de
      voxels, en 3D, le collet entre le bleb et l'anévrisme ; après un clic, la couche que « + » ajouterait est en blanc
      (cachée au choix du pinceau ou de la gomme), le bleb garde sa couleur ; tout outil (bleb, anévrisme / artères)
      s'ouvre en Navigation (plus au pinceau) ;
    - « Retoucher » ne reste plus allumé quand on passe à un autre outil (annulé s'il n'y a pas eu de retouche,
      affiché « Retoucher ✓ » sinon) ; bilan de la correction de l'anévrisme et des artères écrit en clair.
    - formation des non-experts : bouton « Formation » sur l'écran d'accueil, sans identifiant ; les cas annotés par
      un seul expert, un par écran, en 3D, en lecture seule et anonymes (dossier formation/) ;
      « Cas précédent » / « Cas suivant » et plein écran (bouton ou double-clic) dans la fenêtre du viewer ;
    - « − / + Collet » masqué par défaut (BLEB_COLLET=1 l'affiche).
    - identifiant FULL : les 4 patients de playlist_FULL.txt en images complètes (sans découpe), résultats à part.
    04/12/2026, Fakhrielddine Bader (demande de Romain) :
    - données d'entrée (images/, images_full/, formation/) lues sur UNCloud si elles ne sont pas en local (section
      [donnees] des secrets, donnees_distantes.py) : elles quittent le dépôt GitHub.
    04/12/2026, Fakhrielddine Bader : identifiants des lecteurs non experts FA, LP, FB, AM (OBSERVERS), jeux tirés par
    outils/tirer_jeux_non_experts.py.

Décision par bleb en phase 2 : sans choix, un bleb pré-segmenté est gardé tel quel (« garde »). L'observateur peut
le retoucher (« Retoucher » : pinceau et gomme sur ce bleb seul) ou le supprimer (« Supprimer » : il est rendu à
l'anévrisme dans le NIfTI enregistré). Il peut ajouter un bleb manquant (« + Nouveau bleb », noté « ajoute »).
« Retoucher » sans aucune retouche bloque l'enregistrement.
"""

import csv
import hashlib
import os
import random
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import streamlit as st
import streamlit.components.v1 as components

import results_tools as rt
from donnees_distantes import DonneesDistantes
from mpr_utils import (
    counts_to_str,
    crop_bounds,
    label_counts,
    load_case,
    pack,
    read_volume,
    restore_native,
    save_labels_nifti,
    to_label_array,
    to_ras,
    unpack,
)

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
# Dossier de sortie : à côté du script (et NON relatif au dossier courant, qui peut changer ou disparaître).
# Peut être changé avec la variable d'environnement BLEB_OUTPUT_DIR.
BASE_DIR = Path(os.path.abspath(__file__)).parent
OUTPUT_DIR = Path(os.path.abspath(os.path.expanduser(os.environ.get("BLEB_OUTPUT_DIR", str(BASE_DIR)))))
RATINGS_FILE = OUTPUT_DIR / "notes_observateurs.csv"  # journal commun, mis à jour à chaque note
RESULTS_DIR = OUTPUT_DIR / "resultats"  # récapitulatifs CSV par passation + segmentations corrigées

# Étude des observateurs : identifiant -> (nom, playlist). Lancement SANS argument = mode étude : seul un identifiant
# de cette liste est accepté, et il ouvre sa propre playlist (dossier BLEB_PLAYLIST_DIR, par défaut celui du script).
# Lancement AVEC une playlist en argument = mode libre (calibration, démonstration) : tout identifiant est accepté.
OBSERVERS = {
    "JB": ("Julien Boucherit", "playlist_JB.txt"),
    "GG": ("Guillaume Geffroy", "playlist_GG.txt"),
    "VL": ("Vincent L'Allinec", "playlist_VL.txt"),
    # Relecture du 30/11/2026 : GG relit RCAN_01_010 (erreur de saisie signalée sur sa première lecture). Identifiant
    # distinct pour que cette session d'un seul cas ne remplace pas la passation complète de GG.
    "GG_R": ("Guillaume Geffroy (relecture)", "playlist_GG_R.txt"),
    # Lecteurs non experts (04/12/2026, outils/tirer_jeux_non_experts.py) : FA a exactement le jeu de GG ; LP, FB et AM
    # ont les 20 cas communs de l'étude (comparaison experts / non-experts) + des cas propres jamais vus par aucun autre
    # lecteur (entraînement du réseau de neurones) : 30 chacun (50 cas par lecteur). Mêmes fichiers de résultats que l'étude.
    "FA": ("Florent Autrusseau", "playlist_FA.txt"),
    "LP": ("Louise Piecuch", "playlist_LP.txt"),
    "FB": ("Fakhrielddine Bader", "playlist_FB.txt"),
    "AM": ("Adrien Marque", "playlist_AM.txt"),
    # Remplacement du 09/12/2026 : FA lit un cas neuf à la place d'un cas écarté. Identifiant distinct pour que
    # cette session d'un seul cas ne remplace pas la passation complète de FA.
    "FA_R": ("Florent Autrusseau (remplacement)", "playlist_FA_R.txt"),
    "VOIR": ("Exploration des cas exclus (hors etude, 10/12/2026)", "playlist_VOIR.txt"),
}
PLAYLIST_DIR = Path(os.path.abspath(os.path.expanduser(os.environ.get("BLEB_PLAYLIST_DIR", str(BASE_DIR)))))
# Identifiants hors étude, en mode étude (décision du 20/11/2026), FREE_N_CASES cas tirés au hasard :
#  - identifiant commençant par GLOBAL_PREFIX (« GLOB », « glob », « GLOB-LOUISE »…) : dans la playlist globale de toute
#    la cohorte, éligibles et non éligibles (GLOBAL_PLAYLIST) ;
#  - tout autre identifiant (identifiant libre) : parmi les cas éligibles (FREE_PLAYLIST, entrée du tirage de l'étude) ;
#    tant qu'elle n'existe pas, parmi les cas des trois playlists de l'étude.
# Tirage fixé par l'identifiant (même identifiant = mêmes cas, ce qui permet la reprise ; un autre identifiant donne un
# autre tirage) ; l'ordre reste mélangé à chaque passation. Résultats à part : FREE_RESULTS_DIR et FREE_RATINGS_FILE.
FREE_N_CASES = int(os.environ.get("BLEB_FREE_N_CASES", "50"))
FREE_PLAYLIST = Path(os.path.abspath(os.path.expanduser(
    os.environ.get("BLEB_FREE_PLAYLIST", str(PLAYLIST_DIR / "playlist_eligibles.txt")))))
GLOBAL_PREFIX = "GLOB"
GLOBAL_PLAYLIST = Path(os.path.abspath(os.path.expanduser(
    os.environ.get("BLEB_GLOBAL_PLAYLIST", str(PLAYLIST_DIR / "playlist_globale.txt")))))
# Identifiants à playlist fixe (03/12/2026) : hors étude (résultats à part, comme les identifiants libres), mais ils
# reçoivent TOUS les cas d'une playlist donnée, sans tirage (l'ordre reste mélangé à chaque passation).
#  - FULL : 4 patients en images complètes, sans découpe (images_full/, produit par l'outil CAS1
#    cohort_tools/cas1_export_observer_full.py, mêmes labels que les découpes). playlist_FULL.txt est dans le dépôt ;
#    images_full/ est en local ou sur UNCloud (04/12/2026, jamais dans le dépôt). L'application n'envoie au navigateur que la
#    boîte des labels + CROP_MARGIN_VOX, et l'export remet la correction dans le volume complet d'origine.
FIXED_PLAYLISTS = {"FULL": ("playlist_FULL.txt", "les 4 patients en images complètes (sans découpe)")}
FREE_RESULTS_DIR = RESULTS_DIR / "libres"
FREE_RATINGS_FILE = OUTPUT_DIR / "notes_libres.csv"
STUDY_RESULTS_DIR, STUDY_RATINGS_FILE = RESULTS_DIR, RATINGS_FILE
PLAYLIST_ARG = str(Path(sys.argv[1]).resolve()) if len(sys.argv) > 1 else None

SHUFFLE_CASES = True  # ordre des cas aléatoire pour chaque passation (False : ordre de la playlist)
# « 0 bleb » en phase 1 : la phase 2 du cas est ignorée (rien à corriger) et notée comme telle dans le CSV
# « 0 bleb » en phase 1 -> phase 2 ignorée (règle de l'étude). BLEB_SKIP_PHASE2=0 au lancement la désactive, pour
# une annotation de calibration où chaque bleb pré-segmenté doit être vu ; le comportement par défaut est inchangé.
SKIP_PHASE2_IF_ZERO_BLEBS = os.environ.get("BLEB_SKIP_PHASE2", "1").strip() != "0"
# Correction de la segmentation initiale (anévrisme, artères) en phase 2 (02/12/2026, demande de Romain et de
# F. Autrusseau) : bouton « Corriger l'anévrisme / les artères » du viewer. Activée par défaut ; BLEB_EDIT_SEG=0 au
# lancement la retire et redonne exactement le protocole de l'étude des observateurs (anévrisme et artères figés).
EDIT_SEGMENTATION = os.environ.get("BLEB_EDIT_SEG", "1").strip() != "0"
# « − Collet » / « + Collet » dans les outils des blebs : réservé à F. Bader, masqué par défaut (03/12/2026, décision
# avec F. Autrusseau). BLEB_COLLET=1 l'affiche.
NECK_TOOLS = os.environ.get("BLEB_COLLET", "0").strip() == "1"
# Formation des non-experts (03/12/2026) : bouton « Formation » sur l'écran d'accueil, sans identifiant. Chaque cas
# annoté par un seul expert est montré seul, en 3D et en lecture seule, sans le nom de l'expert ni celui du patient ;
# les cas annotés par plusieurs experts (cas communs) ne sont pas montrés. FORMATION_DIR contient un sous-dossier par
# expert (par exemple JB/ et VL/), avec ses segmentations (.nii.gz, .nii ou .nrrd, par exemple les fichiers
# « casNNN_<cas>_corrige.nii.gz » de resultats/corrections_<expert>_<session>/). Un cas est commun quand le même <cas>
# est dans deux dossiers. BLEB_FORMATION_EXPERTS="JB,VL" choisit les sous-dossiers (sinon : tous).
# Dossier en local ou sur UNCloud (04/12/2026, demande de Romain), jamais dans le dépôt.
FORMATION_DIR = Path(os.path.abspath(os.path.expanduser(os.environ.get("BLEB_FORMATION_DIR", str(BASE_DIR / "formation")))))
FORMATION_HEIGHT = 700
# Données d'entrée sur UNCloud (04/12/2026, demande de Romain) : avec une section [donnees] dans les secrets, un fichier
# d'images absent en local est téléchargé depuis UNCloud (même chemin relatif que dans le dépôt), dans un cache du
# serveur hors du dépôt. Sans cette section, tout est lu en local comme avant. Voir donnees_distantes.py.
REMOTE_DATA = DonneesDistantes.from_secrets(st, PLAYLIST_DIR)    # chemins relatifs au dossier des playlists


def data_file(path: str) -> str:
    """Chemin lisible d'un fichier de données : en local s'il existe, sinon copie téléchargée depuis UNCloud."""
    return path if REMOTE_DATA is None or Path(path).is_file() else REMOTE_DATA.fetch(path)


def data_listdir(path: Path) -> list[tuple[str, bool]]:
    """[(nom, est_un_dossier)] d'un dossier de données : en local s'il existe, sinon sur UNCloud."""
    if path.is_dir():
        return sorted((p.name, p.is_dir()) for p in path.iterdir())
    return REMOTE_DATA.listdir(path) if REMOTE_DATA is not None else []
EXPORT_NIFTI = True  # écrire le masque corrigé en NIfTI
CROP_MARGIN_VOX = 12  # marge (voxels) autour de la segmentation : seule cette région est envoyée au navigateur
MAX_VOXELS = 80_000_000  # au-delà (après recadrage), le cas est refusé

CSV_FIELDS = [
    "horodatage", "observateur", "session", "position", "cas_playlist", "phase", "irm", "segmentation",
    "nb_blebs", "voxels_blebs_initial", "voxels_blebs_corrige", "fichier_correction_nifti", "export_nifti",
    "phase2_ignoree", "verdict_blebs", "nb_blebs_final",
    # 02/12/2026 : corrections de la segmentation initiale (phase 2), voir seg_changes(). Ajoutées à la fin : les
    # colonnes précédentes ne bougent pas.
    "segmentation_modifiee", "voxels_anevrisme_ajoutes", "voxels_anevrisme_retires",
    "voxels_arteres_ajoutes", "voxels_arteres_retires",
]

# label -> (nom affiché, couleur par défaut)
LABELS = {
    1: ("Artères", "#d62728"),
    2: ("Anévrismes", "#1f77b4"),
}
# Chaque bleb a son propre label (3, 4, 5...), son nom (« Bleb 1 », « Bleb 2 »...) et sa couleur.
BLEB_COLORS = ["#ffd700", "#00e5ff", "#ff4dd2", "#7cfc00", "#ff8c00", "#b388ff", "#ff5252", "#40e0b0"]
MAX_BLEB_LABELS = 8  # nombre maximal de blebs distincts (bouton « + Nouveau bleb »)
# Textes du bloc « Évaluation » du panneau gauche du viewer
COUNT_QUESTION = "Nombre de blebs sur les anévrismes"            # phase 1
VERDICT_QUESTION = "Blebs pré-segmentés : retouchez ou supprimez si besoin"     # phase 2
ZERO_HINT = "Avec « 0 bleb », la phase 2 de ce cas sera ignorée : vous passerez directement au cas suivant."
PARENT_LABEL = 2  # classe que retrouve un voxel quand on gomme un bleb
ARTERY_LABEL = 1  # artères (vaisseau porteur compris)
# avis de l'observateur sur un bleb pré-segmenté (phase 2) : code écrit dans le CSV -> libellé affiché
# Phase 2 (décision de F. Autrusseau, 17/11/2026) : pas de bouton « Correct ». Sans choix, le bleb est gardé tel quel
# (« garde ») ; l'observateur peut le retoucher ou le supprimer. Un bleb ajouté est noté « ajoute ».
VERDICTS = {"retouche": "Retoucher", "supprime": "Supprimer"}  # codes écrits dans le CSV -> libellés des boutons
KEEP, ADDED = "garde", "ajoute"
BLEB_LABEL = 3  # premier label de bleb : tout label >= 3 est un bleb, et chaque bleb garde son label
FALLBACK_COLOR = "#999999"
VIEWER_HEIGHT = 820

BLEB_OPTIONS = {0: "0 bleb", 1: "1 bleb", 2: "2 blebs", 3: "3 blebs", 4: "> 3 blebs"}
PHASE_COUNT = "comptage"  # entrées 0, 2, 4... de la playlist
PHASE_SEG = "segmentation"  # entrées 1, 3, 5...


def phase_of(idx: int) -> str:
    return PHASE_COUNT if idx % 2 == 0 else PHASE_SEG


st.set_page_config(page_title="Évaluation de segmentations artérielles", layout="wide")

# Le nom du composant dépend du contenu des fichiers du viewer : le navigateur recharge donc le viewer dès
# qu'il change, au lieu de garder une ancienne version en cache.
_VIEWER_DIR = BASE_DIR / "mpr_viewer"
_VIEWER_VERSION = hashlib.md5(
    (_VIEWER_DIR / "index.html").read_bytes() + (_VIEWER_DIR / "mpr_core.js").read_bytes()
    + (_VIEWER_DIR / "formation.js").read_bytes()
).hexdigest()[:8]
_viewer = components.declare_component(f"mpr_viewer_{_VIEWER_VERSION}", path=str(_VIEWER_DIR))


def label_info(lab: int) -> tuple[str, str]:
    if lab >= BLEB_LABEL:
        k = lab - BLEB_LABEL
        return f"Bleb {k + 1}", BLEB_COLORS[k % len(BLEB_COLORS)]
    return LABELS.get(lab, (f"Label {lab}", FALLBACK_COLOR))


# --------------------------------------------------------------------------- #
# Playlist
# --------------------------------------------------------------------------- #
SEP = " ; "


def read_playlist(path: str) -> list[str]:
    """Une entrée par ligne : « image ; segmentation » ou « segmentation ». Chemins relatifs : dossier de la playlist."""
    base = Path(path).parent
    entries = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(";")]
        if len(parts) > 2 or not all(parts):
            raise ValueError(f"playlist, ligne {n} : attendu « image ; segmentation » (ou « segmentation »), reçu : {line!r}")
        resolved = [str(Path(p) if Path(p).is_absolute() else (base / p).resolve()) for p in parts]
        entries.append(SEP.join(resolved))
    return entries


def split_entry(entry: str) -> tuple[str | None, str]:
    parts = [p.strip() for p in entry.split(";")]
    return (parts[0], parts[1]) if len(parts) == 2 else (None, parts[0])


def display_name(entry: str) -> str:
    return Path(split_entry(entry)[1]).name


def phase1_count(ratings: dict, idx: int) -> int | None:
    """Nombre de blebs répondu en phase 1 pour le cas dont la phase 2 est à la position idx."""
    prev = ratings.get(idx - 1)
    return int(prev["nb_blebs"]) if prev and prev.get("nb_blebs", "") != "" else None


def n_blebs_in(labels) -> int:
    """Nombre de blebs distincts (labels >= BLEB_LABEL) présents dans un masque."""
    return sum(1 for k in label_counts(labels) if k >= BLEB_LABEL)


def preseg_blebs(case: dict) -> list[int]:
    """Labels des blebs présents dans la pré-segmentation affichée."""
    return [lab for lab in case["present"] if lab >= BLEB_LABEL]


def viewer_component(**kwargs):
    """Affiche le viewer et renvoie sa valeur (réponse de la phase 1, ou masque corrigé de la phase 2).

    Les tests automatiques ne pilotent pas le navigateur : ils déposent la valeur que le viewer aurait renvoyée
    dans st.session_state["_test_viewer_value"], et elle est rattachée à l'image affichée."""
    value = _viewer(**kwargs)
    fake = st.session_state.get("_test_viewer_value")
    if "_test_viewer_value" in st.session_state:   # tests : arguments reçus par le viewer, sans les volumes
        st.session_state["_test_viewer_args"] = {k: v for k, v in kwargs.items() if not k.endswith("_gz")}
    return {**fake, "scene_id": kwargs["scene_id"]} if fake else value


def clean_stem(path: str) -> str:
    """Nom de fichier sans extension(s) : « x.seg.nrrd » -> « x », « x.nii.gz » -> « x »."""
    return re.sub(r"(\.seg)?\.(nii(\.gz)?|nrrd)$", "", Path(path).name, flags=re.IGNORECASE)


def ordered_cases(playlist: list[str], observer: str, run_id: str) -> tuple[list[str], list[int]]:
    """Réordonne les CAS (paires phase 1 / phase 2) de façon aléatoire pour chaque passation.

    La phase 1 reste toujours juste avant la phase 2 du même cas. L'ordre est reproductible à partir
    de (observateur, session), qui figurent dans le CSV. Renvoie la playlist réordonnée et, pour
    chaque position, le numéro du cas d'origine (0, 1, 2... dans la playlist non mélangée)."""
    order = list(range(len(playlist) // 2))
    if SHUFFLE_CASES:
        random.Random(f"{observer}|{run_id}").shuffle(order)
    shuffled = [playlist[2 * c + k] for c in order for k in (0, 1)]
    case_ids = [c for c in order for _ in (0, 1)]
    return shuffled, case_ids


@st.cache_resource(show_spinner="Chargement et préparation des volumes…", max_entries=3)
def build_case(entry: str) -> dict:
    image, seg = split_entry(entry)
    return load_case(data_file(image) if image else None, data_file(seg), margin=CROP_MARGIN_VOX, max_voxels=MAX_VOXELS)


# --------------------------------------------------------------------------- #
# Formation (03/12/2026, Fakhrielddine Bader, Florent Autrusseau)
# --------------------------------------------------------------------------- #
_SEG_FILE = re.compile(r"\.(nii(\.gz)?|nrrd)$", re.IGNORECASE)


def formation_key(path) -> str:
    """Nom du cas d'un fichier d'annotation : « cas007_<cas>_corrige.nii.gz » -> « <cas> ».
    Sert seulement à reconnaître le même patient chez les deux experts : il n'est jamais affiché."""
    return re.sub(r"_corrige$", "", re.sub(r"^cas\d+_", "", clean_stem(str(path))))


def formation_experts() -> list[str]:
    """Sous-dossiers d'experts de FORMATION_DIR (BLEB_FORMATION_EXPERTS="JB,VL" pour les choisir)."""
    dirs = [name for name, is_dir in data_listdir(FORMATION_DIR) if is_dir and not name.startswith(".")]
    wanted = [x.strip() for x in os.environ.get("BLEB_FORMATION_EXPERTS", "").split(",") if x.strip()]
    return [n for n in wanted if n in dirs] if wanted else sorted(dirs)


def formation_cases(experts: list[str]) -> list[str]:
    """Fichiers montrés en formation : les cas annotés par UN SEUL expert (les cas communs sont retirés, décision du
    03/12/2026 avec F. Autrusseau), triés par nom de cas, ce qui mélange les experts sans dire qui a annoté quoi."""
    found = {}
    for e in experts:
        seen = set()
        for name, is_dir in data_listdir(FORMATION_DIR / e):
            key = formation_key(name)
            if not is_dir and _SEG_FILE.search(name) and key not in seen:
                seen.add(key)
                found.setdefault(key, []).append(str(FORMATION_DIR / e / name))
    return [files[0] for key, files in sorted(found.items()) if len(files) == 1]


@st.cache_resource(show_spinner="Chargement de l'annotation…", max_entries=8)
def build_formation(path: str) -> dict:
    """Annotation recadrée sur la segmentation (marge habituelle), pour la vue 3D."""
    raw, aff, _ = read_volume(data_file(path))
    ras, spacing, _ = to_ras(to_label_array(raw), aff)
    lo, hi = crop_bounds(ras > 0, CROP_MARGIN_VOX)
    crop = np.ascontiguousarray(ras[tuple(slice(x, y) for x, y in zip(lo, hi))])
    if crop.size > MAX_VOXELS:
        raise ValueError(f"volume recadré trop grand ({crop.size:,} voxels)")
    return {"dims": [int(x) for x in crop.shape], "spacing": [float(x) for x in spacing], "labels_gz": pack(crop),
            "present": sorted(int(x) for x in np.unique(crop) if x != 0), "n_blebs": n_blebs_in(crop)}


def formation_button(key: str):
    """Bouton d'accès à la formation, en bas de l'écran d'accueil (sans identifiant)."""
    st.divider()
    st.caption("Non-experts : avant de commencer, vous pouvez voir des blebs annotés par les experts (lecture seule).")
    if st.button("🎓 Formation : voir les blebs annotés par les experts", key=key):
        st.session_state["formation"] = True
        st.rerun()


def formation_page():
    """Un cas annoté par un expert, en 3D et en lecture seule. Anonyme : ni le nom de l'expert ni celui du patient ne
    sont affichés."""
    st.subheader("🎓 Formation : blebs annotés par les experts")
    if st.button("← Quitter la formation"):
        st.session_state["formation"] = False
        st.rerun()
    try:
        experts = formation_experts()
        cases = formation_cases(experts) if experts else []
    except FileNotFoundError as e:                         # UNCloud injoignable ou refus d'accès
        st.error(f"Annotations de formation inaccessibles : {e}")
        return
    if not cases:
        st.warning(f"Annotations de formation introuvables : le dossier `{FORMATION_DIR}` doit contenir un sous-dossier "
                   "par expert (par exemple `JB/` et `VL/`), avec ses segmentations (.nii.gz).")
        return
    idx = min(max(int(st.session_state.get("formation_idx", 0)), 0), len(cases) - 1)
    try:
        vol = build_formation(cases[idx])
    except ImportError as e:
        st.error(f"Module manquant : `pip install {e.name}`")
        return
    except Exception as e:                                  # message sans chemin de fichier (nom du patient)
        st.error(f"Impossible de charger l'annotation de ce cas ({type(e).__name__}).")
        return
    nav = viewer_component(
        mode="formation",
        scene_id=f"formation|{idx}",
        case_title=f"Cas {idx + 1} / {len(cases)}",        # en-tête, boutons et plein écran : dans la fenêtre
        case_text="",
        has_prev=idx > 0,
        has_next=idx < len(cases) - 1,
        panes=[{"title": "", "subtitle": f"{vol['n_blebs']} bleb" + ("s" if vol["n_blebs"] > 1 else ""),
                "dims": vol["dims"], "spacing": vol["spacing"], "labels_gz": vol["labels_gz"]}],
        sync=False,
        classes=[{"id": lab, "name": label_info(lab)[0], "color": label_info(lab)[1]} for lab in vol["present"]],
        viewer_version=_VIEWER_VERSION,
        height=FORMATION_HEIGHT,
        key="formation_viewer",
        default=None,
    )
    # Le viewer renvoie {nav: -1 | 1, t} ; t distingue un nouveau clic de la valeur gardée par Streamlit.
    if isinstance(nav, dict) and nav.get("nav") in (-1, 1) and nav.get("t") != st.session_state.get("formation_nav_t"):
        st.session_state["formation_nav_t"] = nav.get("t")
        st.session_state["formation_idx"] = min(max(idx + int(nav["nav"]), 0), len(cases) - 1)
        st.rerun()


def export_edited(observer: str, run_id: str, case_no: int, entry: str, labels_gz, case: dict) -> dict:
    """Écrit la segmentation corrigée en NIfTI (orientation et espace du fichier d'origine).

    Ne lève jamais d'exception : renvoie {"statut", "fichier", "counts"} pour que l'échec de l'export
    n'empêche pas d'enregistrer la note."""
    if not EXPORT_NIFTI:
        return {"statut": "désactivé (EXPORT_NIFTI = False)"}
    try:
        # labels_gz : volume compressé renvoyé par le viewer, ou directement un tableau de labels (recadré, RAS+)
        edited = unpack(labels_gz, case["dims"]) if isinstance(labels_gz, str) else np.asarray(labels_gz, dtype=np.uint8)
        native = restore_native(edited, case)
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in observer)
        out = RESULTS_DIR / f"corrections_{safe}_{run_id}" / f"cas{case_no:03d}_{clean_stem(split_entry(entry)[1])}_corrige.nii.gz"
        save_labels_nifti(native, case, out)
        return {"statut": "ok", "fichier": str(out), "counts": label_counts(edited)}
    except ImportError as e:
        pkg = {"nrrd": "pynrrd"}.get(e.name, e.name or "module requis")
        return {"statut": f"erreur : {pkg} non installé (pip install {pkg})"}
    except Exception as e:
        return {"statut": f"erreur : {e}"}


# --------------------------------------------------------------------------- #
# Enregistrement des notes
# --------------------------------------------------------------------------- #
def verdicts_to_str(verdicts: dict) -> str:
    """{label de bleb: décision} -> « 3:garde; 4:supprime; 5:ajoute » (colonne verdict_blebs du CSV)."""
    return "; ".join(f"{lab}:{v}" for lab, v in sorted(verdicts.items()))


def verdict_conflicts(initial, current_labels, verdicts: dict) -> list[str]:
    """Incohérences entre le verdict d'un bleb et ce que l'observateur a fait dans le viewer."""
    problems = []
    for lab, verdict in sorted(verdicts.items()):
        name = label_info(lab)[0]
        modified = not np.array_equal(initial == lab, current_labels == lab)
        if verdict == KEEP and modified:
            problems.append(f"{name} : il a été modifié sans que « {VERDICTS['retouche']} » soit choisi.")
        elif verdict == "retouche" and not modified:
            problems.append(f"{name} : aucune retouche n'a été faite. Retouchez-le, ou cliquez de nouveau sur "
                            f"« {VERDICTS['retouche']} » pour annuler ce choix.")
    return problems


def seg_changes(initial, final) -> dict:
    """Corrections de la segmentation initiale (outil « Corriger l'anévrisme / les artères », 02/12/2026) : voxels
    ajoutés et retirés à l'anévrisme (labels >= PARENT_LABEL : sac et blebs) et aux artères (ARTERY_LABEL).

    Garder, retoucher, supprimer ou ajouter un bleb ne change pas l'anévrisme ainsi défini (le bleb est pris sur
    l'anévrisme et lui est rendu) : seules les corrections de la segmentation initiale sont comptées. Renvoie les
    colonnes du CSV (segmentation_modifiee : « oui » / « non »)."""
    a, b = np.asarray(initial), np.asarray(final)
    a0, a1, v0, v1 = a >= PARENT_LABEL, b >= PARENT_LABEL, a == ARTERY_LABEL, b == ARTERY_LABEL
    counts = {
        "voxels_anevrisme_ajoutes": int((a1 & ~a0).sum()), "voxels_anevrisme_retires": int((a0 & ~a1).sum()),
        "voxels_arteres_ajoutes": int((v1 & ~v0).sum()), "voxels_arteres_retires": int((v0 & ~v1).sum()),
    }
    return {"segmentation_modifiee": "oui" if any(counts.values()) else "non", **counts}


def new_run(observer: str):
    """Démarre une nouvelle passation, avec un identifiant horodaté jamais utilisé par cet observateur."""
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    while load_ratings(observer, run_id):  # deux passations dans la même seconde : on attend la suivante
        time.sleep(1.0)
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    st.session_state["started_by"] = observer
    st.session_state["run_id"] = run_id


def archive_if_outdated():
    """Archive un journal dont l'en-tête ne correspond plus au format actuel."""
    p = Path(RATINGS_FILE)
    if not p.exists():
        return
    with open(p, newline="", encoding="utf-8") as f:
        header = next(csv.reader(f), [])
    if header != CSV_FIELDS:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        p.rename(p.with_name(f"{p.stem}_ancien_{stamp}{p.suffix}"))


def load_ratings(observer: str, run_id: str) -> dict:
    archive_if_outdated()
    ratings = {}
    if Path(RATINGS_FILE).exists():
        with open(RATINGS_FILE, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["observateur"] == observer and row["session"] == run_id:
                    ratings[int(row["position"])] = row
    return ratings


def resumable_run(observer: str, playlist: list[str]) -> tuple[str, int] | None:
    """Dernière passation inachevée de l'observateur sur ces mêmes cas : (session, nb d'images notées).

    L'ordre aléatoire d'une passation est recalculé à partir de (observateur, session) : il est donc le même à la
    reprise. La reprise n'est proposée que si chaque réponse déjà enregistrée correspond à la segmentation attendue
    à sa position (même playlist, donc même ordre) ; sinon une nouvelle passation démarre."""
    archive_if_outdated()
    if not Path(RATINGS_FILE).exists():
        return None
    with open(RATINGS_FILE, newline="", encoding="utf-8") as f:
        sessions = sorted({r["session"] for r in csv.DictReader(f) if r["observateur"] == observer})
    if not sessions:
        return None
    run_id = sessions[-1]  # identifiants horodatés : le dernier est le plus récent
    ratings = load_ratings(observer, run_id)
    expected, _ = ordered_cases(playlist, observer, run_id)
    same_cases = all(
        pos < len(expected) and Path(row["segmentation"]).name == Path(split_entry(expected[pos])[1]).name
        for pos, row in ratings.items()
    )
    return (run_id, len(ratings)) if same_cases and 0 < len(ratings) < len(expected) else None


def bleb_free_result(observer: str, run_id: str, case_no: int, entry: str) -> dict:
    """Résultat d'un cas déclaré « 0 bleb » en phase 1 : un NIfTI sans aucun bleb.

    La pré-segmentation de la phase 2 est chargée, tous ses blebs (labels >= BLEB_LABEL) redeviennent
    « anévrisme », et le masque est écrit comme une correction ordinaire. Renvoie les champs du CSV."""
    fields = {"phase2_ignoree": "oui", "nb_blebs_final": 0}
    try:
        case = build_case(entry)
    except Exception as e:
        return {**fields, "export_nifti": f"erreur : {e}"}
    initial = {k: v for k, v in label_counts(case["labels"]).items() if k >= BLEB_LABEL}
    cleaned = np.array(case["labels"], dtype=np.uint8, copy=True)
    cleaned[cleaned >= BLEB_LABEL] = PARENT_LABEL
    res = export_edited(observer, run_id, case_no, entry, cleaned, case)
    remaining = {k: v for k, v in res.get("counts", {}).items() if k >= BLEB_LABEL}
    return {**fields, "voxels_blebs_initial": counts_to_str(initial), "voxels_blebs_corrige": counts_to_str(remaining),
            "fichier_correction_nifti": res.get("fichier", ""), "export_nifti": res["statut"],
            **seg_changes(case["labels"], cleaned)}                # phase 2 ignorée : segmentation inchangée


def save_rating(
    observer: str, run_id: str, position: int, case_no: int, phase: str, entry: str,
    n_blebs: int | None, extra: dict | None = None,
):
    archive_if_outdated()
    image, seg = split_entry(entry)
    new_file = not Path(RATINGS_FILE).exists()
    row = {
        "horodatage": datetime.now().isoformat(timespec="seconds"),
        "observateur": observer,
        "session": run_id,
        "position": position,
        "cas_playlist": case_no,
        "phase": phase,
        "irm": image or "",
        "segmentation": seg,
        "nb_blebs": "" if n_blebs is None else n_blebs,
    }
    row.update(extra or {})
    Path(RATINGS_FILE).parent.mkdir(parents=True, exist_ok=True)
    with open(RATINGS_FILE, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, restval="")
        if new_file:
            w.writeheader()
        w.writerow(row)


def save_final_csv(observer: str, run_id: str, playlist: list[str], ratings: dict) -> Path:
    Path(RESULTS_DIR).mkdir(parents=True, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in observer)
    out = Path(RESULTS_DIR) / f"resultats_{safe}_{run_id}.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, restval="")
        w.writeheader()
        for pos in range(len(playlist)):
            if pos in ratings:
                w.writerow({k: ratings[pos].get(k, "") for k in CSV_FIELDS})
    return out


# --------------------------------------------------------------------------- #
# Barre latérale
# --------------------------------------------------------------------------- #
def observer_playlist(observer: str) -> str | None:
    """Playlist de l'observateur : celle donnée en argument (mode libre), sinon la sienne (mode étude), sinon None."""
    if PLAYLIST_ARG:
        return PLAYLIST_ARG
    return str(PLAYLIST_DIR / OBSERVERS[observer][1]) if observer in OBSERVERS else None


def is_free_id(observer: str) -> bool:
    """Identifiant hors étude (mode étude seulement) : il reçoit un tirage de FREE_N_CASES cas."""
    return bool(observer) and not PLAYLIST_ARG and observer not in OBSERVERS


def is_global_id(observer: str) -> bool:
    """Identifiant hors étude qui tire ses cas dans toute la cohorte (« GLOB », « GLOB-LOUISE »…)."""
    return is_free_id(observer) and observer.upper().startswith(GLOBAL_PREFIX)


def free_source(observer: str) -> list[Path]:
    """Playlist(s) où tirer les cas d'un identifiant hors étude.

    GLOB… : la playlist globale (erreur si elle n'existe pas encore) ; autre identifiant : la playlist des cas
    éligibles si elle existe, sinon les trois playlists de l'étude."""
    if is_global_id(observer):
        if not GLOBAL_PLAYLIST.is_file():
            raise ValueError(f"la playlist de toute la cohorte ({GLOBAL_PLAYLIST.name}) n'est pas encore disponible")
        return [GLOBAL_PLAYLIST]
    if FREE_PLAYLIST.is_file():
        return [FREE_PLAYLIST]
    # playlists existantes seulement : la relecture GG_R (30/11/2026) n'ajoute aucun cas et peut manquer ailleurs
    return [PLAYLIST_DIR / fname for _, fname in OBSERVERS.values() if (PLAYLIST_DIR / fname).is_file()]


def free_source_label(observer: str) -> str:
    """Source du tirage, telle qu'affichée dans le bandeau de la barre latérale."""
    if observer in FIXED_PLAYLISTS:
        return f"{FIXED_PLAYLISTS[observer][1]} ({FIXED_PLAYLISTS[observer][0]})"
    if is_global_id(observer):
        return f"toute la cohorte ({GLOBAL_PLAYLIST.name})"
    return f"les cas éligibles ({FREE_PLAYLIST.name})" if FREE_PLAYLIST.is_file() else "les cas des playlists de l'étude"


def free_playlist(observer: str) -> list[str]:
    """FREE_N_CASES cas (paires phase 1 / phase 2) tirés dans free_source(observer).

    Les cas sont triés par nom, puis tirés avec une graine dérivée de l'identifiant : le même identifiant retrouve
    toujours les mêmes cas (reprise possible). Auteur : Fakhrielddine Bader (20/11/2026).
    Identifiant à playlist fixe (FULL, 03/12/2026) : tous les cas de sa playlist, sans tirage."""
    if observer in FIXED_PLAYLISTS:
        path = PLAYLIST_DIR / FIXED_PLAYLISTS[observer][0]
        if not path.is_file():
            raise ValueError(f"la playlist {path.name} n'est pas encore disponible (à côté de app_mpr.py)")
        entries = read_playlist(str(path))
        if len(entries) % 2:
            raise ValueError(f"{path.name} : nombre impair d'entrées (deux lignes par cas attendues)")
        return entries
    pairs = set()
    for path in free_source(observer):
        entries = read_playlist(str(path))
        if len(entries) % 2:
            raise ValueError(f"{path.name} : nombre impair d'entrées (deux lignes par cas attendues)")
        pairs.update((entries[k], entries[k + 1]) for k in range(0, len(entries), 2))
    seed = int(hashlib.sha256(f"identifiant libre|{observer}".encode("utf-8")).hexdigest()[:16], 16)
    drawn = random.Random(seed).sample(sorted(pairs), min(FREE_N_CASES, len(pairs)))
    return [e for pair in drawn for e in pair]


with st.sidebar:
    st.header("Session")
    if REMOTE_DATA is not None:
        st.caption(f"Images lues sur {REMOTE_DATA.describe()}.")
    observer = st.text_input("Identifiant de l'observateur").strip()
    if observer and not PLAYLIST_ARG:
        observer = observer.upper()          # mode étude : « jb » et « JB » désignent le même observateur
    free_id = is_free_id(observer)
    if free_id:
        # résultats à part : rien ne se mélange aux passations de l'étude (globales relues par les fonctions)
        RESULTS_DIR, RATINGS_FILE = FREE_RESULTS_DIR, FREE_RATINGS_FILE
        st.warning((f"Identifiant hors étude : {free_source_label(observer)} ; " if observer in FIXED_PLAYLISTS else
                    f"Identifiant hors étude : {FREE_N_CASES} cas tirés au hasard parmi {free_source_label(observer)} ; ")
                   + f"résultats enregistrés à part. "
                   f"Observateurs de l'étude : saisissez l'identifiant qui vous a été communiqué ({', '.join(OBSERVERS)}).")
    elif observer and not PLAYLIST_ARG:
        st.caption(f"Observateur : {OBSERVERS[observer][0]}")
    # identifiant libre : pas de fichier, la playlist est tirée en mémoire ; ce nom sert seulement de clé d'état
    playlist_path = (f"tirage libre {observer}" if free_id else observer_playlist(observer)) if observer else None
    playlist, playlist_error = [], None
    if free_id:
        try:
            playlist = free_playlist(observer)
        except (OSError, ValueError) as e:
            playlist_error = f"tirage impossible : {e}"
            st.error(playlist_error)
    elif playlist_path and Path(playlist_path).exists():
        try:
            playlist = read_playlist(playlist_path)
        except ValueError as e:
            playlist_error = str(e)
    playlist_ok = bool(playlist) and len(playlist) % 2 == 0
    started = bool(observer) and st.session_state.get("started_by") == observer
    if started:  # pas de bouton de démarrage pendant le test : un clic accidentel ferait repartir de zéro
        st.caption("Test en cours : vos réponses sont enregistrées à chaque « Enregistrer ».")
    else:
        resume = resumable_run(observer, playlist) if observer and playlist_ok else None
        if resume:
            if st.button(f"▶ Reprendre le test ({resume[1]} / {len(playlist)} images notées)", type="primary",
                         use_container_width=True):
                st.session_state["started_by"], st.session_state["run_id"] = observer, resume[0]
                st.rerun()
            if st.button("Nouveau test (repartir de zéro)", use_container_width=True):
                new_run(observer)
                st.rerun()
        elif st.button("▶ Démarrer le test", type="primary", disabled=not observer,
                       use_container_width=True):
            new_run(observer)
            st.rerun()
    _real_out = Path(os.path.realpath(OUTPUT_DIR))
    if "trash" in f"{OUTPUT_DIR} {_real_out}".lower():
        st.error("Le dossier de sortie est dans la corbeille !")
        with st.expander("Détails"):
            st.markdown(
                f"- Script : `{os.path.abspath(__file__)}`\n"
                f"- Script (chemin réel) : `{os.path.realpath(__file__)}`\n"
                f"- Dossier de sortie : `{OUTPUT_DIR}`\n"
                f"- Dossier de sortie (chemin réel) : `{_real_out}`\n"
                f"- Dossier courant : `{os.getcwd()}`\n"
                f"- BLEB_OUTPUT_DIR : `{os.environ.get('BLEB_OUTPUT_DIR', '(non défini)')}`"
            )
    try:
        import nibabel  # noqa: F401
    except ImportError:
        st.warning("nibabel n'est pas installé : lecture des NIfTI et export impossibles (`pip install nibabel`).")
    rt.admin_panel(st, OUTPUT_DIR, STUDY_RESULTS_DIR, STUDY_RATINGS_FILE)  # téléchargement de tous les résultats, resultats/libres/ compris (si ADMIN_PASSWORD est défini)

if started:
    st.session_state["formation"] = False
elif st.session_state.get("formation"):           # formation : sans identifiant, avant tout test (03/12/2026)
    formation_page()
    st.stop()
if not observer:
    st.info("Saisissez votre identifiant dans la barre latérale pour commencer.")
    formation_button("formation_accueil")
    st.stop()
if not started:
    st.info("Cliquez sur « Démarrer le test » (ou « Reprendre le test ») dans la barre latérale.")
    formation_button("formation_avant_test")
    st.stop()
if not free_id and not Path(playlist_path).exists():
    st.error(f"Playlist introuvable : {playlist_path}")
    st.stop()
if playlist_error:
    st.error(playlist_error)
    st.stop()
if not playlist:
    st.warning("La playlist est vide.")
    st.stop()
if len(playlist) % 2 != 0:
    st.error(
        "La playlist doit contenir un nombre PAIR d'entrées (deux par cas : "
        "sans blebs puis avec blebs segmentés)."
    )
    st.stop()

if any(split_entry(p)[1].lower().endswith(".nrrd") or (split_entry(p)[0] or "").lower().endswith(".nrrd") for p in playlist):
    try:
        import nrrd  # noqa: F401
    except ImportError:
        st.sidebar.warning("pynrrd n'est pas installé : lecture des .nrrd impossible (`pip install pynrrd`).")

run_id = st.session_state["run_id"]
playlist, case_ids = ordered_cases(playlist, observer, run_id)
ratings = load_ratings(observer, run_id)

# --------------------------------------------------------------------------- #
# Navigation
# --------------------------------------------------------------------------- #
state_key = f"idx_{observer}_{run_id}_{playlist_path}"
if state_key not in st.session_state:
    todo = [i for i in range(len(playlist)) if i not in ratings]
    st.session_state[state_key] = todo[0] if todo else 0
idx = st.session_state[state_key]

n_done = sum(i in ratings for i in range(len(playlist)))

# Messages laissés par l'enregistrement précédent (la page est relancée juste après)
for kind, msg in st.session_state.pop("flash", []):
    getattr(st, kind)(msg)

# --- Fin du test : page de remerciements + sauvegarde automatique du CSV ---
if n_done == len(playlist):
    final_key = f"final_saved_{observer}_{run_id}_{playlist_path}"
    try:
        out = save_final_csv(observer, run_id, playlist, ratings)
        first_time = not st.session_state.get(final_key)
        st.session_state[final_key] = True
        saved_ok = True
    except OSError as e:
        saved_ok, first_time = False, False
        st.error(f"Impossible d'écrire le fichier de résultats : {e}")

    if first_time:
        st.balloons()
    st.title("🎉 Merci pour votre participation !")
    st.markdown(
        f"Vous avez évalué les **{len(playlist) // 2} cas** ({len(playlist)} images) de la playlist. "
        "Vos réponses ont bien été enregistrées."
    )
    if saved_ok:
        st.caption(f"Résultats sauvegardés automatiquement : `{out}`")
    st.markdown("Vous pouvez maintenant fermer cette page.")
    if st.button("↻ Recommencer un nouveau test"):
        new_run(observer)
        st.rerun()
    st.stop()

st.progress(n_done / len(playlist), text=f"{n_done} / {len(playlist)} images notées")

current = playlist[idx]
phase = phase_of(idx)
editable = phase == PHASE_SEG
phase_txt = (
    "Phase 1/2 : comptage des blebs"
    if phase == PHASE_COUNT
    else "Phase 2/2 : qualité de la segmentation des blebs (correction possible)"
)
st.subheader(f"Cas {idx // 2 + 1} / {len(playlist) // 2} — {phase_txt}")   # nom du patient jamais affiché

# --------------------------------------------------------------------------- #
# Viewer (3 coupes + 3D)
# --------------------------------------------------------------------------- #
case = None
viewer_value = None
try:
    case = build_case(current)
except ImportError as e:
    pkg = {"nrrd": "pynrrd"}.get(e.name, e.name or "module requis")
    st.error(f"Module manquant : `pip install {pkg}`")
except Exception as e:
    st.error(f"Impossible de charger {display_name(current)} : {e}")

if case is not None:
    class_ids = set(case["present"])
    seg_edit = EDIT_SEGMENTATION and editable
    if editable:
        # Seuls les blebs réellement pré-segmentés sont proposés : aucun « Bleb 1 / Bleb 2 » fantôme. Un bleb
        # manquant s'ajoute avec « + Nouveau bleb », dans le bloc « Évaluation » du viewer.
        class_ids |= {PARENT_LABEL}
    if seg_edit:  # pinceaux « Anévrismes » et « Artères » de l'outil de correction de la segmentation
        class_ids |= {PARENT_LABEL, ARTERY_LABEL}
    classes = [
        {"id": lab, "name": label_info(lab)[0], "color": label_info(lab)[1]} for lab in sorted(class_ids)
    ]
    # Les arguments restent identiques d'une relance à l'autre pour une même image : le viewer n'est pas
    # rechargé, la position, le zoom et les corrections sont conservés.
    # key propre à la passation (et non à l'image) : le même viewer sert d'une image à la suivante (il reçoit seulement de nouvelles données), ce qui
    # conserve le plein écran entre la phase 1 et la phase 2. La valeur renvoyée porte l'identifiant de l'image.
    viewer_value = viewer_component(
        scene_id=f"{current}|{int(editable)}",
        case_label=None,                    # nom du patient jamais affiché (étude en aveugle)
        # progression affichée dans le panneau du viewer : visible aussi en plein écran (remarque de Louise, 20/11/2026)
        progress_text=f"Cas {idx // 2 + 1} / {len(playlist) // 2} — phase {1 if phase == PHASE_COUNT else 2}/2",
        eval_title=COUNT_QUESTION if phase == PHASE_COUNT else VERDICT_QUESTION,
        count_options=[{"value": k, "label": v} for k, v in BLEB_OPTIONS.items()] if phase == PHASE_COUNT else None,
        zero_hint=ZERO_HINT if SKIP_PHASE2_IF_ZERO_BLEBS else "",
        verdict_blebs=(
            [{"id": lab, "name": label_info(lab)[0], "color": label_info(lab)[1]} for lab in preseg_blebs(case)]
            if phase == PHASE_SEG else None
        ),
        verdict_options=[{"value": k, "label": v} for k, v in VERDICTS.items()],
        # réponse de la phase 1 du même cas : le viewer prévient si la segmentation enregistrée n'a pas ce nombre de blebs
        expected_count=phase1_count(ratings, idx) if phase == PHASE_SEG else None,
        expected_label=BLEB_OPTIONS.get(phase1_count(ratings, idx), "") if phase == PHASE_SEG else "",
        count_open_end=max(BLEB_OPTIONS),  # dernier choix (« > 3 blebs ») : au moins ce nombre
        verdict_hint="Sans choix, le bleb est gardé tel quel. « Supprimer » : le bleb est rendu à l'anévrisme, "
                     "on le voit disparaître. Un second clic sur un choix l'annule.",
        no_bleb_hint="Aucun bleb pré-segmenté. Ajoutez-en avec « + Nouveau bleb » si nécessaire, puis enregistrez.",
        dims=case["dims"],
        spacing=case["spacing"],
        center=case["center"],
        classes=classes,
        editable=editable,
        seg_edit=seg_edit,                  # bouton « Corriger l'anévrisme / les artères » (phase 2, BLEB_EDIT_SEG)
        artery_label=ARTERY_LABEL,
        neck_tools=NECK_TOOLS and editable,  # « − / + Collet » (BLEB_COLLET=1 seulement)
        bleb_label=BLEB_LABEL,
        parent_label=PARENT_LABEL,
        bleb_palette=BLEB_COLORS,
        max_bleb_labels=MAX_BLEB_LABELS,
        viewer_version=_VIEWER_VERSION,
        height=VIEWER_HEIGHT,
        key=f"viewer_{observer}_{run_id}",
        default=None,
        **case["payload"],
    )

# --------------------------------------------------------------------------- #
# Enregistrement
# --------------------------------------------------------------------------- #
# La question, les avis par bleb et le bouton « Enregistrer » sont dans le panneau gauche du viewer : rien n'est
# affiché sous le viewer. Le viewer renvoie les réponses, le masque corrigé et, au clic, un numéro d'ordre « save ».
answer = viewer_value if viewer_value and viewer_value.get("scene_id") == f"{current}|{int(editable)}" else {}
n_blebs, verdicts = None, {}
if phase == PHASE_COUNT:
    if answer.get("n_blebs") in BLEB_OPTIONS:
        n_blebs = int(answer["n_blebs"])
    ready = n_blebs is not None
else:
    # Avis obligatoire pour chaque bleb pré-segmenté : valider est une décision, pas une absence de correction
    preseg = preseg_blebs(case) if case is not None else []
    given = answer.get("verdicts") or {}
    # sans choix de l'observateur, le bleb pré-segmenté est gardé tel quel
    verdicts = {lab: (given[str(lab)] if given.get(str(lab)) in VERDICTS else KEEP) for lab in preseg}
    ready = case is not None

save_key = f"last_save_{observer}_{run_id}"
save_id = answer.get("save")
if save_id and ready and st.session_state.get(save_key) != save_id:  # un clic sur « Enregistrer » pas encore traité
    st.session_state[save_key] = save_id
    extra = {}
    case_no = case_ids[idx] + 1  # numéro du cas dans la playlist d'origine (non mélangée)
    if phase == PHASE_SEG and case is not None:
        init_counts = {k: v for k, v in label_counts(case["labels"]).items() if k >= BLEB_LABEL}
        extra = {
            "voxels_blebs_initial": counts_to_str(init_counts),
            "voxels_blebs_corrige": counts_to_str(init_counts),
            "fichier_correction_nifti": "",
            "export_nifti": "",
            "verdict_blebs": verdicts_to_str(verdicts),
        }
        edited_now = bool(answer.get("edited")) and bool(answer.get("labels_gz"))
        labels_now = unpack(answer["labels_gz"], case["dims"]) if edited_now else case["labels"]
        problems = verdict_conflicts(case["labels"], labels_now, verdicts)
        if problems:  # rien n'est enregistré tant que l'avis et les corrections ne concordent pas
            st.session_state["flash"] = [("error", msg) for msg in problems]
            st.rerun()
        final = np.array(labels_now, dtype=np.uint8, copy=True)
        for lab, verdict in verdicts.items():
            if verdict == "supprime":  # le bleb supprimé redevient « anévrisme » dans le masque enregistré
                final[final == lab] = PARENT_LABEL
        for lab in sorted(set(label_counts(final)) - set(preseg)):  # blebs ajoutés par l'observateur
            if lab >= BLEB_LABEL:
                verdicts[lab] = ADDED
        extra["verdict_blebs"] = verdicts_to_str(verdicts)
        extra.update(seg_changes(case["labels"], final))   # corrections de l'anévrisme et des artères (oui / non, voxels)
        extra["nb_blebs_final"] = n_blebs_in(final)  # à comparer au nb_blebs de la phase 1 du même cas
        # Un fichier résultat est toujours écrit en phase 2 : sans modification, c'est la pré-segmentation elle-même.
        # Chaque cas terminé a ainsi son masque final dans le dossier des corrections.
        res = export_edited(observer, run_id, case_no, current, final, case)
        extra["export_nifti"] = res["statut"]
        extra["fichier_correction_nifti"] = res.get("fichier", "")
        if "counts" in res:
            extra["voxels_blebs_corrige"] = counts_to_str({k: v for k, v in res["counts"].items() if k >= BLEB_LABEL})
        if res["statut"].startswith("erreur"):  # un export réussi n'affiche rien
            st.session_state["flash"] = [("warning", f"Export NIfTI : {res['statut']}")]
    save_rating(observer, run_id, idx, case_no, phase, current, n_blebs, extra)
    skip_next = SKIP_PHASE2_IF_ZERO_BLEBS and phase == PHASE_COUNT and n_blebs == 0 and idx + 1 < len(playlist)
    if skip_next:  # « 0 bleb » : la phase 2 est ignorée, et le résultat du cas est un NIfTI sans aucun bleb
        skipped = bleb_free_result(observer, run_id, case_ids[idx + 1] + 1, playlist[idx + 1])
        save_rating(observer, run_id, idx + 1, case_ids[idx + 1] + 1, PHASE_SEG, playlist[idx + 1], None, skipped)
        if skipped["export_nifti"].startswith("erreur"):
            st.session_state["flash"] = [("warning", f"Export NIfTI (0 bleb) : {skipped['export_nifti']}")]
    nxt = idx + (2 if skip_next else 1)
    if nxt < len(playlist):
        st.session_state[state_key] = nxt
    backup_cfg = rt.backup_config(st)
    if backup_cfg:  # sauvegarde distante (le disque de Streamlit Cloud est éphémère) : CSV du parcours + fichier corrigé
        to_send = [save_final_csv(observer, run_id, playlist, load_ratings(observer, run_id))]
        if extra.get("fichier_correction_nifti"):
            to_send.append(Path(extra["fichier_correction_nifti"]))
        if skip_next and skipped.get("fichier_correction_nifti"):   # « 0 bleb » : le masque sans bleb part aussi
            to_send.append(Path(skipped["fichier_correction_nifti"]))
        # chemins relatifs au dossier des résultats de l'étude : les identifiants hors étude arrivent sous « libres/ »
        errs = [f"{n} : {m}" for n, ok, m in rt.backup_files(to_send, STUDY_RESULTS_DIR, backup_cfg) if not ok]
        if errs:
            st.session_state["flash"] = st.session_state.get("flash", []) + [("warning", "Sauvegarde distante : " + " ; ".join(errs))]
    st.rerun()
