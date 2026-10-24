# ROOM50D0 escape elevator lighting review

Status: source-bound lighting component published and installed with five-file
hash readback (see `ROOM50D0_LIGHTING_INSTALL_20261025.json`); the full room
and lit story route remain open.

The installed ROOM50D0/50D1 owner OBJ and camera aliases match the hashes in
`ROOM50D0_SOURCE_LIGHTING_20261025.json`; each RDT has one camera. The owner
reading has one warm overhead source at `[4700,-3600,4500]`, with no visible
fixture. The original `RC50D0.pak` decodes to a dark grated roof with a narrow
warm wash. The profile retains the physical source and uses ambient
`[.090,.075,.055]`, exposure `1.55`, and tint `[1,.94,.86]`. Both `.lights`
aliases are byte identical; the 32-bit baker hit the same 2,518-triangle cache
for the retuned ambient because the shadow-casting source did not move.

Native Windows PE review at 1280x960 used executable SHA-256
`91ed6783a16ef5395aa742cf0f6cb16e520869c65f0ef5d644ea200e5aa85005`.
Chris original camera 0 passed 10/10 scripted steps. Jill camera 0 and two
inside-cage free views passed 18/18. I opened all four final frames at full
size; the cage walls, grated roof, floor slats, rails, and warning plate remain
visible with no obvious light leak or black lighting corner. The owner had
separately walked 9/9 waypoints with each character before this profile.

The first native candidate was too neutral: original whole-frame mean RGB
`[34.7,31.7,25.9]` versus `[38.8,37.2,33.5]` at 320x240. The final Chris
camera frame reads `[34.6,32.0,27.4]` after the warm ambient retune. These
whole-frame numbers include the actor and differ in modeled geometry, so the
match is a colour check, not proof of pixel parity. The modeled roof grid is
still paler than the original in the top crop (`[40.3,37.6,32.4]` versus
`[20.6,19.0,16.0]`); its mesh/finish belongs to the owner room. Further
global dimming would obscure the cage walls and floor.

Chris final quiet presented-frame max was 19.52 ms (0/121 over 25 ms), sampled
GPU max 3.09 ms, and quiet whole-tick max 34.98 ms under 30 Hz game pacing.
Jill's corresponding maxima were 19.81 ms (0/121 over 25), 3.15 ms GPU,
and 36.09 ms whole tick. Stable-room session maxima reached 42.13/66.80 ms
around QA commands and camera transitions. These are lighting-component
measurements, not a complete lit gameplay route.
