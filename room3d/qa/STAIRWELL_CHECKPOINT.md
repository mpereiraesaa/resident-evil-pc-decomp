# Stairwell work checkpoint — 2026-10-18

Support resumed at the user’s request after mailbox requests #33–34. Current
room readings retain v50 geometry and add the source-guided 4K lower-plaster
material documented in `room3d/materials/ROOM10B0-plaster-candidate.json`.
ROOM10B0/2070 and their ROOM60B0/7070 return variants remain work in progress,
not accepted or installed. No Codex-owned mansion room has completed the full
acceptance process (0 of 22 source rooms).

The material update has 145 passing focused tests, four rebuilt isolated QA
exports with exact v50 OBJ bytes and 42 unchanged material maps, and eight
mesh-bound navigation profiles with unchanged routes. Eleven fixed-camera and
two free views were reviewed offline, plus eight Chris native component images
across all four variants. The existing 3600-unit repeat period remains. Fine
grain improves; historical changed-pixel colour MAE is slightly worse
(12.68 → 13.37), so this is not a colour/source-fit improvement claim. The
upper plaster map is unchanged. All four automated paint audits pass (122 objects each). Full room gates/manual
acceptance remain open.
Generated maps live outside git under `build/texgen/library`; the tracked
provenance records their hashes, reference crop, prompts and limitations.

## Committed runtime changes

- `bc23b21`: scripted real-time cutscenes use the same modern room as gameplay,
  retaining authored camera directions. Installed in `build/room3d-playtest`;
  the Chris opening was reviewed on GPU and CPU (36 frames each). Later story
  cutscenes still need gameplay testing.
- `8b0fd24`: opt-in shared-model stair seams preserve translated position,
  heading and follow-camera state. On local main; not installed in the play
  executable. Native Chris/Jill source and return crossings were reviewed.
  Full-width/body/foot-contact acceptance remains incomplete.

## Saved room changes (v50)

Both storeys share the complete lower-room model through a 6800-unit vertical
translation; return variants follow their sources. Work includes recessed
panelled doors, casings and hardware, continuous glass UVs with a cleaner source
sample, local lighting adjustments, a measured lower corridor ceiling and the
removal of overlapping plaster/cornice along the gallery fascia. Stair hints
cover the visible landing and use the new opt-in seam transition.

All four QA meshes have 41,588 faces and 43 material maps. The source/upper
geometry, UVs and colours match after translation; the historically different
city-painting source image remains a material difference. Eight navigation
profiles were regenerated and bound to their meshes. Generated assets remain
local under `build/qa/mansion-codex/10b0` and are not installed by this commit.

The original v50 full gates finished with zero geometry, paint or loader
failures. They still fail manual acceptance: 244/240/244/240 outstanding ledger
requirements for lower/upper/return-lower/return-upper, respectively (122 objects
and 835 poses per room). These counts describe review requirements, not crashes.
141 focused helper tests, return synchronisation and the platform boundary
passed during v50 validation. Eleven fixed-camera images matched reviewed
models. Eight current Chris native component images were reviewed and their
inputs verified; these runs used nearby placement followed by short QA walks,
and do not establish complete normal-input traversal or Jill acceptance.

Important remaining work: rail/newel and chandelier detail, window-frame relief,
wall texture/lighting finish, contaminated paintings, carpet joins, blood
writing, complete object/source-art review, body and foot clearance, and full
stair/door/item interactions. See the four room defect ledgers for details.

## Unapplied roof experiment

`room3d/experiments/ROOM10B0-roof-v51d.json` preserves the latest private overlay,
including its canopy and cord dependencies. It raises the tall roof and cornice
and fills a missing ceiling panel. This is separate from the current v50 room
readings. Two private meshes were rendered and reviewed; return variants,
contact/topology, full source fit and native tests are still needed. The upper
camera 4 black strip remains unresolved. No experiment is accepted or installed.

## Local evidence retained

- `build/qa/cutscenes-codex/install-bc23b21.json`
- `build/qa/cutscenes-codex/opening-review.json`
- `build/qa/mansion-codex/10b0/gate-v50-summary.json`
- `build/qa/mansion-codex/10b0/gallery-rim-actual-v50-export.json`
- `build/qa/mansion-codex/10b0/gallery-rim-native-v50-review/frames.json`
- `build/qa/mansion-codex/10b0/ledger-reconciliation-v50.json`
- `build/qa/mansion-codex/10b0/upper-roof-trial-v51d/trial.json`

Feature work is active under the mailbox-support goal. The private roof
experiment remains unapplied; shared detail helpers are committed separately
as `2c26565` and await lead-agent integration.
