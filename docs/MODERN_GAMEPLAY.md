# Modern aiming and walkable stairs — implementation and verification

Work branch: `feature/modern-gameplay`. The original gameplay audit completed
at `8d10481`; the aim-camera update incorporates local main `8a2b556` and
the landing visibility fix originally committed as `652b439`.
Worktree: `build/modern-gameplay`. Separate builds, Wine prefix, saves and input
files; never edit or terminate the parallel room agent's work/processes.

## Required outcome

1. Camera/crosshair-directed firearm aiming: continuous yaw/pitch, character
   poses that follow aim, nearest animated enemy intersection, room geometry
   and muzzle obstruction, existing ammo/recoil/reaction systems integrated.
   Chris and Jill; common firearm families and special weapon paths must be
   audited, not merely handgun. Classic camera gameplay must remain usable.
2. Normal movement up/down stairs: no stair movie/action requirement, smooth
   height/camera behavior, stopping/turning on stairs, correct automatic
   transitions between original room records, landing placement and protection
   from immediate return transitions. Keep original room-script/save lifecycle.
   Ladders/elevators remain distinct. Zombies following between floors excluded.
3. Build and runtime verification by this agent, with reproducible input,
   screenshots and logs. Include both characters, upward/downward travel,
   misses/body/head hits, cover obstruction, weapon timing/ammo, menu and
   scripted-camera handoff, and classic-mode regression checks.

## Implementation state

- ModernAim traces the renderer's loaded animated joint geometry and the
  Room3D triangles. A camera sight ray selects the point; a muzzle ray checks
  obstruction. Keyboard/D-pad yaw and pitch are continuous. Original firearm
  state machines still handle raising, firing, recoil and ammo.
- Modern-camera widescreen presentation keeps the optical centre centred;
  the original automatic vertical pan otherwise displaced the crosshair.
- Reacting enemies still block rays, retaining their original damage gate.
- Projectile effect slots capture an independent launch matrix, rotated toward
  the camera-selected point. Subsequent collision sweeps the travelled world
  segment against room triangles and current enemy poses, then enters the
  original damage callback with that intersection explicitly selected. Releasing
  aim or moving the camera does not retarget the projectile. Original phase
  velocity/animation data and impact effects remain in use.
- ModernStairs loads separate `.stairs` navigation sidecars, replaces collision
  inside their finite corridors, blocks exits from elevated corridor edges,
  and invokes original room transitions at portals approached by movement.
  Its own transition record bypasses the stair movie. Ladders and elevators
  continue through the original paths.
- Navigation generation covers all 28 original USA stair bindings: main hall,
  west, east and laboratory routes, both characters and return-stage aliases.
  Matching source/destination mesh revisions are required. Runtime traversal
  coverage is complete across the frozen meshes; latest checks and remaining
  camera presentation work are recorded below. Navigation is a separate mod,
  generated with `tools/build_stair_navigation_mod.py` for each room export.
- Both feature implementations are verified below. Room artwork and future
  geometry exports remain the parallel room work; navigation must be regenerated
  for changed exports. Classic camera is still the default.

## Runtime evidence so far

Outputs below are under this worktree's `build/`, each with its own copied
executable, configuration, assets overlay, input files, log and result hash.
They use two isolated Wine prefixes, `build/wine-aim` and `build/wine-gameplay`.

- `runtime-stairs-up-v3`: Chris walked from mansion main hall `1:06` up to
  `2:03`, reaching Y=-6000 before the original room loader ran. No stair movie.
  The driver needed manual continuation after crossing; later scenarios use
  `current:true` commands to follow the new room automatically.
- `runtime-stairs-down`: normal movement down from `2:03`, logged intermediate
  Y=2344 and 3524, then automatic arrival in `1:06` at `(17000,0,14300)`.
- `runtime-stairs-rail`: ascent, stop, turn, and movement toward the side of
  the upper-room staircase. The last recorded X=15729 is at the authored edge
  (15728), with Y=2858 retained. Inspect captures alongside logs; this is not
  proof of every staircase or every possible edge.
- `runtime-aim-body-open`: frozen existing zombie in an unobstructed dining
  room corridor. Both sight and muzzle selected enemy 2, joint 6 (shoulder);
  health 52 -> 43, ammo 50 -> 48. The second ray still selected the reacting
  enemy while the original hit-state gate prevented duplicate damage.
- `runtime-aim-static-body`: a wall between actor and target produced two
  misses and ammo 50 -> 48 with no enemy health change. Its screenshot confirms
  the crosshair at physical screen centre after the presentation correction.
- `runtime-aim-jill-body-v2`: Jill's original room/model/weapon with the same
  frozen visual room geometry. Sight and muzzle both selected enemy 2, joint 6;
  health 59 -> 47, ammo 50 -> 48.
- `runtime-aim-head-open`: shotgun camera ray could see enemy 2 on later
  damage calls, but the muzzle ray hit room geometry first. No enemy damage;
  this is obstruction evidence, not a passed headshot test.
- `runtime-aim-head-west`: in the clear west corridor, both rays hit zombie
  head joint 2. Health 57 -> 48, ammo 50 -> 48, original hit state 17 (head)
  versus 19 in the body test. This uses a frozen existing actor, not a moving
  zombie or a verified shotgun head-explosion reaction.
- `runtime-aim-projectile-acid`: Jill's acid-round effects logged two launches
  and swept impacts against enemy 2, shoulder joint 6. Health 95 -> 0 and ammo
  50 -> 48. The second impact retained collision while the hit-state gate
  prevented duplicate damage to the frozen reacting actor.
- `runtime-aim-projectile-turn`: test fixture changed the camera and forced aim
  release immediately after launch, before the effect travelled. The acid round
  still hit enemy 2, joint 6, at `(3433,-2590,16615)`; health 95 -> 0, ammo
  50 -> 49, actor returned to idle. This verifies launch independence for that
  projectile path.
- `runtime-aim-projectile-rocket`: Chris fired one rocket, then the fixture
  turned the camera and forced aim release. The swept impact still reached
  enemy 2, shoulder joint 6, at `(3693,-2699,16676)`; health 50 -> -850, ammo
  50 -> 49. Impact visuals and other projectile families remain unverified.
- `runtime-stairs-jill-down` failed during debug-menu setup and completed no
  scenario steps. Longer menu key holds improved setup, but an intermittent
  second issue remained: boot's confirm key could already enter the room picker,
  making the harness's extra Enter confirm the starting room. The current
  harness waits for an explicit picker acknowledgement before navigation.
- `runtime-stairs-jill-down-v2` loaded Jill's upper-hall room, logged intermediate
  descent heights 2652/4021, approached the landing and invoked the original
  loader for `1:06`. That load then failed with an empty asset filename and
  crashed in `TmdProcessingCallback`. Jill descent is **not passed**. Compare
  the same fixture through the original stair transition before attributing the
  load failure to the new navigation/animation bypass.
- `runtime-stairs-jill-classic-v2`: the original stair handler with walkable
  stairs disabled reached the same destination and reproduced the empty asset
  filename failure/crash. This rules out the stair-movie bypass as a necessary
  cause in this setup. The setup's NPC/scenario state and held-model loading
  remain under investigation; diagnostic NPC load logging is test-gated.
- `runtime-stairs-jill-scan-exact`: the test-only exact room selector loaded
  Jill's `2:03` through the existing debug-menu confirmation/load path. The
  classic stair comparison reproduced the crash. Diagnostic scan logs show
  `g_enemy_count=2` while only NPC slot 0 is active; slot 1 (Barry) has status
  zero. The loader scans inactive slots 1..30 and then attempts an invalid EMD
  at slot 31. The IDs in actual NPC slots remain 36/34. The count/active-state
  disagreement is proven; its cause and a fix remain unverified.
- `runtime-aim-projectile-flame` and `runtime-aim-projectile-flame-near-v2`:
  launches and ammo consumption occurred, with no recorded impact or health
  change. These are not passed collision tests. An intervening attempt crashed
  in Wine's `FAudio_PlatformInit` before firing and supplies no aiming evidence.
- `runtime-aim-flame-close-body`: short-range Chris flamethrower test with
  camera pitch 0.25 and a frozen target 3300 units along the camera ray. Swept
  flames struck enemy 2 shoulder joint 6; health 61 -> 41, hit state 51, ammo
  50 -> 12. The pre-fire capture places the crosshair on the target's arm.
  Long-range misses do not establish a collision failure: flame effects retain
  their original limited phase velocity/lifetime. Moving targets, fire visuals
  and launch independence for this weapon still require verification.
- `runtime-aim-ingram-v2`: original bonus weapon 0x6f loaded and repeatedly
  selected enemy 2 shoulder joint 6; health 61 -> 52, hit state 19, ammo stayed
  50 (original infinite-ammo behavior). Muzzle selection now uses firing table
  entries 12/13 for Ingram/Minimi instead of falling back to the hand origin.
  The mapping is checked by the host geometry harness.
- `runtime-aim-minimi`: original bonus weapon 0x70 hit enemy 2 shoulder joint 6;
  health 54 -> 45, hit state 19, ammo remained 50. Both bonus-weapon tests use
  frozen targets, so moving-target and reaction timing coverage is still pending.
- For gameplay scenarios, `RE1_GAMEPLAY_TEST_ROOM` selects an exact stage/room
  when entering the debug picker. It requires `RE1_GAMEPLAY_TEST_FILE`; normal
  gameplay is unaffected. This avoids timed room-arrow batches racing boot
  dialogue input. Confirmation and the normal debug room loader still run.
- `runtime-stairs-west-up`: Chris walked the authored west 1F corridor from
  `(4500,0,3724)` through intermediate heights -2390..-4428, crossed slot 3 at
  `(11077,-4540,3724)`, and loaded `2:01`. Movement continued on the destination
  floor without immediately bouncing back. This verifies one ascent; switchback
  descent, Jill and return-stage variants remain unverified.
- `runtime-aim-projectile-explosive`: Jill's explosive grenade swept into enemy
  2 shoulder joint 6 at `(3438,-2597,16690)`; health 71 -> -130, hit state 60,
  ammo 50 -> 48. A second round passed the dead actor and hit room geometry.
- `runtime-aim-projectile-flame-round`: Jill's flame grenade swept into enemy 2
  shoulder joint 6 at `(3431,-2594,16619)`; health 64 -> -31, hit state 75,
  ammo 50 -> 48. Impact/fire visuals and moving targets remain unverified.
- `runtime-stairs-west-down-turn`: normal tank turning completed both changes
  of direction, traversed the landing at Y=3000 and descended the second flight
  to Y=5925. Small heading drift reached a corridor side before the exit portal,
  where full-position rollback stopped forward movement. A corridor-clipping
  correction is being tested; this descent is not yet passed.
- `runtime-stairs-west-down-slide`: rail clipping preserved forward movement
  along the corridor edge. Chris crossed upper west slot 3 at
  `(13932,5911,11904)`, loaded `1:01`, and continued on the lower room floor.
  Both west directions now have Chris runtime evidence.
- `runtime-stairs-mainhall-slide`: stopped on the original main-hall ramp at
  `(17046,-2965,19517)`, turned through normal input, and moved to its side.
  X clipped at 18364 while movement along Z continued to 18761 with Y=-2330.
  This checks grounded rail sliding, not every stair corridor/character.
- The two laboratory entries below are history: since 2026-12-30 `5:03` and `5:05`
  share one straight flight and one simulation (docs/STAIR_CLUSTERS.md).
