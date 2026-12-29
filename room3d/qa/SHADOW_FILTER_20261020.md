# Static shadow comparison filtering

Four existing depth comparisons now use bilinear weights instead of equal quarters. Encoded depth, receiver-plane bias, atlas size, cache keys and light energy are unchanged. HLSL and GLSL share the equations; all seven DXBC caches were regenerated and verified.

The real RTX3060 GPU regression sweeps a single opaque shadow edge across one texel. The old shader fails with a maximum visibility jump of0.5; the revised shader passes at0.015007. Moving actor shadows, the final light/atlas row, finite output and local HDR bloom also pass. Diagnostic results are in `build/mansion/game-goal-10c/pcf-weight-gpu/results.json`; the intentionally failing old-shader control is `pcf-baseline-gpu.log`.

Native Win32 candidate checks captured the installed selected-B hall and upper gallery at1280×720, using unchanged installed geometry and light rigs. Both runs completed9/9 fixture commands. Four full-size views were reviewed under `hall-shadow-pcf/room1060-native-2` and `room2030-native-2`. These are visual component checks; concurrent CPU work invalidates performance conclusions. The first hall runner's expired one-shot menu bootstrap was rejected; only the fresh standard-handshake runs are used.

Validation:787 Room3D tests pass, Windows cross-build passes, shader-source/DXBC fingerprints match, and platform boundary passes.

The hall's complete shadow-band sign-off remains open. Native gallery review still reveals large triangular shadows, with fixture-source alignment under investigation: generic sconce lights sit below their actual bulbs, allowing metal cups to shadow the upper walls. An isolated profile experiment corrects those positions while retaining B's energy and colour. No room, light rig, cache or executable is installed by this filter change.
