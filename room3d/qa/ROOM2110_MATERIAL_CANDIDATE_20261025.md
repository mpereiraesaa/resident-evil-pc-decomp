# ROOM2110 / ROOM7110 terrace-passage material candidate

Private branch: `room3d/codex-2110-material`. No main merge or play-folder install.

Source reviewed: the three Stage 2 HD backgrounds (`RC2110`–`RC2112`), the
original passage reading, and the matching return reading. Camera 0 shows
cream plaster, a nearly black lower wall, a blue-grey runner, a mirror shelf
with a blue vase, and a two-shade brass wall lamp. Cameras 1 and 2 show the
second door, age marks in the plaster, blood on the wall and runner, dark
floorboards at the runner edge, and a dark framed ceiling recess.

The pair now uses existing 4096 px library materials for plaster, ceiling,
floorboards, runner, and wood/paneling. The lower-wall panels have shallow
physical relief; the wall lamps use the source's paired glass shades. Both
doors have art leaves, with the edge-on south leaf borrowing the clear north
leaf. The runner uses a repeatable blue-grey material so a blood mark from one
source camera is not stretched along the whole corridor.

Pre-export checks: both TOML readings load, the return copy is synchronized,
all five library maps are 4096 × 4096, 199 reading/quality tests pass,
platform boundary and `git diff --check` pass.

Open gates: paired mesh/export and no-render audit; source-fit and orbit views;
native Chris/Jill traversal, lighting and performance. The source's blood
smear and runner spots are not yet on the static surfaces, and the mirror's
ornate arched frame and ceiling recess need close visual review. This is a
private candidate, not a room sign-off.
