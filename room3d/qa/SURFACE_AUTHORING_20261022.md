# Optional runtime surface authoring

Owner mail106 ACK432 approves the optional `[materials] surface = [roughness, metallic, height, emission]` path. The reader validates finite numeric values against runtime bounds (.08..1,0..1,0..1,0..20), strips them from texture-generator arguments and the MTL writer emits `re1_surface`. Existing defaults remain unchanged. Explicit solid dictionaries retain their albedo; static-textured solids retain white Kd. Family variants and rectified window leaves carry their source material's surface metadata without mutating shared solids. Opacity and surface metadata compose on the same window material.

Five focused tests pass, covering solid-water albedo, family variants, textured solids, window rectification, opacity composition, texture generation,32 invalid reader/writer cases and exact default MTL text. A separate comparison of all160 existing reading palette exports against maindc153f0 is byte-identical. Evidence: build/room3d-publication/43/build/mansion/game-goal-10c/surface-export-approved.

This is authoring support for the existing runtime BRDF, not new rendering equations. Offline material previews still use their existing color model. Room3020/3021 water and hall glass will be authored/reviewed separately; no room data or installation is changed in this component.

Combined publication validation: merged latest main332efcd as1cc386101cc3617b8875021b935dc195c1578391;893 tests pass in238.857s under the root GPU lease (wrapper241.291s), Windows cross-build/platform/whitespace checks pass. An earlier893-test pass on dfeea9f is retained separately in the evidence pre-3070 folder; it was superseded when main advanced. The final follow-up only records validation/diagnostic findings.
