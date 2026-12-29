# room-flow/env.sh : source it first. Set RF_W (your worktree) and RF_S (your
# scratch folder) before sourcing; RF_PREFIX (wine prefix number) and RF_QA
# (walk output folder) default as below. Nothing here touches another agent's files.
: "${RF_W:?set RF_W to your worktree, e.g. build/room3d-publication/revisit}"
: "${RF_S:?set RF_S to your scratch folder (outside the repo, or under build/qa/<you>)}"
export B=/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build
export K=$B/qa-kit/room-flow
export PY=$B/room3d-tools-venv/bin/python
export LOCK=$B/texgen/gpu.lock
export RF_PREFIX=${RF_PREFIX:-7}
export RF_QA=${RF_QA:-$B/qa/revisit}
mkdir -p "$RF_S" "$RF_QA"
