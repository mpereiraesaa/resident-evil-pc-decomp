# Room proportions

The 1997 rooms were built for fixed cameras standing outside the walls. Seen
from behind the player they are boxes: with a person of 1.75 m (2900 units, so
1657 units to the metre) some corridors have 1.03 m of free width, many have
1.3 to 1.7 m, and the original collision lets arms reach through walls. Doors
(2.0 to 2.6 m) and ceilings (3.26 m median) were already believable, so only
the plan is changed, never the height.

## How it works

`tools/room_space.py` solves one smooth plan-view displacement per room:

- every straight run of wall gets one outward push, so walls stay straight:
  half of what is missing to `target` (2.5 m), at least `clearance` (room for
  arms) and at most `most`; it never uses up the partition to the next passage;
- doors and furniture are stiff: they keep their shape and go with the wall
  they stand at. Pillars keep their thickness; treads never slide along a
  flight; a piece that really touches two opposite walls widens with them;
- `tools/room3d_space.cpp` moves the packed mesh, its door boxes and its lights
  by that field and bakes the light again.

The field is written beside the room as `roomSRRV.space`. At room load the game
(`src/game/RoomSpace.h`, `ModernLayout.cpp`) moves by the same field:

- the solid faces of the collision records, keeping `kArmRoom` off the wall;
- action and item zones, which only grow, so every trigger still works;
- the enemies' walk zones: outer edges grow, edges shared by neighbours stay
  equal, because the original finds neighbours by equal coordinates;
- wall-mounted room objects, items and room effects, when drawn. Objects that
  can be pushed stay in their original coordinates.

Scripts, arrivals and enemies keep the original coordinates: the floor only
grows around them. Without a `.space` file nothing changes, and one is only
used when it lies in the same folder as the packed room that is drawn.

### What does not move

- A crate or statue the player pushes keeps its original coordinates and stops at
  the original walls, so every push puzzle has its 1997 solution.
- The collision of a ladder stays with the ladder it belongs to.
- Camera switch areas are tested against the player's original position, because
  room scripts ask which camera is active.
- Walls a script moves during play (`boundary_set`) go through the same field.

### Uneven rock

The caves have a `[relief]` in their reading (`tools/room3d_relief.py`): the
rock is cut into small faces and moved, up to 90 units into the room at body
height, less than the clearance every wall gets. The solver needs straight
walls, so these rooms keep the field solved from their flat ones
(`keep_field = true` in `room3d/space.toml`). To solve one again, take
`[relief]` out, build and install, solve, and put it back.

## Use

Settings and per-room exceptions: `room3d/space.toml`.

```
P=build/room3d-tools-venv/bin/python
$P tools/room_space.py build              # all rooms, about 6 min; or name rooms: 1050
$P tools/room_space.py check              # collision against the moved walls
$P tools/room_space.py shapes             # furniture that lost its shape
RE1_ROOMS=build/room-space python3 tools/play_scenario.py S.json OUT 1 05   # before installing
$P tools/room_space.py install            # game closed
```

`install` deletes the built copies (`--keep` keeps them) and keeps the authored
rooms in `assets/room3d-original`; the build always
starts from those, so it can be repeated. `tools/room.py` compares with and
installs to the authored room, then widens it again.

A room pair drawn as one model with different origins (1:01-2:01) takes one field:
`same_as` and `shift` in `space.toml`.

`check` also fails a push puzzle whose object can no longer travel as far as in
the original; those rooms get an exception in `space.toml`. It reports floor that could be reached before and cannot now. What is left
in its list is strips behind furniture; confirm a new entry in the game.

Long carpets would bend with the field. List them, border included, as `carpets`
in the room's table of `room3d/space.toml` and their edges move as straight lines;
four more numbers say where the box goes. After changing only that file, run
`room_space.py build`, `check` and `install`: `room.py install` sees no change.
