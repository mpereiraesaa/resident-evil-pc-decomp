# ROOM10B0 defect ledger

AB deployment verified: stair calibration and prior adopted stairwell components onmain06665a5; installed only10B0/2070/60B0/7070 (8actor variants), exact bound navigation,2lighting caches and48lossless texture caches. Backup `backup-20261020-114254-mansion-lighting`;286changed files verified by guarded installer and independently rehashed. Exe/config/saves unchanged. Returns match source geometry/paint/rig; return gameplay/full-room acceptance still open. Receipt: `room3d/materials/ROOM10B0-stair-calibration-ab-deployment.json.gz`.

AB stair calibration adopted: lower run550/rise350,9treads plus landing lip as10th rise; landingY-3500 (was-4072.58), shared storey6500 (was6800), upper13-tread flight now rises3000. Lower noses fit selected HDsource points at4.32px RMS; upper landing corner RMS improves23.31→9.87px (manual grazing-plane limits, not exactCAD). Upper camera-frame rail/cap silhouettes retained; shafts/feet reseated on actual treads,21support rays/storey. Eleven closed timber lips/riser cover the exposed landing plaster. Actual canonical source/native exports exact; all4source/return models match XYZ/RGB/UV/maps after6500shift.517-object final geometry audit0failures;189330triangles/258576vertices;778tests andWindows build pass. Both actors complete ordinary-Up ascent and reverse29/29 with one initial placement and heading-only turns;14frames reviewed but feet often cropped. Source fit component is ready; dark finish/lighting, full-width player foot-contact, doors/items/story/return gameplay and full-room acceptance remain open. Evidence: `room3d/materials/ROOM10B0-stair-calibration-ab.json`. Deployment receipt follows after guarded installation.

Pause checkpoint AA: nine manually selected camera2 far-wall noses suggest repeated run/rise about548/349 world units under the north-wall-plane assumption, differing from current projected tread spacing. This is measurement evidence only; total count/root and lip-versus-wall contact remain unverified. No geometry/nav/height changes. Two reviewed images and exact measurements/recipe saved in `room3d/materials/ROOM10B0-stair-nosing-measurements-aa.json`. Development paused at user request; stair calibration and room acceptance remain open.

Current Y2 closed-window component adopted: own10B0/60B0 now use real arch opening/closed glass/timber reveals and24-segment casing.2070/7070 inherit. Own lighting override migrates window.0 to explicitlight.10 with exact old encoded light bytes. Canonical Builder compact OBJ/camera metadata and lighting match the actual checkedY2 exports for both storeys;189184triangles/260943vertices each.208canonical focusedtests pass49.874s; after merging current main ead5fad,210focusedtests pass54.622s and canonical lower/upper OBJ/cameras/lights remain byte-exact. Platform/returns/diff pass. Complete lower geometry audit506objects/0failures,14offline and3limited native frames reviewed. Window depth/sourcefit, allstaircalibration/footcontact/access/returns and finalgate/cache/build/main/install remain open. Evidence: `room3d/materials/ROOM10B0-window-recess-candidate-y2.json`.

Source-height study Z: observed left-window frame corners plus independent under-stair door head favour a near6500 trial versus6800 within manual pixel sensitivity. Actual trial6500 improves those features but shifts the fixed landing/foot-newel upward away from reference, so rejected. It passed paired geometry/material/map parity and11actual baluster-step contacts, which do not override the art failure. Current6800 retained; need jointly fit lower flight, midlanding floor and newel height, rather than use only head position. Only3of22generatedmodelposes reviewed;19unreviewed have zero credit. Source measurements/originalPAK views/recipes/limits: `room3d/materials/ROOM10B0-shared-height-study-z.json`.

Prior Y2 candidate record (now adopted as component WIP): uses existing reading-only open_sides/closed boxes/panels to make a real arch opening, closed glass, timber reveals and tangent frame grain.24segments smooth the old10-segment arch. Both canonical prototypes189184triangles/260943vertices; fullstorey decoded geometry/RGB/UV/material/maps equal after6800 shift, all prior light bytes retained via private window.0-to-light.10 profile mapping.107new solids/storey checked;414 projected front faces exactly partition the old wall rectangle (interior edges paired, no projected gaps/overlaps). Five actual aperture rays reach glass front20422/back20452, four surround rays hit wall20232. All14offline views and3native captures reviewed; native17/17 transport with actor/darkness limitations, no fine native finish credit. Earlier Y was rejected for coplanar timber/plaster flicker; Y2 enlarges the structural hole30units so timber lines it without coincident exposed faces. Depth240/source fit remain provisional; source/profile adoption now verified below; final gate/cache/install/main acceptance remain open. Complete lower Y2 geometry audit passed506objects/0failures; this is not a paint/final gate. Exact recipes: `room3d/materials/ROOM10B0-window-recess-candidate-y2.json`.

