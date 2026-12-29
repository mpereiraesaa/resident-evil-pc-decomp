# ROOM5070/5071 body-bag lighting rebind: private native review

This review used the installed owner body-bag OBJ SHA
`8e13d40ef5c87b555130fb9e4a58fe847df7a7145452754b23c2b1b9a1a4e690`
and the explicit Windows cross-build executable SHA
`a1a0fa90221c61c5ed669e2ee5243db405f2da844a51e6f9e33d2a3cc28b6551`.
The owner source is still awaiting publication on main, so no installed lighting
sidecar or cache was changed by this review.

The ten added body-bag objects shift four fixture object IDs. All 30 profile
samples still ray-hit their intended glow faces on the new 18,670-triangle OBJ
at two-unit offsets. Rebinding the IDs leaves exported `.lights` byte-for-byte
unchanged (SHA `8e412f41e53951e83829d1a5620dceeea7b6bbd84ab9db5f1643313e6f9371d7`).
The revised 32-bit cache is `room-v1-789cb5e1-f9644a73.bin` (SHA
`27d5fdd79a237b392260349d25dac0a5d1c6e160bbf5f3dd2801679baa92aba4`);
both aliases hit it in the private lab after the cold bake.

Chris ROOM5070 and Jill ROOM5071 each passed the original fixed cameras 0–5,
30/30 runner steps and six cameras seen, with the exact new owner mesh reported
by the runner. The full-size camera frames were inspected. Bags are visible on
the bunks in cameras 0/1; the EXIT and operating lens still light their local
surfaces. No new lighting leak or black corner was seen in the reviewed views.
The camera checks are bounded evidence, not a full story-route play-through.

For the final settled six 121-frame windows, Chris's worst presented-frame
maximum was 18.70 ms and Jill's was 19.52 ms; every window had 0/121 frames
over 25 ms. Sampled GPU maxima were 3.765 and 3.863 ms respectively. The final
settled whole-tick maxima were 34.100 and 34.415 ms; the 30 Hz governor pacing
dominates those ticks. Earlier camera/QA transitions have larger spikes and are
not represented by these settled maxima.

Publication requires the owner source on main, a source-proof rerun against its
final reading, and the post-merge test/build gate. Only the provenance aliases
and new cache need installation; the `.lights` aliases already match.
