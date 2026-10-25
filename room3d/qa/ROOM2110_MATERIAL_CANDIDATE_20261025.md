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
source camera is not stretched along the whole corridor. The old camera-2
plaster exemplar was removed because it overrode the 4K map, and three round
fittings were raised from 10 to 16 segments after the first audit.

Final paired offline export: ROOM2110 and ROOM7110 each have 5,790 triangles,
11,348 vertices and 15 audited objects. Both door leaves have 100% source-art
coverage. The mirror leaf has 31%. Both no-render gates report zero hard
geometry, paint or loader findings and 30 open visual/orbit blockers each.
The whole-room gates correctly remain failed because those views were not
reviewed. Both TOML readings load, the return copy is synchronized, all five
library maps are 4096 × 4096, 199 reading/quality tests pass, and the
platform-boundary and `git diff --check` checks pass.

Open gates: source-fit and orbit views; native Chris/Jill traversal, lighting
and performance; merge against current main and install with `.r1p` preview
companions. The source's blood
smear and runner spots are not yet on the static surfaces, and the mirror's
ornate arched frame and ceiling recess need close visual review. This is a
private candidate, not a room sign-off.