X camera trial rejected: environment0 did not override g_bModernCamera left true by empty QA bootstrap; all5actual frames are modern/cropped, not fixed-camera or foot-contact proof. X2 inspection-target method prepared but not run. Evidence: `room3d/materials/ROOM10B0-stair-contact-x.json`.

Prior W component WIP: eight existing window muntin/transom/fan timbers (objects2..9) use the reviewed walnut with grain aligned along each board. Canonical lower/upper186987triangles/258852vertices; exact fullstorey XYZ/RGB/UV/material parity. Four boxes retessellated at new tile boundaries, with independent exact six-side surface coverage/outwardness checks (no holes/overlaps); all other geometry and unrelated faces/maps retained. Existing camera metadata retained except required new static-material declarations. All12 offline views and3 native captures reviewed; native17/17 transport, but dark window and actor occlusion limit fine paint credit. Backside remains visually unaccepted. Actual source Builder/compact bytes and camera metadata match tested exports;60B0 regenerated,2070/7070 inherit. True recess/closed glass, exterior casing grain, source-fit discrepancy, foot contact/fullwidth, doors/items/returns and final gate/cache/main/install remain open. Evidence: `room3d/materials/ROOM10B0-window-timber-grain-w.json`.

Stair-foot V/V2: ten actual frames reviewed; reapplying pitch0.85 stopped camera recentering but still cropped feet. Both methods rejected for foot-contact verification. Ordinary movement endpoints remain evidence only of travel, not support contact. Evidence: `room3d/materials/ROOM10B0-stair-foot-v.json`.

Gallery approach U: both Chris/Jill walk from the normal room207 arrival3000,3600 through centre vias3000,9000 and3000,11800 to all3 door5 inspection positions (3/3 each, six frames reviewed). Earlier x3495 corner contact is reproduced atZ10710 by actual exported-shell rays and the character radii; centrex3000 sweeps clear1500units. No collision/geometry bypass or in-room position fixture. This resolves the narrow inspection approach, not full-width door activation or room acceptance. Evidence: `room3d/materials/ROOM2070-gallery-approach-u.json`.

Prior T component WIP: gallery door5 has a closed mitered rectangular surround and separate jamb/head grain from the reviewed walnut library; opening and exterior bounds retained. Four chandelier arms now use20 radial sides with every centreline point retained. Canonical lower/upper exports each187443triangles/259204vertices, exact shared geometry/RGB/UV/material/maps and adopted Builder OBJ/camera metadata. Focused actual-export closure passes for two frames and8 arm/storey solids; A later fresh complete T geometry audit passed401objects/0failures; this is not a W paint/final-gate claim. All13 door images reviewed,6 exact P fixture image/pose carries. Native planned approachA2/3,B0/3 incomplete; explicit setupC17/17 yields3 reviewed partial actor-occluded component views. Door access/fullwidth/activation, dark finish, windows, source stairs, returns and final gates/cache deployment/install remain open. Evidence: `room3d/materials/ROOM10B0-gallery-door-trim-t.json`.

Movement evidence S (same O4 geometry): Jill upper left/right lanes9165/10400 both reach galleryY0,Z11104, complementing centre R. Left reverse reaches lower floor3278,0,19838; corrected right reverse (actual3040 then2080 headings) reaches2339,0,20153. Original right reverse failed by drifting onto the gallery; that failure is retained. Both actors can start at2972,0,17800, contact the visible entry post, detour south/east and ascend a clear lane: Jill10456,-4073,18722; Chris10406,-4073,18797. Returning closer to the railing in earlier probes did not complete the ascent, so full-width/foot-contact clearance remains open. One initial position fixture per detour, heading-only turns and ordinaryUp travel; QA events/enemies disabled. All33 S captures directly reviewed, mostly actor/walls. Evidence/failed trials: `room3d/materials/ROOM10B0-jill-edge-detour-s.json`.

Jill movement evidence R (adopted O4): three clear lower lanes reached `[10456,-4073,z]` for z18150/18846/19800. A centre upper ascent reached room2071 gallery `[9675,0,11104]`, then ordinary south/west movement returned to room10B1 `[2217,0,19838]`. The round trip uses one initial position fixture and two explicit heading-only turns (actual3104/2048); it does not claim manual keyboard-turn coverage. An empty QA plan completes the normal room-change bootstrap before movement; events/enemies remain disabled. All11 captures directly reviewed, but endpoint walls/actor limit foot-contact/art credit. Upper left/right lanes, tight-front-post detours, full-width traversal, doors/items/story/returns remain open. Exact recipes/results: `room3d/materials/ROOM10B0-jill-stair-evidence-r.json`.

