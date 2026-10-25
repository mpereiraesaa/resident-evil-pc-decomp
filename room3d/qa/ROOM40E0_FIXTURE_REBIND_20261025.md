# ROOM40E0/40E1 added fixture rebinding checkpoint

Private branch `room3d/40e0-lighting`; no main or play-folder lighting
installation. Claude's owner commit `7bcb0e51` added eleven half-drum
side-wall lamp glow tubes and two additional strip lenses to the four strips
already bound by the old eight-sample profile. That owner commit is installed
in the play folder but has not reached main at this checkpoint.

The private profile now names all seventeen physical glow objects with 23
samples: two samples per original strip, one per each of the eleven short
tubes, and two per new strip. All four original virtual script lights remain
disabled. Export against the owner's read-only reading succeeds for ROOM40E0
with 23 physical sources. Every sample ray first hits its named `fixture_ref`
glow face exactly 18 room units away in the installed 13,602-triangle OBJ.
Exact owner, profile, export hashes and per-sample hits are recorded in
`ROOM40E0_REBIND_FIXTURES_20261025.json`.

The added tube intensity 0.35 and strip intensity 0.50 are initial values.
They have no brightness, shadow, frame-rate or native acceptance yet. Once
the owner commit is on main, recheck the source hashes, bake a 32-bit cache,
compare full-size fixed and modern views to the original art, walk Chris and
Jill, and record the maximum settled frame tick before any installation.
