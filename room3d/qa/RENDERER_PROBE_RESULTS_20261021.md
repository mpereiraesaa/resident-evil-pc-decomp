# Rejected renderer micro-optimizations (2026-10-21)

These private experiments did not change production code or reduce source
samples, shadow taps, fog, or fixture energy. They ran on the RTX 3060 Laptop
GPU under the shared root GPU lock. Times are alternating isolated GPU query
medians, not whole-game frame rates.

| Candidate | Baseline ms | Candidate ms | Numerical checks | Decision |
|---|---:|---:|---|---|
| Project receiver normal into cube-face basis once | 0.765440 | 0.760832 | 2,097,152 visibility samples, no differences | Reject: under 1% gain |
| Two component gathers instead of four packed-depth reads | 0.617984 | 0.613376 | 2,097,152 visibility samples, no differences | Reject: under 1% gain; additional GL extensions required |
| Delay capsule-ray normalization until broad-phase overlap | 0.161792 | 0.172544 | 2,097,152 GPU samples and 1,048,576 float32 boundary probes; no false rejection or image difference | Reject: 6.6% slower |

The gather probe required both `GL_ARB_texture_gather` and
`GL_ARB_gpu_shader5`; its first compile failure is preserved separately.
The capsule predicate conservatively expanded the cylinder by 0.25 units
before squaring its comparison. It retained extra near-boundary work rather
than discarding rays that could shadow the receiver, but the extra arithmetic
and control flow outweighed the saved normalization in this benchmark.

Private reproducible inputs/results are under
`build/mansion/game-goal-10c/{pcf-face-prototype,pcf-gather-prototype,capsule-defer-prototype}`.
These results do not justify adopting the extra complexity or claiming a
native performance improvement. The separately implemented opaque depth pass,
actor-ray cull and plane-aware fog reuse retain their own validation evidence;
the actual-resolution deer-room steady-frame gate remains open.
