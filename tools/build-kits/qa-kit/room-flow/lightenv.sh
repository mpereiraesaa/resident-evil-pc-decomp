# lightenv.sh : sourced by the light*.sh scripts after env.sh. RF_QA_BUILD (default build/qa-all)
# is the QA build whose meshes the reviews and walks load; the lab folder of a room is
# $RF_S/l<room> (its .lights, .lighting.json and baked cache/).
export RF_QA_BUILD=${RF_QA_BUILD:-$B/qa-all}
export PLAY=$B/room3d-playtest
export RE1_TEXTURE_CACHE_DIR="Z:$(echo $PLAY/texture-cache | tr / '\\')"
# The 32-bit cache baker, built from YOUR worktree and rebuilt whenever its sources are newer:
# a stale baker rejects newer rig lines (camera_* since bc36d0ff) and the game then bakes at load.
export BAKER=$RF_S/bake_room_lighting
if [ ! -x $BAKER ] || [ $RF_W/tools/bake_room_lighting.cpp -nt $BAKER ] || [ $RF_W/src/marni/ModernLighting.h -nt $BAKER ]; then
  g++ -m32 -std=c++17 -O2 -pthread $RF_W/tools/bake_room_lighting.cpp -o $BAKER || { echo "BAKER BUILD FAILED"; exit 1; }
fi
winpath() { echo "Z:$(realpath -e "$1" | tr / '\\')"; }
