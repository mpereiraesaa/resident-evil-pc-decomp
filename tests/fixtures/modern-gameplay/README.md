# Modern gameplay development fixtures

These files are route hints and input scenarios, not an installable room mod.
Generate mesh-bound profiles for the current room exports with
`tools/build_stair_navigation_mod.py --assets /path/assets/USA --meshes /path/rooms
--out /path/fresh-navigation-mod`. This fits floor heights, checks all 28 original
bindings, validates destination landings and emits V3 source/destination revision
checks. Significant layout changes can still require updated route hints.
See `docs/MODERN_GAMEPLAY.md` for runtime evidence and remaining verification.
Their coordinates are engine world coordinates: negative Y is upstairs in the
lower room, positive Y downstairs in the upper room. They do not change meshes.

Copy the generated sidecar beside its matching OBJ before starting a fresh run. For a
connected-room scenario, put both room asset directories under a private
fixture root and set `RE1_TEST_CONNECTED_FIXTURES` to that root. The harness
copies those assets before launch into its own output mod tree, with distinct
material texture filenames to preserve each room’s art. Never use a live installation
as the output directory or share a prefix with another game/agent.

Example from the gameplay worktree (supply your own frozen mesh and asset paths):

```sh
python3 tools/check_modern_gameplay_runtime.py \
  --exe build/windows-cross/residentevil.exe \
  --assets /path/to/assets \
  --mesh /path/to/frozen/room1010.obj \
  --out build/aim-body-new-run \
  --scenario tests/fixtures/modern-gameplay/scenarios/aim-body-open.json \
  --prefix build/wine-aim
```

`--character jill` exercises Jill's original RDT and character/weapon models.
The same frozen visual room mesh may be supplied for this comparison. Stairs
scenarios need `--room 06 --stage 1` (up) or `--room 03 --stage 2` (down), the
corresponding mesh and connected fixtures. Every run requires a fresh output.

Scenario timing is in real seconds; movement ticks can vary under Wine. The
rail scenario may complete ascent before turning, then test the upper room's
stair edge. Inspect recorded room/position values, not scenario names alone.

Explicit test commands are gated by `RE1_GAMEPLAY_TEST_FILE`:

- `control`: stop introductory event scripts and return the actor to idle.
- `freeze 1` / `freeze 0`: suspend/resume enemy updates. Frozen targets retain
  their actual posed renderer geometry, health and original damage callbacks.
- `player x y z heading`: set the actor fixture and clear its animation frame.
- `enemy index x y z`: reposition an existing loaded actor.
- `equip id`: load an original weapon animation and give 50 rounds; accepts
  normal ids 1..10 and bonus weapons 111 (Ingram)/112 (Minimi).
- `aim yaw pitch`: set camera angles in radians; this does not turn the actor.
- `turn heading`: drive normal tank-turn input toward a 12-bit heading and
  acknowledge completion. The animation controller performs the turn; the hook
  does not assign the character angle.
- `launch-turn yaw pitch`: on the next projectile launch, change camera angles
  and force aim release for the remainder of the run. This fixture checks that
  an already launched effect does not read a new camera direction for damage.
- `door slot`: invoke the existing original door handler for a comparison run;
  walkable stairs follow the modern camera, so compare original stair
  transitions with the fixed camera.
- `target index distance height`: put an existing actor on the current camera
  ray, at the requested ray distance and hit height above its origin. This is
  artificial placement and can raise the actor above the floor.
- `inspect` / `capture`: log state / save a numbered PPM frame.

Walking and firing are driven through the existing file input hook, using the
normal production gameplay paths. A successful harness exit only proves the
scenario commands completed and the mesh loaded. Health/ammo/shot/transition
logs and captured frames provide the separate gameplay evidence. Frozen targets
do not verify chase, animation reactions or enemy attack behavior.

Generate all 28 original bindings against the current **frozen** room exports
into a fresh standalone navigation mod:

```sh
python3 tools/build_stair_navigation_mod.py --assets /path/to/assets/USA \
  --meshes /path/to/room-mod --out /path/to/fresh-navigation-mod
```

Enable that navigation directory alongside its matching room mod in `[Assets]
Mods`, then set `[Game] ModernCamera=1`. Restart after changing installed room
exports. The manifest records source/destination mesh identities; an outdated
profile retains the original stair interaction. Significant layout changes
can require updated route hints. `export_stair_navigation.py` is the legacy
binding/hint exporter, not the mesh-adapted delivery path.

`room-source 1` / `room-source 0` switches the existing flat geometry diagnostic
view on/off. `inspect` also logs actual camera coordinates and shell/all-mesh
visibility rays toward the player's eye/chest. `stairs-camera-artwork.json`
compares the same west-stair view with and without projected artwork; use
stage 2 room 01, Jill, and the connected frozen fixture set.

`--camera fixed` exercises the original aiming path; the default is modern.
`stage-variant` explicitly sets the original return-mansion flag for debug-jump
fixtures. It uses the engine's MSB-numbered flag accessor. `launch-turn` also
supports the captured shotgun blast, as well as travelling projectiles.

Runtime policy: at most two tests from this worktree and four games on the host.
`RE1_TEST_GPU=nvidia` requests PRIME offload; `software` requests llvmpipe.
The harness records the requested mode; verify actual adapter/residency too.


`aim-camera-transition.json` verifies the dedicated shoulder view with normal
X/C inputs for Chris or Jill in ROOM1010. It captures exploration, aim entry,
settled aim, a handgun hit, release, quick taps and return from inventory.
Run with `RE1_MODERN_CAMERA_TRACE=1` to log blended framing values. Verify the
recorded health/ammo and pictures; scenario completion alone is insufficient.

`aim-camera-landings.json` checks stationary camera framing at both ROOM3010
lower landings. Use the private drained-state assets for visual review and
`RE1_QA=1` to suppress room events. Its `player` commands are test setup, not
ladder traversal evidence. The actual up/down ladder verification used normal
movement without runtime position edits.
