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

## Physical lower painting adopted for validation

The owned source/return reading now uses the clean canvas image, inset within
its original outer surround, a closed linen-backed canvas, and 24 closed
mitred frame components with board-oriented walnut grain. The first narrow
physical frame trial was superseded by D, which completes the backing to the
original outer frame outline. Hidden back construction is plausible, not
recovered from the original art. The generated canvas follows the clearest
source0 composition; source1's conflicting landscape details are not blended.

Evidence: build/qa/mansion-codex/polish-20261019-painting/physical-trial-d.
review.json records the full-size component views and their limitations:
front/both sides/below, isolated whole rear and rear/below angles, both frame
edges, fixed cameras0/1, and all four reached native poses. The native first
pose crops the picture; the corner pose clips the nearby wall and is not
accepted as a whole-frame view. No whole-room/Jill/continuous traversal claim.

The completed D audit-terminal reports147objects,0failures. Two earlier D
audit attempts ended143 with no result and are not passes. The reviewed D
prototype and adopted lower source have exact physical faces/material maps;
only hidden backing UV period changes900->150 for credible fine canvas scale.
The actual source/upper Builder models match after6800Yshift. After restoring
.cameras filtering metadata to the scratch comparison, the adopted front
image is pixel-exact to D; the finer rear views were directly inspected.
Proofs: adopted-source/proof.json and adopted-source/views-filtered/proof.json.

136 reading/quality tests pass again (polish-painting-tests.log); platform
boundary and return sync pass. V6 private exports of all four copies are
running with per-component full gate disabled; no V6 full-gate pass is claimed.
Final full room gates and lighting/texture cache bakes remain required before
main/guarded installation. The painting's final art fit/whole-room acceptance
remain open alongside the other stairwell objects. No renderer changes.


### Adopted city component and action-zone check (2026-10-20)

Owned branch now adopts private C city canvas/25 closed frame/back parts, a shared roof height of -12100 (upper -5300), the non-overlapping zone9 roof patch, and the canopy/rod attachment. This is component progress, not room acceptance or installation. Reference ceiling rays, 59782-pixel old-gap comparison, nine upward rays, physical audit (173 objects, zero failures), exact source/upper geometry proof and full-size fixed/native reviews are under `build/qa/mansion-codex/polish-20261019-city/physical-trial-c`. Camera-hide metadata must be regenerated because roof walls renumber groups. All eleven current fixed renders and seven reached Jill component views were reviewed; several native views crop the picture or include actor occlusion.

Eight isolated production views plus eight neutral diagnostic views were reviewed. The frame has a closed fine-linen rear and mitred walnut relief. Production rear renders are very dark; diagnostic vertex-colour override verifies material coverage without changing assets. Revised diagnostic poses show the whole frame above/below/behind. Canopy top/underside remain blurred brown and need material work; this pass only fixes its attachment to the roof. Source6 shows only part of the city; hidden panorama is explicitly reconstructed. Neither global source fit nor whole-room realism is accepted.

The 2070/7070 slot1 action zone extends only its left edge to X16425, keeping right edge18800 and Z9500..11200. Fresh Chris tests at X16875 with normal Up then C show It's locked with layout enabled, and no response at the same lane disabled; both pre-action frames have no message. Four full-size frames reviewed. First Jill test selected Chris2070 rather than expected2071 and completed zero commands; rejected. Retry process ended143 before target loading and is also rejected. No Jill/full-width/return or unlocked-door acceptance yet. Native Jill city inspection separately did load2071 and reached7/7; it is not interaction proof.

After installing missing private-venv scipy/scikit-image dependencies, the four fusion/genrecon tests pass. The three shared `owned_masks` KeyError regressions reported in mailbox#199 remain open pending owner fix; earlier release checks do not establish the broad suite is green. Main remains a1770fd, no changes from this component adopted on main or installed. Runner, lamp shapes/materials, remaining paintings/relief, rails/source-fit, missing blood writing, props collision, all-object reviews, final gates and both cache bakes remain open.