Current fixture WIP: O4 reshapes the four hollow chandelier bells, extends their glass necks and models conical bronze caps with stems/finials. Arms terminate in four physical internal seats; lights remain inside the glass with measured clearance. This shared model exported identically for both storeys, passed a 401-object geometry audit, and all 33 component/fixed renders plus three native Chris inspection captures were reviewed. Native inspection reached all three viewpoints; this is component evidence, not full room gameplay acceptance. Dark bronze paint, windows, source stair count/root, Jill, tight-front-post detours, return variants, full door/item access, final gates and cache deployment remain open. Exact recipe and evidence: `room3d/materials/ROOM10B0-shade-shape-trial-o4.json`.

Earlier integrated N baseline: the model replaces the old helper rails and oversized stair landing, includes the physical sconces, closed stair bodies and frames, and uses canonical compact export plus rail-aligned timber UVs. This is unfinished work, not a completed-room or installation record. The source tread count/root and window/fixture finishes remain provisional; tight-front-post detours, Jill, return variants, full door/item access, final visual gates and cache deployment remain open.

Prior geometry audit: 397 objects, zero failures, on the canonical N export before the four O4 internal seats. All 32 new rail views were reviewed full size (20 whole-run, four fixed, eight closer details); dark undersides limit fine material credit. Chris reached three clear lower lanes and three upper lanes through ordinary movement from explicit starts. A centre reverse route reached the lower room at floor height, using ordinary movement and a heading-only turn between flights. Captures mainly show the actor and adjacent walls at the endpoints; they do not establish full-room art acceptance. Exact recipes and results: `room3d/materials/ROOM10B0-rail-grain-candidate-v1.json` and `build/qa/mansion-codex/polish-20261020-rail-grain-n/`.

Historical gate rows below refer to older geometry/object indices. Their visual counts do not carry to changed parts; a fresh final gate is still required.

4K plaster update: lower and upper plaster use `10b0-plaster-tan-v1` at
3600 units (upper contrast/gain .60). Upper retessellation preserves physical
coverage; all other geometry/UV/colours and 42 maps match the lower-only baseline.
Current evidence: `build/qa/material-support-codex`; tracked provenance:
`room3d/materials/ROOM10B0-upper-plaster.json`. Full room acceptance remains open;
earlier image credit requires revalidation where these materials are visible.
Generic camera-transition smoke remains unpassed, also reproduced on old meshes.

Generated by tools/room3d_gate.py; the agent fills `orbit viewed`, `in-game viewed`,
`status` (fixed | accepted: <reason>) and `evidence` (a full-size view that proves it).
See docs/ROOM3D_QUALITY_PLAN.md 3.6.

