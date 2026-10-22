# Hall shadow budget diagnostic — no production candidate selected

Frozen current installed ROOM1060 geometry/materials and selected warm B rig (26sources). The exact32-bit offline loader supplies caster classification. A validated production cache (legacy32-row storage, exact current geometry/rig key and payload checksum) supplies the128px baseline. New maps use the same BVH, radial depth encoding and production receiver-plane/bilinear-PCF shader on the RTX3060. No production shader, cache layout, room data or installation is changed.

White Lambertian64x64 west-wall receivers isolate static shadows. Cone shaping, specular, fog and flicker are excluded. The numerical reference uses256 equal-energy spherical source positions; it is not analytical truth or a game screenshot. Two comparison sheets were explicitly reviewed.

| Sources per lamp / map size | Mean display RGB error vs256-source reference | 99th percentile error | Shadow texture fetches per lamp |
|---|---:|---:|---:|
| 1 /128 (production baseline) | .06454 | .23868 | 4 |
| 1 /256 | .06299 | .22047 | 4 |
| 4 /128 | .05674 | .20316 | 16 |
| 8 /96 | .05848 | .21633 | 32 |

Doubling point-map resolution only improves mean error about2.4%. Four independent maps improve it about12%, while visible patchiness remains and fetch work quadruples. Eight lower-resolution maps are not better. A separate receiver control lowers the grazing-plane denominator fallback threshold and treats max-depth misses as lit; it barely changes these errors and is not selected. None establishes a hall fix, contact/seam correctness or frame-time acceptance.

Only arithmetic memory bounds were investigated: hypothetical two-depths-per-RGBA packing would make4x128 about20.45MB and8x96 about23.00MB for26lamps, against today's25.17MB logical production atlas. No packed runtime/GPU layout exists; the arithmetic is not a32-bit game-memory result. Do not publish a larger atlas or these source counts from this diagnostic.

Evidence: build/room3d-publication/43/build/mansion/game-goal-10c/hall-shadow-budget, including frozen-inputs.json, probe.cpp/probe32, cache_baseline.cpp/cache-baseline32, production.glsl, frame/maps/reference data, analyses/results and both comparison PNGs. Inner probe/time receipt exits0 (8m40.72s, peak RSS51552KiB); outer exec wrapper reported143. All expected artifact lengths were checked and hashed before analysis, no duplicate probe was launched. The probe-receipt.json records both results. GPU analyses exit0.

Hall glass preflight separately confirms that the two current512x512 window pictures include painted frame/wall. Simply dissolving them would fade that architecture. Direct original-USA plane inspections and original backgrounds are retained in hall-glass-authoring; actual glazing/frame correction remains open, with no asset change or hall sign-off.