V7 actual four-copy export now complete: `polish-20261019-rooms-v7/scope-proof.json` proves geometry, UV/RGB, used map bytes and current camera metadata exactly match reviewed C, all four physical copies match after storey shift, only2070/7070 carry the intended slot1 zone. These are WIP exports without full gates.

Jill left-lane test subsequently passed in fresh `action-left-jill-layout1-delayed3`: expected2071 mesh loaded,11/11steps, normal Up+C gives It's locked atX16875; both full-size before/after images reviewed. Private driver delayed the character swap until after the early CharSelection loading/fade window (no shared tool edit). First selection/terminated attempts remain rejected. Disabled-control contrast remains Chris only; full-width, returns and unlocked transition still pending.

Runner candidate `codex-stairwell-runner-v1.png` is saved in the shared append-only texture library; built-in imagegen prompt/hash/reference are in material provenance JSON. Five private free renders and source cameras1/2/6 reviewed. Removes photographed railing/wall contamination and baked lighting; reconstructs muted ivory/burgundy lozenge/flower repeat from camera2. Candidate A used box defaults that omit the underside, so it is rejected as closed construction; candidate B changes only those three rug objects to 16-thick closed panels with a separate fine linen backing. Still private, not adopted. Source motif fidelity, ends, edge/back UVs, native walk and topology remain to be checked.


Private runner C corrects B's stretched vertical edge mapping: a separate binding material uses normal box-mapped fine fabric while the rear uses an XZ linen frame. Five full-size neutral rear/side/end views reviewed: linen coverage and binding weave present, three rear coverage views still crop longitudinal extents (not complete-object orbit acceptance). Top pattern/UVs remain A's reviewed candidate. B geometry audit and C frozen-navigation preparation are running in isolated QA output; neither has yet returned a result. C is not adopted; actual V7 remains city/roof/action checkpoint1c3bc79. Prompt/provenance saved with candidate; no room installed or marked done.


Runner C subsequently adopted as an owned-branch component, not a finished room. Draft source/upper proof reproduces reviewed geometry, UV/RGB and maps exactly, including storey shift. Three whole individual linen-back views and five neutral edge/rear coverage views reviewed. Native Chris inspection5/5 poses reached and full-size reviewed: entry gets no runner credit, west/middle/east show the new material, final end view is heavily actor-obscured. Strong rectangular modern shadow areas remain; no renderer edits. B audit terminal0:173objects0failures; fresh C audit pending. Actual V7 still refers to preceding city/roof checkpoint; fresh actual runner exports/cache bakes/full gates remain to do. Runner's finer motifs are reconstructed rather than exact recovered source pattern. Source reading now uses three closed16-thick panels with shared world UVs and separately mapped linen backs/binding; no extra supports or architecture.


### Structural collision and lamp geometry review (2026-10-20)

Adopted only three existing object's structural `solid` group flags so far: entry newel/short rail (object0), gallery rail (object1), newel plinth (object29). Measured geometry/UV/RGB unchanged. Chris normal Up test, startX2800,4s: baseline post-centre reachedX4024/Y-871 and body-edgeX4139/Y-988; with groups stopsX3101/Y-47 andX3230/Y-103. Clear stair laneZ18800 reaches identicalX10406/Y-3000 in both snapshots. Six baseline and six candidate full-size frames reviewed. Initial heading2048 moved away from the post and is rejected; corrected heading0 approaches it. Only entry-post lanes +one clear lane established, not gallery-rail/all-width/return/continuous traversal acceptance. First C frames transiently show a red tint/pattern in Chris's hair, later frames normal; recorded, not attributed or fixed by these data changes. Jill check pending. Source collision groups inherited by upper reading/returns; no runtime edits or installation.

