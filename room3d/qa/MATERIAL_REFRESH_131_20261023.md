# Native review of the cave material refresh — 2026-10-23

Owner mailbox #131 changed olive moss blocks in ROOM3060, dry-stacked stone
in ROOM3070/3080/30A0, green stone in ROOM3090, and closed the typewriter
paper leaves in ROOM3070/30E0. Mailbox #133 synchronized the corrected
ROOM3071/30E1 geometry and projection sidecars. The new paper lighting-cache
keys had already been installed; both variant-one cache reads were verified.

The new materials remain readable under the existing installed lighting.
No lighting retune, material edit or room installation was needed for this
review. Narrower joints are visible; the olive blocks retain their colour.
Flat stone geometry, repeating patterns, coarse dynamic props and simple
furniture remain limitations. This is not full-room or story acceptance.

Eight native sessions completed, covering all real room cameras and four
free views each; ROOM3070 also had two paper approaches. ROOM30E0 camera 3
is a drawer UI backdrop and was excluded. All 82 captured images were
reviewed. The visible paper portions are clean in both characters' views,
but ROOM3070's extra approaches are partly obscured by the actor or pier.
Those views do not establish exhaustive paper or temporal flicker sign-off.

| Actual room / character | Commands | Images | Full 4K maps | Late frame maximum, ms | GPU mean / sampled maximum, ms |
|---|---:|---:|---:|---:|---:|
| 3060 Chris | 36 | 8 | 5 | 36.37 | 3.099 / 15.457 |
| 3070 Chris | 56 | 13 | 7 | 33.47 | 2.887 / 4.483 |
| 3071 Jill | 56 | 13 | 7 | 33.41 | 2.885 / 5.554 |
| 3080 Chris | 44 | 10 | 5 | 34.10 | 2.640 / 9.436 |
| 3090 Chris | 52 | 12 | 7 | 33.40 | 2.936 / 6.686 |
| 30A0 Chris | 52 | 12 | 5 | 33.30 | 2.684 / 8.147 |
| 30E0 Chris | 32 | 7 | 6 | 33.35 | 2.788 / 10.593 |
| 30E1 Jill | 32 | 7 | 6 | 33.70 | 2.754 / 8.437 |

Settled FPS was 60.1–60.6 (3060: 60.2–60.6). Whole-session maximum frame
intervals were 3909.87–3920.12 ms; maxima emitted after texture-ready were
96.02–701.34 ms. These broad counters include boot, loading, screenshots
and camera switches. Upload maxima were 4.34–5.95 ms. Late maxima retain
the final two emitted intervals in each hold and can still include a
straddling capture interval. GPU timestamps exclude CPU and Present/vblank
waits; not every frame returns a sample. No strict 16.7 ms pacing or matched
baseline improvement is claimed.

All sessions used native 1280x960, SMAA and interpolation, and the same
immutable runtime SHA-256
`a923b227808f7ba6660078d47b5a78c876fb5810b3cf4c060c1ab6698023b862`.
The exact staged geometry, rigs, cameras and projection sidecars match the
178-entry immutable owner snapshot. Both variants are byte-identical for
those files in each room. Six rooms were reviewed with both paper rooms
using both characters; single-character material reviews do not replace
the existing movement or story checks. Actual loaded variant names and
all used MTL maps were verified. Full-resolution maps matched frozen bytes;
all texture streams completed without failures before manual observations.

Evidence:
`build/room3d-publication/43/build/mansion/game-goal-10c/material-refresh-131-v1/native-final-133/`:
`frozen-inputs.json`, `bakes-verified.json`, `native-jobs.json`,
`native-reviewed.json` and each session's pixel-verified `png-proof.json`.
Room events were disabled; no new movement, interactions, cutscenes or
story play-through is proven by this appearance review.
