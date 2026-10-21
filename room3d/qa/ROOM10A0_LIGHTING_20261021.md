# ROOM10A0 / ROOM60A0 finite-globe lighting handoff

Status: lighting handoff #84 installed and verified from main 8a1a83f.
This is not whole-room acceptance; painting geometry and global performance
work remain open.

The four visible opal gas globes are the only fixtures. Their physical centres
and radii come from the built `globe_lamp` geometry. Sixteen interior samples per
globe conserve each fixture's total energy, colour, flicker and phase. The room
uses 64 shadowed source nodes; there are no added lamps or windows. Dark olive
walls retain warm light and readable red boards with ambient [0.110, 0.095,
0.065], exposure 1.35. Ambient approximates indirect bounce; it is not computed
multi-bounce illumination. Hall B is unchanged.

Rejected: the initial four centre-point rig made the floor too black. Exact
floor rays hit the actual iron cups. Finite nodes recover visible floor rays:
for three sampled floor locations the visible attenuation-weighted contribution
is 0.0871, 0.1143 and 0.0689; the original corresponding principal point rays
were blocked. A first finite-globe preview still had insufficient ambient and
was also rejected. Geometry and materials were unchanged throughout.

Final source and actual Jill return each completed 39/39 native commands. All
five fixed views, both free views, and the diagnostic/modern switchback images
were reviewed at 1280x720. Jill and `room60A1.obj` were explicitly confirmed.
`room-source` selects the CPU material/projection diagnostic, not original art;
its flat grey faces are expected here. A separate actual ModernCamera=0 classic-camera run passed 30/30;
all five art views and the restored frame were reviewed. The real Z/V inventory regression completed 7/7 and its menu and return
world frames were reviewed without fog/bloom leakage (earlier point fixture).

Bake: 11,510 triangles, 51.14 seconds cold; source/return share the compact
25,718,336-byte cache `room-v1-4640036e-1a801232.bin`. Ambient-only tuning reuses
that geometry/source cache. Native cache preparation: source 432.7 ms, return
486.5 ms. Texture streaming: 11 full textures, zero failures; source 5.54 s /
max tick 18.64 ms, return 4.95 s / max tick 20.26 ms. These are observations
under development load, not isolated steady-frame acceptance. Upload latency
and frame pacing remain open.

Evidence (private worktree build directory):
`build/mansion/game-goal-10c/room10a-lighting-area/`, including source/return
`*-native-area-candidate-2`, `review-candidate-2.json`, ray audit, bake logs and
receipts. Candidate executable SHA256:
`003207a336ba5f7215fae0c36805ff2b658aa5066be5bbca3059f44bb2be0e53`.
The installed current-main renderer is SHA256
`5ff5681dc9b548c17288ef367049936d5d6e7aeb7d7f58201ea8141f4a22d71b`,
separately checked on both hall storeys (9/9 each, all four full images reviewed).
Its code sections match the final repeat build; the earlier prototype remains
identified above for historical evidence.

Still wrong: painting hangs flat and a little smaller than the original art's
forward-tilted painting (geometry owner's known limitation). No geometry,
material, collision, story or full gameplay sign-off is claimed by this report.


Final fixed-view measurements (first two profiling windows discarded):

| Camera | Median FPS | Maximum CPU entry-to-Present interval |
|---|---:|---:|
| 0 | 60.2 | 33.51 ms |
| 1 | 60.1 | 32.06 ms |
| 2 | 60.2 | 34.31 ms |
| 3 | 60.1 | 25.28 ms |
| 4 | 60.2 | 34.46 ms |

All measured holds have clear competing-workload audits. The final two-view
repeat had a deer unit subset during startup, ending 19.04 seconds before its
first capture; the complete measured interval plus a two-second guard was clear.
Its full session is not called quiet. Earlier contaminated view samples remain
excluded. These are frozen-actor fixed-camera component measurements, not display
scanout timestamps or whole-room gameplay/performance sign-off.

Installation: four lighting/provenance aliases (10a0/1, 60a0/1), matching baked
cache. Backup `backup-20261021-030028-fog-lighting-10a0`; nine files changed,
already-installed current-main executable verified and retained. Separate
executable backup `backup-20261021-025637-exe-fog-8a1a83f`. All ten plan hashes
and 38 geometry/material preimages verified afterward. Hall B remains unchanged.
No room geometry, materials, configuration or other room lighting was installed.
Receipts and final `performance-review.json` are with the private evidence above.

Validation: 804 tests from clean committed snapshot 4557abe, 25 affected
lighting/deployment tests, platform boundary, Windows and Linux builds, nine
DXBC cache checks, C++ layout/cache checks and both GPU/native renderer gates.