Lamp changes remain PRIVATE under `polish-20261020-lamps`. Fine cast iron/pewter images generated with built-in imagegen; prompts/hashes in material JSON. Existing8pipe paths joined and smoothed. Source6's clear near fixture is the NORTH-FAR lamp, not east-leg (initial free poses reviewed east-leg and cannot count as source6 fit). Source6 fit/trace corrects four pear bodies and curls, adds separate hanging stems. First direct curl-tip/stem join folded and was rejected by sweep validation; source crop shows a branched stem. B's large cast backing exceeded source silhouette and was rejected; C uses small inferred8-radius mounting studs with closed textured backs. Plate bounds/pear/curl fit is measured on the same readable image, not independent validation. Existing light points remain inside new bulbs. Six B free views and six canonical C fixed source views reviewed; upper near plaque remains cropped in camera2, lower default candle/tulip sconces still wrong, chandelier shade mouths/interiors remain to detail.

QA correction: a raw vertex-shift copy preserves physical geometry but can carry the wrong generated group IDs for the other storey's hide sidecar. C now builds both rooms directly from readings, pairs each OBJ with its own Builder hide metadata, and proves identical shifted physical geometry and per-face shell/collision classification. Prior raw-shift lower visual snapshots are not full source-fit acceptance. Initial draft rail conversion wrongly shifted 2D from/to Z as Y; rejected on exact model proof, corrected by shifting only3D vectors. Second draft's geometry/maps matched but exact group-name check correctly exposed the clone mismatch. Canonical C proof is current. Actual V7 exports remain valid actual-source snapshots from the earlier city/roof pass; fresh exports/cache bakes/full room gates still pending. Shared owned_masks test regression #199 remains open.


Collision-group adoption:141 focused reading/quality tests, platform boundary, return sync and diff check pass. Jill's two runs selected her but stalled in debug main menu before room picker and completed0movement commands (180s and240s), including a private Enter-ready retry; both rejected. No Jill collision acceptance or inferred cause. Full-size twelve Chris contrast frames remain the evidence. Lamp C exact object patch/fit/provenance is preserved in `ROOM10B0-lamp-shape-v1.json`, still PRIVATE. Native lamp and C geometry audit pending; no room done/main/install claim.


2026-10-20 precision/native checkpoint: merged main78c7649 (own merge3cab3ca), including owner mask-ownership fix and optional hollow lathe. Broad Room3D suite now terminal GREEN:740 tests in199.761s, OK; scipy/skimage installed only in private QA venv. General C audit completed181 objects0failures, but strict float32 boundary/degeneracy checks rejected four pear and four socket lathe parts; C is NOT accepted. D uses existing precision3 sweep/radii for the identical profiles (0.25-unit closed pole cap only) and passes24 exact closed-part checks. D six fixed views and all9/9 reached Windows Chris inspection frames are now directly reviewed full size. Entry gives no lamp credit; side views are foreshortened, not rear coverage. Glass is still uniformly bright and modern hardware shadows harsh. Candidate remains private; tracked lamp-shape patch now stores D, not rejected C. Evidence: polish-20261020-lamps/physical-trial-d/review.json and topology-preflight.json.

Private hollow-bowl E adds real inner surfaces, six-unit glass walls, ten-unit bases and rims to four existing chandelier bowls without changing outer profiles. Both rooms built directly with matched hide metadata, exact physical equality after storey shift. Strict float32 check now covers all32 changed lamp parts, including the four bowed chandelier arms: zero nonpaired edges/degenerate polygons, positive volume. Twelve full-size E free views reviewed: four chandelier side/above/below/close views and below/rear-grazing for each upper pear fixture. Rear grazing confirms closed plates and small wall studs, but is not a complete invisible-wall-side orbit. E inside uses outer glow and still reads flat/luminous despite real cavity: not a satisfactory final material. F is a separate private trial using the same white source art with diffuse enamel.glass_inner inside; existing glass classification excludes it from shadow casting, while existing material path gives no glow emission. No runtime or tool edits. F source/upper build completed; strict checks and rendering in progress. No authored room reading adoption, main advancement or install. Lower fixtures, stair strings/rails, other relief, all final gates/caches and22-room goal remain open.

