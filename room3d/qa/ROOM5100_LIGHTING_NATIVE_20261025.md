# ROOM5100/5101 warehouse lighting native review

The installed owner geometry was held fixed: both OBJ aliases SHA-256
`123b940e1be6e61a9d813c411347964f0a0779c9b25c665191ef0a77674a76f4`,
camera aliases `d66cdb936f71cda542072795210eb75d2a23e5fdf722f06b4598968a40dfde11`.
The source script ray-binds 24 samples to four pairs of ceiling tubes, two to
the caged bulbs, and two to the pale panel. Five virtual lights are disabled.
Both aliases export the same 28-light file. The 32-bit offline baker hit a
14,454-triangle cache for each alias.

Original reference: `assets/USA/Stage5/RC5100.pak` through `RC5107.pak`
(decoded locally); RDT cameras 0–6. The original art is strongly red-orange
around the tubes and cages. The initial profile was too brown/cool. Its `tint`
setting did not affect these explicit sources; the final candidate changes
ambient and the actual tube/bulb colours. Native fixed cameras 0, 1, 3, 4 and
5 now have an amber cast closer to the original. Whole-frame RGB means for the
final Jill camera 0 were source `[55.3, 22.9, 12.6]`, native
`[51.3, 25.7, 14.7]`; camera 1 source `[53.6, 22.4, 12.9]`, native
`[53.3, 25.8, 13.9]`. Those means are guides only because the rendered
geometry and character change image coverage.

Native evidence used the installed Win32 executable SHA-256
`91ed6783a16ef5395aa742cf0f6cb16e520869c65f0ef5d644ea200e5aa85005`,
1280x960, modern camera, RE1_PROFILE=1, isolated Wine prefix and the shared
GPU lock. Chris fixed cameras 0–6 passed 34/34 on the previous warm candidate;
the final colour candidate passed 18/18 in representative cameras 0, 3, 4.
Jill final candidate passed all seven fixed cameras plus four free views,
50/50, with both alias cache hits. Full-size frames were inspected, including
the two eastern free views. No light leak or black lighting corner was seen in
those views.

Final quiet window: Chris fixed views presented-frame max 19.68 ms, 0/121
over 25 ms, sampled GPU max 3.87 ms, whole tick max 34.62 ms; Jill fixed/free
max 19.11 ms, 0/121 over 25 ms, sampled GPU max 3.82 ms, whole tick max
34.09 ms. The game paces whole ticks at about 33 ms. Earlier transition and
QA-command windows had spikes; this is not a zero-spike whole-session claim.

**Owner follow-up:** RC5102 shows an overhead opening, floor grates, boxes
and a small console; native camera 2 is dominated by a near-black sloped
surface and close cage plane. RC5106's bright machinery is also under-seen
behind the native cage/equipment and character. Those geometry/material and
framing differences account for the large colour/brightness mismatch in
cameras 2 and 6; this lighting profile does not repair them. The owner was
notified in the mailbox. A full lit story-route replay remains open.
