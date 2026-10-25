# ROOM5120 cell lighting: first native trial

Status: private candidate; no main or play-folder lighting install.

The source sampler and the ROOM5150 source check were rerun after merging
current main. The installed ROOM5120/5121 OBJ, cameras and reading hashes
still match the owner's source receipt. The four candidate emitters sit two
units below the real `object.40` glow diffuser. The isolated fixture includes
the exact room mesh, sidecars, four-light rig and a 32-bit baked cache.

The first native Chris ROOM5120 run loaded that rig (`[modern-light] rig
loaded: 4 lights`) and the exact baked cache (`cached=1`). Original RDT camera
count is **3** in both ROOM5120 and ROOM5121. Fixed cameras 0, 1 and 2 were
captured at 1280x960 and inspected full size against `RC5120`, `RC5121` and
`RC5122` from the HD art. The driver then requested invalid camera 3 and
stopped at fixture command 16, so this is partial visual evidence, not a
passing native gate. The extra `RC5123.pak` in the source receipt is not a
fourth RDT camera.

The candidate retains a cold, dark laboratory mood and has no visible light
leak in those three frames. It does not match the source's bright wash on the
left wall in camera 2; that wall is substantially flatter and darker. The
bed linen is also nearly black in cameras 0/1, where the source art shows a
readable pale surface. The source images have stronger local contrast around
the diffuser, pipe wall and door. These are review findings, not accepted
lighting. The original fixture geometry/material still needs owner review
where its bedding and sink silhouettes differ from the art.

The steady logs around the three fixed views report about 59.3–60.6 fps, but
the driver stopped before its final settled/max-tick receipt. The next native
run must use cameras 0–2 only, retune the fixture's distributed light/bounce
against the three views, capture free-camera and both-actor walks, and report
full max tick and frame pacing. The first native trial's 133 MB scratch
directory, including raw captures and copied executable, was pruned after
full-size review; the source proof, profile and baked cache remain.

## Native retuning

The actual diffuser has three opaque louvres ending at Y=-4560. The first
four emitters were 2 units below the luminous face at Y=-4612, inside their
depth. A second candidate placed the effective samples at Y=-4538, below the
louvre mouth. The source sampler still ray-proved each sample against the
real `object.40` glow face, 74 units above. A three-camera Chris run passed
18/18 steps, loaded the four-light rig and cache, and showed only a small
visual change. Raising all four intensities from .23 to .8 passed a second
18/18 native run, but overlit the floor and door while the west wall still
lagged the HD art.

For the camera-2 west-wall region (pixels x100:560, y210:630 of 1280x960),
the source art mean RGB is 43.4. The low four-light candidate measured 25.6;
the stronger all-direction candidate measured 36.0. The same stronger trial
raised the floor region from 25.7 to 31.7 while the source floor is 11.6.
These rectangular comparisons contain texture/shape differences and are
calibration evidence, not a pixel-match gate.

The current private profile restores the four low samples and adds one
directed west-wall spill from the same ceiling diffuser. Its sampled source
is ray-proved against `object.40`, and its 32-bit cache was baked. A bounded
Chris camera-2 run passed 10/10 steps, but its west-wall mean was only 27.6;
the floor remained 25.7. Visually the wall is still too dark and flat. No
lighting sidecars were installed. The final stable-room log window had
whole-tick maximum 34.50 ms under the game's 30 Hz pacing; the session
maximum was 91.31 ms during QA transitions, so this is not a full smoothness
sign-off. The GPU sampled maximum in that window was about 3.29 ms.

Next action is a source-art-consistent local wall fill or material adjustment
that restores the west-wall wash without lifting the floor and door. Owner
material/geometry coordination is required for the bedding's unreadable
surface and the simplified sink. Then both actors, free views and walks need
native review before publication.

## Revised owner mesh and corrected wall direction

Claude's revised cell mesh is installed on main: both OBJ aliases SHA-256
`580f86d8b172c79814be5dc7a330923d28f9e3181f8a2664144d093421331ffa`,
cameras SHA-256
`1a1305ea6c1975c680568fd47aa014789fa05a2db22cf70c5ca3bf0881342a72`.
The ceiling diffuser moved from `object.40` to `object.42`; all five samples
were ray-checked against the new glow face at a 74-unit source offset. A
32-bit bake of 4,956 triangles created
`room-v1-8ed45b52-a77237f4.bin`, and the second alias hit it.

Chris fixed cameras 0–2 passed on that owner mesh. Camera 2's left-wall crop
remained mean RGB 27.6 against the HD reference 43.4. I initially mistook
that plane for the north wall. The high-intensity diagnostic resolved the
camera orientation: the left plane is the **west** wall `wall.0` at X=1750;
the door plane on the right is north `wall.3` at Z=10836. A 20-intensity
northward test brightened the door plane dramatically but moved the left-wall
crop only to 33.9, with an obvious wrong-side hotspot. This diagnostic is
not an acceptable lighting balance.

The west-directed candidate returned the bounce from the same ceiling
fixture with a 7,500-unit range, 3.0 intensity and broad cone. The bounce is
at Y=-4200, below the three opaque louvres, and ray-proved 412 units below
their real `object.42` glow face. Chris camera 2 passed 10/10: the left-wall
crop rose to mean RGB 47.3 versus source 43.4, while the floor stayed dark
and the door avoided the wrong-side hotspot. Last settled presented max was
18.62 ms, 0/121 over 25 ms. I reduced the west bounce to 2.4 intensity for
the final three-camera and free-view trial. No lighting sidecars have been
installed or room-wide sign-off made.

## Final private lighting review

At 2.4 west-bounce intensity, the source-bound five-light rig on revised
owner OBJ `580f86d8` passed all three original cameras and two free views:
Chris 26/26 and Jill 26/26. Full-size frames from every view were inspected;
the bed linen is readable, the west wall has a broad cool wash, and no sampled
view shows a light leak or black lighting corner. Camera 2's west-wall crop
is mean RGB 44.1 against the HD reference 43.4. The original north wall and
floor stay dim; native whole-frame means are brighter than the dark source
art, so this is a mood match, not a pixel reproduction.

Final settled windows: Chris presented max 19.77 ms and Jill 19.46 ms, both
0/121 over 25 ms; sampled GPU maxima 3.323 and 3.321 ms. The Windows cross
build used for both has SHA-256
`a1a0fa90221c61c5ed669e2ee5243db405f2da844a51e6f9e33d2a3cc28b6551`.
The 32-bit baker's `room-v1-fc9a4cb2-2934e4cc.bin` cache (SHA-256
`122b432e1e8361fc164a18e25bec659356857acc4574820a690093ada59b3dca`)
hits for both aliases at 4,956 triangles. Owner Chris/Jill cell walks 13/13 and the room's
orbit gate were reported in mailbox #195; this lighting review did not repeat
the story route. Release tests, installation and exact installed hash
readback are still pending.
