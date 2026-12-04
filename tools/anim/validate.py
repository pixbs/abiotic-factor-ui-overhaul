import json, os, collections, glob
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
keys = collections.defaultdict(collections.Counter); probs = []
ease = collections.Counter()
for f in glob.glob(os.path.join(ROOT, "ui_anim", "**", "*.json"), recursive=True):
    if f.endswith("_index.json") or "_config" in f: continue
    d = json.load(open(f))
    for a in d["animations"]:
        for k in a["raw_movie_scene_props"]: keys["moviescene"][k] += 1
        for k in a["raw_animation_props"]: keys["animation"][k] += 1
        if not a["tracks"]: probs.append((d["widget"], a["name"], "no tracks"))
        for t in a["tracks"]:
            if "error" in t: probs.append((d["widget"], a["name"], t["error"])); continue
            for k in t["raw_props"]: keys["track"][k] += 1
            if not t["widget_in_tree"]: probs.append((d["widget"], a["name"], "widget not in tree", t["widget"], t["slot"], t["possessable_name"]))
            if len(t["all_runtime_bindings"]) != 1: probs.append((d["widget"], a["name"], "bindings", len(t["all_runtime_bindings"])))
            for s in t["sections"]:
                for k in s["raw_props"]: keys["section"][k] += 1
                for w, e in s["easing_functions"].items():
                    for k, v in e["props"].items(): ease[(k, v)] += 1
                for cn, c in s["channels"].items():
                    for kk in c["keys"]:
                        for fld in ("interp", "tangent_mode", "tangent_weight_mode"):
                            if fld in kk: keys["key_" + fld][kk[fld]] += 1
                    keys["extrap"][(c.get("pre_infinity_extrap"), c.get("post_infinity_extrap"))] += 1
                    if c.get("has_default_value"): probs.append((d["widget"], a["name"], "has default", cn))
for k, c in keys.items(): print(k, dict(c))
print("ease", dict(ease))
for p in probs: print(p)
