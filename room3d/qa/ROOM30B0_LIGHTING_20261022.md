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
profile. Paired offline bake passed: 3,280 triangles, four lights, cold 1526.95 ms,
variant cache hit 55.2985 ms. Cache d3e8ee8f-8416ff3b; finite corner values
and unchanged frozen owner files verified.
Native plan: eight fixed mesh-camera views and four free views (north plaque,
west hatch, double door, tall junction) per character. Both characters completed 52/52 manual commands; 24 native captures reviewed.
Diagnostics: 24 fixed-camera lock rows and eight unlocked free rows per actor.
Plaque and double door readable; hatch partly obscured by actor. Last free view
is a ceiling close-up, not a full tall-junction orbit. Visible coarse stone
repetition, flat rock silhouettes and ceiling/door texture seams remain owner
polish limits. Actual loaded variants and executable hashes recorded.

Settled manual final intervals: Chris/Jill 60.1–60.6 FPS, maximum frame ticks
33.56/33.32 ms. Whole-session maxima 3907.54/3918.67 ms; intervals emitted after
texture readiness max 83.39/226.58 ms; texture upload ticks 4.83/6.05 ms. Boot,
capture, loading and forced switches are included in whole-session measurements;
first emitted interval after readiness can overlap loading. These are not
GPU-time or strict 16.7-ms claims. Fixed holds are capture-to-delayed-inspect;
free holds are inspect-to-delayed-capture (Driver.after delays before command).

Nineteen focused lighting/export/deployment tests, boundary and diff check pass.
Normal-paced both-character walks are running. Windows build, final walk review
and guarded installation remain pending. No play-folder lighting installed.

Known owner limits: flat rock walls and plaque fit about 70 px short at the
north edge in original camera 2. Previous owner walks 31/32 both passes with one
route leg blocked between corridors. Boulder events/story are disabled in QA;
no boulder traversal or full-room gameplay acceptance is claimed.

Evidence root: build/room3d-publication/43/build/mansion/game-goal-10c/
room30b-lighting-v1/{frozen-inputs.json,source-camera-evidence.json,
reading-sources.json,original-camera-board-corrected.png,active-job.json}.
