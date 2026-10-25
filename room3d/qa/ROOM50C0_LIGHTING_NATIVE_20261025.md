# ROOM50C0/50C1 elevator-entry lighting native review — 2026-10-25

The owner's revised ROOM50C0 OBJ SHA `2efdaa79` and cameras SHA `4c7a70f3`
carry a lit gate picture plate and floor lattice in camera 7. The profile
ray-binds 15 sources: the new plate, ten real ceiling discs, two red alarm
lenses, and two green EXIT faces. Its plate light is zeroed in cameras 0–6
and enabled in camera 7. Six virtual RDT lights are disabled. The exact
surface hits and camera directive are recorded in
`ROOM50C0_SOURCE_LIGHTING_20261025.json`. Both aliases use the 6,058-triangle
32-bit cache `room-v1-08abf5b8-bfd70d13.bin`.

Chris and Jill each passed fixed cameras 0, 2, 3 and 7 plus one modern free
view, 26/26 steps each, on executable SHA `59b793a7`. The full-size native
frames show a dark gate in camera 3, then the lit plate and lattice pattern
across the floor in camera 7. No sampled black leak or abrupt lighting edge
appeared in the free view. The installed camera-7 floor stencil and the
POWER HOUSE / OPERATING ROOM stencils in cameras 0/2 remain legible, though
the latter are darker than in the reference.

| Camera | Original mean RGB | Chris native mean RGB |
|---|---:|---:|
| 0, power-house doors | 32.5 / 36.1 / 36.0 | 13.8 / 16.5 / 16.3 |
| 2, main corridor | 20.7 / 27.7 / 28.6 | 18.8 / 24.0 / 24.6 |
| 3, dark lift | 20.9 / 26.0 / 26.1 | 16.6 / 21.5 / 22.0 |
| 7, lit lift | 31.6 / 35.5 / 33.1 | 29.4 / 34.3 / 32.8 |

The final settled whole-tick maxima including 30 Hz pacing were 33.817 ms
for Chris and 33.917 ms for Jill; sampled GPU maxima were 3.332 and
3.331 ms. These are stable-room windows after capture/streaming, not boot
or camera-switch maxima.

Camera 0 remains much darker than the original art despite the visible
alarm button and the nearby ceiling discs. Increasing the first disc pair
did not change this view, and a reflected helper near the power-house doors
had negligible effect; both experiments were discarded. Raising global
ambient would over-light camera 7, so this local art difference remains open.
The alarm housing and floor were revised by the owner, but the modern gate
and stencil detail remain simpler than the art. Full Stage 5 story-route
validation and the whole-room definition of done remain open.
