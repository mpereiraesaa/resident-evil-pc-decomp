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
- `fight SLOT TICKS` is the raw step, slot -1 = nearest; `play_session.py fight N` adds the -1.
- `hardy 1` keeps the player's health up, for watching enemies. `limbs 1` counts
  joints past a wall or furniture (`limbs` in the state).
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

## Checking cutscene cameras

Start the session with `RE1_CINE_LOG=/path/log.txt RE1_CINE_SHOTS=1`, play the
scene, then run `python3 tools/check_cutscene_camera.py /path/log.txt`. It lists
every shot and flags jerks, very short shots and people out of frame. Look at
the pictures too: a flag can be a shot that is about something else, and a
clean list does not prove a good shot. Delete the `.ppm` pictures afterwards.

## Finding a memory overwrite

`RE1_WATCH=<hex address>` (Windows build) sets a hardware write breakpoint on a
global; every change is logged to `crash.log` with the writing instruction and
the return addresses. Addresses: `i686-w64-mingw32-nm residentevil.exe`.
This found opcode `0x4E` writing past the effect pool into the player entity.
