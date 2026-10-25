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

Initial material-only paired offline export: ROOM2110 and ROOM7110 each had 5,790 triangles,
11,348 vertices and 15 audited objects. Both door leaves have 100% source-art
coverage. The original mirror leaf had 31% coverage and painted an unrelated
green floral patch; the arched recess trial below replaces it. Both initial no-render gates report zero hard
geometry, paint or loader findings and 30 open visual/orbit blockers each.
The whole-room gates correctly remain failed because those views were not
reviewed. Both TOML readings load, the return copy is synchronized, all five
library maps are 4096 × 4096, 199 reading/quality tests pass, and the
platform-boundary and `git diff --check` checks pass.

Open gates: remaining source-fit and orbit views; native Chris/Jill traversal, lighting
and performance; merge against current main and install with `.r1p` preview
companions. The alpha-masked runner spots below need native review, and the
arched frame and ceiling recess need close visual review. This is a
private candidate, not a room sign-off.

## East-wall blood detail trial

The wall smear is now a shaped, source-art detail over the library plaster in
both readings. Its outline was measured in RC2112 camera-2 pixels and each
vertex ray-intersected with the east wall (`x=3900`); it covers approximately
`z=9988..11276`, `y=-2931..-2327`. Reprojection puts it beside the north
door in RC2111 as well. The rest of the wall remains tiled 4K plaster; the
runner spots were added separately in the later trial below.

The first paired wall-smear scratch exports each had 5,858 triangles, 11,516
vertices and 16 audited objects. The blood art
leaf had 100% source coverage in both rooms. Camera-1 and camera-2 software
previews were visually checked for placement, and both geometry and paint
audits reported zero failures. That scratch was superseded by the arch-recess
trial below and pruned to save disk space. This is source-placement evidence only, not a native visual or
room acceptance.

## South-end arched recess correction

RC2110 shows a dark recess behind the shelf and blue vase, bounded by an
arched wooden frame. The old `[[painting]]` generated a green floral patch
unrelated to the source and only 31% art coverage. The paired readings now use
the existing physical `arch_panel` geometry with a dark library material and
wood rim, preserving the separate posts, shelf and vase. The source camera-0
preview no longer shows the floral patch, and the opening remains dark behind
the vase. The fitted arch still lacks the source's diagonal wood tracery and
the shelf/vase silhouettes need closer native review.

The superseded arched-recess scratch exports each had 6,410 triangles,
12,682 vertices and 16 objects. Both doors and
the blood leaf have 100% source coverage. Both paired geometry audits report
zero failures, and ROOM2110's paint audit reports zero failures; ROOM7110's
paint audit also reports zero failures. That scratch was pruned after the floor
detail trial replaced it.

## Runner blood detail trial

Eight isolated spots were traced in RC2112 and ray-intersected with the runner
plane. The opt-in `floor_cutout` shape uses each local polygon over the tiled
4096 px carpet, and a source-derived red-chroma alpha mask removes the
photographed carpet from its leaf. The first opaque trial placed the spots
correctly but left tan polygon patches in close free-camera views; the alpha
trial removes those patches. The final local outlines extend 35% beyond the
traced colour to let the stain feather out before the polygon boundary.
Full-size close and approach orbit views of the largest and end spots were
reviewed. A slight cut edge remains on the largest spot from a low oblique
view, so native free-camera review stays open.

Current paired scratch exports are `build/2110-blood-study/alpha-spots/room2110`
and `room7110`: each has 6,446 triangles, 12,790 vertices and 24 audited
objects. Both doors and all nine one-off blood leaves have 100% source
coverage. All eight spot leaves are RGBA with MTL dissolve triggering the
runtime's existing alpha path. The paired OBJ bodies match after room/title
normalization, and all spot PNGs are byte-identical. Both geometry and paint
audits report zero failures. The software QA renderer's RGBA path was updated
to preview the runtime blend; native confirmation, full orbit review,
lighting, performance and story walks are still required. No main merge,
install or room sign-off follows from these offline checks.
