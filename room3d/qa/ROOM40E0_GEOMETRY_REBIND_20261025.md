# ROOM40E0/40E1 lighting rebind candidate

Claude's owner mesh at `5564ec0a` moved the five west wall tubes down 1230
units, removed the third north tube and the second south strip, and shifted the
later object indices. The previously installed rig still baked successfully but
addressed the old fixtures.

This candidate changes only `room3d/lighting/ROOM40E0.toml`. It binds five
strips and ten tubes through 30 explicit samples. Tube samples are 298 units
along each tube axis, just outside the open hood; their first mesh hit is their
own `glow.lamp` cap 83 units inward. All ten pairs have more than 3000 units of
roomward clearance. Strip samples first hit their own `glow` lens 18 units
away. `ROOM40E0_REBIND_20261025.py` checks all 30 against the exact installed
mesh. ROOM40E0 and ROOM40E1 exports are byte-identical.

The source-bound geometry check passes. The current 32-bit baker completed a
cold bake of the 61,692-triangle owner mesh in 117,554 ms, writing
`room-v1-37c7a349-16bf77ce.bin`. ROOM40E1 reused that cache in 209 ms.
Visual lighting, settled frame timing, and guarded installation are separate
gates still open at this checkpoint. This candidate has not been installed in
the play folder.