- `runtime-stairs-lab-up`: walked `5:05`, crossed slot 0 at
  `(3666,-4646,28080)`, applied the authored arrival `(19251,0,6600)` heading
  1024, and loaded `5:03`. Subsequent movement retained Y=0. Laboratory descent
  and both Jill directions remain unverified.

- `runtime-stairs-lab-down`: walked `5:03`, crossed slot 2 at
  `(19251,2980,15840)`, loaded `5:05`, and continued on its Y=0 floor.
- `runtime-stairs-east-down`: reached the lower landing along a corridor edge
  but missed a centre-only spherical portal. The exit now spans the authored
  corridor width while retaining the longitudinal/height approach test.
- `runtime-stairs-east-down-wide-portal`: Chris crossed `2:07` slot 3 from the
  side of the corridor at `(3144,3594,18388)`, loaded `1:0B`, then moved away on
  its Y=0 floor. This verifies the width correction in the affected route.
- `runtime-stairs-east-up`: Chris walked the east switchback and gallery,
  crossed `1:0B` slot 1 at `(3305,-5940,19496)`, applied the authored arrival
  `(9486,0,12400)` heading 1024, and continued in `2:07` on its Y=0 upper floor.
- `tools/export_stair_navigation.py` exported 28 profiles to
  `build/stair-navigation-export`, validating every original stair slot for both
  character variants and mansion return stages. Its manifest records profile
  and RDT hashes. This is binding coverage, not 28 runtime passes or a default
  installed rollout.

### Navigation sidecar format

`RE1STAIRS 1` starts the file; coordinates use the engine's Y-down convention.
`ramp ax ay az bx by bz halfWidth` defines a sloping corridor/flat landing;
`portal slot x y z radius` invokes an original stair action slot. Optional
`arrival slot x y z heading` replaces that portal's original destination
placement with an authored landing and a 12-bit heading. It is consumed only
for the matching walkable-stair transition, before destination-room loading.
The original lock checks and room/script lifecycle remain in use. This metadata
is needed where regenerated stairs differ from original 2D arrival geometry.

- Linux configuration could not run the build gate: the host lacks 32-bit SDL2
  in `/usr/lib/i386-linux-gnu`. Windows cross builds, host geometry checks and
  the platform-boundary verifier pass. No Linux runtime claim is made.
- All these fixtures drive firing/walking through the normal input hook.
  `control` explicitly stops introductory scripts, and aiming isolation uses
  `freeze 1` to suspend enemy updates. These tests do not establish moving-target
  reactions, normal cutscene completion or special-weapon correctness.

`check_modern_gameplay_runtime.py` success means command transport and mesh load
only. It is not a gameplay assertion. Reusable scenarios and main-hall `.stairs`
files live in `tests/fixtures/modern-gameplay/`.

The stair inventory now decodes all shipped USA RDT initialization streams
without errors: 28 stair door records (14 per character) and two height actions.
It does not interpret event bytecode or per-frame commands. The inventory tool
accounts for variable player/enemy property widths and full light instructions,
using the current local decompilation's command implementations.

## Delivery and integration

- Feature branch `feature/modern-gameplay`, isolated Windows executable
  `build/windows-cross/residentevil.exe` and navigation mod
  `build/adapted-navigation-linked-v3` are ready for integration.
- Enable `[Game] ModernCamera=1` and load the navigation mod alongside its
  matching room mesh mod. Both new gameplay features activate in that mode.
- Regenerate navigation with `tools/build_stair_navigation_mod.py` when the room
  agent publishes a new export. Do not install old navigation heights against
  changed geometry. The loader checks source and destination mesh revisions.
- Frozen upper-west room artwork includes a dark wall that initially looked
  like camera obstruction. The final diagnostic section below disproves that
  collision hypothesis. It is room appearance work, not an unresolved aiming
  or stair traversal failure.
- Original skipped-story NPC loading can fail after debug jumps. The same
  invalid fixture also fails with the original stair path. Hall traversal tests
  use explicit story gate flags; the original opening was separately verified
  without any flag edit, debug jump or script teardown. Any occurrence from a
  legitimate save needs original-path investigation through Ghidra.

## Latest checkpoint before performance rebase

- Jill's west descent crossed `2:01` to `1:01`; main-hall return still fails
  during NPC loading, including with the first-tick opening-event bootstrap.
- Return-west ascent crossed `6:01` to `7:01` after the fixture set the original
  MSB-numbered scenario variant bit through `Flg_on`. Debug jumps alone do not
  set that story flag. This is one return-stage route, not full coverage.
- Shotgun passes now sample centre/left/right strips, three vertical rays per
  strip. Original frames 5/7/9, damage callbacks and ammunition remain in use.
  The blast captures its muzzle, direction and pitch at frame 5; subsequent
  passes remain modern after aim release. Recoil retains captured pitch when
  aim is released during the firing animation.
- `runtime-aim-shotgun-turn-nvidia`: first shot hit zombie head joint 2; after
  the fixture turned the camera and released aim, frames 7/9 still used modern
  pellet tracing. Health 55 -> 2, ammo 50 -> 49; the scenario completed.
