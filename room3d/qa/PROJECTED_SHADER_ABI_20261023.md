# Projected UV/depth shader interface — 2026-10-23

## Problem and change

The Wine runtime-compiled projected-model VS wrote TEXCOORD1 linear depth
to register3.x; our native cached modern projected PS read register1.z.
Actual binding audits confirmed the shadow SRV and lighting CB were present;
this is a compiled shader interface mismatch, found in our own source and
shader outputs. No original executable reverse engineering was required.
It produced repeated vertical stripes on ROOM40E0's translucent water.

UV.xy and linear depth.z now share one float3 TEXCOORD0 varying in the
quad/model vertex shaders and their legacy/modern pixel shaders. Cached
projected PS, actual runtime Wine VS and runtime legacy PS now agree on
register1 mask7 float32 for TEXCOORD0, register2 mask15 for COLOR0.
Quad depth stays zero; projected-model depth remains input.pos.z.
The OpenGL branch, vertex data, geometry, light algorithm and defaults are
unchanged. Production contains no diagnostic shader bypass/audit hooks.

Only kModernProjectedPS was regenerated. The other eight arrays remain
byte-identical and their exact source dependencies unchanged. Generator
--verify validates the updated nine-cache manifest. The installed native x32
Lutris d3dcompiler_47.dll was used without downloading/redistributing it:
SHA256 b35b96b1eb5539a3748b98643172681f9b74d0ec726b05f8c2c248c10888e9a5.
Three regression checks verify the compiled cached signature and both
shader interfaces. The private complete Windows cross-link passes.

## Native diagnostic evidence

Four 17/17-command trials, three fixed views 0/1/3 each, all 12 images
reviewed. Original TIM selected only for water CRC FB97FC68; mesh unchanged
f9e40e80e610ee8bc23488082dd058aa8d4313840b5a1304b57922a377e9fec2.
Unchanged modern shading reproduces stripes. Legacy-only projected shading
removes stripes but changes water brightness (diagnostic only). Actual ABI
fix removes stripes for both actors while retaining modern lighting.
Fixed private PE: e9c75a47bb12edb67a5245bb90483ad633018a0d2faf0194a4c4753ae724bc7f.
Chris17/17 in88.61s, Jill17/17 in86.10s.

| Trial | Whole max ms | After-ready max ms | Eight-second idle max ms | GPU mean/max ms |
|---|---:|---:|---:|---:|
| audit-modern-chris | 3918.45 | 138.01 | 21.44 | 3.184/21.572 |
| legacy-projected-chris | 3918.46 | 110.96 | 20.87 | 3.000/16.255 |
| abi-fixed-chris | 3920.04 | 261.66 | 21.20 | 3.388/195.917 |
| abi-fixed-jill | 3917.97 | 610.37 | 20.99 | 3.280/18.793 |

Whole/after-ready/GPU windows include boot, streaming and captures. Idle
excludes the first overlapping rolling window. No matched speedup claim.
Broad overlapping translucent water boundaries and coarse fixture/door
shadows remain. Frozen actors, cleared events and fixed cameras provide
no gameplay or full-room DoD acceptance. ROOM40E0 lighting remains private.

Clean production-candidate full suite passed: 912 tests in575.991s on
explicit llvmpipe (LLVM20.1.2,256bits), with platform boundary, diff and
nine-cache verification passed. Complete private Windows cross-link passed;
root PE remained unchanged. A relink changed only PE headers: every section
is byte-identical between candidate81d2c34ec216fad8da1bb85bb0c89dd4ba83ab6817db5a29b3e37093986dd67f
and a513cb47d5f193105065a9343efedd3b63aff34d6e0c93f5eb8880ee901950ad.
Clean native menu smoke is still pending on the shared GPU queue before
publication. First menu smoke completed20/20 commands and four reviewed
water views but failed the menu assertion because the harness sent C
(action) instead of Z (inventory). It is not counted as a menu pass; corrected
Z/V native trials are queued. No runtime change was made for this harness
error. Neither main nor the installed executable has changed at this checkpoint.

Reviewed diagnostic capture SHA256 receipts:

audit-modern-chris:
- gameplay-0006.ppm: `a3881c786257dee9f9a3478ad1dfd24ed37ee474ab4b518bc2f1f7cb2ac1c582`
- gameplay-0010.ppm: `1f2097ff6c36eb30b272b94b357d0c8da69b39cdd9b5b4d83d447ed25ab9495c`
- gameplay-0014.ppm: `f5668fa0ff30c88f4a9b679612ca7fe7465149e0dae6fb19a84102093eaae63b`

legacy-projected-chris:
- gameplay-0006.ppm: `885ac7ba7ab47b3299cef7737e7be4223cd0d6affe4e101f8b94894016f066bf`
- gameplay-0010.ppm: `cffaa240aa49e908e9f6370fc69dcd4e6176f9f206cbf387195212afd8bee429`
- gameplay-0014.ppm: `a5f0eae09053b5500aaee4ef8505b4ce48b3f7bd7199b884d1f9086966a726e6`

abi-fixed-chris:
- gameplay-0006.ppm: `6dd3b40f29eda10da704c60d1107257562431d4d527cd2eac303242652106d8d`
- gameplay-0010.ppm: `102328306648a2d7965fab45cbadaff182f6087cd49835a8b42ad71e30b35dd0`
- gameplay-0014.ppm: `7f632813901f974efee2339804bd5b47f53e23354dda60b89c96e7891f592a28`