| object | kind | audit | paint | orbit viewed | in-game viewed | status | evidence |
|---|---|---|---|---|---|---|---|
| door.0 | door | pass | pass | 0/6 | - | open: lower panels aligned; hidden foot extent inferred; whole-door/full-width review incomplete | build/qa/mansion-codex/10b0/doors-v36/review.json; orbit-v36-lower-door0/review.json; white-runtime-v36-assessment.json (13 door-facing frames; 8 sweeps assessed separately) |
| door.1 | door | pass | pass | 0/6 | - | open: round knob and real keyhole now modelled; matte metal, soft grain, casing and full-width/whole-door QA remain | build/qa/mansion-codex/10b0/storage-keyhole-actual-v45-export.json; storage-default-v45-review/frames.json; storage-keyhole-actual-v45/review.json; storage-keyhole-native-v45-review/frames.json; v46-review-carry.json (changed images lose old credit) |
| door.2 | door | pass | pass | 0/6 | - | open: casing relief modeled; fine grain, inferred lower extent and full-width review incomplete | build/qa/mansion-codex/10b0/doors-v40/review.json; casing-actual-v40/review.json; casing-export-v40.json |
| door.3 | door | pass | pass | 0/6 | - | open: moulded casing and foot junction corrected; soft grain, bright donor stile, metal finish, left-edge activation and full-door QA remain | build/qa/mansion-codex/10b0/corridor-casing-actual-v43-export.json; casing-orbit-v43/native-review/frames.json; gate-v43/lower-casing-review/frames.json; corridor-casing-inspect-v43a/review/frames.json; corridor-casing-inspect-v43b/review/frames.json; corridor-casing-inspect-v43c/review/frames.json |
| door.4 | door | pass | pass | 0/6 | - | open: curved lever modeled; casing/fine metal finish and full-width activation remain | build/qa/mansion-codex/10b0/blue-hardware-export-v41.json; blue-handle-trials-v41-review.json; blue-handle-data-v41.json |
| door.5 | door | pass | pass | 0/4 | - | open: T closed mitered surround and board grain adopted; dark finish, normal-camera/fullwidth access and activation unverified | room3d/materials/ROOM10B0-gallery-door-trim-t.json; build/qa/mansion-codex/10b0/doors-v39/review.json; gallery-metal-actual-v39/review.json |
| object.0 | rail | pass | pass | 0/13 | - | open: not reviewed |  |
| object.1 | rail | pass | pass | 0/11 | - | open: not reviewed |  |
| object.2 | box | pass | pass | 0/5 | - | open: not reviewed |  |
| object.3 | box | pass | pass | 0/3 | - | open: not reviewed |  |
| object.4 | box | pass | pass | 0/0 | - | open: not reviewed |  |
| object.5 | box | pass | pass | 0/1 | - | open: not reviewed |  |
| object.6 | panel | pass | pass | 0/1 | - | open: not reviewed |  |
| object.7 | panel | pass | pass | 0/1 | - | open: tools pass; review the views |  |
| object.8 | panel | pass | pass | 0/1 | - | open: not reviewed |  |
| object.9 | panel | pass | pass | 0/1 | - | open: not reviewed |  |
| object.10 | lathe | pass | pass | 0/0 | - | open: tools pass; review the views |  |
| object.11 | pipe | pass | pass | 0/6 | - | open: not reviewed |  |
| object.12 | lathe | pass | pass | 0/1 | - | open: not reviewed |  |
| object.13 | lathe | pass | pass | 0/1 | - | open: not reviewed |  |
| object.14 | pipe | pass | pass | 0/4 | - | open: not reviewed |  |
| object.15 | lathe | pass | pass | 0/4 | - | open: not reviewed |  |
| object.16 | lathe | pass | pass | 0/4 | - | open: not reviewed |  |
| object.17 | pipe | pass | pass | 0/1 | - | open: not reviewed |  |
| object.18 | lathe | pass | pass | 0/1 | - | open: not reviewed |  |
| object.19 | lathe | pass | pass | 0/2 | - | open: not reviewed |  |
| object.20 | pipe | pass | pass | 0/2 | - | open: not reviewed |  |
| object.21 | lathe | pass | pass | 0/4 | - | open: not reviewed |  |
| object.22 | lathe | pass | pass | 0/2 | - | open: not reviewed |  |
| object.23 | pipe | pass | pass | 0/1 | - | open: not reviewed |  |
| object.24 | lathe | pass | pass | 0/2 | - | open: not reviewed |  |
| object.25 | lathe | pass | pass | 0/1 | - | open: not reviewed |  |
| object.26 | rug | pass | pass | 0/12 | - | open: tools pass; review the views |  |
| object.27 | rug | pass | pass | 0/14 | - | open: not reviewed |  |
| object.28 | rug | pass | pass | 0/14 | - | open: not reviewed |  |
| object.29 | box | pass | pass | 0/4 | - | open: not reviewed |  |
| object.30 | globe | pass | pass | 0/6 | - | open: individual orbit reviewed; dedicated native object/whole-room review incomplete | build/qa/mansion-codex/10b0/orbit-v36-white-hardware/review.json; hardware-actual-v35/review.json |
| object.31 | pipe | pass | pass | 0/6 | - | open: individual orbit reviewed; dedicated native object/whole-room review incomplete | build/qa/mansion-codex/10b0/orbit-v36-white-hardware/review.json; hardware-actual-v35/review.json |
| object.32 | globe | pass | pass | 0/8 | - | open: individual orbit reviewed; dedicated native object/whole-room review incomplete | build/qa/mansion-codex/10b0/orbit-v36-white-hardware/review.json; hardware-actual-v35/review.json |
| object.33 | globe | pass | pass | 0/6 | - | open: own source metal remains matte; hidden depth/sections inferred; whole-room review incomplete | build/qa/mansion-codex/10b0/blue-hardware-export-v41.json; blue-handle-trials-v41-review.json; blue-handle-data-v41.json |
| object.34 | pipe | pass | pass | 0/6 | - | open: own source metal remains matte; hidden depth/sections inferred; whole-room review incomplete | build/qa/mansion-codex/10b0/blue-hardware-export-v41.json; blue-handle-trials-v41-review.json; blue-handle-data-v41.json |
| object.35 | pipe | pass | pass | 0/6 | - | open: own source metal remains matte; hidden depth/sections inferred; whole-room review incomplete | build/qa/mansion-codex/10b0/blue-hardware-export-v41.json; blue-handle-trials-v41-review.json; blue-handle-data-v41.json |
| object.36 | box | pass | pass | 0/0 | - | open: v42 source-constrained fitting; fresh gate/orbit/native review and reflective finish pending | build/qa/mansion-codex/10b0/corridor-data-v42.json |
| object.37 | pipe | pass | pass | 0/9 | - | open: v42 source-constrained fitting; fresh gate/orbit/native review and reflective finish pending | build/qa/mansion-codex/10b0/corridor-data-v42.json |
| object.38 | pipe | pass | pass | 0/9 | - | open: v42 source-constrained fitting; fresh gate/orbit/native review and reflective finish pending | build/qa/mansion-codex/10b0/corridor-data-v42.json |
| object.39 | pipe | pass | pass | 0/9 | - | open: v42 source-constrained fitting; fresh gate/orbit/native review and reflective finish pending | build/qa/mansion-codex/10b0/corridor-data-v42.json |
| object.40 | globe | pass | pass | 0/9 | - | open: v42 source-constrained fitting; fresh gate/orbit/native review and reflective finish pending | build/qa/mansion-codex/10b0/corridor-data-v42.json |
| object.41 | globe | pass | pass | 0/9 | - | open: v42 source-constrained fitting; fresh gate/orbit/native review and reflective finish pending | build/qa/mansion-codex/10b0/corridor-data-v42.json |
| object.42 | globe | pass | pass | 0/8 | - | open: not reviewed |  |
| object.43 | pipe | pass | pass | 0/9 | - | open: not reviewed |  |
| object.44 | lathe | pass | pass | 0/9 | - | open: not reviewed |  |
| object.45 | lathe | pass | pass | 0/9 | - | open: not reviewed |  |
| object.46 | globe | pass | pass | 0/8 | - | open: not reviewed |  |
| object.47 | pipe | pass | pass | 0/9 | - | open: not reviewed |  |
| object.48 | lathe | pass | pass | 0/9 | - | open: not reviewed |  |
| object.49 | lathe | pass | pass | 0/9 | - | open: not reviewed |  |
| object.50 | globe | pass | pass | 0/9 | - | open: not reviewed |  |
| object.51 | pipe | pass | pass | 0/9 | - | open: not reviewed |  |
| object.52 | lathe | pass | pass | 0/9 | - | open: not reviewed |  |
| object.53 | lathe | pass | pass | 0/9 | - | open: not reviewed |  |
| object.54 | globe | pass | pass | 0/7 | - | open: not reviewed |  |
| object.55 | pipe | pass | pass | 0/7 | - | open: not reviewed |  |
| object.56 | lathe | pass | pass | 0/7 | - | open: not reviewed |  |
| object.57 | lathe | pass | pass | 0/7 | - | open: not reviewed |  |
| object.58 | globe | pass | pass | 0/4 | - | open: not reviewed |  |
| object.59 | pipe | pass | pass | 0/4 | - | open: not reviewed |  |
| object.60 | globe | pass | pass | 0/4 | - | open: not reviewed |  |
| object.61 | globe | pass | pass | 0/6 | - | open: own-source bronze hue restored; fine glint/plate finish and whole-door review incomplete | build/qa/mansion-codex/10b0/doors-v39/review.json; gallery-metal-actual-v39/review.json |
| object.62 | pipe | pass | pass | 0/6 | - | open: own-source bronze hue restored; fine glint/plate finish and whole-door review incomplete | build/qa/mansion-codex/10b0/doors-v39/review.json; gallery-metal-actual-v39/review.json |
| object.63 | pipe | pass | pass | 0/6 | - | open: own-source bronze hue restored; fine glint/plate finish and whole-door review incomplete | build/qa/mansion-codex/10b0/doors-v39/review.json; gallery-metal-actual-v39/review.json |
| object.64 | keyhole_plate | pass | pass | 0/4 | - | open: closed rectangular keyhole plate and source-painted recessed well verified; subpixel outline/depth reconstructed, matte finish and whole-door review remain | build/qa/mansion-codex/10b0/storage-keyhole-actual-v45-export.json; storage-default-v45-review/frames.json; storage-keyhole-actual-v45/review.json; storage-keyhole-native-v45-review/frames.json |
| object.65 | pipe | pass | pass | 0/4 | - | open: original-proportion round-knob stem closed and seated; matte source finish and whole-door/full-width QA remain | build/qa/mansion-codex/10b0/storage-keyhole-actual-v45-export.json; storage-default-v45-review/frames.json; storage-keyhole-actual-v45/review.json; storage-keyhole-native-v45-review/frames.json; v46-review-carry.json (changed images lose old credit) |
| object.66 | pipe | pass | pass | 0/4 | - | open: original-proportion barrel knob replaces wrong lever; source-painted but matte, fine finish and whole-door/full-width QA remain | build/qa/mansion-codex/10b0/storage-keyhole-actual-v45-export.json; storage-default-v45-review/frames.json; storage-keyhole-actual-v45/review.json; storage-keyhole-native-v45-review/frames.json; v46-review-carry.json (changed images lose old credit) |
| object.67 | keyhole_plate | pass | pass | 0/4 | - | open: not reviewed |  |
| object.68 | box | pass | pass | 0/8 | - | open: v42 lower isolated mount; fresh gate/orbit/native review pending | build/qa/mansion-codex/10b0/corridor-data-v42.json |
| painting.0 | painting | pass | pass | 0/7 | - | open: clean canvas, closed linen back and mitred physical frame adopted; final pair/source-fit/Jill review incomplete | build/qa/mansion-codex/polish-20261019-painting/physical-trial-d/review.json; STAIRWELL_POLISH_20261019.md |
| painting.1 | painting | pass | pass | 0/6 | - | open: clean gallery canvas and closed mitred frame/back adopted; 7 custom free + 3 fixed views and 4 upper Chris inspections reviewed; generated gate views, Jill/return/full-room acceptance still incomplete | build/qa/mansion-codex/polish-20261020-gallery-painting/physical-trial-a/renders/review.json; native-review.json; audit/audit.json; STAIRWELL_POLISH_20261019.md |
| painting.2 | painting | pass | pass | 0/7 | - | open: not reviewed |  |
| sconce.0 | sconce | pass | pass | 0/8 | - | open: not reviewed |  |
| sconce.1 | sconce | pass | pass | 0/9 | - | open: not reviewed |  |
| slab.0 | slab | pass | pass | 0/6 | - | open: not reviewed |  |
| slab.1 | slab | pass | pass | 0/5 | - | open: plaster/fascia overlap removed; source fit, wood finish and full side/native object review incomplete |  |
| slab.2 | slab | pass | pass | 0/0 | - | open: measured corridor underside and closed gallery junction; native and full side/below/source-fit review incomplete |  |
| stair.0 | stair | pass | pass | 0/9 | - | open: tools pass; review the views |  |
| stair.1 | stair | pass | pass | 0/13 | - | open: not reviewed |  |
| stair.2 | stair | pass | pass | 0/13 | - | open: not reviewed |  |
| wall.0 | wall-west | pass | pass | 0/9 | - | open: not reviewed |  |
| wall.1 | wall-east | pass | pass | 0/7 | - | open: not reviewed |  |
| wall.2 | wall-south | pass | pass | 0/9 | - | open: not reviewed |  |
| wall.3 | wall-west | pass | pass | 0/9 | - | open: not reviewed |  |
| wall.4 | wall-south | pass | pass | 0/9 | - | open: gallery junction corrected; current full object/source-fit/native/manual review incomplete | gallery-rim-actual-v50-export.json; gallery-rim-verification-v50c/proof.json |
| wall.5 | wall-west | pass | pass | 0/9 | - | open: not reviewed |  |
| wall.6 | wall-east | pass | pass | 0/5 | - | open: not reviewed |  |
| wall.7 | wall-north | pass | pass | 0/8 | - | open: not reviewed |  |
| wall.8 | wall-west | pass | pass | 0/9 | - | open: not reviewed |  |
| wall.9 | wall-east | pass | pass | 0/6 | - | open: not reviewed |  |
| wall.10 | wall-south | pass | pass | 0/9 | - | open: not reviewed |  |
| wall.11 | wall-west | pass | pass | 0/6 | - | open: not reviewed |  |
| wall.12 | wall-east | pass | pass | 0/5 | - | open: not reviewed |  |
| wall.13 | wall-south | pass | pass | 0/6 | - | open: not reviewed |  |
| wall.14 | wall-west | pass | pass | 0/6 | - | open: not reviewed |  |
| wall.15 | wall-south | pass | pass | 0/9 | - | open: casing feet no longer covered by skirting; whole-wall source-art, ceiling junction and walkability review remain | build/qa/mansion-codex/10b0/corridor-casing-actual-v43-export.json; casing-orbit-v43/native-review/frames.json; gate-v43/lower-casing-review/frames.json; corridor-casing-inspect-v43c/review/frames.json |
| wall.16 | wall-north | pass | pass | 0/8 | - | open: not reviewed |  |
| wall.17 | wall-east | pass | pass | 0/7 | - | open: not reviewed |  |
| wall.18 | wall-south | pass | pass | 0/9 | - | open: not reviewed |  |
| wall.19 | wall-north | pass | pass | 0/8 | - | open: not reviewed |  |
| wall.20 | wall-west | pass | pass | 0/9 | - | open: not reviewed |  |
| wall.21 | wall-east | pass | pass | 0/7 | - | open: not reviewed |  |
| wall.22 | wall-south | pass | pass | 0/9 | - | open: not reviewed |  |
| wall.24 | wall-east | pass | pass | 0/7 | - | open: continuous full-height wall removes floating trim; orange soft repetitive finish and whole-room/sourcefit review remain | build/qa/mansion-codex/10b0/stair-wall-actual-v46-export.json; wall-default-v46-review/frames.json; stair-wall-native-v46-review/frames.json |
| wall.27 | wall-south | pass | pass | 0/3 | - | open: gallery junction corrected; current full object/source-fit/native/manual review incomplete | gallery-rim-actual-v50-export.json; gallery-rim-verification-v50c/proof.json |
| window.0 | window | pass | pass | 0/4 | - | open: glass grid replaced with source cloudy finish; frame relief/grain/recess and meaningful rear/source-fit review remain | window-glass-actual-v48-export.json; window-default-v48-review/frames.json; window-glass-native-v48b-review/frames.json (Chris only, one useful pose perroom; view08 clipped) |
| zone.0 | floor | pass | pass | 0/14 | - | open: not reviewed |  |
| zone.1 | floor | pass | pass | 0/14 | - | open: not reviewed |  |
| zone.2 | floor | pass | pass | 0/14 | - | open: gallery junction corrected; current full object/source-fit/native/manual review incomplete | gallery-rim-actual-v50-export.json; gallery-rim-verification-v50c/proof.json |
| zone.3 | floor | pass | pass | 0/14 | - | open: not reviewed |  |
| zone.4 | floor | pass | pass | 0/13 | - | open: not reviewed |  |
| zone.5 | floor | pass | pass | 0/11 | - | open: not reviewed |  |
| zone.6 | floor | pass | pass | 0/14 | - | open: not reviewed |  |
| zone.7 | floor | pass | pass | 0/14 | - | open: not reviewed |  |
| zone.8 | floor | pass | pass | 0/14 | - | open: not reviewed |  |
| zone.10 | floor | pass | pass | 0/14 | - | open: gallery junction corrected; current full object/source-fit/native/manual review incomplete | gallery-rim-actual-v50-export.json; gallery-rim-verification-v50c/proof.json |

