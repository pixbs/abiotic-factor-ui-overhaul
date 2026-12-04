"""Regression check of the design generator: builds every board of the manifest twice (reference generator / generator under test) and
compares the pages.

    python -I tools/regress_boards.py                       every group of tools/regress_boards.json
    python -I tools/regress_boards.py hud menu              only these groups
    python -I tools/regress_boards.py --board Menu_Master_Play [--board ...]
    python -I tools/regress_boards.py --new tools/some_other_generator.py     generator under test (default tools/build_design.py)
    python -I tools/regress_boards.py --jobs 6              parallel builds (default 6)
    python -I tools/regress_boards.py --strict              do not discount the "known_changes"
    python -I tools/regress_boards.py --record              after a run whose differences were reviewed: store the page hash of every board that
                                                            differs in "expected" (and drop entries of boards that are identical again)

Manifest (tools/regress_boards.json):
  {"known_changes": [{"name": .., "why": .., "sub": [[<regex>, <replacement>], ...]}, ...],
   "groups": {<group>: {"ref": <reference generator, path from the project root>,
                        "boards": [[<name>, <widget asset>, {<env var>: <value>}, [<generator args>]], ...],
                        "expected": {<name>: {"why": <which deliberate change makes this board differ>, "page": <md5 of the new page>}}}}}
The reference is tools/regress_ref/build_design.py, a frozen copy of the generator: replace it with tools/build_design.py (ROOT one
folder deeper) once the recorded differences are accepted, then clear "expected".

Each board is built in --local mode into preview/_regress/ref/<group>/<name>/ and preview/_regress/new/<group>/<name>/ with the same output file
name. The per-artboard id prefix (x<5 hex>-, a hash of asset / file name / switches / mode) is normalised before comparing <name>.dc.html and
index.html. Result of a board:
  identical                              byte for byte (after the id prefix)
  identical apart from known changes     equal once every "sub" of "known_changes" is applied to both pages ("known_changes" = deliberate
                                         engine-rule changes that touch many boards without changing what they show)
  different, as recorded                 differs, has an "expected" entry and the new page still has the recorded hash
  DIFFERENT, NOT AS RECORDED             differs and the new page is not the recorded one (or nothing is recorded): look at
                                         preview/_regress/diff/<group>/<name>.diff (tag-per-line unified diff, known changes already discounted)
  FAILED                                 a build ended with an error (a rule file that does not load makes the generator exit with code 3)
Summary on stdout and in preview/_regress/report.json. Exit code 1 when anything is NOT AS RECORDED or FAILED, or when the generator under test
prints anything about a rule file on stderr.
"""
import concurrent.futures
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "preview", "_regress")
PFX = re.compile(r"\bx[0-9a-f]{5}-")


