# Typewriter paper proposal CPU evidence — 2026-10-22

ROOM30E0 native images show view-dependent white stippling on the paper. The
generic table/typewriter builder emits opposite-winding paper quads at identical
positions, with different baked corner colours. A depth conflict is plausible;
no native A/B has proved its cause or resolution.

A concrete proposal replaces only those two quads with the existing
furniture.prism helper, preserving the outline and position with a nominal
six-unit closed paper leaf. Owner ACK requested in mailbox #519. No shared tool,
owner reading, room asset or renderer has been changed.

A private synthetic-table regression executes the proposed source replacement
in memory, changing no repository file. Current output: two sheet faces, one
coincident pair, zero thickness. Proposal: six faces, no coincident pair,
closed edge incidence and exported normal thickness 6.0717 units (vertex
quantization). CPU geometry evidence passes; native A/B remains required.

Evidence: build/room3d-publication/43/build/mansion/game-goal-10c/
room30e-lighting-v1/{paper-coplanar-evidence.json,paper-leaf-proposal.patch,
paper_leaf_cpu_regression.py,paper-leaf-cpu-regression.json}.
