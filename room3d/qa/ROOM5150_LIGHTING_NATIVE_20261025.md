# ROOM5150 heliport lift lighting review

Status: lighting source published on main and five lighting files installed in
the play folder with hash readback (see `ROOM5150_LIGHTING_INSTALL_20261025.json`).
This receipt covers lighting only, not a full room or lit story-route sign-off.

The owner-installed ROOM5150/5151 geometry and camera files match the exact
hashes in `ROOM5150_SOURCE_LIGHTING_20261025.json`. The RDTs each declare one
camera. The reading has one warm light at `[4700,-3600,4500]`, entering the
open cage from above; the private profile retains that source, with ambient
`[.160,.150,.135]`, exposure `1.65` and no invented fixture. Its two exported
`.lights` sidecars are byte-identical, and the 32-bit baker produced a cache
for the 3,112-triangle installed room mesh.

Native 1280x960 Windows PE review used the installed executable SHA-256
`46380ab5fdfca6d66232fa6a3745e17a260d2daabd3de6fc1ec9bded825b683a`
in isolated Wine sessions. Chris's overhead fixed-camera driver passed 10/10
in 73.13 s. Jill's overhead camera plus two inside-cage views passed 18/18 in
89.66 s. I reviewed all four full-size frames. The warm west wall, pale mesh,
floor grate and shaft remain readable; there was no obvious leak, black
corner or flickering shadow in those views. The owner separately reported
9/9 waypoint walks for both characters. Those walks predate this lighting
profile, and a complete lit story route remains open.

The final settled whole-tick window maxima were 34.33 ms for Chris and
33.80 ms for Jill under 30 Hz game pacing; the corresponding sampled GPU
maxima were 3.04 and 3.13 ms. Whole-session stable-room maxima reached 62.36
and 66.02 ms around QA transitions. These numbers report the actual measured
maxima rather than implying a zero-spike session.

Source-art limitation: `RC5150.pak` decodes to diagonal stripes in the
repository PAK viewer, and a native `room-source 1` control rendered a blank
grey background with only the actor. There is no HD background for this
room. The installed owner reading was authored from the original camera and
describes warm overhead illumination; that provides the colour/direction
reference. A pixel-by-pixel original-background comparison is unavailable.

The raw trial frames and copied test executables were reviewed and then
pruned to avoid retaining large QA copies. This receipt, the exact profile,
source check and baked-cache provenance preserve the review findings.
