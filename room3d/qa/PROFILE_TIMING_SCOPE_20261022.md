# Interpreting the native timing evidence — 2026-10-22

`[profile-frames] max` is a wall-clock gap between successive calls to
`Profile_Frame()`, not a GPU timestamp or an isolated room-update duration.
`MarniDX::Present()` calls it before validating the swap chain and before SMAA
or the actual swap-chain presentation. Slot averages and GPU timestamp reports
measure different quantities and must not be substituted for this gap.

The Windows legacy AVI backend uses MCI, which renders into the game window
independently; it does not call the Marni presenter for each movie frame.
The modern video backend does use Marni presentation. Therefore long gaps in
the coarse profile can include playback or transitions while the screen is
being updated by another presenter. Such a gap does not alone prove a frozen
GPU frame, a room-loading stall or movie playback quality.

In the retained ROOM3090 Chris manual log, the 3916.99 ms maximum is in the
first profile window after selection of `capcom.avi` and `OU.avi`, before the
room-picker transition into the generator room. It cannot be attributed to
generator-room lighting or texture loading. The log lacks timestamped video
boundaries, so assigning the entire gap specifically to movie playback would
be an inference; no cause or playback fix is claimed here.

Continue reporting the full-session maximum, the interval emitted after
texture-ready, texture-upload ticks and late stationary intervals separately.
The first profile interval emitted after readiness can still overlap loading.
Captures and forced camera switches can also affect these intervals. Strict
16.7 ms pacing needs an appropriate gameplay interval; average FPS alone is
insufficient.

The collector stores up to 512 intervals per reporting window. Its maximum
is over those stored intervals, so sufficiently high turbo rates can omit later
intervals before the next report. Normal 60 Hz two-second windows fit inside
that capacity. This is a measurement limitation to address before using turbo
reports to certify worst-case pacing, not evidence that the game itself stalls.

Evidence: current `src/game/Profile.cpp`, `src/marni/MarniDX.cpp`,
`src/platform/win32/video.cpp`, and private log
build/room3d-publication/43/build/mansion/game-goal-10c/room309-lighting-v1/
room3090-native-lantern-v1-chris/re1_debug.log. This note changes no runtime code,
installed files or previously recorded raw measurements.