- NVIDIA offload was verified live by `nvidia-smi` listing test PID 20246 on the
  RTX 3060. D3D11 logged NVIDIA vendor 10DE (Wine's adapter name is GTX 470).
  GPU residency JSON for the next two tests matches their exact private cwds.
- The harness allows two concurrent tests per worktree and refuses a launch
  when four games already run. GPU selection is per process, with NVIDIA on
  NVIDIA hosts and a software option. Cleanup only signals known test/game
  debugger processes matching the exact output directory and Wine prefix.
  Wine's unhandled-fault line now ends a test immediately; recoverable
  first-chance exceptions recorded in crash.log are not a fatal gate.
- Fixed-camera live firing remains unverified: earlier setups were interrupted
  by nearby enemies. The repeat pauses AI during setup, then resumes normal AI.
- Integration target is local main's GPU-buffer rendering and raycast grid
  (`ff7b9cc`, merged at `b3701e4`). Rebuild and runtime verification are required
  after rebase; no frame-rate or completion claim follows from ancestry alone.

## Performance rebase verification

Rebased all nine gameplay commits onto local main `b3701e4`. The source lists
retain QA/profiler sources and all three gameplay sources. Camera profiling and
QA hooks coexist with the gameplay hooks. The shared harness retains QA's
`hold_until`/`extra_env` support, matches picker/placement acknowledgements to
the latest menu opening, and retains the gameplay driver and process limits.
`Room3D.cpp`, `MarniDX.h` and `MarniDX_GL.cpp` are unchanged from main.
Backup: `backup/modern-gameplay-before-main-rebase-20261015`.

- Windows cross build, host geometry executable, Python syntax checks and
  platform-boundary verifier passed after rebase.
- `runtime-rebase-mainhall-up`: Chris crossed lower main-hall slot 4 at
  `(17046,-6000,23153)` and loaded the upper hall. GPU views logged 156298 and
  165879 triangles. Steady gameplay samples were approximately 60 fps, Room3D
  0.10..0.15 ms/frame, camera 0.03..0.11 ms/frame. A room-load window dipped to
  25.8 fps; this is not a claim of constant 60 fps during loading or all rooms.
- The pre-rebase fixed-camera repeat `runtime-aim-classic-safe-setup` froze AI
  only during fixture placement/weapon loading, then resumed live AI. Zombie
  health 54 -> 36, ammo 50 -> 48, followed by a normal zombie attack. No modern
  aiming shot logs were emitted.
- Post-rebase `runtime-rebase-classic-live` resumed normal AI before firing:
  zombie health 54 -> 45, ammunition 50 -> 48, with no modern aiming shot logs.
- `runtime-rebase-shotgun-turn` hit head joint 2 on frames 5/7 after turning
  the camera and releasing aim at launch. Health 53 -> 0, ammunition 50 -> 49.
  AI was frozen, so this verifies damage and captured blast direction, not a
  completed death animation. Steady profiler samples were approximately 60 fps.
- `runtime-rebase-wall-cover` stopped both handgun shots at room geometry
  (distances 499/536). Target health stayed 61; ammunition 50 -> 48. This
  exercises the integrated accelerated room raycast through the aiming path.
- `runtime-modern-live-target` missed the approaching zombie: health stayed
  54, ammunition 50 -> 49, followed by a zombie attack. Scenario transport
  passed, but moving-target aiming is not verified by this run. A clean aimed
  screenshot and isolated single-ray test are needed to distinguish fixture
  alignment/timing from an aiming defect.

- `runtime-rebase-clean-head` moves unrelated actors away before weapon
  loading and captures the aimed view before firing. The reticle visually
  overlaps the target head; both handgun traces hit joint 2. Health 61 -> 52,
  ammunition 50 -> 48. AI was frozen; this is controlled sight alignment and
  head intersection evidence, not moving-target or death-animation coverage.

## Live targets and expanded stair verification after rebase

- `runtime-aim-live-body`: normal AI resumed before firing; zombie 2 moved
  `(3614,0,19747)` -> `(3116,0,18318)` before the input-triggered shots. Two
  handgun rays hit torso joint 1, health 61 -> 43, ammunition 50 -> 48. The
  actor resumed walking afterward. The reusable scenario is `aim-live-body.json`.
- `runtime-aim-jill-live-adjusted`: a single camera adjustment aims at the
  approaching torso. The pre-fire capture places the reticle over the lower
  torso. Rays hit joints 1/8, health 61 -> 37, ammunition 50 -> 48; normal AI
  resumed walking. Reusable scenario: `aim-jill-live-body.json`. The earlier
  fixed camera-direction/pitch test missed and is not presented as a hit.
- `runtime-aim-python-dumdum-live` and `runtime-aim-python-magnum-live`: weapons
  4/5 hit joint 6 on the approaching actor. Initial health 55/54 -> -300,
  ammunition 50 -> 48. The subsequent rays missed the dead target. This verifies
  their firing paths; it is not a proof of every death-animation frame.
- Jill's `runtime-stairs-jill-lab-up`, `runtime-stairs-jill-lab-down-rebase`,
  `runtime-stairs-jill-east-up-rebase`, `runtime-stairs-jill-east-down-rebase`
  and `runtime-stairs-jill-west-up-rebase` each crossed the intended room
  record and reached a grounded destination. Earlier Jill west-down evidence
  remains listed above. Long held-input scenarios sometimes continue to a wall
  after arrival: those final screenshots do not establish a useful arrival view.
- `tools/check_stair_navigation_runtime.py` runs the 14 original directional
  routes for both characters. It independently checks exactly one automatic
  crossing, expected final room, grounded landing, completed transport and
  captured screenshots. Visual review is explicitly pending. Its movement
  steps release keys when the destination stair profile loads; a final idle
  inspection catches unintended return/other-room transitions.
- Initial return-mainhall descent checks exposed skipped-story fixture state:
  Chris reached `6:06`, then an original scripted event moved him to `6:05`;
  Jill reproduced an NPC-loading fault. These failed the new destination checks.
  The optional `--hall-free-roam` fixture sets bank-1 bits 0/2/3/5/0a explicitly,
  using the original flag accessors through the test-only `scenario-bit` command.
  Those gates are read by ROOM1061/6061 init at 0x2fc44..0x2fdf0 and ROOM6060 at
  0x2fcbe..0x2fd68. This acknowledges those hall scene gates for traversal tests;
  it is not a complete story save, an NPC engine fix, or a production script edit.
- The two remaining height actions are ROOM40D0/1 slot 4, zone X17700..24700,
  Z2000..5800, handler 0x11. The existing `stairs_height_update` (0x0041bf90)
  changes height from the player's position automatically, without a door movie
  or action press. Its 175-unit run/36-unit rise already supplies normal in-room
  stair movement; it is distinct from the 28 cross-room stair door records.

## Hall fixture results and anatomical reaction correction

- `runtime-return-{chris,jill}-rebase` passed five of six logged directional
  return routes per character: hall ascent, west ascent/descent, east
  ascent/descent. Hall descent failed for the story reasons above, not silently
  accepted as a transport pass. All ten final captures were reviewed together
  in `build/return-stair-review.png`; characters reached the room floor, though
  several frozen room/camera views remain close to walls or partially occluded.
- `runtime-hall-free-{chris,jill}` passed base hall ascent, base hall descent,
  and return-hall descent for both characters. The explicit story fixture
  prevented the earlier duplicate/unfinished NPC scenes; no original NPC loader
  fix was made. The source of that skipped-story fault still needs original-code
  investigation if it occurs from a legitimate played save.
- The original aim-height code uses **0x80 above the muzzle, 0x20 below,
  0x40 level** in Y-down world coordinates. Several old source comments reverse
  those names. ModernAim previously assigned 0x20 to zombie head joint 2, which
  selected the leg-drop hit-state. The zombie rig's actual arms are 3..8 and
  legs 9..14; the original leg effect directly addresses joints 10/11.
- ModernAim now maps head 2 -> 0x80, legs 9..14 -> 0x20, torso/arms -> 0x40.
  In the same close-head fixture, `runtime-sg-head-reaction-before-close`
  selected joint 2 but produced hit state 26 and a positive-health damage/drop
  state. `runtime-sg-head-reaction-after` selected joint 2 with flags 0x81 and
  produced hit state 30, health -300 and death state 3. Both consumed one shell.
  Normal AI resumed after firing. These are actual callback/reaction results;
  the horizontal follow-up screenshots do not clearly expose the prone corpse.
- Modern keyboard/D-pad pitch now follows the right-stick convention: Up
  reduces Y-down pitch and Down increases it. Previously those keys were
  inverted. Runtime checks are recorded below.

- `runtime-sg-leg-reaction`: pitch 0.55, real intersections at lower-leg joints
  10/13 with flags 0x21. One shell consumed; the original leg-drop state 26 ran
  after normal AI resumed. It later marked this cramped-floor corpse health -1;
  this run does not prove crawling recovery, which the original handler gates
  on room collision and behavior state.
- `runtime-aim-pitch-menu`: Up changed pitch 0.000 -> -0.132; Down increased it
  to +0.066. Different numbers of sampled frames explain unequal magnitudes;
  this is directional evidence, not a fixed-rate angular-speed measurement.
  The real inventory menu opened (`menu=1`) and closed (`menu=0`), then returned
  to a valid modern view with the same pitch and unchanged ammunition 50.

## Projectile integration and changing room geometry

Post-rebase projectile runs use the same copied executable and private NVIDIA
Wine sessions. The test hook captures frames 1/3/9/21 after the first impact,
then logs active projectile phases at later inspections. The review montage is
`build/projectile-impact-review.png`; these are actual game-rendered effects.

- `runtime-projectile-acid-turn-rebase`: Jill's acid round hit joint 6 after
  the launch hook turned the camera and released aim. One round consumed;
  target health fell below zero and the original death state ran after AI
  resumed. No active projectile phases remained at later inspections.
- `runtime-projectile-rocket-turn-rebase`: same independence check for Chris's
  rocket; one round consumed, joint 6 impact and original death state. The
  target took the original 900 damage. Projectile phases expired.
- `runtime-projectile-explosive-rebase` and `runtime-projectile-flame-round-rebase`:
  first rounds hit joint 6; later rounds continued past the dead target into
  the far wall. Original smoke/debris/flame effects are visible in the impact
  captures. Projectile phases expired; impact effects later finished too.
- `runtime-projectile-rocket-world-rebase`: the target was moved away before
  firing. The rocket hit room geometry at `(3677,-2688,21672)`, with the original
  explosion visible at the far wall. No actor was selected. One round consumed,
  no active projectile phases at later inspections.
- `runtime-projectile-flame-close-rebase`: short-range flame sweeps hit shoulder
  joint 6, health 54 -> 34 and ammo 50 -> 12. The impact sequence visibly shows
  flame and smoke. Projectile phases expired; four attached/body fire effects
  remained while normal AI attacked. Those effects are not surviving projectiles.

The room agent continues improving geometry. Our eight frozen stair meshes
still match `build/room3d-readings-final/built`, but the live hall QA snapshot
`build/qa/hall-exp3/session` differs: its stair top is Y=-6800 rather than -6000.
The hall's old walk profile therefore cannot be installed for that revision
without adaptation. No other agent's asset or source file was changed.

`tools/check_stair_mesh_surfaces.py` compares authored corridors against upward
walkable OBJ triangles, sampling centre and sides every <=200 units. It reports
floor-support errors separately from portal/runtime evidence, and excludes
ceilings/undersides in Y-down space. Preliminary checks also exposed unsupported
extensions at the west stair ends and upper landing edge, plus discrepancies
smaller than one tread in other profiles. These are integration work still to
resolve; transport/crossing passes do not override this geometry evidence.
The navigation/room interface must accommodate new room revisions instead of
silently installing a fixed height profile over a changed stair flight.

## Navigation generated for each geometry revision

The `.stairs` files under tests are development route hints; revised production
layouts take their hints from `room3d/stairs/` first. Installable navigation comes
from `tools/build_stair_navigation_mod.py`, which fits heights against upward
structural floor/stair/gallery surfaces from the current OBJ. It smooths tread
heights, trims unsupported end extensions, relocates flat landings where needed,
adds connecting walk surfaces, and derives safe destination arrival overrides.
It preserves original portal slots and checks all 28 USA RDT bindings.

The exporter writes a separate mod tree, never edits room meshes, and publishes
it only after the full set passes surface checks. Version-2 profiles contain an
FNV-1a fingerprint of the exact OBJ bytes. The engine computes that fingerprint
once when loading the room; stale navigation retains original stairs. Version-1
manual development profiles remain accepted. Adapted profiles support up to 256
segments; the tested west upper profile uses 76.

```sh
python3 tools/build_stair_navigation_mod.py \
  --assets /path/to/assets/USA \
  --meshes /path/to/current-room-mod \
  --out /path/to/new-navigation-mod
```

Without `--rooms`, the room mod must provide all 28 actual runtime mesh names, including both
characters and return-stage aliases. The tool also accepts the isolated
`roomNNNC/roomNNNC.obj` fixture layout. Re-run it after room exports change;
footprint/layout changes that cannot be fitted require updated route hints.
`--rooms 106 606` selects the current main hall staircase and its return-stage
counterpart, automatically including both connected upper halls and both actors.
`--install` publishes the validated files directly beside a StageN mesh tree;
the separate export remains available for review. The readings batch performs
this refresh automatically for each exported stair connection and reports
missing connected meshes or unsupported routes as navigation errors.

Enable the resulting mod alongside the matching room mod:

```ini
[Assets]
Mods=/path/to/new-navigation-mod;/path/to/current-room-mod
[Game]
ModernCamera=1
```

Modern aim and walkable stairs activate with modern camera mode. Holding aim
lets the right stick or keyboard/D-pad steer continuous yaw/pitch. The existing
fire, ammo, recoil and original weapon effects remain in use. Ladders/elevators
retain their original behavior; enemy stair following remains excluded.

`build/adapted-navigation-mod-v1` contains 28 profiles for the older frozen
meshes. `build/adapted-navigation-new-hall` contains 28 profiles including the
newer 6800-unit hall. Both were generated without manual height substitutions.
The west upper landing moved from X14100 to X14900, with matching arrival data;
its stairwell opening is excluded. All generated corridors passed centre/side
floor-support sampling with <=200 units of error (smooth ramp vs discrete tread).

- `runtime-adapted-west`: both characters traversed west stairs in both
  directions, using all 76 upper-room segments and the relocated landing.
- `runtime-adapted-new-hall`: Chris traversed the newer hall in both directions,
  using the fitted 6800-unit ascent rather than the old 6000-unit height.
- `runtime-stair-mismatch`: a deliberately wrong OBJ fingerprint disabled the
  profile. Normal movement stopped at the original stair blocker, with no
  automatic crossing. Original stair interaction remained available in code.
- The remaining adapted routes completed in two private prefixes. Their
  checker now verifies final floor support against the actual destination OBJ,
  instead of assuming every new room's ground is Y=0. Results also record the
  copied navigation hashes independently of executable and mesh hashes. Across
  the reused six cases and remaining 22, 27/28 routes passed. Jill return-west-down
  was interrupted by an active zombie during a timed turn: requested heading
  3072 drifted to 3200 and no crossing occurred. This remains failed evidence,
  not a successful traversal. A separate enemy-frozen navigation check isolates
  corridor behavior; it does not validate that enemy encounter.


### Linked geometry revisions and texture isolation

Installable exports now use `RE1STAIRS 3`: source OBJ FNV-1a plus one
`destination slot stage roomHex variant fingerprintHex` binding per portal.
Both rooms are checked on source-room entry. A changed or missing destination
rejects the complete source profile before ascent; original stairs remain.
V1 development hints and V2 single-room adaptation previews remain supported.
The revision check is file identity, not a promise that future topology can be
adapted without updating route hints. Restart after changing installed room mods.

Connected-room runtime fixtures now install before game launch. Copied MTL
texture names gain a material-specific prefix, avoiding different room-local
`wood.png`, `panel.png`, etc. overwriting one another. OBJ bytes and geometry
stay unchanged. Earlier multiroom captures with the old copier are useful for
positions/transitions but are not reliable evidence of the room's texture art.


Final-source V3 checks (`95bbf09a…` executable):

- `runtime-v3-destination-mismatch`: source hall OBJ matched, destination binding
  deliberately did not. Runtime refused automatic navigation, normal walking
  stopped at `(17046,0,15886)`, and original `door 4` reached stage 2 room 03.
  This also exercises the synthetic debug room entry with the final bounds fix.
- `runtime-v3-jill-return-west`: one automatic crossing from stage 7 room 01 to
  stage 6 room 01; final placement `(4300,0,3100)` had mesh floor support.
  Enemies were explicitly frozen to isolate navigation after the live encounter
  interrupted the earlier test. Visual review: the intermediate over-shoulder
  view is largely black/occluded; destination room art is visible. This is not
  evidence that all camera clearance/room rendering issues are solved.
- All 28 generated V3 profiles contain their original portal bindings and linked
  destination dependencies. Maximum sampled floor error is 171.5 world units.
- All 290 copied material texture references matched their own frozen source
  image bytes after material-specific naming; no room geometry was rewritten.
- Windows cross build, Python compilation, platform boundary and diff checks pass.

- `runtime-v3-stop-rail`: the old six-second rail fixture completed ascent
  before turning. It verifies a matching V3 hall crossing and a stable upper
  landing, not stopping midway on a flight. The shorter mid-flight fixture
  therefore remains the appropriate rail check.

- `runtime-v3-midflight-rail`: stable stop at `(17046,-4382,20580)` across
  two inspections; normal turning/walking then clipped at the corridor edge
  `(18364,-2991,19161)`, stable across another two inspections. Both positions
  had floor support within 200 units; no unintended crossing or drop to Y=0.
  Captures reviewed: actor remains on the stair flight, then beside the rail.
  The gallery slab still partly obstructs the side-facing camera view. The
  reproducible scenario is `stairs-midflight-rail.json` (explicit enemy freeze).

These checks use frozen room snapshots. No geometry, live room exports,
other-agent worktree, Wine prefix, or running game was modified. The separate
navigation output is `build/adapted-navigation-linked-v3`; regenerate for newer
room exports instead of copying old heights into them.


## Stable turns, actor occlusion and original story handoff

Checkpoint executable SHA256: `30b4a176d4aa47065866adbdfd6df8145b0e310485d1c14e4eff06de56fcc321`.
The only source change since the previous V3 binary is in the env-gated test
hook: turn acknowledgements now wait for the final original 0x60 rotation step
and behavior release. The original production turn functions are unchanged.
The hook's `door` slot bounds also use the actual 24-entry table size.

- `runtime-v3-jill-return-west-live` reproduced the old harness failure.
  `runtime-v3-jill-stable-turn-live/jill-return-west-down` then passed with no
  enemy freeze or enemy repositioning. The first turn acknowledged yaw 3104 and
  subsequent walking retained 3104; the next turn settled at 4064. Exactly one
  stage-7/room-01 crossing occurred; destination stage 6 room 01 was stable at
  `(3840,0,3100)` with floor support. The active source zombie chased normally.
  This supersedes the outstanding live traversal failure: the earlier attribution
  to zombie interruption was incomplete; premature turn acknowledgement caused
  a repeatable steering error. Captures reviewed; gallery occlusion persists.
- `runtime-v3-aim-nearest`: two posed zombies aligned on the sight ray. Four
  normal handgun calls selected actors `[2,2,1,1]`. Initially near health 55 ->
  46 while far health stayed 54, including the reacting-actor shot. After
  explicitly moving the near actor aside, far health 54 -> 45. Ammo 50 -> 48 ->
  46. AI resumed afterward, both actors moved, and projectile phases were zero.
  Captures reviewed; the reticle is over the nearer head, then the farther head.
  This is geometric occlusion evidence with frozen placement, separately from
  the existing live moving-target evidence.
- `runtime-v3-ingram`: Jill equipped 111; fourteen original interval damage
  calls selected actor 2, torso joint 1; health 48 -> 36. `runtime-v3-minimi`:
  Chris equipped 112; thirteen calls selected actor 2, joint 1; health 61 -> 52.
  Both retained ammo 50, matching the original bonus infinite-ammo path, and AI
  resumed afterward. Logs label their original damage class as weapon 2; the
  actual equipped IDs are 111/112. FireRay uses those equipped IDs for muzzle
  table entries 12/13. Captures reviewed; these verify the bonus firing paths,
  not a custom new animation style for the waist-held original guns.
- `runtime-v3-original-story-handoff-dining`: original new-game opening, normal
  title/dialogue input only. No debug jump, `control`, actor warp, flag edit or
  freeze. Script animation 8/camera lock used fixed authored hall shots and
  `view=0`; the original scene moved Chris into the dining room (1:05), then
  animation 1/lock 0 resumed `view=1`. Captures 0039 and 0079/0080 reviewed:
  fixed overhead hall NPC scene, then modern over-the-shoulder dining-room view.
  `tools/check_modern_story_handoff.py` reproduces this with frozen 1060/1050
  meshes; its extra-room option must include 1050, not the later zombie scene.
- `build/core-weapon-effect-phase-audit.json` decodes CORE00.ESP using the
  existing loader format. Zero depth offsets are unsupported entries. Clone
  behavior 18 appears only in sprite 0/depth 3 (blood using enemy-joint frames),
  not the core projectile or launch-matrix trail blocks. No speculative clone
  lifecycle change was made to the original effect system.

### Current completion audit

| Requirement | Evidence / state |
|---|---|
| Separate repository, build, Wine state; preserve room agent work | `build/modern-gameplay`, two private prefixes, bounded ownership cleanup; room geometry read/copy only |
| Continuous camera-directed aim and pose, both actors | Live Chris/Jill aim captures, pitch/menu check, current ModernAim/ModernCamera integration |
| Animated joint hits, nearest target and reacting actor occlusion | Live/body/head/leg evidence plus `runtime-v3-aim-nearest` |
| Room and muzzle obstruction | `runtime-rebase-wall-cover`, earlier sight-visible/muzzle-blocked shotgun evidence |
| Original firearm families and bonus paths | Handgun, shotgun, Python variants, three GL rounds, flamethrower, rocket, Ingram/Minimi runtime records |
| Original ammunition, recoil/callbacks, travelling-shot independence | Weapon records, shotgun frame 5/7/9 release-turn test, projectile turn/world impact records |
| Classic aiming and menu/script camera handoff | `runtime-rebase-classic-live`, pitch/menu test, original story handoff above |
| Original stair connections up/down for both characters | 27 prior adapted cases plus the corrected live Jill return-west descent |
| Fitted height, stable stop, turn, rail limits and landing support | V3 generator surface checks; `runtime-v3-midflight-rail`, west landing checks |
| Automatic original room lifecycle, no stair action/movie, no return loop | Crossing logs, one-transition assertions, stable destination inspections, original record/loader integrations |
| Stale source or destination retains original interaction | Source mismatch and V3 destination mismatch/original door check |
| Ladders/elevators distinct, enemies do not follow rooms | Original non-stair type paths retained; no enemy navigation/room transport changes |
| Reproducible standalone navigation output | 28-profile `build/adapted-navigation-linked-v3`, manifest, generation/install instructions |
| Stair-camera appearance investigation | Completed below: clear camera-to-player rays; dark wall is reproduced by textured CPU/GPU and becomes visible geometry in flat view |

The remaining camera hypothesis at this checkpoint was investigated below before
completing the audit.


## Final stair-camera diagnosis and completion audit

The earlier claim that the minimum 800-unit boom caused the observed gallery
view was a hypothesis, not an established fault. It is **not supported** by the
fixed-position probes. No camera collision, geometry or renderer production
change was made in response.

- `runtime-camera-idle-hall`: idle Chris at `(18364,-2991,19161)`, three view
  pitches 0.12/0.35/-0.2. Camera-to-eye/chest rays are clear through both shell
  and full mesh queries. The camera retains its full boom, so the minimum boom
  clamp is not involved. The slab at the top of the frame is the actual gallery
  above the staircase, not a camera crossing it.
- `runtime-camera-idle-west`: idle Jill at `(7340,3000,11980)`, the same three
  pitches; again, all camera-to-player rays are clear. Offline triangle rays
  locate the forward wall at Z12740, material `plaster.dark`; floor support
  under the camera is the turn platform at Y3000.
- `runtime-camera-west-source`: the exact same camera and navigation with
  textured GPU, diagnostic flat geometry, then textured GPU restored. The dark
  wall becomes a visible grey surface in flat view. `runtime-camera-west-cpu-art`
  repeats it with the textured CPU renderer. All captures reviewed: both
  textured backends produce the same appearance. A wall-only image region has
  mean RGB `(3.99,2.00,0.45)` with artwork and `(64,64,64)` in flat view on both
  backends. This distinguishes appearance from a missing/occluded wall or
  GPU-only failure. The room agent can improve that artwork independently.
- The final source adds only env-gated `inspect` camera diagnostics and the
  `room-source` fixture command for the existing flat geometry view. The same
  diagnostic executable was built and exercised above. No gameplay production
  code changed after the verified V3 implementation.

`build/modern-gameplay-completion-evidence.json` consolidates 28 successful
character/route cases. Each was re-assessed for exactly one original crossing,
expected destination, stable final floor support and completed input transport.
For every source room, its runtime OBJ SHA256 matches the delivered manifest,
and its ramp/portal/arrival records exactly match the delivered V3 profile.
The differing V2/V3 headers add revision validation; they do not change those
verified movement records. V3 matching and deliberately mismatched linked-room
checks were separately exercised on the final implementation.

The same evidence file indexes the verified live hits, head/leg reactions,
cover misses, classic path, menu, projectile families, bonus weapons and original
story handoff. These checks are described individually above; transport success
alone is not treated as gameplay proof. `runtime-v3-aim-nearest` independently
checks near/far actor damage and reacting-actor occlusion.

Final gates: Windows Release cross build passed; CMake and vcxproj both include
ModernAim/ModernStairs/ModernGameplayTest; WholeProgramOptimization remains false;
platform boundary and diff checks pass. Final runtime checks use the isolated worktree,
private output/prefixes and NVIDIA offload, bounded to two owned sessions/four
host games. The other agent's room exports, working tree and games were preserved.

The two requested features are implemented and self-tested for the shipped USA
stair connections and firearm families, with opt-in modern mode and reproducible
navigation generation for evolving room exports. This completes the gameplay
feature objective. It does not claim finished room artwork, zombie floor/room
following, or a complete story playthrough of every modified room.


## Dedicated shoulder camera while aiming

Holding aim in modern mode smoothly blends from exploration framing into a
closer view behind the right shoulder. Releasing aim eases back out. The camera
uses a 2400-unit exploration boom and 1700-unit aim boom, with shoulder offset
620 -> 680 and focal length 220 -> 260 (about 57 -> 50 degrees vertical FOV).
The aim pivot is 200 units lower to frame the weapon and upper body. These are
framing targets: room collision can shorten or move the camera as necessary.

The transition follows the existing aim input for either character and any
supported firearm. Quick release/repress continues from the current blend.
Head/chest/hip shell visibility includes the earlier pool-landing fix, and its
recovery candidates respect the blended camera distance. During aim, collision
recovery may shorten the boom but does not automatically rotate the sight
away from the player's chosen direction. Classic camera mode retains its
existing projection and aiming path.

Runtime verification uses the final private Windows build:

- `build/runtime-aim-camera-chris` and `build/runtime-aim-camera-jill`: normal
  aim/fire input, eight full-size captures each, zoom/release, rapid taps and
  inventory menu. Both settled at distance 1700/focal 260 while aiming and
  returned to distance 2400/focal 220 after release. Chris hit zombie 2/joint 6,
  health 61 -> 52; Jill hit the same joint, health 71 -> 59. Each used one
  handgun round (50 -> 49). Targets were posed/frozen for this framing and
  alignment check; the earlier moving-target audit remains separate evidence.
- `build/runtime-aim-camera-landings`: six full-size captures reviewed at the
  south and north lower pool landings, using the private drained-state QA
  assets. Both exploration and aim views keep Chris visible; head/chest shell
  rays are clear in aim captures 9 and 17. These stationary camera tests do not
  replace the earlier direct four-direction ladder traversal verification.
- `build/aim-camera-assessment.json` records checked framing values, actual
  target damage/ammunition and landing visibility. The two JSON scenarios are
  under `tests/fixtures/modern-gameplay/scenarios/aim-camera-*.json`.

The 32-bit `tests/modern_camera_body_test.cpp` also checks a landing that clears
only the head ray, the normal corridor, smooth aim/release/repress bounds and
both settled framing endpoints. Windows Release cross build, geometry tests,
platform boundary and diff checks pass. Shared QA builds and room assets were
preserved; the update is on the feature branch pending shared integration.

## Aim ownership during enemy grabs (2026-10-16)

Holding aim previously remained active in player animation state 5. The
zombie snapped Chris into its paired bite and assigned his heading; on the
next tick modern aim replaced that heading with the camera yaw. The actors
then faced different directions during the same paired animation. The HD
mesh buffers retain the original joints; the fault was in aim ownership.

Modern aim now requires the normal player controller, no attack/grab flag,
and a living actor outside death behaviors. This gates heading changes,
upper-body pitch, shoulder framing and the reticle, and invalidates a
captured shotgun pose on interruption. Held input can resume aiming after
recovery. Original raw escape input remains available.

`tests/modern_aim_grab_test.cpp` exercises held aim through animation states
2–8, the grab transition flag, stale shotgun capture, death and recovery.
The 32-bit regression, camera and geometry tests, Windows cross build and
platform boundary pass. Archived live evidence at
`build/modern-gameplay/build/verified-model-camera-20261016/bite/re1_debug.log`
(under the shared root) uses HD models and GPU rendering: a normal standing
bite stays at yaw 14 while the camera is rotated, then resumes camera aim
after the grab flag clears. The recording was reviewed, then deleted with
the rejected demo workspace at the user's request. This verifies the observed bite fault; it is not
a claim that every enemy animation or mesh contact has been audited.

## Visible weapon shoulder framing (2026-10-16)

The original focused view put Chris's HD upper arm in front of most of the
handgun. The revised aim endpoint uses distance 1800, shoulder offset 1100,
eye height 2750 and focal 280. It keeps the head/torso on the left and exposes
the hands and weapon above the shoulder. Exploration framing retains its
existing endpoint, and normal aim/release still blends between the two.

The higher eye can see across a retaining wall onto an upper landing while
the actor is below it. Body fitting first tries the desired view, then an
eye height of 2500 at the same yaw/pitch, preserving aim direction and room
collision. The 32-bit camera regression covers this exact obstruction and
the wider aim offset inside a narrow corridor. The opt-in gameplay fixture
also accepts `aim-frame distance shoulder eyeHeight focal` to compare actual
weapon poses within one QA session; production does not enable that hook.

Archived live evidence under the shared root's
`build/modern-gameplay/build/verified-model-camera-20261016`:

- `aim/combat.log`: HD Chris enters the revised shoulder view and
  fires a normal magnum round at a live zombie. Ammo 50 -> 49, enemy health
  53 -> -300. The weapon/hands remained visible in the reviewed recording.
- `aim/re1_debug.log`: Beretta, magnum and shotgun framing comparisons;
  `aim/before.png` and `aim/after.png` retain the selected neutral views.
- `landings`: final-default binary, six reviewed captures at both
  lower pool landings using the existing private drained-room QA assets.
  Retained `south-aim.png` and `north-aim.png` keep Chris and the weapon visible; head/chest shell
  sight rays are clear. This checks camera framing, not new ladder traversal.

Windows cross build, 32-bit camera and grab regressions, platform boundary
and diff checks pass. Room geometry/readings and model animations are not
modified by this framing change.

The user rejected the POC as not ready. Its videos and temporary Wine/audio,
generated room exports and bulk QA files were deleted; `cleanup.json` records
the removal. Only small engineering logs/reports and selected snapshots remain.

## Main hall stair installation repair (2026-10-17)

The shared `build/room3d-playtest/mods` contained no `.stairs` files, so the
merged traversal code retained the original stair transition. The earlier hall
hints also described a single full-height flight, whereas the current readings
use a central flight to -4300 and two side flights to the -6800 galleries.

`room3d/stairs/room1060.stairs` and `room2030.stairs` describe the current
central/side routes. Generated version-3 profiles bind each source and
destination OBJ, preserve the original door slots, and override arrivals onto
the connected landing. Eight profiles were generated and installed for Chris,
Jill and the stage-6/7 return halls, without changing the room meshes or EXE.
Each profile passed 774 surface samples (maximum tread error 107.5).

Live evidence under this worktree's `build/installed-stairs-*-20261017` uses the
actual play-folder EXE (SHA-256
`36f5b6478cf46fa62f6d332324d1eaf648b95577549d81a312bee269b1e350cc`)
and exact installed meshes. Chris walked up ROOM1060 -> ROOM2030 and down
ROOM2030 -> ROOM1060 through normal movement, with one automatic crossing each,
no stair animation task, and supported final positions. Both upper side flights
also reached the middle landing at y=2500 from the galleries at y=0. Captured
arrival/side-flight poses were reviewed for visible, grounded actor placement;
this does not certify the room's visual polish. Jill/return variants passed
surface and original-record checks; this repair did not repeat their live walks.

The readings batch now refreshes connected navigation after visual mesh exports,
and fails its navigation gate on missing connected meshes or unsupported hints.
The standalone exporter can select connected room sets and install them with
`--rooms 106 606 --install`. Four publication regressions cover both actors and
destination hashes, missing destinations, unsupported geometry, and a concurrent
mesh revision before publication. All four, the 43 room-reading tests, platform
boundary and diff checks pass. Other stair layouts retain their separate live
QA requirements; this repair verifies the main hall connection.

## Main-hall landing load hitch (2026-10-29)

The middle landing crosses from ROOM1060 to ROOM2030. Holding the last complete
frame during its synchronous room load can look like a fade or freeze even when
the stair movie and menu fade are correctly bypassed. The portal distance also
accepted a nearby perpendicular landing's wide band, triggering before the
central flight ended. It now uses the corridor nearest the portal centre line;
the central and rail approaches remain supported.

Room preparation now uses locale-free numeric parsing with the previous CRT
parser as a compatibility fallback, reuses its face scratch buffer and material
lookup, defers unused camera background images in modern rooms, and transfers
identical completed material textures across a walked seam. Source-content keys
guard the GPU handoff; partial previews and different content cannot be treated
as complete. Unused old handles are released during the load. Classic cameras
load their deferred background on demand. This adds no disk cache or room copy.

A visible 320x240 Wine/DXVK diagnostic with the installed HD background pack
crossed through normal forward input. It retained 31 complete textures and
measured 282.5 ms for the room loader plus 647.9 ms for camera/mesh preparation:
930.3 ms total. The preceding pass was 1127.7 ms; these warm development timings
do not certify full-resolution or cold-load performance. A residual synchronous
hitch remains; this is not a fully seamless/preloaded room transition.
Four 32-bit stair/renderer/cutscene/glass-bake harnesses, texture preparation and
disk-budget tests, the Windows cross build and platform boundary check passed.

## Main-hall arrival and blackout regression

Ordinary doors from ROOM2020 and ROOM2040 return to ROOM2030 with the shipped
entry height -2885, while the regenerated gallery's walk surface is at 0.
The modern arrival hook now resolves nearby upward-facing floor/gallery/stair
faces after the destination is loaded, and updates the matrix, position and
posY together. It requires enabled modern stairs and an accepted stair profile;
fixed-camera/disabled navigation and rooms without support keep the original
entry. Ceiling undersides, props and remote lower floors cannot supply support.

Walked stair seams now load synchronously within the gameplay frame after the
original door handler accepts them. They skip the instant black door rectangle,
the menu fade/standalone loop and the stair movie. The destination camera is
updated before drawing that frame. Ordinary doors retain their original movies;
lock rejection does not become a seamless transition.

Runtime evidence is in `build/qa/i-arrival-before`, `i-arrival-fixed`,
`i-arrival-east-fixed`, `i-arrival-classic`, `i-crest-before`,
`i-stair-full-up-fixed` and `i-stair-down-reviewed`, using frozen copies of the
pilot room meshes/profiles. Both gallery entries arrive and remain at Y=0 while
walking. The same west entry in fixed-camera mode retains Y=-2885. Before the
fix, the stair crossing trace entered standalone rendering; the corrected full
ascent and descent have no standalone or door-render frame after crossing.
`i-arrival-fixed/before-after.png` compares the same west-door arrival position;
`verification.json` records the assertions. The lower hall's opening script can
resume after descent in a new-game fixture; that is separate from the stair seam.

Repeat through the existing runtime driver using `hall-door-return-west.json`
(stage 2, room 02), `hall-door-return-east.json` (stage 2, room 04),
`hall-stair-seam-up.json` (stage 1, room 06) and `hall-stair-seam-down.json`
(stage 2, room 03) under `tests/fixtures/modern-gameplay/scenarios/`.
Headless support/mode/lock regressions:

```sh
g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
  tests/modern_walk_floor_test.cpp -Wl,--gc-sections -o build/modern-walk-floor-test
./build/modern-walk-floor-test
g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
  tests/modern_stairs_test.cpp -Wl,--gc-sections -o build/modern-stairs-test
./build/modern-stairs-test
g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
  tests/modern_layout_zone_test.cpp -Wl,--gc-sections -o build/modern-layout-zone-test
./build/modern-layout-zone-test
python3 -m unittest tests.test_stair_rooms   # frames, enemy routes, joined models
```


## Stair loading presentation follow-up

Skipping the door task and menu loop did not prevent all intermediate frames:
`room_transition_load` calls resource helpers that yield through `ExecAsync`.
The scheduler could present the new room with the previous camera and no player
while those callbacks were still rebuilding its resources. A presented-frame
capture on main 1a3499b reproduced this during ascent, despite both the door and
standalone trace flags remaining zero.

The renderer now holds the last complete frame for an accepted walked seam,
including nested resource yields, until the destination and follow camera are
ready. The seam also restores its incoming screen gate/countdown after the
fixed-camera texture setup. Ordinary doors and rejected locks do not activate
this hold; an already masked incoming frame retains its own mask. The headless
stair regression checks the hold across the loader and camera update, gate
restoration, lock rejection and disabled navigation.

Frame diagnosis uses frozen copies of the installed 1060/2030 meshes, layouts
and full-width profiles in `build/qa-inspect-logs/stair-flicker-fixtures`.
Before/after ascent captures are under `build/qa/i-flicker-up-present-before`
and `i-flicker-up-present-fixed`. The temporary D3D presentation capture saves
60 consecutive refreshes from the seam; the corrected trace records no
presentation while the seam is active. Diagnostic capture instrumentation is
not part of the shipped code. The descent fixture sets scenario-bank-1 bits
0, 2 and 3, matching the existing free-movement fixtures, to prevent unrelated
opening-story events from restarting when the lower hall is reloaded.

The explored-hall descent captures are in
`build/qa/i-flicker-down-explored-fixed`; both directions have 60 consecutive
presented-frame captures with zero presentations while loading (assertions in
`i-flicker-up-present-fixed/verification.json`). Final runs with diagnostic
instrumentation removed are `i-flicker-up-final` and `i-flicker-down-final`:
one crossing each, supported arrivals, all 5/8 scenario steps complete, and no
door/standalone frame after arrival. The Windows build, three 32-bit regressions,
134 Python tests and platform boundary check pass.

## Stair body clearance against the room mesh

A wide stair profile previously constrained only the player's centre to its
floor footprint. In the joined 10B/207 fixture, Chris could walk until his
centre reached the east wall at x10850 or the north wall at z20232.
`ModernStairs_ResolveMove` now sweeps the body's perimeter at three heights
against the rendered shell, using the player's SCA radius plus its existing
18-unit skin. Tangent movement continues along a wall. Faces below the
supported route floor (within the exporter's 200-unit tread interpolation)
remain climbable risers. This applies only to accepted modern stair movement.

The 32-bit `modern_stairs_test.cpp` checks wall/corner clearance, sliding,
head-height obstruction, supported risers, player-field synchronization and
mode gating. The Windows build and platform-boundary check pass. Frozen
runtime evidence is in `build/qa/mansion-codex/10b0/pair-runtime-v6-up` and
`pair-runtime-v6-down`: Chris crosses the original stair slots in both
directions and finishes on supported destination floors. The landings stop
at x10406 and z19788, respectively, leaving 444 units to the drawn walls.
All six captures were reviewed at their native 854x480 size.

These checks establish those Chris traversals and shell-wall clearances.
The room's art, relief, prop collision and full object review remain open;
they are not room acceptance or runtime coverage of Jill/return variants.

### Same-model stair seams

When both storeys use the same physical model, route hints can replace a fixed
`arrival` with `seam SLOT DY`. At an accepted crossing the modern stair loader
keeps the player's X/Z, current step height plus DY, and current heading. The
follow camera keeps its yaw, pitch and fitted boom through this coordinate
change; destination scripts can still take camera control. For
example, a model whose upstairs room adds 6800 to Y uses `seam 1 6800` on the
ascent and the opposite shift on the descent. Ordinary arrivals keep their
existing behavior.

`build_stair_navigation_mod.py` checks the complete source/destination face
geometry after the shift before publishing this opt-in profile. Matching floor
support alone is insufficient. The resulting `RE1STAIRS 4` profile binds both
mesh revisions and requires one unambiguous arrival or seam for each portal.
Older executables reject version 4 and retain the original stairs. Invalid
translations cannot wrap the player's 16-bit height.

This addresses the joined 10B/207 model's fixed-arrival jump: the measured
crossing `(9764,-6484,13726)` previously became `(9850,0,11750)`, with an
additional heading and camera reset. Runtime verification of newly authored
profiles remains required; this format alone does not certify a room's
walkability or visual quality. The 32-bit `modern_camera_seam_test.cpp` checks
that an actual camera update translates its eye and target by DY without an
entry reset, while ordinary entries, classic mode and story locks retain their
existing behavior.

Frozen v46 room meshes and private v4 profiles were checked in-game before
publishing the helper. The final camera version keeps both crossing coordinates
and framing in Jill's `2:07 -> 1:0B` descent and Chris's `6:0B -> 7:07` north
lane ascent; both move onto the destination floor afterwards. Their 36 native
854x480 frames were reviewed in
`build/qa/mansion-codex/10b0/stair-route-v47-jk-review`. The eight profiles
without a seam remain byte-identical to v46. This is sampled route evidence;
full-width body clearance, foot contact and whole-room acceptance remain open.

## Scripted scenes use the modern room

In modern camera mode, in-engine cutscenes keep the authored RDT shots while
rendering the same Room3D mesh and assigned materials as exploration. Camera
locks and scripted player animation 8 still yield control of the camera to the
scene. They no longer select the old whole-frame background or a `backdrop`
exception. The shot's per-camera visibility groups remain active, including
shots outside the room shell. Returning to exploration restores the follow
camera over the same room.

GPU draw caches separate classic fixed views, scripted modern-world views,
and the free camera. A cached classic view cannot reintroduce its background
overlay when the same camera later runs in modern mode. CPU rendering follows
the same material and visibility selection. Classic mode retains its existing
presentation; menus, transitions and standalone screens retain ownership of
their frames.

Verification for this change:

- `tests/room3d_cutscene_test.cpp`: 32-bit headless test of actual GPU draw
  batches and cache reuse, checking assigned projected art and static materials,
  absence of the classic frame overlay, per-shot hides, complete free-camera
  geometry, and camera indices beyond the 32 visibility bits.
- `tests/modern_camera_body_test.cpp`, platform boundary check, Windows cross
  build and diff checks pass.
- `build/qa/cutscenes-codex/story-{gpu,cpu}-v1`: real Chris new-game opening,
  normal confirm/dialogue input only. No debug menu, room/actor/state fixtures
  or QA event suppression. All 72 native frames reviewed (48 new images and
  24 exact PNG carries), raw captures verified against retained PNGs and pruned.
  The opening's scripted walks, camera locks, shot changes, NPCs and follow
  handoff remain in the authored 3D hall on both renderers. GPU views
  34/35/36/39/40 select scripted room materials; view 32 resumes exploration.
  `build/qa/cutscenes-codex/opening-review.json` records hashes and scope.
  This is opening-sequence coverage, not an end-to-end audit of every scene.

Run the renderer regression from the repository root:

```
g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
  tests/room3d_cutscene_test.cpp -Wl,--gc-sections -o /tmp/room3d_cutscene_test
/tmp/room3d_cutscene_test
```

## Automatic door bypass (2026-10-19)

`[Game] SkipDoorAnimations=1` now bypasses the entire door presentation
without button input: no `.dor` resources or door animation task are created.
The ordinary loader still preserves door access checks, enemy state, room
scripts, player arrival, audio and Room3D loading. The outgoing fade takes four
fade ticks; actual loading and the existing arrival fade still take time.
`SkipDoorAnimations=0` plays the complete original animation. Walkable stair
seams retain their own automatic crossing and arrival handling.

Verification uses real unlocked door slot 0 from mansion main hall (`1:06`)
to gallery (`1:07`) and back, with no skip-button input. Isolated native Linux
runs with both settings passed; the disabled setting completed all three door
animations (including initial debug-room setup), each reporting 295 frames.
Evidence: `build/qa/mansion-atmosphere/auto-doors-{on,off}-linux/result.json`,
including destination reports with modern lighting and textures ready. These
checks cover the transition lifecycle; ordinary playtesting remains useful for
judging the fade and arrival feel.
The hidden Windows/D3D11 round trip also passed without skip-button input:
`build/qa/mansion-atmosphere/auto-doors-on-windows/result.json`. Its sampled
command-to-arrival waits were approximately 1.0 and 2.0 seconds, including
room loading; these are not a fixed transition duration. Linux and Windows
32-bit release builds and the platform-boundary check passed.

## Play-test fixes: locomotion shake, door spots, stair hitch (2026-10-29)

Four issues from the modern play-test build were reproduced with the normal
play runtime (`tools/play_scenario.py` runs a scenario against the play
folder's mods, HD models and the prepared Wine 9 / DXVK runtime that
`tools/play_mod.py` uses) and fixed.

**HD walk/run shake.** `ModernPose` placed the HD body each tick so that the
original's lowest foot and the HD's lowest reconstructed foot coincided. The
two cycles have different flight phases, so the body height swung about 250
units per step with jumps of up to 86 units between ticks (reproduced
numerically with the shipped clips: `tests/modern_pose_test.cpp`
`TestHdLocomotionHeightIsContinuous`, and in game with `RE1_POSE_TRACE=1`).
The body is now placed by the HD cycle's own pelvis height, scaled once per
clip (`FitLocoClip`) so that the cycle's lowest foot meets the original's
planted ankle height and never sinks; the stance leg is then bent with a
two-bone solve so the planted foot stays on that height while the pelvis
bobs. In-game trace of a continuous hall run: pelvis span 100 units, largest
per-tick step 37 (the natural HD bob), planted foot on the floor.

**Stair walk shake.** `ModernStairs_ResolveMove` snapped the actor onto each
drawn tread, raising the whole body by a riser every two or three ticks under
a camera that follows the smooth ramp guide. The actor now follows the fitted
ramp line (the treads' nosing line); a drawn surface within 24 units still
supports the boots exactly and flat landings are unchanged.

**Door spots.** The RDT door zone is a thin strip for the original art and
the action press tests one point 600 units ahead of the player. In a modern
room `ModernDoors_ZoneHit` widens the strip to the drawn leaf (`door_N`
builder groups, exposed by `Room3D_DoorFootprint`) plus a 300-unit margin,
and a player pressed against any part of that leaf while facing its wall also
enters. Original stair records and classic mode keep the original test.
`tests/modern_doors_test.cpp` covers the leaf, margin, facing, storey and
type rules; an audit of the 160 modern rooms found drawn leaves extending
more than 300 units past their original zone in dozens of rooms. In game,
`room1110-door-leaf-edge.json` presses the action button against the edge of
ROOM1110's door 0 where the original strip misses (`[modern-doors] widened
zone` in the log) and arrives in the hall; the hall's own west door scenarios
still enter through the original strip.

**Main-hall stair hitch.** The walked seam ROOM1060 -> ROOM2030 held one
frame for 1.0-1.3 s (measured 1045 ms: 401 ms original loader, 644 ms mesh
parse/camera, plus a 120 ms first-frame GPU upload). Causes and fixes:
- The destination's 25 MB OBJ, materials and texture previews were read and
  decoded during the seam. `Room3D_PrefetchRoom` now parses the rooms behind a
  stair profile on a worker thread while the player climbs (`ParseRoomFiles`;
  `InstallRoomParse` does only graphics uploads and RDT-dependent art), with
  the ray grid and the modern lit vertex array built on that thread too.
- `bgm_fade_out_all` yielded six frames while the frame was held. Across a
  seam the banks are retired and the same mute / stop / destroy runs over the
  following ticks (`Bgm_RetireTick`).
- The entry camera's HD background was decoded twice (camera setup, room
  image); decoded backgrounds are remembered by path and the prefetch thread
  decodes the arrival camera's (switch zones read from the destination RDT).
- Mesh fingerprints asked by stair profiles are remembered per file.
The arrival camera's HD mask page is prefetched the same way, and
`Room3D_StagePrepareGpu` uploads the staged room's texture previews and its
vertex buffer on the render thread during the climb, one piece per tick.
Measured on the same scenario with the final build: seam 92 ms (66 ms
original loader, 26 ms room install and camera), first frame 37 ms of
lighting setup with a pre-made vertex buffer and a 5 ms view build, worst
frame 162 ms (from 1243 ms before). Running up the
same stairs (`hall-stair-seam-up-run.json`, `RE1_POSE_TRACE=1`): the actor's
height rises every tick without plateaus and the HD run keeps its 37-unit
maximum per-tick pelvis step through the seam. `[roomtrans] timing` and `[room] set timing`
lines in the debug log break the original loader down per phase.

## Packed rooms and the texture library (2026-10-29)

The modern rooms used to ship as authoring output: ASCII OBJ meshes (the main
hall is 25 MB of text, parsed on every load), 4096x4096 PNGs copied per room
under room-prefixed names, `.r1p` preview sidecars of the same images, and two
runtime caches (decoded textures, baked lighting) that grew to 5 GB. The
content folder was 15.7 GB for 160 rooms.

Rooms now ship as `roomXXXX.r1m` plus a shared library `lib/<hash>.dds`:

- `tools/room3d_pack.py` resamples every distinct PNG (content hash; the
  Chris/Jill copies and the per-room copies of library materials collapse
  to one file) so the longer side is at most 2048, encodes DXT1 (DXT5 with
  real transparency) with the full mip chain, and runs `build/room3d-pack`
  (`tools/room3d_pack.cpp`, the engine's own `ParseRoomFiles` and
  `bakeLighting`) per unique mesh. The packed file holds the parsed
  triangles (LZ4), materials pointing at the library, door leaves, art
  settings, patches, tints, the lights rig, the source OBJ's fingerprint
  (stair profiles still bind to it) and the baked normals, occlusion and
  shadow atlas.
- `LoadRoomMesh` prefers `roomXXXX.r1m` when it is not older than the OBJ,
  reads `lib/*.dds` straight into block-compressed GPU textures
  (`MarniDX::CreateTextureCompressed`, D3D11 BC1/BC3 and GL S3TC), and applies
  the shipped bake instead of baking and caching at runtime. The OBJ/PNG
  path remains for rooms that are not packed yet, so authoring and
  re-export work as before; re-run the packer afterwards.
- `tests/room3d_pack_test.cpp` covers the write/read round trip, the
  shipped bake, library texture reads, the OBJ-newer rule, fingerprints
  without an OBJ and rejection of corrupt files.

Hall pilot: 25 MB OBJ to 12 MB packed (including its 8 MB bake), 42 library
textures in 46 MB instead of 650 MB of PNGs and previews. The whole-set
numbers are at the end of this section.

Whole set (160 rooms, 2026-10-29): 160 packed rooms 0.63 GB (one bake
missing: ROOM3110, 64 triangles, no rig) and a 1,360-image library of 0.78 GB
(art at 2048, tiling materials at 1024). The game's runtime set is therefore
1.4 GB plus the small `.stairs`/`.layout` sidecars, down from 15.7 GB of
OBJ/PNG/`.r1p` plus 5 GB of caches, and nothing is cached at runtime any
more. The hall seam on packed data measured 86 ms with a 132 ms worst frame;
the arrival frame was reviewed for texture and lighting integrity.

### Compact storage (2026-12-30)

The set had grown to 2.3 GB, because more lamps mean larger baked shadows and
because the two players' rooms were separate copies. It is now 0.7 GB with
every vertex, shadow and texel identical:

- `.r1m` revision 2 keeps each distinct triangle corner once, in byte planes of
  the difference to the corner before, and the shadow atlas as 16-bit distances
  stored as differences to their neighbours (it used 32 bits for 16). Revision 1
  still loads.
- `lib/*.dds` files are LZ4-compressed (`R1LZ`, size, block) and reach the GPU as
  the same blocks. Other DDS viewers need the plain file.
- The packer compresses with LZ4's slow mode; the game only needs the LZ4
  decoder it already had. `room3d-pack repack` and `squeeze` convert single
  files and check that the result reads back the same.
- Chris's and Jill's identical rooms are one file on the disk (hard links),
  renewed by every tool that installs or relights rooms.

Reading the main hall takes about 70 ms instead of 60 from memory, and 10 MB
less from the disk; lamp-heavy rooms read faster than before.

The OBJ/PNG sets under `assets/room3d` (0.8 GB of meshes, 8.6 GB of unique
PNGs) and the generator outputs in `assets/room3d-textures` are authoring
data the game no longer reads; keep them where rooms are still being
re-exported, archive or delete them otherwise. Re-pack after any re-export:
`python3 tools/room3d_pack.py --rooms room1060` (one room) or with no
arguments for the set; the packer skips textures already in the library.

## Stair traps, flight ownership and the seam frame (2026-10-30)

Play-testing the packed build on a DualSense at 1920x1080 found four stair
problems: invisible traps beside rails and newel posts (hall balcony corner,
both ends of the east stairwell), the room behind a flight standing empty
until the seam at its far end (a zombie materialising next to the player),
a 180 ms hold at that seam, and a question about room scale.

**Traps.** `tools/stairs_trap_scan.cpp` (+ `stairs_trap_nav.cpp`) drives the
engine's own `ModernStairs_ResolveMove` and mesh raycasts from every point of
a room's ramps in eight directions and reports the points no move leaves
(`build/stairs-trap-scan assets/room3d 1 0b 0 [--step N] [--probe X Z Y]`).
It reproduced the reported spots exactly. Cause: the corridor clip can leave
the body's perimeter inside a rail or post; from inside, every sweep ray
hits a back face within a few units, so no direction moves. `ShellStep` now
ignores a perimeter point that is already behind a surface (the ray from the
body centre to that point is blocked); the centre's own rays still keep the
centre out of the shell, so a penetrating point only slides out. Rescans of
the hall and the east stairwell at a 150-unit grid: 0 trapped of 10064 and
5768 samples (previously 4 and 3 places). At a 100-unit grid one sample
remains inside a newel post's solid at the stairwell's top corner, a point
the sweep never lets the player reach; the centre itself inside such a
solid (faces within a few units both ways along the move) is let out too.

**The destination owns the flight.** The seam used to sit at the far end of
each flight, so the whole climb happened in the room being left and the
destination's enemies appeared only on arrival. Every stair profile now has a
portal at *each* end of its flight (the hall: foot of the main flight and
the tops of both side flights), all on the original door slot, with a
relative `seam`. A portal with an arrival offset and a sloped ramp near it is
directional: a plane across the flight, crossed only towards the destination
(uphill when the seam goes up, `OrientPortals`), within the ramp's width and
storey, with no spherical trigger. Going down, the room below is loaded on
the first tread and the descent happens among its enemies; going up, the
upper room takes over on the first step. Arriving places the player just
short of the destination's co-located portal, so turning straight back
crosses again (the post-seam cooldown is two ticks, `s_afterSeam`). The
hall's absolute arrivals became seams too, so its follow camera continues
across the storey change. Profiles with a single far-end portal and old
executables are unaffected: one slot may now carry several portals
(validation counts distinct slots), and a flat landing or missing arrival
keeps the old trigger. `tests/modern_stairs_test.cpp` covers both exit
directions, standing in the plane, passing beside the flight and the flat
fallback.

**Seam frame.** Measured on the east descent with the destination prefetched:
182 ms (room set 87 of which enemy models 55, mesh install 33, HD background
21, follow camera 37) plus a 35 ms shadow-atlas upload on the render thread.
Changes: the staged room's 25 MB shadow atlas is uploaded during the climb
(`Room3D_StagePrepareGpu` step 2, `atlasHandle`); decoded HD skin pages are
cached by content hash (`MarniLoadClassicHdPixels`), so a zombie's 1024x1024
WebP decodes once per session; the prefetch decodes the HD background and
mask of every arrival camera a slot's portals can reach (the spot 200 units
past each portal, `Room3D_PrefetchRoom` takes a list), not only the door
record's; the procedural detail-grain textures survive room changes
instead of being generated per load (25 ms); `InstallRoomParse` logs its
phases (`[room3d] install phases`); for a walked stair the prefetch decodes
the HD background of every camera of the destination (the original cuts are
pairwise, so an arrival camera cannot be guessed reliably; the remembered
set holds 16). After these: east descent 121 ms, hall descent 94 ms, east
ascent 80 ms with the enemy skins cached and 200 ms on the first visit of
the upper room. That first-visit cost is the original loader's enemy phase
(`[entity] model` shows the EMD read and texture steps near 0 ms; the time
is the deferred `TmdProcessingCallback` building the Marni TMD objects with
the HD part replacement and curved subdivision). `RefineEntityTmd` now
caches its output by a hash of its input buffers and flags, so every part
(the player's twelve on each room load, each enemy type after its first
build) skips the two map-building passes: a repeat visit's enemy phase is
17 ms and a first visit's 103 ms (177 ms seam), the remaining cost being
the first refinement itself.

**Inventory on the stairs.** The reported broken item screen (panel half a
screen to the lower right, the fixed-camera room drawn behind it; the
pickup prompt showed the same) does not reproduce in the harness: the
inventory renders correctly mid-flight at 854x480 and at 1920x1080 with
SMAA, frame interpolation and widescreen, standing still and right after a
seam. Both symptoms are exactly what a "rebuild" screen-mode frame produces
under a menu (`ResetScreenAndRebuildSprites` re-centres the 2D origin and
redraws the room), so `main_loop` now treats any frame with the in-game
menu task alive (`MSF_MENU_ACTIVE`) as a menu frame regardless of the mode.
If it recurs, note the exact button sequence; see the harness notes below
for how to capture the screen inside a menu.

**Scale.** The rooms are not small: Chris is ~2900 units tall, doors ~3300,
ceilings have a median of 5400 (lowest 3300) across the 279 authored zones,
which is 1.9 character heights (a 2.7 m ceiling over a 1.8 m person is 1.5).
Scaling the meshes up 1.4-1.5x is not viable: collision, enemy paths, door
and camera zones are all in RDT units, so the drawn walls would move away
from the walls the player collides with. What makes rooms read large or
small is the follow camera, now configurable: `[Game] CameraDistance`
(boom, default 2400), `CameraHeight` (eye pivot, 2700) and `CameraFov`
(vertical degrees, 57). A longer boom, a lower eye and a narrower view make
the same rooms look bigger around the player. For the vertical dimension
there is an experiment, `[Game] RoomHeightScale` (percent, default 100):
at load every vertex of a non-walkable face keeps its first 600 units above
the walk floor under it (risers, skirting, furniture feet) and the rest is
multiplied, stopping short of any upper floor so a lower storey never pokes
through a gallery (`StretchRoomHeight`, on the prefetch thread before the
ray grid). Floors, stairs and the plan stay authored, so collision and
navigation are untouched; textures stretch with the walls and the shipped
lighting bake was computed for the authored shape, so this is a way to judge
the proportion in game, not a finished look.

**Harness.** `tools/play_scenario.py` honours `RE1_WINEPREFIX` (a copy of
`build/wine9-prefix`) so scenarios run beside a live play session;
`RE1_SCENARIO_DISPLAY="Width=1920;Height=1080;SMAA=1;..."` overrides the
scenario's `[Display]` keys. Scenario `inspect`/`capture` steps are addressed
to the scenario's start room unless they say `"current": true`; since the
seam now fires on the first tread, the stair scenarios use `current`. The
harness capture does not work inside a menu; screenshot the game window
(`import -window`) after `menu=1` appears in `re1_debug.log` instead.

## Seam warm-up, cinematic cutscene shots and prop-safe height (2026-10-30, afternoon)

**The hitch after a walked stair, taken apart.** With the destination's
mesh already staged, the cached east seam still cost 110 ms: the enemy
phase (meshes), 48 enemy sound banks reloaded from disk (17 ms), the
destination's HD background uploaded to the GPU although a modern room
never draws it (21 ms), and a whole tick spent in `init_room`'s
`set_player_animations_functions`, whose `Task_sleep(1)` yields to a door
animation task that a bypassed door never starts (28 ms on every
stage-change seam). The enemy phase itself was two costs: the curved
subdivision (`RefineEntityTmd`) of every part, and then, for most parts, an
HD replacement (`<RE1_HD_MODELS_DIR>/<stem>_<offset>.r1mesh`, up to 15k
vertices each) read and validated from disk and written over the refined
mesh just computed.

Fixes, all port-only:

- `EntityMesh_WarmRoom(stage, room, variant)` (TmdAnimation.cpp): a worker
  thread that `ModernStairs::PrefetchDestinations` starts once for every
  room behind a flight as soon as a door delivers the player into a stair
  room. It reads the destination RDT, scans its init script for `enemy_set`
  spawns (`EntityMesh_ScanInitScdEnemies`, opcode widths from
  `tools/mine_room_scd.py`), maps each id to its EMD (`EntityEmdPathFor`,
  the player's block), and for each TMD part either reads its `.r1mesh`
  into the replacement cache or converts the part with `PSXObject_Store` on
  the file's own header (an EMD's TMD chunk starts with its size, the
  parser's `0x41` magic is patched in like `CreateTmdObjectInternal` does;
  the TIM's pixel width is the UV divisor) and runs both refinement passes
  into the shared cache under a mutex. The room loader patches every
  textured primitive's palette and page words by the bank and page it
  assigns the model (`ProcessTmdTextures` mode 2; 6/10 for the first enemy
  model, 8/12 for the next, ...) and the parser's U base depends on the
  patched word against the bank it is handed, so the warm-up converts each
  part under every pair the loader can produce (banks 6..14, pages 7..16,
  parser bank = patch bank or the next) and refines only the distinct
  results, one or two per part. `[entity-warm] stage=.. room=..: N
  spawn(s), M model(s), P part(s), R refined, S replaced in .. ms`.
- Replacement meshes are parsed once (`LoadReplacementMesh`, by filename,
  missing files remembered) and a part that has one skips the refinement it
  would discard (unless `RE1_ENTITY_OBJ_EXPORT_DIR` wants the refined stage).
- `emsnd_load_slot` keeps a record whose file name is unchanged (the
  footstep, door and prop banks every room shares), so a seam reloads only
  the banks that differ: 17 ms -> 2 ms.
- The HD room background decoded at load is uploaded lazily
  (`MaterializePendingBackground`, on the first frame that draws the
  backdrop quad, which a modern room never does): 21 ms -> 1.5 ms.
- The `init_room` yield is skipped inside a bypassed door transition.
- `[roomtrans] timing` now prints `room=.. (snap=.. set=..)` and `[room] set
  timing` a `tickets=` phase; `[entity-mesh] refine miss key=.. offset=..
  bank=.. texref=..` traces a part the warm-up did not cover.

Measured with the harness (RE1_WINEPREFIX copy, 1280x720): east up second
visit 110 -> 28 ms seam, hall down 86 -> 45 ms, east down first visit 120
-> 77 ms, east up first visit 172 -> 87 ms, with no refinement miss at any
seam. The first-visit remainder is the enemy phase's other work (joints,
replacement install, textures: 50-68 ms) and the camera step.

**Cutscene camera: static cinematic shots.** The shoulder view that stood
in for a wide authored shot turned with every turn of the player's head
(its fallback aim was "where the player faces"), and the 16:9 crop of the
modern presentation cut the script's letterbox bars away. Now a wide shot
(same verdict as before, `CutsceneShoulder`) becomes one fixed camera per
cut: on the authored shot's line of sight, dollied in until the people in
it (the player, whoever the authored shot shows, the line's speaker) fill
`kCineShare` (48 %) of the frame, backed off to fit the group across the
frame, pulled out of walls (the authored angle first, then its neighbours
at +/-0.45 and +/-0.9 rad), a little above chest height with a 0.1 rad
tilt. It holds still for the cut; the aim pans at 5 %/tick only when the
aim leaves the middle 35 % of the frame or a subject leaves 88 % of it. Cuts
stay where the script put them, framed shots and close-ups stay authored.
The letterbox bars are drawn along the visible band of the crop
(`ModernPresentation_VisibleBand`), so they show in the replaced shots too.
`tests/cutscene_camera_test.cpp` covers subjects, aim, placement, the wall
stop and the hold; the opening was reviewed with a half-second capture of
the real new game (`scratchpad/opening_capture.py` pattern: title keys,
`story-command.txt` captures, Wine prefix copy).

**Cutscene camera: coverage and smoothness (2026-12-29).** Replaces parts of
the above. All in `src/game/ModernCamera.cpp`:

- *Which shots are replaced.* Besides wide ones, those that hide, crop or cut
  open somebody (`PoorShot`; `KnownPoorShot` names the ones that only go wrong
  after the cut). An authored shot of a conversation gives way after 5 s
  (`kEstablishTicks`). A reading's `[[camera_shot]]` stays until somebody's
  head leaves it (`ReadingOutgrown`, Tyrants only). A second
  `[[camera_shot]]` of the same camera is the one while somebody other than
  the player speaks (`ReverseShot`; Richard in 2:0D).
- *Where the new shot goes.* `PlaceCine` scores 13 angles, 3 pitches and 2
  distances by who is visible, whose head is cropped, whose face is shown,
  headless backs near the lens (`Looming`) and the side of the talk line. Each
  character is framed at their own height (`PersonHeight`: joint 1 is the head
  of the human rigs, 0 and 2 the pelvis; the Tyrants are 4100).
- *Conversations.* `CoverTalk` shows the group, then cuts to each speaker over
  the listener's shoulder, never crossing the line between them. `TalkScene`
  does the same where the script only holds the player in place (5:01).
- *Motion.* Moves follow a critically damped spring (`Ease`), a slow push-in,
  at least 1.5 s between recuts, and a 26-tick travel back to the follow camera
  when the way is clear. `ModernCameraView.h` gives rooms, actors, shadows and
  effects one shared half-way camera at 60 Hz; a cut is never blended.
- *Positions* come from `scaMatrixData.localMatrix`: `position` stays at the
  start of a scripted walk.

`RE1_CINE_LOG=file` writes the camera of every scripted tick,
`tools/check_cutscene_camera.py file` lists the shots with jerks, very short
shots and people out of frame, and `RE1_CINE_SHOTS=1` saves pictures of them.

**RoomHeightScale and props.** The stretch scaled every non-walkable
vertex, so a dining table top at waist height rose to chest height. The
mesh tags architecture (`Triangle::shell`) and groups props by `object`:
now only the shell stretches; a prop standing on its floor (bottom within
700 units) is left as authored, and one hanging or mounted higher (a
chandelier, a painting, a sconce) moves rigidly by the shell's rise at its
top, so it stays on its wall or ceiling without changing shape.

The "floor under it" lookup then bit: a door or a picture in a perimeter
wall, and a rail beside a flight, have no walk surface directly beneath
them in plan, so they measured from the room's lowest floor and the hall's
gallery doors, pictures and balustrade rose a storey (play-test reports
0001-0007 of 2026-10-30). The lookup now takes the nearest walk surface
within 350 units in plan (searching the neighbouring grid cells), and
failing that the nearest storey level by height (distinct walk-surface
heights 300 apart), never the lowest floor. Verified by replaying the
reports' own modern camera (`contact-view dx dy dz dist pitch`, the
harness op gained the pitch field for this) at scale 140.

## Stair clusters: one simulation across a walked stair (2026-10-30, evening)

The rooms at both ends of a walked stair now run together: the room behind
the flight is loaded beside the player's, its enemies exist, move and are
drawn the whole time, the seam crossing swaps which room is the player's
without reloading anything, and an enemy more than 800 units above or below
its target cannot attack it. The design, the engine's single-room
assumptions it works around and the verification are in
`docs/STAIR_CLUSTERS.md`; the code is `src/game/RoomCluster.cpp` with hooks
in RoomInit, DoorSystem, EntityCommon, CmdFunctions, RoomEvents and
ModernStairs.

## Bodies and the follow camera (2026-12-30)

- **See-through bodies.** An enemy between the lens and the player fades instead of
  filling the picture: `UpdateGhosts` in `ModernCamera.cpp` decides how much,
  `TmdRenderer.cpp` draws the body in two passes (depth only, then the picture) so
  its inner sides do not show. Parts around the lens itself are dropped until then.
- **Knocked down.** The view sinks with a player who lies on the floor
  (`UpdateDownDrop`); at standing height it looked over them.
- **Parts that ride on joints.** The original queues the Tyrant's heart and claws
  during its update, on the joints of the tick before. The port queues them with
  the body (`Tyrant_DrawFollowers`), on the blended pose, or they hang in the air.
- **Claw ribbon.** With the follow camera it fades towards its old end and the
  wrist. The fixed cameras keep the original's even sheet.
- **Original shots.** `InsideRoom` ends a fixed camera's line of sight at the floor
  when its target lies below ground; otherwise the shot is taken from under it.
- **The shot that is judged is the shot that is drawn.** When `InsideRoom` pulls
  the eye in, `UpdateCutscene` judges from the pulled eye. From behind the wall
  nobody was "seen" and the player passed for somebody elsewhere, so the whole
  talk with Barry in the 2F hall (7:03 camera 3) stayed in one shot that cut
  him at the waist. `CutOff` names that fault: two or more people, one of them
  only head and shoulders at the bottom of the letterbox.

**Nobody walks through the camera (2026-12-30).** A cinematic shot is never
placed within 900 units of anybody, and when somebody comes that near to the
lens the scene cuts at once (`BodyAtLens` in `ModernCamera.cpp`). Seen in the
dying scene of Barry, 5:02, where Chris walked through the shot.

**Cutscene doubles (2026-12-30).** `em102b`/`em102d` (Barry), `em102c`
(Rebecca) and `em102e` (Wesker) are the regular models byte for byte with other
animations, so `SkinnedEntity.cpp` (`kDoubles`) gives them the smooth, lip-synced
model. The dying Barry (`em102a`), Richard and Enrico have heads of their own,
rigged like the rest of the cast (`tools/remaster_characters.py`; judge a face
with `tools/preview_face_rig.py`). Forest and Kenneth are only ever corpses and
never speak. A model without a jaw is still followed by the camera when it
speaks (`LipSync::Candidate::still`).

## Close combat (2026-12-31)

With the modern camera the fight is closer to Resident Evil 4. The classic view
keeps every original rule.

- **Quick knife** (`ModernMelee`): F, or LB / L1, slashes with any weapon in the
  hand, and the gun is back after it. The knife need not be carried. A press is
  kept for two thirds of a second, so it follows a shot. The slash turns to the
  nearest enemy in front, steps in, and hits only while the blade is across the
  front (frames 6-10) and near a body part. Low for what lies or crawls.
  `[Input] QuickKnife=0` turns it off, `QuickKnifeKey` is the key.
- **Stagger, throw, finish**: the first slash stops a zombie (once in 5 s each),
  a slash on a reeling one does double and throws it down, to the side with more
  room and not through the player. Lying, it takes 2x of the knife's base.
- **Grip**: the knife button stabs a zombie that holds the player and it lets go
  at once; again after 12 s. Shaking loose works as before.
- **Every round counts**: bullets and the knife wound ordinary enemies during a
  hit reaction; the original dropped those hits. Bosses keep their own rules.
- **Heads**: dog, hunter and chimera take 1.6x there, zombies 2.2x as before. A
  handgun round that kills through the head bursts it one time in three.
- **Shotgun**: a blast wounds each enemy once, less if only one or two of its
  three pellets land, and a pellet on the head is preferred.
- **Noise**: standing and wandering zombies within 14000 units of a gunshot on
  the same floor come for it. Those a script holds, or that eat, do not.
- The end of a zombie's grip no longer spins the player to face away for a moment
  (`TurnRootWithHeading`, `TurnPose`).

Checked in play with `side`, `struggle` and `rig` of `docs/PLAY_SESSION.md` and
in `tests/hit_reaction_test.cpp`.

## Enemy AI (2027-01-01)

Senses, turns, new zombies, dogs and hunters, and what makes them fair:
[ENEMY_AI.md](ENEMY_AI.md). The classic view keeps the original AI.

## How a zombie dies

The original death animation leads (`ModernPose.cpp`, `Ragdoll`): the knees give,
the hands come down, the body drops. Physics only adds to it:

- the round pushes the struck part and its neighbours; the feet stay planted;
- walls stop the body and each joint finds its own floor, so it lies over steps;
- it swings up to 30 degrees aside over its knees as it drops, so no two fall alike;
- once the animation has ended and the hips are down, it goes limp and comes to rest.

Only zombies have this. Other enemies keep their original death. `RE1_RAGDOLL=0`
shows the plain animation. `tests/modern_pose_test.cpp` covers the rules; film one
with the `body <distance> <slot>` step of `docs/PLAY_SESSION.md`.
