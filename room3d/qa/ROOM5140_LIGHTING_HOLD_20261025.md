# ROOM5140/5141 lift-gate light box: owner geometry hold

The private profile samples the installed OBJ SHA `3ef8970a` at nine real
luminous faces: two on the lift-gate light box, one on the red double-door
sign, and two on each of the three ceiling strips. All samples hit the
intended glow mesh. The 2,862-triangle 32-bit bake and alias cache hit pass.

Chris fixed cameras 0–6 passed 34/34 steps on current-main cross executable
SHA `d709f496`. RC5140's gate corridor remains darker than the source art.
Increasing only the gate light box from intensity 0.60/range 5,800 to
0.95/range 8,000 made almost no change to the corridor pixels.

The light box glow is on plane x=13930, while the iron gate frame has a front
plane at x=13880. From both light-box samples, rays toward the corridor floor
at x=12000 and x=9000 first hit that iron frame after 23–47 room units.
The exact ray hits are recorded in `ROOM5140_SOURCE_LIGHTING_20261025.json`.
The light box needs an exposed face or an opening in the frame so its light
can reach the corridor. Claude owns this room geometry; the fixture finding
was sent through the mailbox. No ROOM5140 lighting was installed or merged to
main. The private profile remains a trial until the owner publishes a fix.
