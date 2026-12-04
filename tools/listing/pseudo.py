"""Reader for the bytecode listings in ui_logic/cfg (agent `filled`): turns the indented expression trees into one readable line per statement
and can follow the control flow from an entry offset of the ubergraph.

    python -I tools/listing/pseudo.py <listing path under ui_logic/cfg, e.g. Blueprints/Widgets/Inventory/W_InventoryItemSlot> <function>
        [--entry N [N ...]]   print only the blocks reachable from these ubergraph offsets
        [--block N [N ...]]   print only these blocks (no following)
        [--grep TEXT]         print only statements that contain TEXT

Notation:  @Name = instance variable (widget element / blueprint variable),  $Name = local / temp,  obj.fn(args),  IF !(c) GOTO n,
           PUSH n / POP = ExecutionFlow (sequence nodes), cast<Class>(x), LinearColor(r,g,b,a), switch(i){k: v ...}.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LET = {"EX_Let", "EX_LetBool", "EX_LetObj", "EX_LetDouble", "EX_LetWeakObjPtr", "EX_LetDelegate", "EX_LetMulticastDelegate", "EX_LetValueOnPersistentFrame"}
CALL = {"EX_CallMath", "EX_FinalFunction", "EX_LocalFinalFunction", "EX_VirtualFunction", "EX_LocalVirtualFunction", "EX_CallMulticastDelegate"}


def read(path):
    raw = open(path, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8", "replace")


class Node:
    def __init__(self, off, text, depth):
        self.off, self.text, self.depth, self.kids, self.attrs = off, text, depth, [], []
        parts = text.split(" ", 1)
        self.op, self.rest = parts[0], (parts[1] if len(parts) > 1 else "")


def parse_function(lines):
    """-> (blocks {offset: {"succ": str, "stmts": [Node], "line": n}}, order)"""
    blocks, order, cur, stack = {}, [], None, []
    for ln, line in enumerate(lines):
        m = re.match(r"=== Block @ (\d+) ===", line)
        if m:
            cur = {"succ": "", "stmts": [], "line": ln}
            blocks[int(m.group(1))] = cur
            order.append(int(m.group(1)))
            stack = []
            continue
        if cur is None:
            continue
        if line.strip().startswith("Successors:"):
            cur["succ"] = line.split(":", 1)[1].strip()
            continue
        m = re.match(r"^(\d+):( +)(\S.*)$", line)
        if m:
            depth = (len(m.group(2)) - 1) // 4
            n = Node(int(m.group(1)), m.group(3).rstrip(), depth)
            while stack and stack[-1].depth >= depth:
                stack.pop()
            if stack:
                stack[-1].kids.append(n)
            else:
                cur["stmts"].append(n)
            stack.append(n)
        elif line.strip() and stack:
            stack[-1].attrs.append(line.strip())
    return blocks, order


def short_name(s):
    return s.split("->")[-1].split(".")[-1].strip()


def var(n):
    m = re.search(r"\[([^\]]*)\]", n.rest)
    return m.group(1) if m else n.rest


def r(n):
    op, k = n.op, n.kids
    if op in ("EX_InstanceVariable", "EX_DefaultVariable"):
        return "@" + var(n)
    if op in ("EX_LocalVariable", "EX_LocalOutVariable"):
        return "$" + var(n)
    if op in LET:
        if op == "EX_LetValueOnPersistentFrame":
            return "frame[%s] = %s" % (var(n), r(k[0]) if k else "?")
        return "%s = %s" % (r(k[0]), r(k[1])) if len(k) >= 2 else "LET?"
    if op in CALL:
        return "%s(%s)" % (short_name(n.rest), ", ".join(r(c) for c in k))
    if op in ("EX_Context", "EX_Context_FailSilent", "EX_ClassContext", "EX_InterfaceContext"):
        if not k:
            return "CTX?"
        if op == "EX_InterfaceContext":
            return r(k[0])
        return ".".join(r(c) for c in k)
    if op == "EX_StructMemberContext":
        return "%s.%s" % (r(k[0]) if k else "?", var(n))
    if op == "EX_JumpIfNot":
        return "IF !(%s) GOTO %s" % (r(k[0]) if k else "?", n.rest)
    if op == "EX_Jump":
        return "GOTO %s" % n.rest
    if op == "EX_PushExecutionFlow":
        return "PUSH %s" % n.rest
    if op == "EX_PopExecutionFlow":
        return "POP"
    if op == "EX_PopExecutionFlowIfNot":
        return "POP IF !(%s)" % (r(k[0]) if k else "?")
    if op == "EX_ComputedJump":
        return "COMPUTED_JUMP"
    if op == "EX_Return":
        return "RETURN"
    if op in ("EX_True", "EX_False", "EX_Self", "EX_Nothing", "EX_NoObject"):
        return {"EX_True": "true", "EX_False": "false", "EX_Self": "self", "EX_Nothing": "nothing", "EX_NoObject": "null"}[op]
    if op in ("EX_IntConst", "EX_FloatConst", "EX_DoubleConst", "EX_ByteConst", "EX_Int"):
        return n.rest or "0"
    if op in ("EX_StringConst", "EX_NameConst"):
        return '"%s"' % n.rest
    if op == "EX_ObjectConst":
        return "obj(%s)" % short_name(n.rest)
    if op == "EX_SoftObjectConst":
        return "soft(%s)" % (r(k[0]) if k else "")
    if op == "EX_TextConst":
        a = {x.split("=", 1)[0].strip(): x.split("=", 1)[1].strip() for x in n.attrs if "=" in x}
        if "TableKey" in a:
            return "TEXT[%s:%s]" % (short_name(a.get("TableId", "")), a["TableKey"])
        return "TEXT(%s)" % ", ".join("%s=%s" % kv for kv in a.items()) if a else "TEXT()"
    if op == "EX_StructConst":
        return "%s(%s)" % (short_name(n.rest), ", ".join(r(c) for c in k))
    if op == "EX_DynamicCast":
        return "cast<%s>(%s)" % (short_name(n.rest), r(k[0]) if k else "")
    if op == "EX_PrimitiveCast":
        return "prim%s(%s)" % (n.rest, r(k[0]) if k else "")
    if op == "EX_SwitchValue":
        out = []
        for c in k[1:]:
            if c.op == "":
                pass
            t = c.text
            if t.startswith("case") and len(c.kids) >= 2:
                out.append("%s: %s" % (r(c.kids[0]), r(c.kids[1])))
            elif t.startswith("default") and c.kids:
                out.append("default: %s" % r(c.kids[0]))
        return "switch(%s){%s}" % (r(k[0]) if k else "?", "; ".join(out))
    if op in ("EX_SetArray", "EX_ArrayConst"):
        if n.attrs:
            return "ARRAY%s" % n.attrs[0]
        return "SetArray(%s)" % ", ".join(r(c) for c in k)
    if op == "EX_BindDelegate":
        return "BindDelegate(%s, %s)" % (n.rest, ", ".join(r(c) for c in k))
    if op in ("EX_AddMulticastDelegate", "EX_RemoveMulticastDelegate"):
        return "%s(%s)" % (op[3:], ", ".join(r(c) for c in k))
    if op == "EX_SkipOffsetConst":
        return "skip%s" % n.rest
    return "%s %s(%s)" % (op, n.rest, ", ".join(r(c) for c in k))


def succ_targets(s):
    out = []
    for part in s.split(","):
        part = part.strip()
        if not part or "(Function)" in part:
            continue
        m = re.match(r"(\d+)", part)
        if m:
            out.append(int(m.group(1)))
    return out


def main(argv):
    path, func = argv[0], argv[1]
    entry, only, grep = [], [], None
    i = 2
    while i < len(argv):
        if argv[i] in ("--entry", "--block"):
            tgt = entry if argv[i] == "--entry" else only
            i += 1
            while i < len(argv) and not argv[i].startswith("--"):
                tgt.append(int(argv[i]))
                i += 1
        elif argv[i] == "--grep":
            grep = argv[i + 1]
            i += 2
        else:
            i += 1
    lines = read(os.path.join(ROOT, "ui_logic", "cfg", path + ".txt")).splitlines()
    start = next(n for n, l in enumerate(lines) if l.strip() == "FunctionExport " + func)
    end = next((n for n in range(start + 1, len(lines)) if lines[n].startswith("FunctionExport ")), len(lines))
    blocks, order = parse_function(lines[start + 1:end])
    show = order
    if entry:
        seen, todo = set(), list(entry)
        while todo:
            b = todo.pop()
            if b in seen or b not in blocks:
                continue
            seen.add(b)
            todo.extend(succ_targets(blocks[b]["succ"]))
        show = [b for b in order if b in seen]
    if only:
        show = [b for b in order if b in only]
    for b in show:
        out = []
        for s in blocks[b]["stmts"]:
            t = r(s)
            if grep and grep not in t:
                continue
            out.append("  %d: %s" % (s.off, t))
        if out or not grep:
            print("@%d  (-> %s)" % (b, blocks[b]["succ"]))
            print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1:])
