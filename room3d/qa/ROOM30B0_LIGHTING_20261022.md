# Boulder passage 1 lighting candidate — 2026-10-22

Private ROOM30B0/30B1 candidate, not installed or accepted. Owner handoffs
#119/#121/#130, final cave-stack-v2 materials, baseline b1cc445.

All eight original USA camera backgrounds were decoded with the existing
batch_room3d.background loader and inspected at their 320×240 source size.
The generic pak_view outputs are skewed by this asset's inset stride and are
excluded. There is no HD art and no visible lamp in these eight views; the
reading has no physical fixture source either.

Four broad diffuse helpers approximate the original yellow-green cave fill
along the west and east corridors. They do not add fixture geometry. Ambient
is neutral/olive, with no artificial lamp flicker. No owner geometry, materials,
collision, navigation, executable or hall changes.

Final installed inputs frozen: 26 variant entries / 16 unique owner files;
eight RDT cameras per character variant. Both rigs exported from this canonical
profile. Offline paired bake and native sessions queued under shared GPU lock.
Native plan: eight fixed mesh-camera views and four free views (north plaque,
west hatch, double door, tall junction) per character. Actual captures must be
reviewed before acceptance. Normal-paced both-character walks, performance,
final tests/Windows build and guarded installation remain pending.

Known owner limits: flat rock walls and plaque fit about 70 px short at the
north edge in original camera 2. Previous owner walks 31/32 both passes with one
route leg blocked between corridors. Boulder events/story are disabled in QA;
no boulder traversal or full-room gameplay acceptance is claimed.

Evidence root: build/room3d-publication/43/build/mansion/game-goal-10c/
room30b-lighting-v1/{frozen-inputs.json,source-camera-evidence.json,
reading-sources.json,original-camera-board-corrected.png,active-job.json}.