V50: all4actual41588face models match verifiedC after6800shift. All43maps exactv49; everyprop/door/stair/slab XYZUVRGB unchanged. Wholefloor orientedboundary/area unchanged, wholewall orientedplanarcoverage equals explicit overlappingplaster/corniceprism removal andclosedcorniceendcap.36f32contact/floorsupportrayspass plus42priorroofrayscarry through exactlabels.8navbindings/frozenprofiles; everyroutecoordinate exactv49.
Actual11fixed1280images byte-exact reviewedprivateC (4changedviewsdirect,7exactv49carry).6privatefreeviewsdirectseen; eastend blocked/rejected, behindmostlyfloor. SourceHD0/4re-read. Existingbelowview47506pixelceilingvoidmask exactv49/C; ceilinghole remainsopen.
8currentChrisnativecomponentimages reviewed/pixelSHA/dependencyverified/pruned afterall4mesh/nav/43mapchecks. Firststopnearbyplaced,secondQaMode38tickwalk,allreached; samephysicallowerfloortranslatedacrosssource/upper/returns. Secondstopnowtargetsactualfascia. NoJill/body/fullwidth/footcontact/fullobject/whole-roomacceptance. No forcedpositivein-gameobjectcount fromcomponentimages.
Original4fullgates terminalexit1,122objects each; geometry/paint/loader failures0. Only exact physicalobject mapping plus image+pose carries visualcredit (v50-review-carry.json). Sourcefit/fixtures/rails/art/carpet/ceilings/body/dooractivation andwholepairmanual requirements remainopen. No roomcommit/install; all22sources+returns0/22accepted.


