"""pc.py <asset path under Blueprints (no ext)> <function name | @offset> [maxblocks]
Pseudo-code of a blueprint function from the kismet-analyzer listing. '@N' = ubergraph blocks reachable from offset N."""
import sys, re, os
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load(asset):
    path = os.path.join(ROOT, "ui_logic", "cfg", "Blueprints", *asset.split("/")) + ".txt"
    raw = open(path, "rb").read()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "replace")
    funcs, cur = {}, None
    for l in text.splitlines():
        if l.startswith("FunctionExport "):
            cur = funcs.setdefault(l[len("FunctionExport "):].strip(), [])
        elif cur is not None:
            cur.append(l)
    return funcs


LINE = re.compile(r"^(\d+): ( *)(EX_\w+|case [^:]+:|default:)\s*(.*)$")


class N:
    def __init__(self, off, depth, op, arg):
        self.off, self.depth, self.op, self.arg, self.kids, self.raw = off, depth, op, arg, [], []


def short(s):
    s = s.strip()
    s = re.sub(r"^import ", "", s)
    s = s.split("->")[-1]
    s = re.sub(r"^\[(.*)\]$", r"\1", s)
    return s


def parse_stmts(lines):
    stmts, stack = [], []
    for l in lines:
        m = LINE.match(l)
        if not m:
            if stack and l.strip() and not l.startswith("===") and not l.strip().startswith("Successors"):
                stack[-1].raw.append(l.strip())
            continue
        off, ind, op, arg = int(m.group(1)), len(m.group(2)) // 4, m.group(3), m.group(4)
        n = N(off, ind, op, arg)
        while stack and stack[-1].depth >= ind:
            stack.pop()
        if stack:
            stack[-1].kids.append(n)
        else:
            stmts.append(n)
        stack.append(n)
    return stmts


def r(n):
    op, a, k = n.op, n.arg, n.kids
    if op.startswith("case") or op == "default:":
        return "%s %s" % (op, ", ".join(r(x) for x in k))
    op = op[3:]
    if op == "Context" or op == "Context_FailSilent":
        return ".".join(r(x) for x in k)
    if op in ("InstanceVariable", "LocalVariable", "LocalOutVariable", "DefaultVariable"):
        return short(a)
    if op in ("ObjectConst",):
        return short(a)
    if op == "StructMemberContext":
        return (r(k[0]) if k else "") + "." + short(a)
    if op in ("ByteConst", "IntConst", "FloatConst", "DoubleConst", "Int64Const", "UInt64Const", "IntConstByte"):
        return a.strip()
    if op == "NameConst":
        return "'%s'" % a.strip()
    if op == "StringConst":
        return '"%s"' % a.strip()
    if op == "True": return "True"
    if op == "False": return "False"
    if op == "NoObject": return "None"
    if op == "Self": return "self"
    if op == "Nothing": return ""
    if op == "TextConst":
        t = [x for x in n.raw]
        inner = " ".join(r(x) for x in k)
        return "Text(%s%s)" % (" ".join(t), inner)
    if op in ("StructConst",):
        return "%s{%s}" % (short(a), ", ".join(r(x) for x in k))
    if op in ("PrimitiveCast", "DynamicCast", "ObjToInterfaceCast", "InterfaceToObjCast", "MetaCast"):
        return "cast%s(%s)" % (("<" + short(a) + ">") if op != "PrimitiveCast" else "", ", ".join(r(x) for x in k))
    if op.startswith("Let"):
        return "%s = %s" % (r(k[0]), r(k[1])) if len(k) >= 2 else "let"
    if op == "Let":
        return "%s = %s" % (r(k[0]), r(k[1]))
    if op == "JumpIfNot":
        return "if !(%s) goto %s" % (r(k[0]) if k else "?", a.strip())
    if op == "Jump":
        return "goto %s" % a.strip()
    if op == "PushExecutionFlow":
        return "push %s" % a.strip()
    if op == "PopExecutionFlow":
        return "pop"
    if op == "PopExecutionFlowIfNot":
        return "popIfNot(%s)" % (r(k[0]) if k else "?")
    if op == "Return":
        return "return"
    if op == "SwitchValue":
        return "switch(%s)" % "; ".join(r(x) for x in k)
    if op in ("SkipOffsetConst",):
        return "skip%s" % a.strip()
    if op == "ArrayConst" or op == "SetConst" or op == "MapConst":
        return "[%s]" % ", ".join(r(x) for x in k)
    if op == "BindDelegate":
        return "bind(%s, %s)" % (short(a), ", ".join(r(x) for x in k))
    if op in ("AddMulticastDelegate", "RemoveMulticastDelegate", "ClearMulticastDelegate", "CallMulticastDelegate"):
        return "%s(%s)" % (op, ", ".join(r(x) for x in k))
    if op == "Assert":
        return "assert"
    if op.endswith("Function") or op in ("CallMath", "FinalFunction", "VirtualFunction", "LocalVirtualFunction", "LocalFinalFunction", "CallMulticastDelegate"):
        return "%s(%s)" % (short(a), ", ".join(r(x) for x in k))
    if op == "EndOfScript":
        return ""
    if op in ("Skip", "WireTracepoint", "Tracepoint", "InstrumentationEvent"):
        return ""
    return "%s %s(%s)" % (op, short(a), ", ".join(r(x) for x in k))


