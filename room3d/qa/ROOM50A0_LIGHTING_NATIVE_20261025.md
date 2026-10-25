# ROOM50A0/50A1 laboratory room B lighting review

The installed owner aliases have OBJ SHA `ed55c0c1`, cameras SHA `0246fb71`,
and the committed reading has SHA `0d11422d`. Four light samples are tied to
the sink bar (`object.3`) and ceiling strip (`object.19`); every sample ray
hits its named `glow` mesh. Three virtual script lights are disabled.

The original RC50A0–2 views represent the lights-off state. The sink bar
still illuminates its wall while the ceiling strip stops lighting the room.
The optional camera directives in the rig select that state for cameras
0–2. All other cameras retain the authored ambient and four light samples.
The room reading's original shade values remain in force for classic mode.

| Camera | Original mean RGB | Native Jill mean RGB |
|---|---:|---:|
| 0, dark sink | 15.1 / 14.5 / 10.5 | 15.6 / 14.8 / 11.6 |
| 1, dark panel | 11.9 / 11.7 / 7.2 | 7.4 / 6.9 / 5.2 |
| 2, dark room | 10.1 / 10.0 / 6.7 | 13.3 / 12.6 / 9.8 |
| 3, picture | 96.0 / 95.2 / 73.0 | 92.7 / 88.9 / 69.4 |
| 4, lit sink | 79.4 / 76.6 / 59.7 | 60.5 / 56.1 / 43.2 |
| 5, lit room | 65.6 / 62.7 / 46.9 | 53.1 / 48.4 / 36.9 |
| 6, lit picture wall | 64.0 / 61.6 / 46.4 | 65.2 / 61.0 / 47.7 |
| 7, picture | 97.0 / 96.0 / 75.1 | 92.7 / 88.9 / 69.4 |

These are whole-frame means at 1280×960, not a pixel-match claim. Chris
passed the dark and lit fixed-camera subset (30/30), then the final lit
balance on cameras 4–6 (18/18). Jill passed all fixed cameras 0–7 and one
valid modern free view (42/42) on the final profile using Windows cross
executable SHA `8d3b8345`. No new light leak or black corner appeared in
the full-size captures. Jill's final settled presented-frame window had
p50 16.51 ms, p95 17.71 ms, max 18.09 ms, and 0/121 frames above 25 ms;
sampled GPU max was 3.293 ms. The whole-tick max including the 30 Hz
governor was 33.682 ms.

The owner follow-up is in the mailbox: camera 1 lacks the original visible
blue control panel and pale wall patch; the plaster/floor read darker and
greyer than RC50A4–6; prominent pipes and sink details are simplified;
camera 3 shows the English painting texture where RC50A3 has glyph labels.
The ceiling strip's white `glow` material also stays visually white in the
dark state even though its light contribution is zero. Those visible limits
remain open. The full Stage 5 story route and whole-room DoD remain open.
