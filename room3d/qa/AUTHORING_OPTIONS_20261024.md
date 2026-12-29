# Opt-in authoring controls

Claude mailbox #161 authorizes these changes. Existing readings keep their
default geometry, pixels and lighting; prechange default mesh/grout hashes are
recorded in `AUTHORING_DEFAULT_BASELINE_20261024.json` and checked by the new
authoring-option tests.

- Top-level `art_source = "original"` reads native PAK/TIM pixels directly from
  the supplied RDT asset tree. Return stages 6/7 use stage 1/2 backgrounds. It
  never falls back to HD pixels, guesses inset stride or enlarges the image.
  The default remains `"hd"`. Missing source images remain missing, and
  malformed source/mode/camera identities fail. This does not waive density
  or 4K material/unique-art quality gates.
- Ordinary chandelier entries may select `globe_material`, `globe_rings` and
  `globe_segments`. Defaults are `glow`, 6 and 10. Light positions, strength
  and rig generation are unchanged; selected material emission remains an
  explicit material property.
- Sconces may use `style = "bare_candles"`, with one or three candles. These
  have closed brass cups, wax, wicks and flame meshes. The profile resolver
  uses their actual flame centres. Existing sconce styles keep their geometry.
- Library exemplars may combine rectangular `tile = [across, up]` periods
  with scalar or paired grout `width`/`every`. Width is a complete physical
  joint, split across wrap boundaries. A count-one joint changes only the
  outer strips. Existing scalar computations are retained; new rectangular
  spacing finer than the image can represent is rejected.

The eight new tests check prechange default bytes, lighting/geometry centre
agreement, source pixels/caching/return selection without HD lookup, unchanged
grout interiors, grid/board parity and malformed inputs. These are authoring
contracts, not room, final material, native gameplay or performance acceptance.
