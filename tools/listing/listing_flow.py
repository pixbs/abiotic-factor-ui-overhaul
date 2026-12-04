"""Condensed pseudo-code view of a kismet-analyzer listing.
usage: flow.py <listing .txt> FUNC [FUNC2 ...]   -> prints the function (and, for ubergraph jumps, the blocks it reaches) as pseudo code
       flow.py <listing .txt> @N [@M ...]       -> prints the ubergraph blocks starting at offsets N, M (follows successors)
       flow.py <listing .txt> --blocks          -> list every ubergraph block with its first statement
"""
import re, sys, os

def read_text(path):
    raw = open(path, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8", "replace")

class Node:
    def __init__(self, off, op, rest, depth):
        self.off, self.op, self.rest, self.depth = off, op, rest, depth
        self.kids = []
        self.extra = []

def parse_function(lines):
    """lines of one FunctionExport -> blocks {id: {'succ': [...], 'stmts': [Node]}} in file order"""
    blocks = {}
    order = []
    cur = None
    stack = []
    for l in lines:
        m = re.match(r"=== Block @ (\d+) ===", l)
        if m:
            cur = {"succ": "", "stmts": [], "id": int(m.group(1))}
            blocks[cur["id"]] = cur
            order.append(cur["id"])
            stack = []
            continue
        if cur is None:
            continue
        m = re.match(r"\s*Successors:(.*)$", l)
        if m:
            cur["succ"] = m.group(1).strip()
            continue
        mc = re.match(r"(\d+):( *)(case \d+:|default:)\s*$", l)
        if mc:
            n = Node(int(mc.group(1)), "CASE", mc.group(3), len(mc.group(2)) // 4)
            while stack and stack[-1].depth >= n.depth:
                stack.pop()
            if stack:
                stack[-1].kids.append(n)
            continue
        m = re.match(r"(\d+):( *)(EX_\w+)(.*)$", l)
        if m:
            off, ws, op, rest = int(m.group(1)), m.group(2), m.group(3), m.group(4).strip()
            depth = len(ws) // 4
            n = Node(off, op, rest, depth)
            while stack and stack[-1].depth >= depth:
                stack.pop()
            if stack:
                stack[-1].kids.append(n)
            else:
                cur["stmts"].append(n)
            stack.append(n)
            continue
        if l.strip() and stack:
            stack[-1].extra.append(l.strip())
    return blocks, order

def short(name):
    return name.split("->")[-1].split(".")[-1] if name else name

def ex(n):
    op, rest, k = n.op, n.rest, n.kids
    a = lambda i: ex(k[i]) if i < len(k) else "?"
    if op == "EX_Context" or op == "EX_Context_FailSilent" or op == "EX_ClassContext":
        return "%s.%s" % (a(0), ", ".join(ex(x) for x in k[1:]))
    if op in ("EX_Let", "EX_LetBool", "EX_LetObj", "EX_LetWeakObjPtr", "EX_LetValueOnPersistentFrame"):
        return "%s = %s" % (a(0), a(1))
    if op == "EX_InstanceVariable" or op == "EX_LocalVariable" or op == "EX_DefaultVariable":
        m = re.search(r"\[([^\]]*)\]", rest)
        return m.group(1) if m else rest
    if op in ("EX_VirtualFunction", "EX_FinalFunction", "EX_LocalVirtualFunction", "EX_LocalFinalFunction", "EX_CallMath"):
        nm = rest.split()[-1] if rest else "?"
        nm = nm.split("->")
        nm = ".".join(nm[-2:]) if op == "EX_CallMath" or op == "EX_FinalFunction" else nm[-1]
        nm = nm.replace("import ", "")
        return "%s(%s)" % (nm, ", ".join(ex(x) for x in k))
    if op == "EX_TextConst":
        d = {}
        for e in n.extra:
            mm = re.match(r"(\w+)\s*=\s*(.*)$", e)
            if mm:
                d[mm.group(1)] = mm.group(2)
        if "TableKey" in d:
            return "TEXT[%s:%s]" % (short(d.get("TableId", "?")), d["TableKey"])
        if d:
            return "TEXT" + str(d)
        return 'TEXT("")'
    if op == "EX_StringConst":
        return repr(rest)
    if op == "EX_NameConst":
        return "Name:" + rest
    if op in ("EX_ByteConst", "EX_IntConst", "EX_FloatConst", "EX_DoubleConst", "EX_IntConstByte", "EX_Int64Const"):
        return rest
    if op in ("EX_True", "EX_False", "EX_Self", "EX_Nothing", "EX_NoObject"):
        return op[3:].lower()
    if op == "EX_ObjectConst":
        return short(rest.replace("import ", ""))
    if op == "EX_StructConst":
        return "Struct<%s>(%s)" % (short(rest.replace("import ", "")), ", ".join(ex(x) for x in k))
    if op == "EX_JumpIfNot":
        return "IFNOT %s -> %s" % (a(0), rest)
    if op == "EX_Jump":
        return "JUMP " + rest
    if op in ("EX_PopExecutionFlowIfNot",):
        return "POPIFNOT %s" % a(0)
    if op == "EX_PushExecutionFlow":
        return "PUSH " + rest
    if op == "EX_PopExecutionFlow":
        return "POP"
    if op == "EX_Return":
        return "RETURN"
    if op == "EX_DynamicCast":
        return "Cast<%s>(%s)" % (short(rest.replace("import ", "")), a(0))
    if op == "EX_PrimitiveCast":
        return "(%s)" % a(0)
    if op == "EX_BindDelegate":
        return "BIND %s -> %s" % (rest, ", ".join(ex(x) for x in k))
    if op == "EX_AddMulticastDelegate":
        return "ADD_DELEGATE(%s)" % ", ".join(ex(x) for x in k)
    if op == "EX_SkipOffsetConst":
        return "skip" + rest
    if op == "EX_SwitchValue":
        sel = ex(k[0]) if k else "?"
        out_, i = [], 1
        while i < len(k):
            if k[i].op == "CASE" and k[i].rest.startswith("case") and i + 2 < len(k) + 0:
                out_.append("%s -> %s" % (ex(k[i + 1]), ex(k[i + 2])))
                i += 3
            else:
                i += 2
        return "SELECT(%s){%s}" % (sel, "; ".join(out_))
    if op in ("EX_ArrayConst", "EX_SetArray"):
        return "%s(%s)" % (op[3:], ", ".join(ex(x) for x in k))
    if op == "EX_Vector":
        return "Vec"
    if op in ("EX_RotationConst", "EX_VectorConst"):
        return op[3:]
    return "%s %s(%s)" % (op[3:], rest, ", ".join(ex(x) for x in k))

def show_block(b, out):
    out.append("--- block %d  -> %s" % (b["id"], b["succ"]))
    for s in b["stmts"]:
        out.append("    " + ex(s))

def main():
    path = sys.argv[1]
    text = read_text(path)
    funcs = {}
    cur = None
    for line in text.splitlines():
        if line.startswith("FunctionExport "):
            cur = funcs.setdefault(line[len("FunctionExport "):].strip(), [])
        elif cur is not None:
            cur.append(line)
    ug_name = next((n for n in funcs if n.startswith("ExecuteUbergraph")), None)
    ug = parse_function(funcs[ug_name]) if ug_name else ({}, [])
    args = sys.argv[2:]
    out = []
    if args == ["--blocks"]:
        for i in ug[1]:
            b = ug[0][i]
            first = ex(b["stmts"][0]) if b["stmts"] else ""
            out.append("%6d: %s  [%s]" % (i, first[:150], b["succ"]))
    elif args == ["--funcs"]:
        out.extend(funcs.keys())
    else:
        seen = set()
        def visit(i, depth=0):
            if i in seen or i not in ug[0]:
                return
            seen.add(i)
            b = ug[0][i]
            show_block(b, out)
            for m in re.finditer(r"(?:ExecuteUbergraph_\w+:)?(\d+)", b["succ"]):
                visit(int(m.group(1)), depth + 1)
        for a in args:
            if a.startswith("@"):
                visit(int(a[1:]))
            else:
                out.append("=== FUNCTION %s" % a)
                blocks, order = parse_function(funcs.get(a, []))
                for i in order:
                    show_block(blocks[i], out)
                    for m in re.finditer(r"ExecuteUbergraph_\w+:(\d+)", blocks[i]["succ"]):
                        out.append("   (ubergraph entry %s)" % m.group(1))
                        visit(int(m.group(1)))
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(out))

main()