## 2026-10-20 — AC dark timber finishes and lighting review

Replaced shadow-baked flat timber crops and orange trim with existing fine-grain dark walnut. The two tread flights have perpendicular grain frames; measured sloped rail/window/door-frame UV directions stay intact. Native before/after review retains the existing 11-source warm-fixture/cool-window balance and deep shadows. No profile or renderer change.

All actual XYZ/RGB and polygon vertex order are exact AB; 189330 triangles, 6500 shared-storey parity, return/map parity and new mesh-bound navigation verified. 780 Room3D tests, Windows build, platform boundary and return sync pass. Four lower plus three upper native inspection poses reached before/after, no void frames; upper painting-centred pose is not accepted as full trim coverage. Offline back/underside views check UVs only, not modern lighting.

Evidence: `room3d/materials/ROOM10B0-finish-ac.json` and compressed reproducible evidence; paired native images in `room3d/materials/evidence-finish-ac/`. This is component acceptance only: full room source/native/body, doors/items/story and gameplay review remain open.

AC deployment: source commit `8d174c5` fast-forwarded to main. Guarded installation changed 48 files across 8 actor/storey/return variants; backup `backup-20261020-125008-mansion-lighting`. Independently rehashed all 259 planned targets. Two lighting caches and 39 lossless texture caches (209.0 MiB) verified. Executable/config/saves unchanged. Deployment receipt/plan/cache manifests retained in `ROOM10B0-finish-ac-deployment.json.gz`. Removed only 416.9 MiB of own disposable native mod/exe copies and pixel-identical reviewed raw captures.


