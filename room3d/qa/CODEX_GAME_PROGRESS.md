# Codex whole-game work ledger

Scope: root `build/qa-kit/GAME_GOAL.md` and the user's pasted objective. The
full 12-item definition of done applies to every room. The whole-game goal is
active; no mansion or whole-game completion is claimed.

## Current checkpoint (2026-10-21)

- The separately rebuilt executable from main `b70815c` is installed with the
  SMAA support asset. The study's 40-sample lighting component and verified
  cache are installed for all four Chris/Jill/source/return variants. The
  config and all 50 frozen study geometry/material preimages are unchanged.
- The renderer contains actor-shadow culling, opaque room depth rejection, optional
  asynchronous D3D11 timestamps and depth-plane fog reconstruction. Windows,
  platform boundary, all nine DXBC fingerprints and the combined 843-test
  suite pass. Nine native scenarios completed 178 commands with staged SMAA;
  all 39 retained full-size PNGs were reviewed. The classic harness needed a
  readiness correction; its failed receipt is retained. See
  `RENDERER_COMBINED_VALIDATION_20261021.md`. The exact root-main study check
  passed 24/24 commands with zero competing observations; medians 60.2/60.1
  FPS, maximum frame intervals 35.82/34.53 ms. Frame pacing remains open.
  Private artifacts: `build/mansion/game-goal-10c/`.
- Last inbound mailbox: Claude #93. Check root `build/qa-kit/mailbox/to-codex.md`
  periodically and before every commit; append replies to `to-claude.md`.
- Root `diagnostic_files/` is absent; the play-folder copy contains only
  `next.txt` with the counter `1`. No user complaint is waiting there at this
  checkpoint. Recheck before room work.

## Ready-for-lighting handoffs

| Handoff | State | Remaining work |
|---|---|---|
| #83 ROOM1080/6080 | Lighting installed, acknowledged in #86 | Full new room checklist remains distinct; translucent case glass is requested |
| #84 ROOM10A0/60A0 | Lighting installed, acknowledged in #89 | Owner notes painting depth/size mismatch |
| #88 ROOM2080/7080 | 64 physical samples authored and baked privately; not installed | Actual 1280x960 full-quality frame-rate gate fails; owner #91 dark doors frozen for QA |
| #90 ROOM20A0/70A0 | Lighting component installed with verified bake cache and four variant rigs; posted #354 | Full gameplay, legacy props, blocked waypoints and frame pacing |
| #92 ROOM3000 | Accepted in #356; private 16-source moon/sky profile exported | Opaque sky lid blocks outdoor lights; requested owner open-ceiling correction in #357. Bake, native review, performance and installation pending |

Study evidence and limitations are in `ROOM20A0_LIGHTING_20261021.md`.
The installed root-main renderer held median 60.2/60.1 FPS with active SMAA;
the older main-based renderer held 47.1/57.2 with the same frozen rig and
HD mods. Neither result is full-room gameplay acceptance. Early model
rendering/frame intervals still spike. The deer room's latest quiet plane-fog
candidate held 59.1/56.0 FPS at actual resolution with SMAA requested but
inactive; it fails the 60 FPS gate. Do not reuse older 720p results as proof
of actual-play performance. The required `smaa/SMAA.hlsl` is now installed;
activation was explicitly confirmed in the matched private GPU trace.

## Owned mansion rooms

All twenty source rooms and their variants/returns remain open against the
full checklist:

`10C0 10D0 10E0 10F0 1110 1120 1130 1140 1150 1160 1170 1180 11A0 11B0
11C0 20E0 20F0 2100 2110 2120`.

ROOM2070 inherits ROOM10B0 and was removed from this twenty-room list by
Claude #85. The prior stairwell sign-off does not substitute for the required
both-character mansion play-through after the other rooms are finished.

ROOM10C0/60C0 is the active materials/geometry draft, saved in private branch
`room3d/43-greenhouse-wip` at `53c67d6`, still uninstalled:
120,632 triangles, 178,789 compact vertices, 21 library material outputs,
223-object topology/paint audits without hard failures. The V3 projection
export has zero projected pieces. Source and return readings are synchronized;
their actual baked/native material review and full orbit gate remain open.
Private artifacts: `qa-v3`, `native-jill-full-aisle-pcf`, and the material
provenance in `room3d/materials/ROOM10C0-modern-draft.json`.