def blocks_of(lines):
    blocks, cur = {}, None
    for l in lines:
        m = re.match(r"=== Block @ (\d+) ===", l)
        if m:
            cur = int(m.group(1))
            blocks[cur] = {"succ": [], "lines": []}
        elif cur is not None:
            if l.strip().startswith("Successors:"):
                s = l.split("Successors:")[1]
                for x in re.findall(r"(?<![\w:])(\d+)(?: \(\w+\))?", s):
                    blocks[cur]["succ"].append(int(x))
                for x in re.findall(r":(\d+) \(Latent\)", s):
                    blocks[cur]["succ"].append(int(x))
            else:
                blocks[cur]["lines"].append(l)
    return blocks


def show_block(b, off, label=""):
    print("--- @%d %s succ=%s" % (off, label, b["succ"]))
    for s in parse_stmts(b["lines"]):
        t = r(s)
        if t:
            print("  %d: %s" % (s.off, t))


def main():
    asset, what = sys.argv[1], sys.argv[2]
    maxb = int(sys.argv[3]) if len(sys.argv) > 3 else 60
    funcs = load(asset)
    if what.startswith("@"):
        ug = next(f for f in funcs if f.startswith("ExecuteUbergraph"))
        bl = blocks_of(funcs[ug])
        seen = []

        def visit(o):
            if o in seen or o not in bl or len(seen) >= maxb:
                return
            seen.append(o)
            for s in bl[o]["succ"]:
                visit(s)
        visit(int(what[1:]))
        for o in seen:
            show_block(bl[o], o)
    else:
        if what not in funcs:
            print("(no function %s; have: %s)" % (what, ", ".join(sorted(funcs))[:600]))
            return
        lines = funcs[what]
        bl = blocks_of(lines)
        for o in sorted(bl):
            show_block(bl[o], o)
            # follow the ubergraph call
        # if the function just calls the ubergraph, follow it
        m = [s for b in bl.values() for s in parse_stmts(b["lines"]) if s.op == "EX_LocalFinalFunction" and s.arg.startswith("ExecuteUbergraph")]
        if m and m[0].kids:
            off = int(m[0].kids[0].arg)
            ug = next(f for f in funcs if f.startswith("ExecuteUbergraph"))
            bl2 = blocks_of(funcs[ug])
            seen = []

            def visit(o):
                if o in seen or o not in bl2 or len(seen) >= maxb:
                    return
                seen.append(o)
                for s in bl2[o]["succ"]:
                    visit(s)
            visit(off)
            print("=== ubergraph from %d" % off)
            for o in seen:
                show_block(bl2[o], o)


if __name__ == "__main__":
    main()
