# Manual QA camera-lock correction — 2026-10-22

With `RE1_QA=1`, `QaMode_Update()` released camera locks every tick so skipped
room events would not leave an autopilot stuck. A manual gameplay command file
without an autopilot plan also uses camera locks to hold `fixed-view` fixtures.
QA released those authored locks immediately: camera-ID logs and completed
commands reported coverage while screenshots returned to the player's view.

The first private ROOM30A0 manual sessions exposed this. Both ran 52/52 commands
and logged eight camera IDs, but fixed-view inspections showed `lock=0` and
several screenshots repeated the same over-shoulder view. They are retained as
failed controls and excluded from source-camera visual acceptance.

Load the QA plan before deciding whether to release the lock. With no autopilot
rooms and a nonempty gameplay command-file path, manual observations own the
camera lock. Ordinary QA still releases locks, and an autopilot still releases
them even when a command file is present for its startup transport. NoEvents,
NoEnemies and production gameplay with QA disabled are unchanged.

The existing 32-bit QA regression now exercises actual flag storage: bare QA,
empty command path, repeated manual updates and autopilot ownership. Unrelated
flag bits and the adjacent original flag-bank word remain intact. The existing
look parser/plan checks also pass. Thirty-three focused QA/lighting tests,
Windows cross build, platform boundary and diff checks pass.

Native correction remains pending: repeat both actors with sixteen fixed-view
inspections required to show `lock=1`, followed by four free-view inspections
showing `lock=0`; review the actual source images against the reference art, then
complete both normal-paced autopilot walks. Command completion alone is not a
visual acceptance gate. No ROOM30A0 lighting or executable has been installed.

Private evidence: build/room3d-publication/43/build/mansion/game-goal-10c/
room30a-lighting-v1/{native-v1-rejected.json,qa-camera-focused-tests.log,
windows-build-qa-camera.log,qa_look_test}. Initial failed captures remain in
`room30a0-native-lantern-v1-*`; the corrected repeat uses separate `v2` folders.
