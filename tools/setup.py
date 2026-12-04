"""
Fetches what git does not track (third-party tools, engine source, game files) and checks it against deps.lock.

    python -I tools/setup.py [install|verify|lock]

install  fetch missing or changed files, then verify (default)
verify   compare the files with deps.lock
lock     rewrite deps.lock from the files present (after a game or tool update)

Game folder: env AF_PAKS (default: Steam's Content/Paks). Engine source: GitHub account linked to Epic Games.
"""
import hashlib, io, os, re, shutil, subprocess, sys, tempfile, urllib.request, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import extract_textures  # noqa: E402

LOCK = os.path.join(ROOT, "deps.lock")
TOOLS = {  # folder: release zip
    "tools/retoc": "https://github.com/trumank/retoc/releases/download/v0.1.5/retoc_cli-x86_64-pc-windows-msvc.zip",
    "tools/kismet-analyzer/kismet-analyzer-e8982e9-win-x64":
        "https://github.com/trumank/kismet-analyzer/releases/download/latest/kismet-analyzer-e8982e9-win-x64.zip",
}
ENGINE = ("https://github.com/EpicGames/UnrealEngine.git", "5.4.4-release")
ENGINE_SPARSE = [
    "Engine/Shaders/Private/Slate",
    "Engine/Source/Runtime/Core/Private/Math", "Engine/Source/Runtime/Core/Public/Math",
    "Engine/Source/Runtime/Core/Public/Misc", "Engine/Source/Runtime/CoreUObject/Private/UObject",
    "Engine/Source/Runtime/Engine/Classes/Curves", "Engine/Source/Runtime/Engine/Classes/Engine",
    "Engine/Source/Runtime/Engine/Private/Curves", "Engine/Source/Runtime/Engine/Private/Slate",
    "Engine/Source/Runtime/Engine/Public/Curves", "Engine/Source/Runtime/Engine/Public/Slate",
    "Engine/Source/Runtime/MovieScene", "Engine/Source/Runtime/MovieSceneTracks", "Engine/Source/Runtime/Slate",
    "Engine/Source/Runtime/SlateCore", "Engine/Source/Runtime/SlateRHIRenderer", "Engine/Source/Runtime/UMG",
]
ENGINE_SHADERS = [  # copied to engine_src/_shaders/
    "Engine/Shaders/Private/SlateElementPixelShader.usf",
    "Engine/Shaders/Private/SlateShaderCommon.ush",
    "Engine/Shaders/Private/SlateVertexShader.usf",
]
RETOC_FILTERS = ["Content/Blueprints/", "Content/UI/", "Content/GenericRadialMenus/", "Content/RadioSelect/",
                 "Content/SettingControls/", "Content/SettingsMenu_MP/", "Content/StringTables/"]
PAK_FILES = r"\.(ini|ufont|ttf|png|svg)$"
LOCKED = re.compile(r"^(tools/retoc/|tools/kismet-analyzer/|extracted/|fonts/|ui_logic/_legacy/|ui_logic/_strings/"
                    r"|ui_anim/_config/|ui_logic/config/.*\.ini$)")
GAME = re.compile(r"^(extracted|fonts|ui_logic|ui_anim)/")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def files_under(top):
    for d, _, names in os.walk(top):
        for n in names:
            yield os.path.join(d, n)


def read_lock():
    with open(LOCK, encoding="utf-8") as f:
        return {line[66:].rstrip("\n"): line[:64] for line in f if line.strip()}


def bad_entries(lock):
    return sorted(p for p, h in lock.items() if not os.path.isfile(os.path.join(ROOT, p)) or sha256(os.path.join(ROOT, p)) != h)


def run(*cmd):
    print(">", " ".join(cmd))
    subprocess.run(cmd, check=True)


def install_tools(bad):
    for folder, url in TOOLS.items():
        if not any(p.startswith(folder + "/") for p in bad):
            continue
        print("download", url)
        z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(url).read()))
        tops = {n.split("/", 1)[0] for n in z.namelist()}
        strip = len(tops) == 1 and all("/" in n for n in z.namelist())
        for n in z.namelist():
            rel = n.split("/", 1)[1] if strip else n
            if rel and not n.endswith("/"):
                out = os.path.join(ROOT, folder, rel)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out, "wb") as f:
                    f.write(z.read(n))


def install_engine():
    src = os.path.join(ROOT, "engine_src")
    if not os.path.isdir(os.path.join(src, ".git")):
        url, tag = ENGINE
        run("git", "clone", "--filter=blob:none", "--depth", "1", "--branch", tag, "--sparse", url, src)
        run("git", "-C", src, "sparse-checkout", "set", *ENGINE_SPARSE)
    os.makedirs(os.path.join(src, "_shaders"), exist_ok=True)
    for path in ENGINE_SHADERS:
        out = os.path.join(src, "_shaders", os.path.basename(path))
        if not os.path.isfile(out):
            data = subprocess.run(["git", "-C", src, "show", ENGINE[1] + ":" + path], check=True, capture_output=True).stdout
            with open(out, "wb") as f:
                f.write(data)


def install_game(lock, bad):
    """Extract candidates into a staging folder, then place each locked file by its hash."""
    retoc = os.path.join(ROOT, "tools/retoc/retoc.exe")
    paks = extract_textures.GAME_PAKS
    with tempfile.TemporaryDirectory() as stage:
        filters = [a for f in RETOC_FILTERS for a in ("-f", f)]
        run(retoc, "to-legacy", "--version", "UE5_4", "--no-shaders", *filters, paks, os.path.join(stage, "retoc"))
        run(sys.executable, "-I", os.path.join(ROOT, "tools/pak_extract.py"), PAK_FILES, os.path.join(stage, "pak"), "--tree")
        textures = sorted({p[len("extracted/"):-4] for p in bad if p.startswith("extracted/") and p.lower().endswith(".png")})
        if textures:
            rx = r"/Content/(?:%s)\.uasset$" % "|".join(re.escape(t) for t in textures)
            extract_textures.main([rx, os.path.join(stage, "tex")])
        by_hash = {sha256(p): p for p in files_under(stage)}
        for p in bad:
            if GAME.match(p) and lock[p] in by_hash:
                out = os.path.join(ROOT, p)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                shutil.copyfile(by_hash[lock[p]], out)


def verify(lock):
    bad = bad_entries(lock)
    for p in bad:
        print("missing or changed:", p)
    print("%d of %d locked files OK" % (len(lock) - len(bad), len(lock)))
    return 1 if bad else 0


def write_lock():
    paths = sorted(os.path.relpath(p, ROOT).replace(os.sep, "/") for top in ("tools", "extracted", "fonts", "ui_logic", "ui_anim")
                   for p in files_under(os.path.join(ROOT, top)))
    paths = [p for p in paths if LOCKED.match(p)]
    with open(LOCK, "w", encoding="utf-8", newline="\n") as f:
        f.writelines("%s  %s\n" % (sha256(os.path.join(ROOT, p)), p) for p in paths)
    print("%d files locked" % len(paths))
    return 0


def main(argv):
    cmd = argv[0] if argv else "install"
    if cmd == "lock":
        return write_lock()
    lock = read_lock()
    if cmd == "install":
        install_tools(bad_entries(lock))
        install_engine()
        bad = bad_entries(lock)
        if any(GAME.match(p) for p in bad):
            install_game(lock, bad)
    elif cmd != "verify":
        print(__doc__)
        return 2
    return verify(lock)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
