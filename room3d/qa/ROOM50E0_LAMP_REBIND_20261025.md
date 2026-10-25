# ROOM50E0/50E1 desk-lamp lighting rebind

Owner handoff #233 moved `object.5`'s glow plate to x3420–3920,
z10058–10188, y-2194..-2186. On the installed owner OBJ
`9c6d5f8b7c1e3e599f69d119ac50207466e5796364f83f4e996b2866ced11979`,
the old light origin `[3450,-2110,10350]` no longer ray-hits the lamp. Its
downward ray first hits the ceiling 4190 units away. The rebinding at
`[3670,-2184,10123]` hits `object.5`'s `glow` plate exactly two units above
the sample. The six wall-tube samples and the balance are unchanged.

Both aliases export byte-identical seven-light rigs (SHA-256
`a7901178eeca5e1e78877e877bdaf9492a525077d085fae82b52fea7dfa99d87`).
The 32-bit baker generated `room-v1-16016534-3e706d85.bin` from the current
4,788-triangle owner OBJ (SHA-256
`cf1309d71734611b8d9ddfbd4c503fcf886967405c97110585530eb9fdd8ac43`).
The private native Chris review loaded that exact OBJ and rig, passed its
scenario steps, hit the baked cache, and streamed 15 full textures with zero
failures. The two original-camera positions and three free-position captures
were inspected; neither showed a new leak or black corner. The final settled
121-frame window in the original-camera review had 1 frame over 25 ms, max
34.24 ms, with 30 Hz pacing. The two preceding settled windows had 0/121
over 25 ms and maxima 18.39/19.08 ms.

The native shots did not frame the desk lamp close enough for a source-art
appearance sign-off. The ray hit establishes the fixture binding; a close
desk shot remains a visual follow-up. This rebind does not alter geometry,
navigation, story events or the two wall tubes.

The same two original-camera-position scenario also passed 7/7 steps with
Jill on the paired ROOM50E1 mesh and rig. Its two full-size captures were
inspected; they match the same room lighting without an alias-specific leak.

The six relevant lighting/deployment Python modules passed 38 tests; the
platform boundary check passed; the Windows cross build produced
`residentevil.exe` SHA-256
`9099e4ffd0a1c6cb4bfc2cb5ba8e8d4447f972f56f2bc23b545445b80c5af7d0`.
The optional whole Python suite was stopped while rebuilding every legacy
reading in `test_room3d_window_defaults`; it did not report a result.
