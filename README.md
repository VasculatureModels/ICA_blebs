# ICA_blebs — Bleb segmentation validation

Authors: Fakhrielddine Bader, Florent Autrusseau.

Copyright © 2026 Fakhrielddine Bader, Florent Autrusseau. All rights reserved (see [Copyright](#copyright)).

A Streamlit application designed to allow observers to assess intracranial aneurysms using a PACS-like viewer, featuring three orthogonal views (axial, coronal, and sagittal) of the grayscale image, along with a 3D view.

Each case is reviewed in two phases:

1.  **Counting:** The observer is presented with the image, the arteries, and the aneurysm, and is asked to report the number of blebs. The question is displayed in the left-hand panel of the viewer (under the "Assessment" section), alongside the images.

2.  **Segmentation:** The observer is shown pre-segmented blebs (each bleb assigned a unique label and color) and can correct them directly at the voxel level using brush or eraser tools. If no changes are made, the original segmentation is retained. Each bleb can be edited ("Edit") or removed ("Delete"), and missing blebs can be added ("+ New bleb").

After phase 2, the application automatically proceeds to the next case (the final preview, formerly referred to as "phase 3", was removed on November 19, 2026).

## Observer Study: One Dataset per Observer ID

Each observer has a unique identifier and an associated playlist (a set of 50 cases: 20 cases shared by all three observers to measure inter-observer agreement, and 30 observer-specific cases; decision made on November 20, 2026, using the `tirer_jeux` v1.1.0 script):

| ID |  Playlist |
|---|---|
| `JB` |  `playlist_JB.txt` |
| `GG` |  `playlist_GG.txt` |
| `VL` |  `playlist_VL.txt` |

The three datasets are sampled from the **144 eligible cases** listed in `playlist_eligibles.txt`: the 146 cases included in the study playlist dated November 17, 2026, minus the 2 cases excluded in `cas_exclus.txt`. A total of 110 cases are selected (20 shared cases + 3 × 30 observer-specific cases), while the remaining 34 are not selected.

The image and segmentation data are read from the `images/` directory, alongside `app_mpr.py`, or from UNCloud when it is absent (see [Input Data on UNCloud](#input-data-on-uncloud-not-in-the-repository)).

Observers launch the application **without any command-line arguments**, enter their identifier (uppercase or lowercase), and click "Start Test" to load their assigned playlist.

**IDs not included in the study:** When the application is launched in the same way (without arguments), 50 randomly selected cases are provided. Responses are stored separately (`notes_libres.csv` and `resultats/libres/`, also included in the remote backup under `libres/`) and are never mixed with the study assessment data. A banner labeled "ID not included in the study" indicates that the cases are drawn from this separate pool.

| Identifier | Cases sampled from | Source playlist |
|---|---|---|
| `JB`, `GG`, `VL` (study) | Eligible cases: 50 cases = 20 shared + 30 observer-specific (fixed sampling) | `playlist_JB/GG/VL.txt` |
| `GLOB`, `glob`, `GLOB-…` | The entire cohort, including both eligible and non-eligible cases | `playlist_globale.txt` |
| `FULL`, `full` | All cases of its playlist (no random draw): 4 patients as full images, without cropping | `playlist_FULL.txt` |
| Any other identifier (`TEST`, `LOUISE`, etc.) | Eligible cases | `playlist_eligibles.txt` |

Case selection is deterministic and depends on the identifier: entering the same identifier always retrieves the same cases (allowing the assessment to be resumed), while a different identifier (`GLOB-2`, `TEST-2`, etc.) generates a different selection. The case order is shuffled for each assessment session.

If `playlist_eligibles.txt` is missing, a free-access identifier draws cases from the three study playlists. If `playlist_globale.txt` is missing, the `GLOB` identifier is rejected; likewise for `FULL` without `playlist_FULL.txt`.

**Full images (`FULL`).** The 4 patients are complete volumes (image, segmentation, segmentation with blebs), not 64³ crops, with exactly the same labels as the crops (arteries 1, aneurysm 2, one label per bleb from 3). They are produced on the computing PC by `cohort_tools/cas1_export_observer_full.py` (CAS1 repository, same options as the study crops; it also checks, voxel by voxel, that each full volume contains the study crop at its position). `playlist_FULL.txt` is stored in the repository; the `images_full/` folder is on UNCloud (or local). The viewer receives only the box around the labels plus 12 voxels; the corrected segmentation is saved in the full original volume. Responses are stored separately, like other identifiers not included in the study.

Environment variables: `BLEB_FREE_N_CASES` (50), `BLEB_FREE_PLAYLIST`, `BLEB_GLOBAL_PLAYLIST`.

**Cases excluded from the study:** Listed in `cas_exclus.txt` (case, reason, date). These cases are not included in `playlist_eligibles.txt` and are therefore excluded from both the study datasets and the free-access identifier selections. However, they remain included in `playlist_globale.txt`.

```bash
uv run streamlit run app_mpr.py
```

Playlists are read from the directory containing `app_mpr.py`, or from the directory specified by `BLEB_PLAYLIST_DIR`.

The three study datasets are generated using `outils/tirer_jeux.py` (v1.1.0, random seed 20261119; see the script header). To reproduce the exact same selection, use a new output directory and run:

```bash
uv run python outils/tirer_jeux.py --playlist-etude playlist_eligibles.txt \
    --manifeste <crops_manifest.csv des découpes> --calibration <analyses_calibration.txt> --sortie <dossier_neuf>
```

The tool also generates `tirage_jeux.csv` (recording the group assigned to each case) and `tirage_jeux.json` (containing the random seed, sample sizes, and input file fingerprints).

These two files, along with the crop manifest (`crops_manifest.csv`, which contains the number of pre-segmented blebs), must **not** be included in the public repository or shared with the observers.

**Excluding a case:** Add it to `cas_exclus.txt` (case; reason; decision), remove it from `playlist_eligibles.txt`, then regenerate the selection and replace all three study playlists **before the first study assessment session** (never during the study).

The only exclusion criterion currently retained is poor aneurysm segmentation quality. Poor bleb pre-segmentation is not a reason for exclusion, as this is precisely what the study aims to evaluate.

## Installation and Launch

Using [uv](https://docs.astral.sh/uv/getting-started/installation/):

```bash
uv sync
uv run streamlit run app_mpr.py                      # study: ID JB, GG or VL -> assigned playlist
uv run streamlit run app_mpr.py -- my_playlist.txt   # free mode: any ID, specified playlist
```

For calibration annotations where every pre-segmented bleb must be displayed, setting `BLEB_SKIP_PHASE2=0` ensures that phase 2 is still shown even when "0 blebs" is reported in phase 1 (by default, phase 2 is skipped, as in the study):

```bash
BLEB_SKIP_PHASE2=0 uv run streamlit run app_mpr.py -- my_playlist.txt
```

The "Correct the aneurysm / arteries" tool of phase 2 (see below) is enabled by default. Setting `BLEB_EDIT_SEG=0` removes it and restores exactly the protocol of the observer study (aneurysm and arteries locked):

```bash
BLEB_EDIT_SEG=0 uv run streamlit run app_mpr.py -- my_playlist.txt
```

To save the annotation results outside the repository directory:

```bash
BLEB_OUTPUT_DIR=~/my_outputs uv run streamlit run app_mpr.py -- my_playlist.txt
```

Alternatively, without uv: run `pip install -r requirements.txt`, then `streamlit run app_mpr.py`.

## Playlist

One entry per line, using the format `image ; segmentation`, with **two consecutive lines per case**:

```text
images/RCAN_01_167_S_0.4__ICA_1.nrrd ; images/RCAN_01_167_S_0.4__ICA_1.seg.nrrd
images/RCAN_01_167_S_0.4__ICA_1.nrrd ; images/RCAN_01_167_S_0.4__ICA_1_blebs.seg.nrrd
```

- First line (phase 1): arteries = 1, aneurysm = 2.
- Second line (phase 2): same labels, plus one label per bleb (3, 4, 5, etc.).

Files can be in either NRRD or NIfTI format. The image and segmentation must share the same voxel grid.

## Assessment Procedure

- **All interactions take place in the viewer's left-hand panel.** The "Assessment" section contains the phase 1 question, the phase 2 options for each bleb, and the "Save" button. Nothing is displayed below the viewer; any notification (e.g. rejected selection or export error) appears at the top of the page.
- **Full-screen mode.** Use the "Full Screen" button or double-click the left-hand panel (outside buttons and controls) to enter full-screen mode. Double-click again to exit. Full-screen mode is maintained when moving from one image to another, across both phases.
- **Patient name.** Never displayed (blinded assessment), in either phase 1 or phase 2.
- **Phase 1.** No toolbar is displayed in the panel. Only navigation tools are available: crosshair, scrolling, zoom, window/level adjustment, and 3D rotation.
- **Randomized order.** Cases are shuffled for each assessment session; phase 1 of a given case is always followed by its phase 2.
- **No going back.** Once a response has been saved, it can no longer be modified. The assessment always moves forward.
- **"0 blebs" in phase 1.** Phase 2 is skipped for that case, and a NIfTI file containing no blebs is saved as the result.
- **Guided phase 2.** Only the blebs that were actually pre-segmented are listed, each with two buttons:
  - If no option is selected, the bleb is **kept** as originally segmented.
  - **"Edit"** displays the brush and eraser tools for that bleb only (default brush size: 1 mm, adjustable). The brush expands the bleb within the aneurysm, never overlapping another bleb; the eraser returns its voxels to the aneurysm label.
  - **"Delete"** immediately returns the bleb to the aneurysm label. The bleb disappears from view and its name is struck through. Clicking "Delete" a second time restores it.
  - Clicking a selected option a second time cancels it. Exiting "Edit" discards any modifications made to that bleb.
  - Only the open tool is highlighted. Switching to another tool (another bleb, "+ New bleb", the aneurysm / arteries tool) without having edited the bleb cancels its "Edit"; if it was edited, the choice is kept and shown as "Edit ✓".

  **"+ New bleb"** adds a missing bleb, with "Draw" and "Delete" options. "Delete" immediately removes the entire added bleb; to create another one, click "+ New bleb" again. An added bleb left empty (never drawn, or with a brush stroke outside the aneurysm) prevents the assessment from being saved and triggers a warning.

  **"Correct the aneurysm / arteries"** (below the bleb list) opens a separate tool to correct the initial segmentation, for example to clean the neck. It never modifies a bleb, and only one tool is open at a time (opening it closes the tools of a bleb, and the other way round; corrections already made are kept).
  - **Brush.** Choose "Aneurysms" or "Arteries" above the tools. In the 2D views, the brush puts this label on the background or on the other label. In the 3D view, it only reassigns voxels between aneurysm and arteries; to add volume, paint in the 2D views.
  - **Eraser.** Returns the voxels of the chosen label to the background.
  - **"Reset aneurysm and arteries"** restores the initial segmentation without touching the blebs; "Undo" (Ctrl+Z) works as for the blebs.
  - **Summary.** The panel shows, in plain words, how many voxels were added to and removed from the aneurysm and the arteries ("Segmentation modified — aneurysm: N voxels added, M removed; arteries: …").

  **"− Neck" / "+ Neck"** (bleb tools only: edited bleb and new bleb; hidden by default, shown only with `BLEB_COLLET=1`). Each click moves the neck between the bleb and the aneurysm by one layer of voxels (0.4 mm), in 3D, over its whole surface: "+" adds to the bleb the layer of the aneurysm that touches it, "−" gives one layer of the bleb back to the aneurysm. Only these two labels change, never the background or another component; each click is one stroke ("Undo" reverses it).
  - The bleb always keeps its own colour. After a click on "+" or "−" (not when the tool opens), the layer that "+" would add is shown in white, in the 2D and 3D views (with the bleb hidden, its whole base is white). It disappears when the tool is closed or when "Brush" or "Eraser" is chosen.
  - "Only around the crosshair" restricts the move to a sphere around the crosshair, with the brush size as radius.

  Every tool ("Edit", "Draw", "+ New bleb", "Correct the aneurysm / arteries") opens in Navigation mode, so that nothing is painted by mistake; choose "Brush" or "Eraser" to edit (choosing "Aneurysms" or "Arteries" does not switch to the brush). The brush works in both views: in a 2D view it paints a disc in the displayed slice, in the 3D view a sphere around the clicked surface point; for a bleb it only takes voxels of the aneurysm.

  The "Display" section (opacity, contrast, full-screen mode) is expanded in phase 1 and collapsed in phase 2. Clicking its title expands it.
- **3D view.** Hiding a component in the "Display" section (aneurysm, bleb, arteries) leaves a closed surface on its neighbours instead of a hole. With the aneurysm hidden, the parent artery is shown with its neck surface, in the artery colour, as in 3D Slicer; with a bleb hidden, its base is shown on the aneurysm. Rotation is free in every direction: the view no longer stops when it reaches the top or the bottom of the object.
- **Undo and reset.** "Undo" (Ctrl+Z) reverses the most recent brush or eraser stroke, one stroke at a time. "Reset this bleb" restores the current bleb to its original state without affecting the others.
- **Pre-save validation (phase 2).** Validation messages are displayed in the panel above the Save button. Selecting "Edit" without making any modifications prevents saving. If the final number of blebs differs from the number reported in phase 1, a second click is required to confirm.
- **Resuming an assessment.** If the page is reloaded or the browser is closed, the observer can enter the same identifier and click "Resume Test" to continue from where they left off, in the same case order. Only responses confirmed using "Save" are retained; any ongoing, unsaved corrections are lost.

## Training Mode (Non-Experts)

The start screen (before any identifier is entered, or before "Start Test") has a **"Training"** button. It shows bleb annotations made by the experts, one case per screen, in the 3D view only and read-only: trainees can rotate (left button), zoom (wheel) and pan (right button), but nothing can be edited and nothing is saved.

- **Cases:** only the cases annotated by a single expert (for example the 30 + 30 own cases of JB and VL, i.e. 60 cases); the cases annotated by both experts are not shown. Cases are sorted by case name, which mixes the experts.
- **Anonymous:** neither the expert's name nor the patient's name is displayed; the window shows "Case 3 / 60" and the number of blebs.
- **Window:** "Previous case" / "Next case" buttons at the bottom; the arteries, the aneurysm and the blebs can be hidden; "Reset views" returns to the front view.
- **Full screen:** "⛶ Full screen" button at the top right, or double-click in the window; a second double-click (or the button) returns to the normal size. Changing case keeps the full screen.

**Data.** Put the annotations in a `formation/` folder next to `app_mpr.py` (or set `BLEB_FORMATION_DIR`), with one subfolder per expert, for example:

```
formation/JB/cas001_<case>_corrige.nii.gz ...   (the files of resultats/corrections_JB_<session>/)
formation/VL/cas007_<case>_corrige.nii.gz ...   (the files of resultats/corrections_VL_<session>/)
```

A case is "common" (and not shown) when the same `<case>` is found in two folders (the `casNNN_` prefix and the `_corrige` suffix are ignored). `BLEB_FORMATION_EXPERTS=JB,VL` selects the expert subfolders; by default, all subfolders are used. The `formation/` folder is on UNCloud (or local), never in the repository.

## Output Files

- `notes_observateurs.csv`: one row per response, appended each time "Save" is clicked. The `verdict_blebs` column records the decision for each bleb: `garde`, `retouche`, or `supprime` for a pre-segmented bleb, and `ajoute` for a newly added bleb. For example: `3:garde; 4:supprime; 5:ajoute` (3 = Bleb 1, 4 = Bleb 2, etc.). The `nb_blebs_final` column records the number of blebs in the final segmentation saved during phase 2; this can be compared with the `nb_blebs` value recorded in phase 1 for the same case. The last five columns record the corrections of the initial segmentation in phase 2: `segmentation_modifiee` (`oui` / `non`), then the number of voxels added to and removed from the aneurysm (`voxels_anevrisme_ajoutes`, `voxels_anevrisme_retires`; aneurysm = sac and blebs, labels ≥ 2) and the arteries (`voxels_arteres_ajoutes`, `voxels_arteres_retires`). Keeping, editing, deleting or adding a bleb does not change these counts. As for any change of columns, the shared log written by a previous version is renamed `notes_observateurs_ancien_<date>.csv` at the first start; a session started with a previous version cannot be resumed.
- `resultats/resultats_<observateur>_<session>.csv`: summary file generated at the end of the assessment.
- **Free-access identifiers:** The same files are generated in `notes_libres.csv` and `resultats/libres/`.
- `resultats/corrections_<observateur>_<session>/*_corrige.nii.gz`: corrected segmentation, preserving the orientation and coordinate space of the original file. One file is generated for each case: after phase 2 (the original pre-segmentation if no changes were made), or after a "0 blebs" response (segmentation without any blebs).
- 
## Contents

| File | Purpose |
|---|---|
| `app_mpr.py` | Streamlit application (protocol and response recording) |
| `mpr_utils.py` | Volume loading, reorientation, and NIfTI export |
| `mpr_viewer/` | MPR and 3D viewer (Streamlit component); `formation.js`: training mode (two read-only 3D views) |
| `tests/test_app_mpr.py` | Tests using synthetic volumes: `python tests/test_app_mpr.py` |
| `tests/viewer/` | Viewer tests in a real browser (Playwright): `python tests/viewer/test_viewer_retouche.py`, `python tests/viewer/test_viewer_affichage.py`, `python tests/viewer/test_viewer_segmentation_3d.py`, `python tests/viewer/test_viewer_collet.py`, `python tests/viewer/test_viewer_formation.py`; prerequisites described in `tests/viewer/banc.py` |
| `playlist_JB.txt`, `playlist_GG.txt`, `playlist_VL.txt` | Study datasets (one per observer, 50 cases each) |
| `playlist_eligibles.txt` | The 144 eligible cases: input for study dataset generation and source for free-access identifiers |
| `playlist_globale.txt` | Entire cohort (for `GLOB…` identifiers); added with the export of the full cohort |
| `cas_exclus.txt` | Cases excluded from the study, with reasons and decisions |
| `images/` (local or UNCloud, never in the repository) | Cropped data: image, segmentation (arteries and aneurysm), and bleb pre-segmentation for each case |
| `outils/tirer_jeux.py` | Study dataset generation; tests: `python tests/test_tirer_jeux.py` |
| `outils/verifier_sorties.py` | Validation of assessment output files (study and out-of-study identifiers) |
| `donnees_distantes.py` | Reading of the input data from UNCloud (WebDAV), with a local cache |
| `images_full/` (local or UNCloud, never in the repository), `playlist_FULL.txt` | Full images for the `FULL` identifier |
| `formation/` (local or UNCloud, never in the repository) | Expert annotations for the training mode, one subfolder per expert |
| `pyproject.toml`, `requirements.txt` | Environment configuration (uv or pip); Streamlit Cloud uses `requirements.txt` |

## Verifying Recorded Assessment Results

`outils/verifier_sorties.py` reads the CSV file, each output NIfTI file, and the original pre-segmentation without modifying anything. It then performs case-by-case checks, including: file existence, identical voxel grids, no modifications outside the aneurysm unless the case declares a corrected segmentation (`segmentation_modifiee = oui`, whose voxel counts must then match the files), no blebs in cases reported as "0 blebs", consistency between the recorded decisions and the output files (`garde`: unchanged; `retouche`: modified; `supprime`: returned to the aneurysm label; `ajoute`: any newly added bleb), and consistency between the CSV counts and the actual files.

```bash
uv run python outils/verifier_sorties.py --sorties ~/mes_sorties --observateur mon_identifiant
```

End-to-end test (simulates a complete assessment, then deliberately modifies the output files):

`uv run python tests/test_verifier_sorties.py`.

## Input Data on UNCloud (Not in the Repository)

Since December 4, 2026, the input data (`images/`, `images_full/`, `formation/`) are no longer stored in the repository: they are kept in a folder on UNCloud (Nextcloud of Nantes Université), so that patient images cannot be downloaded from GitHub. The playlists (lists of file names) stay in the repository.

- The UNCloud folder has the same layout as the repository: `images/…`, `images_full/…`, `formation/JB/…`, `formation/VL/…`.
- A file that exists locally is read locally (computing PC, as before). Otherwise the application downloads it from UNCloud, once, into a cache on the server (`BLEB_DATA_CACHE`, by default a temporary folder, never inside the repository), and reads it from there. Nothing is ever written to that UNCloud folder.
- Configuration, in the application secrets (Streamlit Cloud: "Settings" > "Secrets"; locally: `.streamlit/secrets.toml`, never committed):

```toml
[donnees]
url = "https://uncloud.univ-nantes.fr"
share_token = "token-of-the-link"       # READ-ONLY share link of the folder: .../s/<token>
share_password = "password-of-the-link" # recommended
folder = ""                             # subfolder inside the share (empty: its root)
# or a dedicated account: user = "...", password = "app password", folder = "ICA_blebs_data"
```

- Without a `[donnees]` section, everything is read locally, as before. The sidebar shows "Images lues sur …" when the UNCloud source is active.
- This prevents downloading the images from GitHub, not from the application: whoever opens the application sees the images, and the browser receives the displayed region. Access to the application itself must therefore be restricted (private app with invited viewers, or hosting on a university machine).

## Deployment on Streamlit Community Cloud

Community Cloud uses a single dependency file. Since the repository does not include a `uv.lock` file, `requirements.txt` defines the environment used by the deployed application.

Community Cloud storage is ephemeral: results are uploaded after every click on "Save" to the remote backup (UNCloud), configured through the application secrets (`.streamlit/secrets.toml` locally; this file must never be committed to the repository).

## Version History

- **Original version** (MPR viewer, voxel-level brush and eraser tools, NIfTI export, randomized case order): Florent Autrusseau.
- **November 16, 2026 – Fakhrielddine Bader:** Added recovery of interrupted assessment sessions, unique session identifiers, hiding the start button during an assessment, NIfTI export without blebs after a "0 blebs" response, tests, uv environment, and this README; mandatory per-bleb decisions in phase 2 and the `verdict_blebs` column.
- **November 17, 2026 – Fakhrielddine Bader:** Moved assessment controls into the viewer panel; introduced guided phase 2, final preview (phase 3), and output validation script. At Florent Autrusseau's request: removed the "Correct" button and introduced "Edit" and "Delete", set the default brush size to 1 mm, added deletion of newly created blebs, and enabled double-click to enter full-screen mode.
- **November 19, 2026 – Fakhrielddine Bader:** Introduced the observer study, with one dataset per identifier (`JB`, `GG`, `VL`; 60 cases each, including 20 shared cases); added the dataset generation script `outils/tirer_jeux.py`; ensured that patient names are never displayed; removed the toolbar from phase 1; removed the final preview (phase 3); removed data, test responses, and auxiliary scripts from the repository.
- **November 20, 2026 – Fakhrielddine Bader:** Updates following testing and feedback from Louise, Laurence, Adrien, and Florent Autrusseau:
  - Fixed a bug where returning to a previously edited bleb ("Edit" after selecting another bleb) erased its modifications. Edits are now preserved, and any action that discards existing modifications (cancelling "Edit" or selecting "Delete") requires a second click for confirmation.
  - Changed the navigation crosshair to white dashed lines (it previously blended in with yellow blebs).
  - Added progress information ("Case 12 / 50 — phase 2/2") to the viewer panel, also visible in full-screen mode.
  - Added Shift + mouse movement interaction: the crosshair follows the mouse and all three views remain synchronized (as in Slicer).
  - Added free-access identifiers: 50 randomly selected cases from the eligible pool (free identifier) or from the entire cohort (`GLOB…`), with results stored separately.
  - Excluded 2 cases due to poor aneurysm segmentation (`cas_exclus.txt`); introduced `playlist_eligibles.txt` (144 cases);
  - Generated 50-case datasets (20 shared + 30 observer-specific) using tirer_jeux v1.1.0, sampled from the 144 eligible cases; added 5 selected cases to images/; introduced browser-based viewer tests.
- **December 2, 2026 – Fakhrielddine Bader:** Requests from Romain and Florent Autrusseau:
  - Phase 2: the "Correct the aneurysm / arteries" tool corrects the initial segmentation without ever touching a bleb. Five new columns are added at the end of the CSV, and `BLEB_EDIT_SEG=0` disables the tool. `outils/verifier_sorties.py` accepts declared corrections and checks their counts (rule R9).
  - 3D view: hiding a component leaves a closed surface (neck visible on the parent artery) instead of a hole.
  - 3D view: free rotation, using a trackball written for the viewer instead of three.js OrbitControls, which stopped the rotation at the top and the bottom of the object.
- **December 3, 2026 – Fakhrielddine Bader:**
  - Fixed: "Edit" stayed highlighted after switching to "+ New bleb". Only the open tool is highlighted; leaving a bleb without editing it cancels its "Edit", and an edited bleb is shown as "Edit ✓".
  - Phase 2: "− Neck" / "+ Neck" buttons in the bleb tools move the neck between the bleb and the aneurysm by one layer of voxels, in 3D. The bleb keeps its colour; after the first click, the layer that "+" would add is shown in white. Option "only around the crosshair".
  - Every tool (bleb or aneurysm / arteries correction) opens in Navigation mode instead of the brush.
  - Summary of the aneurysm / arteries correction reworded in plain words.
  - Training mode for non-experts: "Training" button on the start screen, annotations of two experts side by side in 3D, read-only, common cases first with synchronized views, then different cases (`formation/` folder, never in the repository). Case title and "Previous case" / "Next case" buttons inside the window; full screen with a button or a double-click.
  - Training mode reduced to the cases annotated by a single expert, one anonymous view per case (no expert name, no common cases).
  - "− Neck" / "+ Neck" hidden by default (`BLEB_COLLET=1` shows it).
  - `FULL` identifier: 4 patients as full images (no cropping), all cases of `playlist_FULL.txt`, results stored separately; `outils/verifier_sorties.py` also checks sessions of identifiers not included in the study (`notes_libres.csv`).
  - Copyright notice added to this README.
- **December 4, 2026 – Fakhrielddine Bader** (request of Romain):
  - Input data read from UNCloud (`[donnees]` secrets section) instead of the repository: `images/`, `images_full/` and `formation/` leave the repository and are listed in `.gitignore`. Local files are still read first; downloaded files are cached outside the repository.
  - `formation/`, `images_full/` and `playlist_FULL.txt` added to the repository, so that Florent Autrusseau can try the training mode and `FULL` in the deployed application.
 

## Copyright

Copyright © 2026 Fakhrielddine Bader, Florent Autrusseau. All rights reserved.

The source code, the viewer and the documentation of this application are the work of Fakhrielddine Bader and Florent Autrusseau. No license is granted: they may not be copied, modified, redistributed or used in another project without the written permission of the authors. Any use in a publication or a presentation must cite the authors.

The images and segmentations of patients are not covered by this notice: they remain subject to the data use agreement of the cohort.