D lamp component is now adopted in owned source/return readings (upper/upper return inherit it). Scoped semantic comparison confirms exactly20 existing objects,8 additions and2 metal exemplars change; unrelated data retained. Return identity/header preserved with canonical regenerate; sync stale:none. F trial completed32 strict closed-part checks; above/close/side inspected, still visually flat inside and not accepted. Private F four-object patch saved in ROOM10B0-chandelier-bore-v1.json. All final cache/export/gates, lower fixtures and remaining room work still pending.


2026-10-20 hollow chandelier component: E's four real bores/rims now adopted, with G support repair. Opening the old cups exposed each arm ending270units above its base; G continues it into the existing socket using a small inferred interior bend. Light centres remain unchanged and minimum centreline distance is74.29units versus22-unit pipe radius, so no light point is enclosed. Both canonical rooms agree after storey shift;32 changed lamp parts have exact paired float32 edges, zero degenerate polygons and positive volume. Four unobscured G side/above/below/close views reviewed. E and G Windows Chris inspections each reached3/3; G two above views reviewed, rail obscures some cups; entry provides no lamp credit. Original luminous white glass retained; rejected F diffuse alias adds no useful improvement.43 reading tests after G,98 quality tests after E, boundary/diff/return checks pass. Final general gates, fresh four-copy exports, both caches and full-room/native acceptance still pending.

Private stair-string A raises existing string heights to435 and352.3076923076923 (one riser+60), retaining every upward/walk triangle exactly. Both canonical storeys match. Six fixed renders generated, three directly reviewed; lower camera1 gives a continuous side closer to the art. Eight isolated actual-lit views reviewed but cropped/dark; eight subsequent fully framed QA-neutral views directly reviewed, with original texture maps retained. They expose the zero-thickness original string sheets and openings above the treads. Height-only trial NOT adopted. Owner request#210 asks for optional closed physical thickness/top/end caps, default unchanged. The room's stairs remain open work, not accepted.

New floor albedo candidates stored append-only in library with built-in imagegen prompts/hashes. Parquet v1 rejected for irregular block grid. V2 visually has requested regular4x4basket-weave/five-slats blocks and neutral fine grain, but in-room scale/tint/seam/native checks pending; not adopted. Existing map has blurred photographed grain and baked illumination, still open. No renderer edits or real diagnostic reports; real diagnostic_files has only next.txt. No main advancement/install from these components. Lower fixtures, rail/newel fidelity, remaining upper painting/relief and all22-room scope remain outstanding.


2026-10-20 closed stair body component: D adopted in owned source/return readings. Uses existing panel primitive only; two original flights keep all tread/rail coordinates, disable original string sheets with string=false/open=true, and add10closed side-board/soffit/foot/head parts. Each has paired float32 edges, no degenerate polygons and positive volume; both canonical storeys match. Side skin is1unit out to bury coplanar step-end surfaces; body top follows cut-string pitch line at/below tread tops. A/B/C higher-board variants rejected after source2 wall/tread silhouette review. Source1/2 D fixed and8full-flight neutral side/back/above/below views reviewed. Fine wood, rail/newel/nosing details still open. Original gameplay up-facing triangles unchanged; named generated outer enclosure's farZ extends1unit because bounds include the skin (explicitly excluded from tread equality, not hidden).

D native Chris37/37steps: ordinary Up from three clear lower lanes z18500/19100/19700 reaches(10406,-3000,z). Centre upper ascent crosses to207 at(9850,-6455,13759), exactly matching original-G control; continues onto gallery atY0,z12525 then11154.9Dframes and2Gcontrol frames full-size reviewed, with actor/near-wall framing limits. No upper full-width, descent, returns or Jill acceptance. Earlier B planned left lanes z18050 andx9350 stopped near posts; stage2expected command waited. Exact pending33/34 were rearmed to current-room inspect/capture, then only own verifiedPID SIGTERM; diagnostic run explicitly rejected. Corrected evidence records left lower stop(3541,-368,18050), centre/right landing, upper-left stop(9350,-3106,17152); do not count all3B lanes as passed. Transient red/patterned Chris hair appears in both original-G control and D; root cause unproven, no renderer changes.

