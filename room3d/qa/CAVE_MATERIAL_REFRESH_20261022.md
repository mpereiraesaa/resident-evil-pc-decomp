# Cave material and paper update — cache maintenance

Owner receipt #131, main bba2788: refined moss/stone textures in 3060, 3070,
3080, 3090 and 30A0, plus a closed paper leaf in 3070 and 30E0. These changed
inputs invalidate earlier appearance receipts until native review; none of the
six rooms is newly visually accepted by this maintenance.

The installed variant-zero OBJ changes add eight triangles per sheet:
3070 10100→10108; 30E0 3582→3590. Unchanged installed rigs were checked against
canonical profiles. Fresh CPU caches verified through the exact 32-bit runtime
baker's write/read, key, full payload checksum and finite-corner checks:

- 3070: 574a53dd-ff4cd194, cold bake 3168.71 ms;
- 30E0: 3423c6e9-a2ff65b3, cold bake 1293.53 ms.

Installed precisely those two cache files, with 28 owner preimages guarded,
backup backup-20261022-222618-paper-light-cache-refresh. Geometry, materials,
rigs, executable, config and hall unchanged by this maintenance. Existing old
cache keys remain available for meshes that still use them. No native load-time
or frame-rate improvement is claimed before measuring the updated scene.

Twenty tests total (nineteen lighting/deployment and the new closed-paper regression),
platform boundary and a subsequent Windows build passed. C++/headers/project/
build-script inputs are unchanged from the previously built 3e31b17 baseline;
no executable installation or main advancement was needed for cache data.

Preflight found installed 3071 and 30E1 still using the old OBJ/projection bytes
(08afbb4c04d9 / e58b8d0d298c), while 3070 and 30E0 have the new geometry
(bcdacebcc150 / d975db7abf7b). The owner was asked to synchronize them (#531).
Their old matching caches still hit; this is not a both-character paper-fix
sign-off. Recheck the later owner receipt rather than treating this snapshot as
current indefinitely. Native material brightness, paper appearance, gameplay
and full-room DoD remain open.

Evidence: build/room3d-publication/43/build/mansion/game-goal-10c/
material-refresh-131-v1/{variant-preflight.json,frozen-inputs.json,bakes.json,
cache-installation.json,post-install-validation.json}. All copies/proofs are
private; only generated lighting-cache files were installed.
