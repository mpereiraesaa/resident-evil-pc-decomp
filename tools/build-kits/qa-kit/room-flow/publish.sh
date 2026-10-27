#!/bin/bash
# publish.sh BRANCH COMMIT : fast-forward main to COMMIT (cherry-picked on BRANCH in a
# candidate worktree $RF_W.pub) after rebasing on main, the Windows build and the full test
# suite under gpu.lock; retries (TRIES, default 6) when main moves meanwhile.
source "$(dirname "$0")/env.sh"
R=$B/..; P=$RF_W.pub
cd $R && git worktree add -q $P -b $1 main && cd $P && git cherry-pick $2 >/dev/null || { echo "CHERRY-PICK FAILED"; exit 1; }
for try in $(seq 1 ${TRIES:-6}); do
  cd $P || exit 1
  git rebase -q main || { echo "REBASE FAILED"; exit 1; }
  python3 tools/build_windows_cross.py > $RF_S/pub-win.log 2>&1 || { echo "WINDOWS BUILD FAILED"; tail -5 $RF_S/pub-win.log; exit 1; }
  # The suite runs on llvmpipe, off gpu.lock (Codex's request, Claude #4 to revisit).
  IDX=$($PY tools/run_software_room_tool.py --probe 2>/dev/null | sed -n 's/.*SOFTWARE_RENDERER=llvmpipe.*EGL_DEVICE_INDEX=\([0-9]*\).*/\1/p')
  [ -n "$IDX" ] || { echo "NO SOFTWARE RENDERER"; exit 1; }
  GLCONTEXT_DEVICE_INDEX=$IDX $PY -m unittest discover -s tests -q > $RF_S/pub-suite.log 2>&1
  grep -E '^Ran|^OK|^FAILED' $RF_S/pub-suite.log
  grep -q '^OK' $RF_S/pub-suite.log || { echo "SUITE FAILED"; exit 1; }
  C=$(git rev-parse HEAD); cd $R
  if git merge --ff-only $C >/dev/null 2>&1; then
    echo "MAIN=$(git log --oneline -1)"
    git worktree remove $P && git branch -d $1 && git -C $RF_W merge -q main -m "Merge branch 'main'" && echo merged-back
    exit 0
  fi
  echo "try $try: main moved to $(git log --oneline -1 main)"
done
exit 1
