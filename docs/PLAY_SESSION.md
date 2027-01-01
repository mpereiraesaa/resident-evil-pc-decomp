# Playing the game from the command line

`tools/play_session.py` runs the real game in `build/play-session` (own saves)
and plays it through the pad: `src/game/PlayBot.cpp` (`RE1_PLAYBOT`) presses the
buttons and reports the state. Enemies, events, doors and menus are the normal
ones. On 2026-12-29 Jill's game was played to both the Barry-lost and the best
ending, through the credits, the result, the Special Key, the save and into the
second run. It was played in saved segments, using `kill` for ordinary enemies;
the bosses were fought.

## Rules worth knowing

- The game runs in real time between commands. `do "a" "b"` queues steps in one go.
- `aim SLOT TICKS` keeps the weapon on an enemy without a shot.
- `fight SLOT TICKS` is the raw step, slot -1 = nearest; `play_session.py fight N` adds the -1.
- `flag <bank> <bit> <0/1>` sets one story flag (bank 0 `g_ScenarioFlags`, 1
  `g_ScenarioFlags2`, 2 door locks, 3 dead enemies, 7 items still lying there; bits numbered as in the room
  scripts), to film a scene no save leads to. A room reads most of them as it
  loads, so set them in the room before it. In the scripts `bit_op .. 00` sets a bit and `bit_test .. 00`
  asks for a set one.
- `room <stage 1-7> <room, decimal>` changes room as the debug menu does and
  enters by a door the game itself uses there; with `flag` it reaches any scene
  without walking. A scene that starts at one door, or whose script places the
  player, needs `room <stage> <room> <x> <z> <angle>`: the arrival out of the
  door record that leads there (`tools/dump_init_doors.py` on the room before).
- `RE1_PLAY_SIZE=1920x1080` before `start` sets the window; the usual one is 960x540.
- For fights: `give`, `equip`, `near`, `knife <ticks>`, `revive`, `side <distance>`
  (films the player and the nearest enemy from the clearest side, `body <distance> <slot>`
  one enemy alone, dead or alive; aim before it,
  the aim follows the camera), `struggle 0` (steps go on while held) and `rig`
  (joint positions). All are listed at the top of `src/game/PlayBot.cpp`.
- `hide <distance>` stands at the nearest place no enemy can see; `minds` in the state says
  what each one is doing (calm, notice, hunt, search) and where it believes the player is.
- `hardy 1` keeps the player's health up, for watching enemies. `limbs 1` counts
  joints past a wall or furniture (`limbs` in the state).
- `look X Y Z [BACK]` holds the camera at the player's shoulder (BACK units behind it) and turns
  it to a point of the room, for pictures of one thing; `look 0 0 0` lets go.
- `kill` / `autokill 1` skip bosses. `route` uses save slots 97 and 98 as scratch.
- Do not save inside a cutscene: running events are not stored.
- The self-destruct clock is not stored either (as in the original): a save made
  after the battery goes into the lift loads without a clock.
- Dialogue: `talk` presses confirm and can answer a question again; for
  questions use `use N --press`, wait, then `yes` or `no` once.

## Best ending (Jill)

1. 7:0C after Yawn: down the hole (zone 3), accept Barry's rope, wait about 600
   ticks for his return (flag 1:25).
2. 3:08: "Will you go with him?" yes, "go first?" no (1:58, 1:59, 1:5B, 1:5D).
3. Free Chris; 5:14 arms the self-destruct when Barry lives (0:2B).
4. 3:03: use the flare in the open. The launcher drops after 1800 ticks, or as
   soon as the Tyrant is under 201 health (four explosive rounds); only the
   rocket kills him. `python3 tools/play_scenarios/final_tyrant.py` plays the fight;
   carry five herbs and a full bazooka.

## Chris

Follow Jill's route with Rebecca's scenes; the differences that cost time:

- 5:0F comes before 5:11: switch the generator on, then the lift power.
- 5:07 crates, with the steps at z 4600: crate 0 to x 20000, z 6900; crate 1 to
  z 10700; crate 0 to x 17300; crate 1 to x 17300; steps to x 17600, z 8860. Climb,
  face the duct (about 1790) and enter.
- 5:12 opens with the three passcodes at 5:08.
- 3:03 is the same fight; the rocket changes the room to 3:11 for the blast, which
  is drawn with the heliport's own files (`ModernLayout_FileRoom`).

## Checking cutscene cameras

Start the session with `RE1_CINE_LOG=/path/log.txt RE1_CINE_SHOTS=1`, play the
scene, then run `python3 tools/check_cutscene_camera.py /path/log.txt`. It lists
every shot and flags jerks, very short shots and people out of frame. Look at
the pictures too: a flag can be a shot that is about something else, and a
clean list does not prove a good shot. Delete the `.ppm` pictures afterwards.

## Filming

- `RE1_PLAY_SMOOTH=1` before `start` turns on VSync and frame interpolation (60 pictures a second).
- `film TICKS fx fy fz tx ty tz fx2 fy2 fz2 tx2 ty2 tz2 [focal] [follow]` glides a camera of its
  own from the first eye and target to the second (30 ticks a second) while the next steps run,
  also over a cutscene. `film 0` gives the view back. Walls do not stop it.
- `follow`: 0 = room coordinates; 1 = beside the player (forward, down, right), turning with
  them; 2 = the same with the heading they had at the start; 3 and
  up = like 1, beside the enemy in slot `follow` - 3. `focal` 200 is wide, 330 suits faces.
- `fight SLOT TICKS JOINT` aims at that joint; 2 aims at the head of a humanoid, above its neck joint.
- `tools/build-kits/teaser-kit/tools/film_takes.py` records scripted takes of the window and its sound.
- Hold aim first (`press 100 10`) near anything that can be examined, or the shot opens its message.

## Finding a memory overwrite

`RE1_WATCH=<hex address>` (Windows build) sets a hardware write breakpoint on a
global; every change is logged to `crash.log` with the writing instruction and
the return addresses. Addresses: `i686-w64-mingw32-nm residentevil.exe`.
This found opcode `0x4E` writing past the effect pool into the player entity.