D general audit TERMINAL:191objects0failing. Focused141tests OK in21.483s, platform boundary/return sync/diff pass. Main/install unchanged; final room gates, both caches, actual four-copy exports and remaining objects still pending. Owner request210 held by212 while data-only solution verified; shared thickness feature no longer needed for this component.

Parquet correction: QA-only projective rectification of source3 reveals staggered single-plank herringbone; generated v2basket-weave rejected as wrong pattern. New v3uses source3+rectification, neutral fine grain, private B period3600/contrast.65/gain.8; approximate180unit pitch balances source's exploratory X~160/Z~200unit lattice (not exact metric claim). Five valid free floor views, fixed0/2/3 and2x2repeat reviewed; native still pending. One initial branch-back eye z11800 was outside lower footprint z>=13300, rejected, replacement branch-inside retained. Failed first UV-fit assertion was integer XYZ/four-decimal UV quantization (max.000146), bounded by.0002; seam locations inferred from fitted actual UVs. No adopted floor exemplar yet. Private floorB uses preceding G geometry; future adoption must replace ONLY its parquet exemplar, preserving D's10newpanels. No room or22-room completion claim.


2026-10-20 parquet component adopted: corrected lower-room Windows Chris run4/4reached, all4full-size frames reviewed. Earlier copied driver targeted upstairs2070 with lower poses and got1/4; that run is rejected in rejected-test-scope.json, not floor validation. Corrected driver targets1:0b and valid lower branch footprint. Actor occludes portions in all4frames; credit visible floor areas only. Herringbone layout/fine grain retained, large modern hard-shadow patches remain. Only parquet exemplar changed, preserving D137objects/closed bodies and all unrelated data; returns canonically synced.43reading tests/platform boundary pass after adoption.

Actual V8four-copy exports are now terminal complete, all4batch entries ok. scope-proof.json proves combined reviewed Dnon-parquet + reviewed parquetB exact geometry/UV/RGB, used map bytes, used MTLsemantics, matching own Builder camera metadata and intended2070/7070only action zones; all4physical models match after6800shift. Source reading hashes saved. These were built on main78tools, with no projection/full room gates. Latest incoming54/55adds dining pair and opt-in builders/string_thickness on main1667ddb; acknowledged214, existing tested closed-panel data retained. Current floor checkpoint will be saved before merging latest main and checking builder invariance. No installer/cache/final paint/loader/visual acceptance claim. All22room scope remains open.

Pruned15reviewed rawPPM duplicates only after exact decoded-pixel PNG equality, freeing18,446,625bytes. PNGs, reports, source meshes, materials and authored WIP retained; receipt reviewed-raw-prune-20261020-floor-stair.json. Main/playfolder not advanced by this work.

### 2026-10-20 — main1667 verification and private gallery painting A

Merged main1667ddb into owned branch as059a937. Fresh broad Room3D suite:
748 tests, OK (198.259s), `build/mansion/polish-main1667-full-tests.log`.
Correct custom 32-bit Windows cross-build completed successfully in
`polish-main1667-windows-cross.log`. An earlier CMake invocation failed to
find a cache because this output directory belongs to the custom build tool;
it was an incorrect invocation, not a source compilation failure. All four
V8 models' Builder OBJ bytes and camera sidecars are unchanged under the
merged tools (`post-merge-builder-proof.json`). Main/art installation has
not advanced through this checkpoint. User-requested main report sent as215.

Upper gallery painting1 private A: the old flatart7 included a photographed
wood frame inside the modelled frame. Built-in image_gen created a clean
colonnade/tree landscape from the existing rectification and camera4 source.
Provenance, hash, exact private reading patch and limits are saved in
`room3d/materials/ROOM10B0-gallery-painting-v1.json`; image copied to the
append-only texture library. Candidate shrinks the canvas to source-guided
inner edges, adds a closed linen backing and 24 mitred wood profile/backing
parts. All 137 prior objects retained. Source/upper built independently with
their own metadata; exact physical/UV/RGB parity after storey shift. Only
existing painting1 changes, all unrelated used map bytes remain exact.
All 25 actual new parts per storey have paired opposed polygon edges, no
float32 degenerates and positive signed volumes. Two earlier private checks
stopped on OBJ label spelling assumptions; these are retained as failed
logs, and the final proof requires nonempty exact labels. No false pass.

