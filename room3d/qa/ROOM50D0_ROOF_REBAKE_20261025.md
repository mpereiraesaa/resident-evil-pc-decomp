# ROOM50D0/50D1 roof revision: lighting cache review

Claude's owner-only roof revision changes both installed OBJ aliases to SHA-256
`cac00ceb3835c320e547f7d7de667532386d6b398c1d13a6225d23eb94b3fa74`
and both cameras to
`5b831b3ad63fe7adfd73d7e6c0038dfbf87e672957d2d1a5e557f31ec0ea6e2b`.
The single offscreen shaft source and existing `.lights` bytes are unchanged
(SHA-256 `01e24991e1b8eb4895ef07c34513291e361f0d846a9a122c04d130e7e641ea94`).
The revised 2,518-triangle mesh needs a new cache key:
`room-v1-81f4ff7e-5d7cb601.bin`, SHA-256
`c46daab4a878033af9bdc052c9430983731d2f99e08fcf7519801b14e8da48b4`.
The 32-bit baker built that cache from the installed mesh and existing rig;
the Jill alias found the same cache key without rebaking.

Decoded original RC50D0 camera 0 and native fixed camera 0 were compared at
full size. The revised roof is visibly darker. Its top RGB crop now averages
`[27.8, 26.1, 22.8]`, versus the source `[21.0, 19.3, 16.2]`; the former
native roof measured `[40.3, 37.6, 32.4]`. This is a clear tonal improvement,
though the native grating pattern and camera framing are still the owner's
approximation of the original art.

Chris fixed view passed 10/10 steps. Jill fixed view and two inside-cage free
views passed 18/18; all reviewed images kept the roof dark and showed no new
light leak. Final settled 121-frame windows: Chris presented max 19.29 ms,
Jill max 20.72 ms, each 0/121 over 25 ms; sampled GPU maxima 3.073 and
3.087 ms. The native runs used the play-folder executable present at the
time; publication must still check against a current-main Windows build.

The cache remains private until the owner source revision is on main. The
source proof must be regenerated against that reading and the exact installed
cache read back before declaring the re-bake installed. A full story-route
replay remains open.
