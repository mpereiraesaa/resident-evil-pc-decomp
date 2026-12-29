# ROOM5130/5131 main lab lighting review

The profile binds 12 samples to the six green tank cores, three to the white
capsule core, and 12 to the two louvred ceiling diffusers. All 27 samples
ray-hit their intended `glow` faces on the installed 17,032-triangle OBJ SHA
`a5c72a3650a7ea1a95d580b039a334f0d266ea7202b2f1a12d1cec82910cf862`.
The three virtual room-script lights are disabled. Both room aliases export
identical `.lights` SHA
`dd518d0d6f6c721f2c5a42957829474f8e227494d6d31804dbb90be1c850ae74`.
The 32-bit baked cache is `room-v1-e1d2cd15-5fa22c7a.bin`, SHA
`43880e5ed666bee6317c37182bb975949f17115a9e3b77164f93d008a5a25e7b`;
the second alias hit the same cache in 63.6 ms.

The first trial used only the tank and capsule cores and underlit the banks.
The owner then added the ceiling fixtures shown in RC5131–3. The final rig
uses those real fixtures, with a modest cool fill. Full-size original art and
native views were compared. The floor is less reflective than the source art,
and the tank interiors are simpler; those are material/owner differences.
The final lighting has no observed black corner or leaking source in the
reviewed fixed and valid free view.

With current-main Windows cross-build executable SHA
`4a30ebb88e46fb90f0727c323b9c688a65e4b525efc6782679aeecfdc0956104`,
Chris ROOM5130 and Jill ROOM5131 each passed fixed cameras 0–7 and one
room-specific modern free view, 42/42 runner steps and eight fixed cameras
seen. The free view looked across the tank bed from a valid position at
`(10500, 8000)`; generic free-camera coordinates were rejected after they
landed inside geometry. This checks lighting in these views, not the full
Stage 5 story route.

In the final four settled windows, Chris presented max 18.72 ms and Jill
19.81 ms, with 0/121 frames over 25 ms in each window. Sampled GPU maxima
were 4.226 and 4.229 ms. Stable-room whole-tick maxima were 34.352 and
34.845 ms, including 30 Hz governor pacing. QA camera changes are excluded
from those settled maxima.

Focused lighting tests: 19 passed. Platform boundary: passed. Windows
cross build on current main: passed. Owner source main commit: `c171292e`.
