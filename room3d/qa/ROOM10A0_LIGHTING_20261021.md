# ROOM10A0 / ROOM60A0 finite-globe lighting candidate

Status: native visual component reviewed; performance, publication and install
remain pending. This is not whole-room acceptance.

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
This includes the privately validated deferred-source-fog renderer; the lighting
must not be installed until its performance and publication gates pass.

Still wrong: painting hangs flat and a little smaller than the original art's
forward-tilted painting (geometry owner's known limitation). No geometry,
material, collision, story or full gameplay sign-off is claimed by this report.
