# Actual Linux32 monotonic platform control — 2026-10-24

Compiled the actual candidate `src/game/Profile.cpp` and complete Linux `platform.cpp` as separate 32-bit, optimized translation units. The candidate uses `clock_gettime(CLOCK_MONOTONIC)`, subtracts a fixed integer origin before conversion, and normalizes its return to binary64. Link-time section collection removes unrelated SDL services; the resulting executable links libc32 and C++ runtime libraries, with no SDL dependency. Source and executed-artifact hashes are in the companion JSON.

The actual clock/profiler console completed 100,000 attempts: 100,000 retained, zero rejected, zero direct or stored reversals. The observed clock span was 0.000202–45.180329 milliseconds; the smallest observed positive difference was about 43 nanoseconds. This observed difference is not a guaranteed clock resolution. Direct-header and Globals-first layouts matched; pointers were 32-bit and the x87 control word remained 0x037f.

All seven actual candidate 32-bit unit cases passed (0.501 seconds), including genuine backward/nonfinite rejection, platform routing, invalid presentation samples, default-off behavior, and completed-only flushing. Platform-boundary, Python syntax, and whitespace checks passed. The probe banner still prints standard-library chrono metadata; the selected clock in this control is the actual platform API, not chrono.

Reproduce compilation from this worktree with `python3 room3d/qa/profile_tick_probe_build.py --out <empty-private-output> --candidate-linux <candidate-worktree>`, then execute `profile-platform` in that output directory. The helper compiles only; it never launches the probe. The recorded run used a fresh private working directory. Console objects, executable and log were hashed and pruned afterward.

This clears the earlier missing-SDL execution hold for the revised Linux candidate. It does not measure gameplay or certify a room maximum. No game, GPU, Wine, production-source edit, installed binary or frozen mirror PE was involved.
