# Main hall static-shadow band correction

The user-selected warm-B hall rig remains the reference. The installed
ROOM2030 gallery showed broad triangular dark wedges on its upper plaster and
ceiling in modern free views. A controlled native comparison used the same
installed OBJ, rig values and executable, changing only valid baked atlas rows:

- All-white static atlas: wedges and railing shadows disappear.
- Upper sconce rows 8–17 white: broad ceiling/upper-wall wedges disappear;
  the narrower physical railing shadows remain.
- Lower sconce rows white: railing shadows disappear; the broad wedges remain.

The private implementation adds `static_shadow N 0` to the strict rig format.
It defaults to the original shadowed path for all existing rooms and cache
keys. ROOM1060's profile opts out only its ten upper sconces; ROOM2030 and the
Chris/Jill return variants inherit it. Dynamic actor shadows remain. The
shader avoids the four static-atlas taps for each opted-out light. Existing
lighting values, including the selected exposure and both window positions,
export byte-identically across all eight variants after removing the ten new
marker lines. The eight OBJ+rig pairs resolve to just two cache keys:
`9ab106f3-6e64a1f8` for ROOM1060/1061/6060/6061 and
`1b7f042f-2d1e6249` for ROOM2030/2031/7030/7031.

The 32-bit baker wrote both new caches. The ROOM2030 cache's corners and full
logical atlas are byte-identical to the isolated upper-row-white visual trial.
The old installed ROOM2030 rig still hits its original cache key. Focused
parser/exporter/bake tests, shader bytecode verification, platform-boundary
check, NVIDIA GPU lighting check (including a blocked atlas with an opted-out
light), and a private Windows cross-build passed.

Private native modern-camera checks with that rebuilt executable: ROOM2030
Chris 11/11 scenario steps, 26-light rig loaded and cache hit; ROOM1060 Chris
11/11 with the same rig/cache checks. Their original cameras 0–2 were
inspected in warm-cache controlled trials. ROOM2030 Jill then passed 11/11
with the correct `room2031.obj`, `player=1`/`char11.emd`, 26-light rig and
cache hit. Its 32 texture previews also hit the warm texture cache, and the
gallery ceiling is clean in the full-material native captures. The lower hall
keeps the selected warm brightness. In the identical gallery-camera 1 crop,
upper-wall mean RGB moved from 140.6/127.4/90.2 to 145.3/131.6/93.0;
ceiling mean RGB moved from 84.2/75.5/54.4 to 121.1/108.3/74.8. This is
the removed wedge, not a changed exposure or lamp intensity. One ROOM2030
Jill attempt was **invalid**:
the test runner's short character-selection RIGHT input missed, log showed
`player=0`, the game requested ROOM2030 rather than the staged ROOM2031 and the
run timed out before mesh load. It gives no Jill evidence. The corrected
character-selection timing produced the valid upper-gallery Jill run above.
An initial warm-cache ROOM1060 Jill run loaded the correct `room1061.obj`,
`player=1`/`char11.emd`, 26-light rig and cached materials, but the QA runner
waited for a debug menu even though direct-start ROOM1060 was already in
gameplay. That run is not a completed scenario. The direct-start runner fix
(`a1c694ad`) then completed ROOM1060 Jill 11/11 on the same private game
build: correct Jill/`room1061.obj`, all three original cameras reached,
26-light rig, baked-lighting `cached=1`, and all 32 texture previews cached.
The full-material lower-hall captures retain the selected warm lighting and
show no new upper-wall shadow wedge.

The full suite ran 1,030 tests (2 skipped). Its sole failure was the skinned
shader source fingerprint, because that separate cache manifest hashes the
shared lighting prelude. Recompiling with the same local x86 shader compiler
produced byte-identical skinned DXBC; only its manifest fingerprint changed.
The skinned cache verifier and failed test now pass (`00cdb2b4`).

A quiet paired ROOM2030 Chris run used the same rebuilt executable, OBJ,
textures, scenario and GPU lock for both rigs. The baseline `.lights` came
from the installed warm-B set; removing the ten `static_shadow` marker lines
from the candidate makes the two rig files byte-identical. Both runs passed
11/11, reached all three original cameras, used 32/32 cached texture
previews and hit their respective baked lighting caches. The candidate's
camera-1 full-material capture removes the broad triangular wall/ceiling
wedge visible in the paired baseline while retaining the railing shadows.
Host load at start was 2.67 for baseline and 3.78 for candidate. In the
final settled 121-frame window, baseline p50/p95/max was
16.66/18.74/19.12 ms and candidate was 16.53/18.60/19.94 ms; both had
zero frames over 25 ms and about 60.1 fps. The room3d CPU component was
roughly 0.2–0.3 ms/frame in both runs. The combined branch's Windows cross
build and 19 focused Python tests pass.

The validated branch fast-forwarded to main at `9bda4a16`. A guarded install
placed the eight `.lights` and eight `.lighting.json` aliases, the two baked
caches, and the executable built from that main commit in the play folder.
The 19 installed files and eight owner OBJs passed SHA-256 readback. A native
post-install ROOM2030 Chris run reached all three original cameras and passed
11/11 scenario steps with baked lighting `cached=1` and 32/32 texture preview
cache hits. Its final settled 121-frame window had p50/p95/max
16.65/18.23/23.32 ms, with no frames over 25 ms. The full-material camera-1
capture confirms the broad wedge remains absent. Exact hashes and preimages
are in `room3d/qa/HALL_STATIC_SHADOW_INSTALL_20261025.json`. Scratch captures
and invalid-run copies are not deliverables.
