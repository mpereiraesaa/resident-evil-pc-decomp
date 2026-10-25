# ROOM50C0/50C1 elevator-entry lighting: owner-state hold

The installed aliases have OBJ SHA `9433bf73`, cameras SHA `fe1b379b`,
and reading SHA `02ceb583`. The private 14-source rig ray-hits ten
ceiling discs, two red alarm lenses, and two green EXIT faces on those
owner meshes. Six virtual script lights are disabled. The 32-bit baker
created `room-v1-1a8e51a2-c1a49215.bin` from 5,800 triangles, and the
room50c1 alias read the same cache key.

Chris native fixed cameras 0, 2, 3, 4, and 7 passed 26/26 steps on the
current-main Windows cross executable SHA `59b793a7`; the room loaded
14 lights and its cache hit. Full-size source and native frames were
reviewed. The final sampled presented-frame window reached 18.51 ms
(0/121 above 25 ms); GPU max was 3.308 ms and whole-tick max including
30 Hz pacing was 33.773 ms. This is a baseline performance sample,
not final room sign-off.

| Camera | Original whole-frame mean RGB | Native baseline mean RGB |
|---|---:|---:|
| 0, branch/alarm | 31.3 / 34.4 / 32.1 | 12.8 / 15.7 / 16.0 |
| 2, main corridor | 20.1 / 25.9 / 24.9 | 18.3 / 23.3 / 23.9 |
| 3, closed lift | 19.3 / 23.5 / 21.4 | 17.7 / 22.4 / 22.7 |
| 4, main corridor | 22.1 / 28.5 / 27.2 | 17.6 / 22.3 / 22.9 |
| 7, open lift | 29.3 / 32.6 / 27.6 | 17.7 / 22.4 / 22.7 |

RC50C7 shows the lift open with light through the grating and checkerboard
shadows on the floor. Native fixed cameras 3 and 7 render essentially
the same closed gate. A brighter camera preset would leave that geometry
and shadow state wrong, so the profile stays private until the owner
provides the open gate/visible shaft state. The source art also has a
warm, pale alarm housing at camera 0 and a brighter concrete floor in
camera 2; native has a plain grey housing and darker floor. Those owner
material/detail differences are recorded in the mailbox. No owner or
installed play files were changed for ROOM50C0.
