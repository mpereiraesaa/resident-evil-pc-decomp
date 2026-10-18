# Stairwell work checkpoint — 2026-10-19

Paused at the user's request; feature work has stopped. Owned readings now use
4K lower and upper plaster in ROOM10B0/2070 and ROOM60B0/7070 returns.
See `room3d/materials/ROOM10B0-upper-plaster.json` for current provenance;
the lower-only record preserves the earlier baseline.

Current isolated QA exports have 40,782 faces each. Physical coverage remains
unchanged; upper plaster was retessellated for a 3600-unit repeat. Other geometry,
UVs, colours and 42 material maps match the lower-only baseline. Eight navigation
profiles bind to the final exports with unchanged routes. 145 focused tests pass;
all four geometry and paint audits report 122 objects and zero failures each.
Eleven fixed and two free offline views, and eight final native Chris component
images were reviewed. The generic camera-transition smoke remains unpassed on
both old and new meshes. These checks do not establish whole-room acceptance.

Nothing from this material pass was installed in the play folder. Full room
acceptance remains open (0/22 owned source rooms). Shared moulded-frame and twin
frosted-globe lamp helpers are committed at `2c26565`, awaiting integration.
Generated maps and detailed QA evidence remain local outside git; provenance,
readings and this checkpoint are tracked. Remaining defects are listed below.

## Committed runtime changes

- `bc23b21`: scripted real-time cutscenes use the same modern room as gameplay,
  retaining authored camera directions. Installed in `build/room3d-playtest`;
  the Chris opening was reviewed on GPU and CPU (36 frames each). Later story
  cutscenes still need gameplay testing.
- `8b0fd24`: opt-in shared-model stair seams preserve translated position,
  heading and follow-camera state. On local main; not installed in the play
  executable. Native Chris/Jill source and return crossings were reviewed.
  Full-width/body/foot-contact acceptance remains incomplete.

## Historical geometry baseline (v50; superseded by upper-plaster retessellation)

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