## 2026-10-20 — AD requested stairwell acceptance checks

Completed the requested full-width/body-contact, door/item/story/return, and whole-room art/free-view review components. Chris and Jill traverse three clear lanes in both directions on both flights. All 108 stopped support samples match the actual tread exactly. The character now stands on visible treads while the camera follows the continuous route, preserving its heading instead of switching obstacle orbits. A test-script heading sign error also exaggerated upper-flight auto-follow; corrected native run has maximum 0.53 degrees moving yaw change across 141 pairs.

Ordinary keys verify herb transfer and persistence through storeroom return, upper locked-door actions and east-door round trips for both characters, and Jill's return visit. Original Chris return-mansion radio branches are triggered by ordinary doorway entry with scripts active; both show the same 3D room during the event and return to modern camera without fixture teardown. Enemy freeze is used only for isolated item/door checks; movement lanes use QA; story tests do not. No complete-game/save/combat acceptance claim.

All 11 original-camera comparisons and 8 additional free views reviewed. Restored the original upper corridor blood writing from camera5, continuing unseen plaster from that wall's photographed pixels. Fixed camera4 hides its exterior north-wall group so the authored shot sees the shared3D room. Final native capture covers all 11 fixed cameras and the seamless stair connection. 189,590 triangles; all previous physical surfaces unchanged; 518-object audit has0 failures; full6500-storey/return geometry, UV and map parity.780 Room3D tests, Win32 build, 32-bit stair/camera regressions, platform boundary and return sync pass. Evidence/limits: `room3d/materials/ROOM10B0-acceptance-ad.json` and compressed evidence. Jill return item/door retry uses QA with events disabled; her normal-visit interactions and Chris radio events are independently tested with QA off. A small dark mark on the native gallery ceiling remains a visual follow-up; the source art does not show it, and its cause is not established. These are completed acceptance checks, not a claim that every visual defect in the room or the whole mansion is resolved. Other mansion work remains paused.

