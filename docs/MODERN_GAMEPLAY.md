# Modern aiming and walkable stairs — implementation in progress

Work branch: `feature/modern-gameplay`, based on camera commit `6b2b1ff`.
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
- ModernStairs loads separate `.stairs` navigation sidecars, replaces collision
  inside their finite corridors, blocks exits from elevated corridor edges,
  and invokes original room transitions at portals approached by movement.
  Its own transition record bypasses the stair movie. Ladders and elevators
  continue through the original paths.
- Only main-hall navigation profiles are authored so far. These are private
  fixtures, also saved in `tests/fixtures/modern-gameplay`, not installed game
  data or a complete/default staircase rollout.
- No completion claim; both features remain in development.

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

## Next audits

- Verify model-space units/index layout, posed mesh intersection, actual muzzle
  offset and continuous pose alignment in the running game.
- Audit flame/grenade/rocket damage paths (some spawn effects rather than call
  apply_weapon_damage directly), shotgun spread and correct head/leg reactions.
- Projectile trajectories must be captured at launch; reusing the camera ray
  when their effect later calls damage would retarget an in-flight projectile.
- Derive and deliver all remaining walk surfaces/transition profiles against
  frozen Room3D meshes, including return-mansion stage variants and laboratory
  stairs. Test both characters, both directions and landing behavior.
- Verify precise misses/head hits, continuous pitch alignment, moving targets,
  all firearm families, menus/scripted camera handoff and classic-mode fallback.
