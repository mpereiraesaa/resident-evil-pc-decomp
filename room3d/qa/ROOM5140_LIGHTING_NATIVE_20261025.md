# ROOM5140/5141 source-bound lighting native review

The owner moved the gate light-box glow to the corridor side of the iron frame.
Both installed OBJ aliases now hash to `43039267599dc7304d8202cbbc31cb9aa3ba99f919ebac6fcdd849e779006106`.
The nine emitter samples hit the intended luminous mesh: two on the exposed
gate panel (`object.1`), one red sign (`object.6`), and two on each ceiling
strip (`object.18`–`object.20`). Corridor-directed rays from both gate samples
clear the gate frame and first hit the corridor floor. The four virtual script
lights are disabled. The 32-bit bake has 2,906 triangles; both aliases return
`cache_hit=true` for `room-v1-ca840ede-1aa0c052.bin`.

Native review used current-main Windows cross executable SHA `59b793a7` and
the revised installed owner mesh. Chris fixed cameras 0–6 and a valid free
view passed in two runs, 26/26 and 18/18 steps. Jill fixed cameras 0–6 and
the same free view passed 38/38. Full-size captures were reviewed: the gate
end is lit by the exposed panel, the red door sign and strip lamps stay local,
and no sampled black corner or light leak appeared. The final settled
presented windows were Chris max 18.15 ms and Jill max 18.31 ms, each 0/121
over 25 ms; sampled GPU maxima were 3.371/3.344 ms respectively. Whole-tick
maxima include 30 Hz pacing. The native corridor and gate are somewhat simpler
than the RC5140 art, and the camera 4 door/floor is brighter than its source
view; these are material/detail limits, not a missing light source.

The owner published the revised source on main `c45d7f18`. The lighting
profile and proof advanced by fast-forward to main `7df27f12` after 27 focused
lighting tests, the platform boundary check, and the Windows cross build.
The installed-file verification and final receipt are recorded separately.
