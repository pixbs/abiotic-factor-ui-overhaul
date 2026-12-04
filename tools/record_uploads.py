"""Adds uploaded pictures to an asset table (local path -> /_blob/<id>).

  python -I tools/record_uploads.py <pending.json> [--table tools/design_assets.json] [transcript ...]

<pending.json> = a JSON list of local paths, or a <out>.dc.html.needed.json (its "pending" list is used).
upload_asset answers with (opaque_id, sha256) per file; this pairs them with the local files by content hash, so nobody copies
ids by hand. Without transcripts it scans every session / agent transcript of this project (main session .jsonl files and the
agents' tasks/*.output files), so it works the same from the main session and from a sub-agent.
"""
import glob
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = re.sub(r"[^A-Za-z0-9]", "-", ROOT)   # Claude Code names a project folder after its path
args = sys.argv[1:]
table_path = os.path.join(ROOT, "tools", "design_assets.json")
if "--table" in args:
    i = args.index("--table")
    table_path = args[i + 1]
    del args[i:i + 2]
pending = json.load(open(args[0], encoding="utf8"))
if isinstance(pending, dict) and "pending" in pending:
    pending = pending["pending"]
pending = list(pending)   # a list of paths, or a {path: kind} mapping
transcripts = args[1:]
if not transcripts:
    home = os.path.expanduser("~")
    transcripts = glob.glob(os.path.join(home, ".claude", "projects", PROJECT, "*.jsonl"))
    transcripts += glob.glob(os.path.join(home, ".claude", "projects", PROJECT, "*", "subagents", "*.jsonl"))
    transcripts += glob.glob(os.path.join(os.environ.get("TEMP", ""), "claude", "*", "*", "tasks", "*.output"))

pairs = {}
for path in transcripts:
    try:
        text = open(path, encoding="utf8", errors="replace").read().replace("\\", "")
    except OSError:
        continue
    for m in re.finditer(r'"opaque_id":"([0-9a-f]{32})"', text):
        s = re.search(r'"sha256":"([0-9a-f]{64})"', text[m.end():m.end() + 400])
        if s:
            pairs[s.group(1)] = m.group(1)
table = json.load(open(table_path, encoding="utf8")) if os.path.exists(table_path) else {}
missing = []
for path in pending:
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    if digest in pairs:
        table[path] = "/_blob/" + pairs[digest]
    else:
        missing.append(path)
json.dump(table, open(table_path, "w", encoding="utf8"), indent=1)
print("%d in table, %d not uploaded yet" % (len(table), len(missing)))
for path in missing:
    print("  " + path)