Full-size offline review completed for cameras0/1/4 and seven isolated free
views: front, left, right, above, below, rear, rear-below. Clean canvas has
no baked frame; grain and textured linen rear remain visible from the new
angles. Manual source4 outer-corner fit max9.49px; single-view approximate
fit, not exact recovered source geometry. Camera1 still shows generic rail
and newel shapes requiring work. Native inspection started in private
prefix2 against four frozen source/upper actor fixtures and exact navigation
bindings. Native result is pending at this journal entry. Candidate remains
PRIVATE, not adopted/installed; general gates, final caches, returns and
full-room/gameplay acceptance remain open. All22 scope unchanged.

Gallery native setup correction: first private run loaded the correct2070
mesh but waited without inspecting because the candidate omitted unchanged
`.lights` and `.layout` sidecars. Rejected explicitly, no inspection credit.
Stopped only its verified own PID3064180 after checking exact session cwd
and prefix2; receipt saved. Added unchanged V8 sidecars to source/upper and
all four frozen actor fixtures. Fresh corrected output run is now live;
this is a QA-fixture repair, no runtime/shared-tool change.

Corrected gallery native run is now terminal0: Chris4/4 poses reached,
missingnone, all four full-size D3D frames reviewed. Canvas and physical
edges are readable, no duplicate photographed frame remains. These are
close component inspections, not a whole-room walk. Adopted the exact
reviewed private reading after asserting every unrelated loaded value is
unchanged; canonical return regenerator touched only60B0, stale:none.
Platform boundary and diffcheck pass. General audit now live, no pass claim
until its actual result. No game from this component test left running.

Gallery adoption reading suite:43tests, OK (0.977s).

Gallery painting general audit terminal0:216objects,0failing. Report under
physical-trial-a/audit; no whole-room paint/loader/visual acceptance implied.

### 2026-10-20 — private gallery rail C, not adopted

Source4 clearly continues its baluster row across the gallery slab's entire
x1800..8850 extent; the old rail only spans4650..8850, placing an extra
newel midway along that edge. Source1/4 finial centre triangulation gives
approximately8575,-1776,13105 in upper coordinates (closest-ray gap71.56).
Source0 projection also falls near its visible upper newel. Fourteen manual
source4 centre-knob picks produce a row at the measured plane; world spacing
is variable, retained as reference rather than claiming a uniform recovered
structure. The actual silhouette has two long droplets around a central
knob, not the generic single vase. Probe/crops under
`build/qa/mansion-codex/polish-20261020-rail-source` are QA-only.

Private C replaces only object1 with a full-length main handrail and adds55
closed profile/spindle/foot/newel pieces. All other existing geometry/UV/RGB
and used maps remain exact. Independently built source/upper meshes agree
after6800shift.56 actual parts per copy pass opposed-edge/no-float32-degenerate/
positive-volume checks. Existing-floor rays at all15foot/newel centres and
representative corners:45/45 contact exactlyY0, with the changed component
excluded from support triangles. This does not prove player collision.

A rejected: whole-unit lathe cap rounding made a collinear fan triangle.
B uses the existing precision3 swept-pipe path for the same circular profiles,
no tool/runtime edit. B nevertheless rejected after full-size review:
extra raised bottom rail shortens the feet; fixed two-axis material projection
collapses1548triangles to texture lines. C removes that extra rail (the
existing gallery rim supplies the base), keeps full200-unit feet and uses
normal-based box UVs. A built-in image_gen horizontal fine-walnut variant
allows correct handrail grain with normal-based mapping. Both new texture
maps copied to library, provenance/hash/prompt tracked. Actual C changed
parts:67812triangles, zero degenerate or tiny UV triangles. Fine side/back/
underside grain visible in11full-size reviewed fixed/context/free images.