AD deployment: source `4ada07467ac51dab789c801b8b6bd3c85213d3a3` on main; backed-up guarded install changes 52 files across 8 stairwell variants, their exact caches and the verified executable. Backup `backup-20261020-143733-mansion-lighting`; independently hashed all 264 installed targets. Freed 13.79 GiB of owned disposable test copies and duplicate raw captures while retaining lossless evidence and frozen/source inputs. Receipt: `ROOM10B0-acceptance-ad-deployment.json.gz`.


## 2026-10-20 — AE final stairwell visual sign-off

The previous ceiling-mark follow-up is resolved: native static-shadow isolation and mesh ray intersections identify the upper sconce’s curved iron arm as its physical caster. The mark is retained; no production lighting, shader, cache or geometry correction is needed. Reviewed all11 AD native fixed cameras plus eight new native walking/free views, including both directions along the gallery and ceiling, timber/door frames, lower stair approach and upper window/landing. The new run completes46/46 steps with QA off and enemies frozen, including an ordinary walked stair seam. Final visual sign-off is complete for this stairwell pass; other mansion work remains paused. Evidence, images, reproducible diagnostics and limits: `room3d/materials/ROOM10B0-visual-signoff-ae.json`. Temporary projection logging was removed after diagnosis; deployed production files are unchanged.
