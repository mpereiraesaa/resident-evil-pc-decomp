# Hall shadow diagnosis — 2026-10-21

Status: investigation, not hall acceptance. Selected B energy, installed room geometry, and play-folder files remain unchanged.

## Controlled native comparison

Two disposable gallery fixtures use the same geometry, materials, camera shots, private physically aligned sconce positions, and main62c25f4 executable. Its SHA256 is `1e49782d63464ffaa5323ad34d3b818c2c8ea8b6cc9d0364c9bce906236c1407`. Both complete9/9 commands; all four1280×720 PNGs were reviewed.

- Static-shadow atlas forced fully visible: large upper-wall/ceiling wedges disappear.
- Contact AO forced to1, static atlas retained: wedges remain.

These caches deliberately omit shading terms and are marked DO_NOT_INSTALL. They are not candidate lighting. Private evidence: `build/mansion/game-goal-10c/hall-term-diagnostics/term-isolation-result.json` in worktree43.

Earlier exact-surface refinement (190,386 triangles, original materials/UVs retained) completed a textured native9/9 gallery run, but retained the wedges. Mesh refinement is rejected as the primary remedy.

## Exact-ray checks

Private CPU ray checks identify genuine gallery slabs, window arch geometry, cornice boxes, and sconce geometry between sources and sampled receivers. Some clear exact rays also receive partial/full shadow in the128² face atlas, so coarse shadow-map coverage remains relevant. These samples do not justify removing architectural casters.

Pixel rays use the actual runtime RDT camera and camera-specific ceiling cutaway. The art-comparison cameras carry a3000-unit Y offset and must not be substituted for runtime cameras in this diagnostic.

## Rejected filter prototype

A private RTX3060 GLSL prototype estimated finite-source penumbra from central blocker taps. It broadened a synthetic distant edge from32 to236 partial pixels, but introduced a.416 visibility jump (baseline.058). It misses blockers when the centre ray is lit. This is rejected; no production shader was edited. A solution must search for blockers across the source footprint and preserve contact, continuity, cube seams, and frame time.

## Validation and limits

The combined committed tree of main62c25f4 passes792 Room3D tests (693.826s), Windows cross-build and a separate root-main rebuild. This validates the published PCF/geometric-normal/Fresnel fixes and shared tools; it does not establish full hall visual or performance acceptance. No new production change is claimed here.

Completed diagnostic staging was pruned after terminal/pass receipts, executable hashes and lossless PNG identity checks;1,051,803,048 bytes removed. Source fixtures, caches, logs and full-size PNGs remain.

## Finite-source reference

A separate CPU BVH reference traces64 source-disk samples per light toward a96×96 west-wall receiver grid, using the authored source radii and unchanged B energy. Compared with exact point rays, the authored finite sources remove the severe near-fixture wedges; increasing the radius fourfold is not necessary for that result. This is a geometry/visibility reference with white Lambertian material, not a game screenshot or calibrated material review. The comparison image is `area-shadow-prototype/west-wall-reference.png` in the same private evidence directory.

The next candidate should represent finite emitters without the central-ray failure demonstrated above. A bounded set of independently baked source positions is worth testing: it handles near-fixture parallax that a single point depth map cannot capture. Measure sample convergence and frame time before choosing the sample count or changing production caches.