The exact private patch is saved as a compact template recipe in
`ROOM10B0-gallery-rail-candidate-v1.json`; expansion was checked equal to all
55 appended authored objects. Horizontal material provenance is separate.
C remains PRIVATE: the original upper stair head posts/low handrail duplicate
or miss the new gallery post. Resolve that shared join before adoption.
Footnewel correspondence from10B2/2070 was rejected (>2378unit ray gap,
wrong finial association); no stair footprint is moved from that hypothesis.
Source0 newel/floor-plane disagreements need further geometry evidence.

Four source/upper actor fixtures and exact navigation bindings frozen.
Native Chris material inspection is running in prefix2, no pass claim yet.
Owner tool request217: forward nested stair rail material (currently hard-coded
wood), plus existing baluster style for rail objects; no shared tool edited.
No main advance/install, no room/all22 acceptance.

Gallery C native rejected: actual OBJ has203477triangles, exceeding the
existing200000loader cap. It never inspected the rail. Only own exact
PID3074378 stopped after cwd/prefix2 checks; rejection receipt retained.
No renderer change. D removes redundant height samples from each circular
spindle profile, preserving all authored knots and32radial sides.74rings
become53, bounded maxradius change0.0905units against C's piecewise-linear
profile (all original knot heights checked). Actual room184661triangles,
15339headroom.56parts closed/positive/opposed-edge checks pass in both
independent storeys; physical/UV/RGB pair exact. D changed48996triangles:
zero degenerate or tiny UV triangles.45actualfloorcontactrays pass again.
All11Dfixed/context/free views reviewed fullsize, including rear and below.
Exact private recipe now archives D, not C; previous rejected artifacts kept.

D native terminal0: correct184661triangle mesh loaded,47fulltextures ready
failures0, lighting preparation ready before inspections. Chris4/4 poses
reached and all4frames reviewed. Silhouettes visible, heavy actor occlusion
and deep shadow make fine material credit insufficient; no native material
acceptance claim. Old/new stairhead post duplication is visible, next to fix.
No ordinary-input perimeter/fullwidth/Jill/return/story acceptance. D remains
private; source reading still30ff911. No game from this test left running.

Painting4 + rail4 reviewed rawPPM duplicates pruned only after exact decoded
PNG equality;9838200bytes freed. PNGs/reports/authoredWIP retained, receipts
`reviewed-raw-prune-20261020-gallery-{painting,rail}.json`. Platform/return
sync/diff checks pass. No shared tools/runtime/other rooms changed by me.

Mainbd8de2e merged as65f5cf8 after private checkpoint91b0dbe. Fresh753tests
PASS in183.234s; Windows custom cross-build PASS, C++ sources unchanged from
main1667. New optional rail material forwarding available for next prototype.

Merge byte-invariance check caught our private sidecar generation mistake:
map-extraction filters of door_leaves/static_tiles remained active when
hides_text was written. All4rawOBJ bytes exactly match current full Builder;
noncomment command sets and ordered runtime visibility rules are identical,
but legacy/unrelated material #statictile comments were missing offline.
No shared-tool regression. Private drivers now capture full metadata before
map filtering, four source/upper sidecars regenerated,16frozen fixture/mod
sidecars updated; old sidecars/native session snapshots retained. Original
native visibility/MTL rules are unchanged, so native scope remains as reported.

Canonical offline rerenders: all13isolated changed-component views are exact
decoded-pixel matches, so previous side/back/below review carries precisely.
Eight full-context views have changed surrounding-material shading(maxRGB30)
and were directly reviewed fullsize anew. Proofs under gallery-rail/
canonical-metadata-bd8-proof.json, canonical-render-compare.json and
canonical-frozen-metadata-receipt.json. Old filtered context renders are no
longer current room presentation evidence. No geometry/map/profile/nav or
runtime changes; no full-room/install acceptance. All22scope remains open.
