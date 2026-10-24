# Scoped modern action zones — private implementation

`[[action_zone]] modern_only = true` emits `zone_modern SLOT X Z WIDTH DEPTH`
inside the existing `RE1LAYOUT 1` sidecar. Absent or false emits the exact existing
`zone` line. Existing `zone`, `shift_x`, `stretch_x`, collision widening and door
arrival widening keep their established behavior in both configured camera modes.
No actual room reading or installed sidecar is enabled by this checkpoint.

The portable runtime caches modern rules separately by file stage / room /
character variant. It selects them only at original door/action setup through
`ModernCamera_Enabled()`, the stable configured flag. It does not use transient
`ModernCamera_Active()`, which is false while room loading or scripts suspend the
view. Parsing both scopes before selection also avoids a classic-first cache
read permanently discarding modern rules. Selection applies when the original VM
sets the record; this is not a new per-frame camera-mode mutation or live config
hot-reload mechanism. No renderer, GPU/resource load or Room3D availability query
is introduced by the patcher.

Only the first four u16 fields of the copied record are replaced (X/Z/width/depth).
The original 16-byte generic / 24-byte door source record and the entry's other
8 bytes remain unchanged. Existing legacy widening is applied afterward as before.
The existing cmd_door_set and cmd_room_action_set callers remain authoritative;
this does not add a new item-model action route or change scripts, facing, locks,
keys, handler/probe flags, destination, arrival or yaw fields.

The new parser accepts bounded decimal fields and only whitespace after the last
field, rejecting overflow, bad size/range, partial/overlong lines and extra tokens.
At most eight modern rules are stored; a repeated modern slot uses its first valid
rule. Authoring rejects duplicate slots, nonboolean modern_only, invalid fields
and more than eight scoped rules. The legacy parser and emitted bytes are retained.
Slot/pointer/record-size guards prevent a malformed call writing a partial copy.
All new metadata is fixed-size; no decoder, cache, thread or texture allocation is
added. No new translation unit or platform dependency is needed.

The 10F0 study remains unapplied. Its source slot 0 is `(13700, 960, 1700, 1900)`;
the proposed scoped zone is `(13700, 960, 2550, 1900)`. The original 24-byte record
is `8435c003a4066c0701001f058604ec7700003c0f00043381`; only bytes 4/5 become `f609`.
The remaining 16 bytes, including direction/sfx/type/camera/lock/destination,
arrival `(30700, 0, 3900)`, yaw `1024`, key `0x33` and probe flags `0x81`, are kept.
The source audit verifies the identical door opcode in original 10F0/10F1/60F0/60F1.
`MODERN_ACTION_ZONE_SOURCE_20261024.json` records the four RDT digests and fields.
The bust owner's blueprint and initial-rectangle separation proof remain in its
private `43-bust-room` worktree; initial separation does not clear later live
script states or native interaction acceptance.

Initial targeted checks passed 11 tests in 11.420 seconds on explicit llvmpipe:
existing legacy harness, actual 32-bit reader/patcher, cached mode selection,
transient camera flags, collision/stretch invariance, strict malformed cases,
exact record/entry retention, distinct stage/variant cache probes, real four-RDT
records, geometry/texture export byte parity and original StretchTests. The
immutable main baseline's action serialization also matched all 160 current
readings / 2 legacy action zones byte-for-byte. Exact parent source checkpoint `e1d225a` was then merged without action-code
changes. Merged targeted checks passed 24 tests in 15.763 seconds plus all 4
source_joint checks in 0.025 seconds. The final full suite passed **954 tests in
791.706 seconds**, exit 0, on explicitly verified llvmpipe. Current main `e69c2be`
is included; its post-source changes were only QA/material-study receipts.

The private Win32 build freshly compiled all **114** translation units and passed
its dependency-aware post-main-sync rerun. PE SHA-256:
`ccf5e8556ea1d71414cefd1ae5433e514ce84f936a1063502e8d68165c426bf6`.
The shared FFmpeg prefix was reused by symlink. Platform and whitespace checks
pass. No new translation unit/source-list entry or /GL/LTCG was introduced.
`MODERN_ACTION_ZONE_VALIDATION_20261024.json` records exact source, log and PE
hashes. The combined BC7/runtime worktree remains frozen and unchanged.

Native configured/classic comparison, real facing, locks/keys, destination/arrival,
adjacent live action states and both actors still require primary-owned validation.
No install, main merge or final door/room acceptance is claimed.
