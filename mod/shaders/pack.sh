#!/bin/sh
# Builds the mod's materials with the Mod Editor (headless), cooks them and packs them for the game. From Git Bash:
#   mod/shaders/pack.sh [output folder]      default: the game's Content/Paks/~mods
# The game keeps a mounted container open: close the game first.
# Shader code is cooked into the material itself: the game opens no shader library for a loose mod container.
set -e
EDITOR="${ABF_MOD_EDITOR:-/d/Epic Games Launcher/AbioticFactorModEditkx2ug}"
GAME="${ABF_GAME:-/c/Program Files (x86)/Steam/steamapps/common/AbioticFactor}"
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:-$GAME/AbioticFactor/Content/Paks/~mods}"
WORK="$(mktemp -d)"                       # no spaces: the editor's -script= path may not have any
cp "$HERE/materials.py" "$WORK/materials.py"
cd "$EDITOR/AbioticFactor/Binaries/Win64"
run() {
    MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' ./AbioticFactorEditorCooked-Win64-Test.exe AbioticFactor "$@" -unattended -nopause -nosplash -nullrhi > /dev/null 2>&1 || true
}
run -run=pythonscript "-script=$(cygpath -m "$WORK/materials.py")" "-abslog=$(cygpath -m "$WORK/build.log")"
grep -a "UIO: material" "$WORK/build.log" || { echo "material build failed, see $WORK/build.log"; grep -a "Error" "$WORK/build.log" | tail -5; exit 1; }
run -run=cook -targetplatform=Windows -map=/Game/Mods/UIOverhaul/M_UIO_Box -cooksinglepackagenorefs "-OutputDir=$(cygpath -m "$WORK/cook")" \
    "-ini:Game:[/Script/UnrealEd.ProjectPackagingSettings]:bShareMaterialShaderCode=False" "-abslog=$(cygpath -m "$WORK/cook.log")"
test -f "$WORK/cook/AbioticFactor/Content/Mods/UIOverhaul/M_UIO_Box.uexp" || { echo "cook failed, see $WORK/cook.log"; exit 1; }
mkdir -p "$OUT"
"$HERE/../../tools/retoc/retoc.exe" to-zen --version UE5_4 "$(cygpath -m "$WORK/cook")" "$(cygpath -m "$OUT/UIOverhaul_P.utoc")"
ls -la "$OUT" | grep UIOverhaul_P
rm -rf "$WORK"
