# West stairwell polish in progress

Scope: ROOM10B0 / ROOM2070 and returns ROOM60B0 / ROOM7070.
This is an open component checkpoint, not room acceptance or an installation.

The owned reading now supplies finer door-leaf pictures for all six physical
leaves: pale grey four-panel, walnut four-panel, walnut three-panel and muted
blue-green six-panel. Existing measured spans, panel relief, recesses and
hardware remain. The blue and gallery surrounds lose projecting head caps
absent from RC2073 / RC2074. The first coarse blue paint candidate was rejected.
Generator prompts, reference assets and candidate hashes are recorded under
room3d/materials/ROOM10B0-*.json. Source provenance fields remain available;
art_picture selects the library candidate for these builds.

Evidence root: build/qa/mansion-codex/polish-20261019-doors-v4.

- scope-proof.json compares actual exports: four physical models agree after
  the 6800-unit storey offset; only cap geometry and six leaf maps change
  against the resumed baseline. Unrelated geometry, UVs, colours and maps agree.
- doors-qa-wide/review.json records full-size review of all 13 reached native
  inspection frames. These are Chris component views, not a full-width action
  test. The storage approach is grazing; the corridor close-up partly includes
  the actor. Frozen navigation/fixtures bind the actual exports.
- white-lighting-isolation.json records two paired white-door close views:
  broad bands appear with modern lighting and disappear with it disabled.
  Same V4 mesh and leaf image. This isolates a modern-path problem, not a
  specific shader term. No renderer change is included. Do not disguise the
  defect in an albedo texture.
- trim-proto-b/proof.json and review.json cover a separate walnut casing trial:
  all 14 front/side/grazing/head/below/threshold images reviewed, physical
  geometry exact, UV changes confined to doors 2/3, four material maps changed.
  The native prototype reached all nine poses, all reviewed full-size; the four
  material changes are now adopted in owned readings. Actual V5 four-variant
  exports now match the reviewed prototype exactly (geometry/UV/RGB/maps);
  see polish-20261019-doors-v5/scope-proof.json.
- storage-clearance-review.json in the preceding doors-v3 evidence explains
  the rejected landing inspection stop: body radius plus skin intersects the
  visible landing/stair face. The revised stop reaches; no collision fix was
  justified by that failed test.

136 reading/quality tests, Windows 32-bit Release build and platform boundary
check pass (build/mansion/polish-reading-tests-v4.log,
polish-windows-build.log). These do not prove visual completion. Full gates
still have open visual ledger requirements; no room is marked done.

Remaining: remaining door casing finishes, normal-input full-width
activation including the corridor's previously reported left edge, Jill and
return traversal, lower painting, city picture, runner, lamps, relief, rails,
ceiling opening and prop collision. Complete every object's ledger review,
then rebake both caches, pass gates/build/tests, and use guarded owned-room
installation with a backup. Main and the play folder remain unchanged by this
art pass.

## Subsequent evidence

V5 full gates finished: geometry/paint/loader failures remain zero; the room
visual ledgers remain open (244 blockers for lower copies, 240 for upper).
This is not a passing room gate.

Fresh normal-input corridor actions reproduce the left-edge defect. Chris
reaches Z10969 at X16875/17092/17300. C has no response at the first lane;
the centre shows "It's locked" and the right shows "A carving of armor".
All six screenshots reviewed; evidence doors-v4/corridor-normal-action/review.json.
The original action zone starts X16900 while the modeled leaf starts X16425.
An owner-side optional layout action-zone override was requested in mailbox
#195; no competing runtime patch or arbitrary silhouette change is included.

Lower painting investigation: current flatart.6 contains photographed wooden
frame and stretched offscreen pixels; source views also disagree on interior
landscape details. A private clean canvas candidate follows the clearest
RC10B0 facade/trees composition. Prompt/hash/provenance are in
ROOM10B0-lower-painting-v1.json. Missing offscreen regions are reconstructed,
not recovered original pixels. The five private canvas-trial-a views were
reviewed full size. Front pose crops the object; the behind pose sees the
wall's old projected picture, exposing the need for a real closed canvas back.
Frame width/profile and source fit remain open; no painting data is adopted.
Evidence: build/qa/mansion-codex/polish-20261019-painting.