abi-fixed-jill:
- gameplay-0006.ppm: `0fc1e7637687db835e15c59b01e25b3f037373c9af0407fc4d25c105948e4ac6`
- gameplay-0010.ppm: `1ab3b788b24fbb2bd731f4c762ffbb7398b21cd2921977dbb343cbc3b3d68a38`
- gameplay-0014.ppm: `7cc0076bb0d1375fa3192448aa8316dfb86b3ff57287054d4d6314a8dd128127`

Completed four diagnostic output folders pruned: 497596223 bytes. Tools retained.

## Clean production candidate native smoke

Chris20/20 in96.60s on candidate
a513cb47d5f193105065a9343efedd3b63aff34d6e0c93f5eb8880ee901950ad.
Actual room-events include menu=1 followed by menu=0; normal Z/V inventory
open/close assertions pass. All four water captures reviewed (fixed0/1/3
and restored room after inventory): regular stripes remain absent, modern
lighting retained. Menu transport is checked, not a pixel review of inventory.
The repeated legacy translucent boundaries remain. A clean Jill confirmation
is queued behind other GPU jobs; it is not counted as passed. Both actors
already passed the same shader interfaces in the private diagnostic build;
production excludes only its test/audit hooks. No room/gameplay sign-off.

Whole max 3917.66ms; after-ready emitted max 449.53ms; eight-second idle max excluding first rolling window 20.02ms; GPU weighted mean 3.355ms and max 20.309ms. No FPS improvement claim.

Reviewed PPM capture SHA256:

- gameplay-0006.ppm: `4fd0123de4af9f78392a471218550fdb6fde9583c374cec389f231640356152a`
- gameplay-0010.ppm: `834410eba937f8de92b4365aa6744b4f0c40debf2497bd9c31e14b30d2c3f84c`
- gameplay-0014.ppm: `9d71da4d2b0fd028d11fa1605a1149848f73b5aefce9ec301acfc602412a59ce`
- gameplay-0018.ppm: `68ef42fea7aadb8638ed78a6a58cec5aa31c4ce53eeab5f9faa0df5782f42327`

The completed full suite, Windows link, native clean Chris smoke and both-actor
shader isolation clear this specific renderer interface fix for publication.
Room40E0 profile installation and whole-room fidelity are separate pending work.

## Main build, installation and reviewed-output cleanup

Root main fast-forwarded to db6ac50 after the recorded checks. The actual
current-main complete Windows build passed. Every PE section is identical
to the native-tested clean candidate a513cb47d5f193105065a9343efedd3b63aff34d6e0c93f5eb8880ee901950ad;
only PE header bytes differ. Root build/installed executable SHA256:
`6e44a3e462127cc5463425d8a72966c924e78af473cf76d1a7d5518089a3b49f`.
It replaced the previously installed packed-mip executable
`2debec6e6801bf404ca27047c3dd542fdce37437a210e2c1d639aede83ec4fb1`.
Installed only the executable, from current main, verified by readback;
in-memory rollback, no retained backup/copy and no room data edit. Canonical
installer tool: build/local-qa-tools/install_projected_abi.py.

First C/V harness attempt failed the inventory assertion (not a menu pass). Its four reviewed water captures SHA256:

- gameplay-0006.ppm: `7d93bcd0bd168d315ee697fcf50b242cbc98fec12e8e793df653787b45ac6c75`
- gameplay-0010.ppm: `920c8d58f3c96f51f8609c765706f94d2511553fc0a4710937e894d9b85fd576`
- gameplay-0014.ppm: `59d2f79f2b7652e9873584726dff1c3db9278c43237f95c15cf567e50dc172a4`
- gameplay-0018.ppm: `5e5050ed8f08cd7c08d767d56a4432bee0be3a5c45dafccf848c515dc8cdfed9`

Completed reviewed production-abi-chris output removed: 128786225 bytes.

Completed reviewed production-abi-ui-chris output removed: 128784847 bytes.

Clean Jill follow-up remains live on the shared queue; its active fixture,
cache, candidate and reusable tools remain until that result is reviewed.

## Clean Jill follow-up completed

Jill20/20 in98.11s on the same clean candidate
a513cb47d5f193105065a9343efedd3b63aff34d6e0c93f5eb8880ee901950ad.
Normal Z/V inventory open/close assertions pass. All four fixed0/1/3 and
post-inventory water captures reviewed: regular stripes absent, modern
lighting retained, broad legacy overlap boundaries still visible. Mesh
SHA remains f9e40e80e610ee8bc23488082dd058aa8d4313840b5a1304b57922a377e9fec2.
This completes the clean production both-actor smoke; no full-room or
gameplay acceptance, and no matched FPS improvement is claimed.

Whole max 3918.71ms; after-ready emitted max 504.55ms; eight-second idle excluding the first rolling window 20.66ms; GPU mean/max 3.310/16.398ms.

Reviewed PPM SHA256:

- gameplay-0006.ppm: `4fd0123de4af9f78392a471218550fdb6fde9583c374cec389f231640356152a`
- gameplay-0010.ppm: `834410eba937f8de92b4365aa6744b4f0c40debf2497bd9c31e14b30d2c3f84c`
- gameplay-0014.ppm: `9d71da4d2b0fd028d11fa1605a1149848f73b5aefce9ec301acfc602412a59ce`
- gameplay-0018.ppm: `1f7d477d5877d4e118ef65b065b978145ce211cde20b57ff45ea4fe7c931eeb4`
