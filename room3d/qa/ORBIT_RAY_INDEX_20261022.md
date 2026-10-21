# Orbit ray-query integration — owner ACK384

The offline orbit Room now builds and reuses three conservative spatial indexes: solid geometry, floors and shell. Leaf tests retain the existing two-sided Moller-Trumbore conditions, strict distance cutoffs and first-input-triangle tie ordering. A label exclusion filters shell leaf hits without building an extra whole-room index for every object. Existing public exhaustive `first_hit` and `ray_hits` functions remain available as references and for other callers. No pose acceptance rule, game renderer or collision changes.

Nine CPU-only tests pass: empty/degenerate/parallel/zero rays, near/limit boundaries, equal-distance ties across leaves, exclusions with original IDs, translated edge/vertex hits, non-finite primitive isolation,300 random queries, invalid arguments and exact synthetic Room decisions/poses. Bounds are conservatively padded; the final triangle predicate is unchanged.

Integration comparison uses the actual pre-change orbit source from6800c75 and frozen hall1060, stairwell10B0, courtyard3000 and greenhouse10C0 meshes. All800 real-room rays match nearest IDs and distances exactly. Eighteen selected objects have identical pose names, eyes and targets, including a zero-pose stair object. All223 greenhouse object counts match the saved canonical gate's1987 poses. This does not prove every greenhouse pose coordinate or constitute render review/gate/room acceptance.

Observed200-query times (seconds, exhaustive/indexed): hall7.563/0.308, stair8.907/0.100, courtyard4.227/0.067, greenhouse8.993/0.194. Three-index construction costs1.22–2.64 seconds per room. The complete greenhouse count pass takes9.294 seconds excluding construction. These are CPU component timings with concurrent native QA/full-suite activity; no isolated whole-gate or game speedup is claimed.

Evidence is retained under worktree43's `build/mansion/game-goal-10c/ray-index-prototype/integration-{unit.log,rooms.json,all-counts.json}`. Full combined tests, Windows build, latest-main merge and publication remain pending at this checkpoint. Authoritative room inputs/hashes are recorded there; no room files or installed assets changed.
