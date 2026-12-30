# Stair clusters: rooms joined by a walked stair run as one simulation

Status: design accepted 2026-10-30, implementation in progress (see the
"Stages" list at the end for what is done).

## The problem

A walked stair (`docs/MODERN_GAMEPLAY.md`, "Stair traps, flight ownership and
the seam frame") joins two original rooms visually: both rooms draw the same
physical model, the player walks a flight on the mesh, and the seam in the
middle of the flight is a door transition with no animation. Everything else
about the two rooms stayed original: one room at a time exists. `room_set`
(RoomInit.cpp) rebuilds the enemy list from the destination's init script, so
the 2F zombies stop existing when the player crosses to 1F and come back from
a snapshot (`BuildEnemySnap`, DoorSystem.cpp) on return. From the landing the
player watches the other floor's enemies pop in and out. And because the
player on a flight is still inside one room's simulation, a 1F zombie at the
foot of the stairs attacks a player standing two metres above it (the attack
range `checkAngularViewAndDistance` is 2D).

## What "one simulation" has to mean here

The engine's room layer is single-room by construction. Everything below
reads globals that `LoadRoomRdt`/`room_set` fill from the current RDT:

| Concern | Global state | Readers |
|---|---|---|
| Room record | `g_RdtPointer` (RDT in `g_DataBuffer`) | collision (`boundaries`), NPC paths (`walk_zones`), cameras, lights, sprites, item/omodel tables |
| Scripts | `g_RoomInitScd`, `g_RoomScdOpcodes`, `g_RoomEventScripts`, `g_ScdEventTable[8]` | `run_command_functions` each tick, `room_events_check` |
| Doors and zones | `g_RoomActionTable[24 x 12]`, `g_RoomActionTail` | `room_check_actions`, `door_try_enter`, ModernStairs portals |
| Enemies | `g_EnemiesList[30]`, `g_enemy_count`, hit data in `g_entityDataBlock` | `update_entities`, the render loop, scripts (`enemy_pos_set` by slot), weapons, hit reactions |
| Room objects | `g_omodel_table[14]`, `g_item_model_table[8]` | `update_room_objects`, `render_room_objects`, pickups |
| Identity | `g_stageId`, `g_roomId`, `g_roomCameraId` | sounds, BGM, special-case rooms, save data |

Two rooms cannot share these at once, but they can take turns: each room keeps
its own copy of this state, and the tick runs each room's share of the work
with that room's state installed. That is the design.

## Design

**Cluster.** When a door delivers the player into a room whose stair profile
names destinations (`destination` lines in `.stairs`), the cluster is that room
(the *primary*) plus every destination (*secondary* rooms). A cluster has at
most 3 rooms (the hall: 1F hall + 2F gallery; the east wing: 1F corridor + 2F
corridor).

**Room slot.** `RoomCluster` (new, `src/game/RoomCluster.cpp`) keeps a
`RoomSlot` per room in the cluster:

- its RDT, loaded into the slot's own arena (the primary keeps `g_DataBuffer`;
  each secondary gets a 1 MB static arena for its RDT and its enemies' EMDs),
  with pointers resolved exactly as `LoadRoomRdt` does;
- its script pointers, its action table (24 x 12 + tail), its omodel/item
  tables, its event table (8 entries);
- its enemy range: a room's scripts address entity slots 0-15 of their
  own, so the foreign room's entities live at 16-29 and `g_scdEnemyBase`
  (installed with the slot's context) is added to every slot operand
  (`enemy_set`, `enemy_pos_set`, `enemy_prop_set`, `enemy_flags_get`,
  `sfx_3d_play`); the list stays one list, so weapons, aim, hit reactions
  and the render loop see every enemy without change;
- its vertical frame: `yOffset`, the `seam` value from the profile (the
  secondary's coordinates = primary's + offset for the pair 1060/2030, 6800);
- its identity (`stage`, `room`, `variant`).

**Frames and context.** Every coordinate in the engine is kept in the
player's room's frame. Around a foreign enemy's update
(`RoomCluster_BeginEntity`/`EndEntity`, called from `update_entities`) that
room's RDT and ids are installed and the entity and the player are shifted
by the frame difference, so its collision, walk zones, reach and
above/below tests are its own; both shifts are undone after. A full context
(scripts, action table, object and item tables, event table, camera zones,
arena pointer) is only installed when the player's room changes.

**Secondary init.** A secondary room's init script runs once, when the
cluster forms, in *quiet* mode: only the opcodes that build state are
honoured (`door_set`, `room_action_set`, `item_model_set`, `omodel_set`,
`enemy_set`, `enemy_pos_set`, `model_flag_set`, the `if`/`else`/`bit_test`
family that gates them). Cuts, BGM, voices, events, messages and effects are
skipped: the room is not being entered, it is being made present. Its
enemies load their EMDs into the slot's arena; the texture banks continue
from where the primary's stopped.

**Tick.** Only the player's room runs its per-frame script, events, door
and zone probes and room objects: the two rooms share one footprint, so a
foreign room's zone tests against the player would fire from the wrong
floor. A foreign room's enemies run their AI every tick (under their room,
above); its script runs again when it becomes the player's room.

**The player's room.** Crossing a portal plane (`ModernStairs_Update`) calls
`RoomCluster_SwitchPlayer`: every coordinate shifts by the seam, the other
room's context is installed, its sound banks, backgrounds, camera zones and
BGM are set up as `room_set` would, the stair profile reloads for the new
room and the camera continues. Nothing is reloaded, no entity is
destroyed. The door transition remains the fallback for a destination
that did not load.

**Reach.** `checkAngularViewAndDistance` (EntityCommon.cpp), the gate every
enemy's attack and chase decisions pass through, refuses a target more than
800 units above or below the entity in modern mode. A zombie at the foot of
the flight no longer bites or vomits on a player half-way up. (The original's
own `ENTITY_STATUS_PLAYER_ABOVE/BELOW` bits already note the difference; they
just never gated the attack.)

That gate only covers the enemies that call it (zombies, Chimeras). Since
2026-12-29 `RoomCluster_OtherFloor` covers everything in a cluster: sight is
blocked beyond 800 units of height, and beyond 2000 `RoomCluster_EndEntity`
undoes whatever an enemy's update did to the player, for every species. Splash
effects, the knife and the flame use the same test. Found with a 2F hunter that
clawed Jill through the ceiling of 6:0B.

**Leaving.** A normal door out of any cluster room: `BuildEnemySnap` runs for
every slot under its context (so both floors' zombies are remembered), the
secondary arenas are released, and the door transition proceeds as before.
Saving is unchanged: the save stores flags, not entities.

**Collision and paths.** Each enemy moves against its own room's boundaries
and walk zones (its slot's context is installed while it updates); the
player moves against their slot's boundaries plus the ModernStairs ramps as
today. An enemy after the player leaves them for the stairs (next section).

**Enemies on the stairs.** Zombies, dogs and hunters that have seen the player
within the last 20 s follow over the flight (`PlanRide`, `Ride`). The route is
found on the profile's ramps (`src/game/StairRoute.h`). On the way, the enemy's
own AI walks towards a substitute target, a point ahead on the route too far off
to attack; on a ramp its floor is the step under it, so near the player it turns,
bites and claws as on the flat. It goes back to its room's boundaries once they
leave it a free way to the player. Followers queue instead of overlapping. An
enemy on another floor that has not seen the player is shown a far-away one.
Leaving by a door puts an enemy that is away back where it left its own room.

**Rooms with different origins.** The seam line is `seam slot dy`, or
`seam slot dy shifted x z` (1:01-2:01, 5:03-5:05), or `seam slot dy turned x z` for a
room drawn half a turn round (no room needs it: both pairs once believed turned are
one straight flight; check the door records and the original pictures first). `StairFrame.h` holds the change of
coordinates; it is applied to the player, enemies, camera and loose effects. The
shared model of such a pair is made by a `[join]` table in both readings
(`tools/room3d_join.py`), and `same_as`/`shift` in `room3d/space.toml` gives both
the same widening. Where one storey has something behind a wall of the other (5:03's
walkway beside the flight), `held` in `space.toml` keeps that wall and the opposite one
gives all the room.

**What stays single-room.** Cameras and camera zones (the follow camera is
free; scripted cuts use the player's room), the BGM/sound rows (the player's
room's row; the stair pairs share their enemy banks), the Room3D mesh and
light rig (one physical model for the cluster; the secondary's entities are
lit by the primary's rig), and the stair profiles themselves.

## Stages

1. Vertical reach gate in `checkAngularViewAndDistance`: done.
2. `RoomCluster` (src/game/RoomCluster.cpp, hooks in RoomInit, DoorSystem,
   EntityCommon, CmdFunctions, RoomEvents, ModernStairs): done. Pitfall met:
   a freshly read RDT's boundary groups are counts until
   `Room_SetupCollisionCallbacks` turns them into pointers; a foreign enemy's
   line-of-sight test read address 5 before that call was added.
3. Harness (2026-10-30, `tests/fixtures/modern-gameplay/scenarios/cluster-east.json`, `cluster-hall.json`):
   east wing 2F->1F with three 2F zombies and the 1F zombie all present and
   moving through the crossing (`[gameplay-test] enemy slot=..` lines), main
   hall 2F->1F->2F with the hall's two NPCs present throughout; one
   `[room] set timing` per run (the scenario's own jump), none at a seam.
   Still to review in play: the foreign floor's enemies drawn from the
   landing, the sound banks after a crossing, scripted spawns in the room
   the player is in.
4. Open: retire the seam-time warm-up and prefetch for cluster seams (they
   still serve the door fallback); door objects of the foreign room are not
   drawn until it becomes the player's room; enemy death events trigger in
   the player's room's event table.
5. Enemies on the stairs (2026-12-29): done for zombies, dogs and hunters;
   zombies seen in play going both ways, a hunter going up and shot on the steps. No
   dog is ever placed in a stair room.
6. 1:01-2:01 (6:01, 7:01) joined 2026-12-29
   (`tests/fixtures/modern-gameplay/scenarios/west-stair-up-down.json`). 5:03-5:05 in the
   laboratory joined 2026-12-30 (`stairs-lab-up`, `stairs-lab-down`): every walked
   stair of the game is now one simulation.
7. By design: a room with a scene waiting (`ScdStoryPending`) is entered by a
   normal load, so the hall is not joined during those moments.

## Rules learned in play (2026-12-29)

- Joints change frame with their body (`MoveJoints`). A landing or falling
  enemy pivots about a joint's last drawn place; left in the other frame it
  drifted a whole room shift per leap, off the map.
- An enemy beside the player on the same height is never "on the way". What an
  enemy on the way does to the player is undone, so one that switched in the
  middle of a bite never released its hold (soft lock). Distance alone does not
  decide it: a zombie at the foot can bite a player two steps up, so whoever holds
  the player (`s_holder`) skips the routing until it lets go (2026-12-30).
- An enemy's shadow and blood pool are queued in its own frame and moved back with
  it (`FadeSpr_Move`); a pool of a hunter killed on a step hung in the air.
- Leaving the first or last step sideways puts the player on the room's floor.
- The room model is the player's for the whole tick: `LoadRoomMesh` never loads
  while a foreign enemy updates. It reloaded both rooms every tick once the
  follow camera was off, and a death ran at 8 fps.
- `ResolveEntityScaCollision` skips bodies further apart than their radii: the
  original's squared distance overflows past 46340 units.
- `ShellClear` eases a player shoved part-way into a wall back out.
- After touching any of this run `stairs-east-down` (2:07) and
  `west-stair-up-down` (1:01, 6:01) several times, and the trap scanner.

## The drawn flight (2026-12-30)

A `[[stair]]` in a reading draws its rails itself: `rails = [{ side = "west" }]`.
`stair_rail` (`tools/room3d_handmade.py`) lays one piece along the line of the
tread noses, from newel to newel, so no tread cuts into it, and flights that
run on in the same direction and width share one rail. Before, every flight
had its own, shortened at both ends: that was the gap near the lower posts.

| Key | Where | Meaning |
|---|---|---|
| `nosing` | stair | how far each tread's lip stands over its riser |
| `rod` | stair | material of the brass bar that holds the carpet in the corner |
| `foot`, `head` | rail | how far inside the flight the newels stand (negative: outside) |
| `inset` | rail | distance from the flight's side |
| `newels`, `height`, `spacing`, `baluster`, `string_material` | rail | as named |
| `rail = true` | raked `wall_band` | a moulded cap along the band's slope |

`string_height` of a flight with `string = true` must be more than its riser
height, or the noses stand out over the board. The walkable ramp in
`room3d/stairs/*.stairs` follows the drawn flight: the hall's central stair is
one ramp now. `tests/test_room3d_stair_rail.py` covers the line, the chaining
and the keys.
