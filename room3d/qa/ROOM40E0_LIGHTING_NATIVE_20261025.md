# ROOM40E0/40E1 water-tank hall lighting base — 2026-10-25

The private eight-source base samples the four installed end-wall strip
lenses twice each. Every sample ray first hits its intended `glow` face 18
units ahead, on OBJ SHA `f9e40e80` (7,466 triangles). The four virtual RDT
lights are disabled. Both aliases export identical `.lights` bytes. The 32-bit
baker created `room-v1-96b2162a-ace95c77.bin`.

Chris fixed cameras 0–5 passed 30/30 steps on current-main executable SHA
`59b793a7`. All six full-size frames were compared with RC40E0–5. The end
walls and concrete remain readable, with whole-frame RGB means close to the
art in cameras 0/1. The side walk views lack the round wall lamps and their
local wall/floor pools shown in the art. Those fixtures are absent from the
owner reading and installed OBJ, so this profile stays private until the
owner adds them and the light rig can be rebound. Ceiling pipes and beams
over the west walk, and the ARMAS sign, are also owner detail gaps from the
handoff.

| Camera | Original mean RGB | Chris native mean RGB |
|---|---:|---:|
| 0 | 67.2 / 67.3 / 65.4 | 67.1 / 68.3 / 65.0 |
| 1 | 65.6 / 65.8 / 63.9 | 62.8 / 64.9 / 60.2 |
| 2 | 79.9 / 82.0 / 80.5 | 60.1 / 62.2 / 58.9 |
| 3 | 76.0 / 79.6 / 78.7 | 71.3 / 74.5 / 70.0 |
| 4 | 71.5 / 71.4 / 69.8 | 57.4 / 60.3 / 55.3 |
| 5 | 76.2 / 76.2 / 74.8 | 81.4 / 83.3 / 80.4 |

The settled whole-tick maximum was 34.126 ms including 30 Hz pacing; the
sampled GPU maximum was 3.121 ms. The final both-character/free-camera
lighting gate, install and full Stage 4 story route remain open.