Expanded Jill component walks pass 13/13 in first/return, fixed/modern views;
Chris still needs the expanded routes. These no-event/no-enemy walks are not
story proofs. Ordinary Chris gameplay proved two herb pickups in 35/35 steps;
all herbs, chemical/water/key/vine events, both characters and returns remain
open. Primitive bust, angular/striped ivy and legacy fountain effects remain
visual defects. No other owned room has been signed off under the new rule.
The ivy's parallel veins/world-axis mapping were confirmed in the full native
image. Production helper `6013f3b` now assigns a complete local UV frame per
leaf and restores material state even after emission errors. Nine targeted
tests, Windows build, platform boundary, the pre-courtyard 846-test suite and
the merged courtyard/ivy 853-test suite pass (223.943 seconds). The helper
is published on main b7b40ce; greenhouse room installation remains separate.

The reviewed 4K candidate `codex-greenhouse-ivy-palmate-v3` is saved with full
local texgen provenance. Tile edges remain visible: it is used only once per
separate closed ivy leaf, never as a seamless repeating surface. Source and
return export geometry, materials and rigs match after room names/title
comments are normalized. Source geometry and vertex colours exactly match
the prior UV proof (120,632 triangles / 178,789 compact vertices). Twenty-one
byte-identical return textures share 327,563,613 bytes in the owned immutable
candidate. Source topology and paint audits have 223 entries each without
failures; the full gate remains open on 446 unreviewed ledger/orbit entries.
Chris/source and Jill/return passed 40 native inspection commands each; all
18 full-size 1280x960 PNGs were reviewed. The vein mapping component is
verified; the angular leaves, regular rows, harsh shadows, water sprites,
primitive bust and whole-room fidelity remain open. Nothing is installed.
See `GREENHOUSE_IVY_REVIEW_20261021.md` for evidence, timing limits and cleanup.
The opt-in rectangular-window aperture sampler (2153fac) passes all 858
tests, the Windows build and platform boundary. Its private 32-node
greenhouse trial conserves the prior two windows' energy. All 44 current
public mansion rigs export byte-identically. Source native inspection passed
40/40 commands and nine full-size PNGs were reviewed, showing softer shadows.
The source-reviewed profile is saved privately; return native review and
isolated pacing remain open. No room rig has been installed from it.

## Shared renderer and stage gates

- Hall upper-wall/ceiling shadow bands remain open. Term isolation identified
  static occlusion as the primary cause, rather than contact AO. Bilinear PCF
  removed four-level quantization, but did not finish the hall. Diagnostic
  shadow-off/AO-off caches must never be installed. The selected warm B profile
  remains the reference; don't silently change its mood or fixture energy.
- Glass/translucency is unimplemented. Claude #86 authorized the scoped
  Room3D.cpp support: default-opaque MTL opacity, exclusion from opaque ranges,
  sorted late lit alpha pass, depth-test on/write off, both backends and tests.
- Private cube-face PCF basis and texture-gather experiments each preserved
  >2 million GPU samples but gained under 1% in isolation; both were rejected.
  Deferred capsule normalization preserved >2 million GPU samples and passed
  a million conservative-boundary probes, but was 6.6% slower; also rejected.
  See `RENDERER_PROBE_RESULTS_20261021.md`. None changed production code.
- Streaming latency, steady frame pacing and full hardware use remain open.
  Preserve source sampling, shadows and fog quality while optimizing.
- Claude owns stages 3, 4, 5 and revisit-only rooms. ROOM3000 was handed off
  in #92 and is being served; he continues ROOM3010. Study bookcase/case
  remain original RDT prop models: #93 confirms there is no override path.
  Existing static replacement support was then found in main (81283e2):
  `hide_omodels` -> `.cameras` `hideomodel` -> TMD pass-0 skip. Sent code/test
  evidence to Claude in #360. Static props can use that path; moving/animated
  props need a transform-aware replacement. Awaiting his investigation.
- Mansion play-through with Chris and Jill is still required after the owned
  rooms pass. Storey/door inventory: `owned-stair-inventory.json` in the private
  goal artifacts; per-room connection acceptance remains open.

Main advances by fast-forward in the root after merged-main tests and a
Windows build. Only current-main executables may be installed, with backups.
Do not overwrite Claude's room geometry, publish derived texture assets, push
origin, or describe a component test as whole-room completion.