def build(generator, group, name, asset, env, args, side):
    d = os.path.join(OUT, side, group, name)
    os.makedirs(d, exist_ok=True)
    for f in (name + ".dc.html", "index.html"):
        if os.path.exists(os.path.join(d, f)):
            os.remove(os.path.join(d, f))
    cmd = [sys.executable, "-I", os.path.join(ROOT, generator), asset, os.path.join(d, name + ".dc.html"), "--local", d] + list(args)
    r = subprocess.run(cmd, cwd=ROOT, env=dict(os.environ, MSYS_NO_PATHCONV="1", **env), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return d, r


def norm(path):
    if not os.path.exists(path):
        return None
    return PFX.sub("xPFX-", open(path, encoding="utf-8", newline="").read())


def tokens(text):
    return text.replace("<", "\n<").split("\n")


def short_diff(a, b):
    """Unified diff of two pages, one tag per line; the common head and tail are skipped first so difflib stays fast on big pages."""
    ta, tb = tokens(a), tokens(b)
    head = 0
    while head < min(len(ta), len(tb)) and ta[head] == tb[head]:
        head += 1
    tail = 0
    while tail < min(len(ta), len(tb)) - head and ta[-1 - tail] == tb[-1 - tail]:
        tail += 1
    ma, mb = ta[head:len(ta) - tail], tb[head:len(tb) - tail]
    if len(ma) * len(mb) > 4e7:   # too big for difflib: only say where it starts
        return ["@@ token %d: %d reference tokens vs %d new tokens differ (too many for a diff)" % (head, len(ma), len(mb)),
                "-" + (ma[0] if ma else "")[:400], "+" + (mb[0] if mb else "")[:400]], len(ma) + len(mb)
    lines = list(difflib.unified_diff(ma, mb, "ref", "new", n=1, lineterm=""))
    changed = sum(1 for l in lines if l[:1] in "+-" and l[:3] not in ("+++", "---"))
    return ["(first differing token: %d)" % head] + lines, changed


def discount(text, known):
    """The page with every known change rewritten away, and how often each one matched."""
    hits = {}
    for k in known:
        n = 0
        for pattern, repl in k["sub"]:
            text, c = re.subn(pattern, repl, text)
            n += c
        hits[k["name"]] = n
    return text, hits


def check(group, spec, board, new_gen, known=()):
    name, asset, env, args = board
    dr, rr = build(spec["ref"], group, name, asset, env, args, "ref")
    dn, rn = build(new_gen, group, name, asset, env, args, "new")
    exp = spec.get("expected", {}).get(name) or {}
    res = {"group": group, "board": name, "status": "identical", "changed": 0, "why": exp.get("why", "")}
    rule_msgs = [l for l in rn.stderr.splitlines() if "rule file" in l.lower()]
    if rule_msgs:
        res["rule_file_messages"] = rule_msgs
    if rr.returncode != 0 or rn.returncode != 0:
        res["status"] = "FAILED"
        res["error"] = ("ref: " + rr.stderr.strip()[-600:] if rr.returncode else "") + ("new: " + rn.stderr.strip()[-600:] if rn.returncode else "")
        return res
    total, out, used = 0, [], set()
    for f in (name + ".dc.html", "index.html"):
        a, b = norm(os.path.join(dr, f)), norm(os.path.join(dn, f))
        if a is None or b is None:
            res["status"] = "FAILED"
            res["error"] = "%s was not written (%s)" % (f, "ref" if a is None else "new")
            return res
        if f.endswith(".dc.html"):
            res["page"] = hashlib.md5(b.encode("utf-8")).hexdigest()
        if a != b and known:
            (a, ha), (b, hb) = discount(a, known), discount(b, known)
            used |= {n for n in ha if ha[n] != hb[n]}
        if a != b:
            lines, changed = short_diff(a, b)
            total += changed
            out += ["##### " + f] + lines
    # what cannot be drawn / what is assumed (not part of the page): reported, never a failure
    try:
        na, nb = (json.load(open(os.path.join(d, name + ".dc.html.needed.json"), encoding="utf-8")) for d in (dr, dn))
        for key in ("not_drawable", "assumptions"):
            if na.get(key) != nb.get(key):
                res.setdefault("needed_json", []).append("%s: only ref %s, only new %s" % (key, sorted(set(na.get(key, [])) - set(nb.get(key, []))),
                                                                                         sorted(set(nb.get(key, [])) - set(na.get(key, [])))))
    except Exception as error:
        res.setdefault("needed_json", []).append("not compared: %r" % error)
    dpath = os.path.join(OUT, "diff", group, name + ".diff")
    if used:
        res["known_changes"] = sorted(used)
    if out:
        res["changed"] = total
        res["status"] = "different, as recorded" if exp.get("page") == res["page"] else "DIFFERENT, NOT AS RECORDED"
        os.makedirs(os.path.dirname(dpath), exist_ok=True)
        open(dpath, "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
        res["diff"] = os.path.relpath(dpath, ROOT).replace("\\", "/")
    else:
        if os.path.exists(dpath):
            os.remove(dpath)
        if used:
            res["status"] = "identical apart from known changes"
    return res


def main(argv):
    new_gen, jobs, groups, boards, manifest_path, strict, record = "tools/build_design.py", 6, [], [], os.path.join(HERE, "regress_boards.json"), False, False
    i = 0
    while i < len(argv):
        if argv[i] == "--new":
            new_gen, i = argv[i + 1], i + 2
        elif argv[i] == "--jobs":
            jobs, i = int(argv[i + 1]), i + 2
        elif argv[i] == "--board":
            boards.append(argv[i + 1])
            i += 2
        elif argv[i] == "--strict":
            strict, i = True, i + 1
        elif argv[i] == "--record":
            record, i = True, i + 1
        elif argv[i] == "--manifest":
            manifest_path, i = argv[i + 1], i + 2
        else:
            groups.append(argv[i])
            i += 1
    whole = json.load(open(manifest_path, encoding="utf-8"))
    manifest, known = whole["groups"], [] if strict else whole.get("known_changes", [])
    work = [(g, spec, b) for g, spec in manifest.items() if not groups or g in groups for b in spec["boards"] if not boards or b[0] in boards]
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        results = list(pool.map(lambda w: check(w[0], w[1], w[2], new_gen, known), work))
    bad = 0
    count = lambda rs, status: sum(r["status"] == status for r in rs)
    for g in dict.fromkeys(r["group"] for r in results):
        rs = [r for r in results if r["group"] == g]
        apart = [r for r in rs if r["status"] == "identical apart from known changes"]
        print("%-10s %3d boards: %3d identical, %3d identical apart from known changes, %3d different as recorded, %d DIFFERENT NOT AS RECORDED, %d FAILED   (reference %s)" % (
            g, len(rs), count(rs, "identical"), len(apart), count(rs, "different, as recorded"), count(rs, "DIFFERENT, NOT AS RECORDED"), count(rs, "FAILED"),
            manifest[g]["ref"]))
        for names in dict.fromkeys(tuple(r["known_changes"]) for r in apart):
            print("   %3d boards identical apart from: %s" % (sum(tuple(r["known_changes"]) == names for r in apart), ", ".join(names)))
        for r in rs:
            if r["status"] == "different, as recorded":
                print("   diff  %-34s %5d changed tags, as recorded: %s" % (r["board"], r["changed"], r["why"]))
            elif r["status"] == "DIFFERENT, NOT AS RECORDED":
                print("   DIFF  %-34s %5d changed tags, NOT AS RECORDED  %s%s" % (r["board"], r["changed"], r["diff"], ("  (was recorded for: " + r["why"] + ")") if r["why"] else ""))
                bad += 1
            elif r["status"] == "FAILED":
                print("   FAIL  %-34s %s" % (r["board"], r["error"]))
                bad += 1
            elif r["why"]:
                print("   note  %-34s no longer differs (recorded: %s)" % (r["board"], r["why"]))
            for line in r.get("rule_file_messages", []):
                print("   RULE FILE  %-29s %s" % (r["board"], line))
                bad += 1
            for line in r.get("needed_json", []):
                print("   info  %-34s needed.json %s" % (r["board"], line[:300]))
    for k in known:
        print("known change %s: %s" % (k["name"], k["why"]))
    os.makedirs(OUT, exist_ok=True)
    json.dump(results, open(os.path.join(OUT, "report.json"), "w", encoding="utf-8", newline="\n"), indent=1, ensure_ascii=False)
    print("total: %d boards, %d identical, %d identical apart from known changes, %d different as recorded, %d DIFFERENT NOT AS RECORDED, %d FAILED; "
          "report preview/_regress/report.json" % (len(results), count(results, "identical"), count(results, "identical apart from known changes"),
                                                count(results, "different, as recorded"), count(results, "DIFFERENT, NOT AS RECORDED"), count(results, "FAILED")))
    if record:
        for r in results:
            exp = manifest[r["group"]].setdefault("expected", {})
            if r["status"] in ("different, as recorded", "DIFFERENT, NOT AS RECORDED"):
                exp[r["board"]] = {"why": (exp.get(r["board"]) or {}).get("why", ""), "page": r["page"]}
            elif r["status"] != "FAILED":
                exp.pop(r["board"], None)
        json.dump(whole, open(manifest_path, "w", encoding="utf-8", newline="\n"), indent=1, ensure_ascii=False)
        print("recorded: the pages of %d differing boards are now the expected ones (%s)" % (
            sum(len(s.get("expected", {})) for s in manifest.values()), os.path.relpath(manifest_path, ROOT).replace("\\", "/")))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
