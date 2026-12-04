"""Compact pseudo-code of a function of a bytecode listing (reading aid; see tools/listing_exec.py for the parser).

    python -I tools/listing/decompile.py <asset> <function> [from offset] [to offset]
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import listing_exec as L


def fmt(n):
    op, r = n.op, n.rest
    nm = L.name_in(r) if r else ""
    k = [fmt(x) for x in n.kids]
    if op in ("EX_ByteConst", "EX_IntConst", "EX_FloatConst", "EX_DoubleConst", "EX_Int64Const"):
        return r.split()[0]
    if op == "EX_True":
        return "true"
    if op == "EX_False":
        return "false"
    if op in ("EX_NameConst",):
        return "'%s'" % r
    if op == "EX_StringConst":
        return '"%s"' % r
    if op == "EX_NoObject":
        return "null"
    if op == "EX_Self":
        return "self"
    if op == "EX_Nothing":
        return ""
    if op in ("EX_LocalVariable", "EX_LocalOutVariable"):
        return nm
    if op == "EX_InstanceVariable":
        return "@" + nm
    if op == "EX_StructMemberContext":
        return "%s.%s" % (k[0], nm)
    if op in ("EX_Context", "EX_Context_FailSilent", "EX_InterfaceContext"):
        return ".".join(k)
    if op == "EX_TextConst":
        d = {}
        for x in n.extra:
            if "=" in x:
                a, b = x.split("=", 1)
                d[a.strip()] = b.strip()
        return "TEXT(%s,%s)" % (d.get("TableId", "").rsplit(".", 1)[-1], d.get("TableKey", "")) if d.get("TableKey") else 'TEXT("")'
    if op == "EX_ObjectConst":
        return "OBJ(%s)" % r.split("->")[-1]
    if op == "EX_StructConst":
        return "%s{%s}" % (r.split("->")[-1], ",".join(k))
    if op in ("EX_CallMath", "EX_LocalVirtualFunction", "EX_LocalFinalFunction", "EX_VirtualFunction", "EX_FinalFunction", "EX_BindDelegate",
              "EX_CallMulticastDelegate"):
        return "%s(%s)" % (nm, ", ".join(k))
    if op in ("EX_PrimitiveCast", "EX_ObjToInterfaceCast", "EX_DynamicCast"):
        return "cast<%s>(%s)" % (r.split("->")[-1].split()[-1] if "->" in r else r, k[-1] if k else "")
    if op == "EX_SwitchValue":
        cases = []
        for c in n.kids[1:]:
            cases.append("%s: %s" % (c.rest, " -> ".join(fmt(x) for x in c.kids)))
        return "switch(%s){%s}" % (k[0], "; ".join(cases))
    if op == "case":
        return n.rest
    if op in ("EX_AddMulticastDelegate", "EX_RemoveMulticastDelegate"):
        return "%s(%s)" % ("add" if "Add" in op else "remove", ", ".join(k))
    if op == "EX_SetArray":
        return "SetArray(%s)" % ", ".join(k)
    return "%s %s (%s)" % (op, r, ", ".join(k))


def stmt(n):
    op = n.op
    if op in ("EX_Let", "EX_LetBool", "EX_LetObj", "EX_LetDelegate", "EX_LetMulticastDelegate", "EX_LetValueOnPersistentFrame"):
        return "%s = %s" % (fmt(n.kids[0]), fmt(n.kids[1]) if len(n.kids) > 1 else "")
    if op == "EX_PushExecutionFlow":
        return "push %s" % n.rest
    if op == "EX_PopExecutionFlow":
        return "pop"
    if op == "EX_PopExecutionFlowIfNot":
        return "if !(%s) pop" % fmt(n.kids[0])
    if op == "EX_Jump":
        return "goto %s" % n.rest
    if op == "EX_JumpIfNot":
        return "if !(%s) goto %s" % (fmt(n.kids[0]), n.rest)
    if op == "EX_Return":
        return "return %s" % (fmt(n.kids[0]) if n.kids else "")
    return fmt(n)


def main(asset, fname, lo=0, hi=10 ** 9):
    fn = L.parse_listing(asset)[fname]
    targets = set()
    for n in fn["nodes"].values():
        if n.op in ("EX_Jump", "EX_JumpIfNot"):
            targets.add(int(n.rest))
        if n.op == "EX_PushExecutionFlow":
            targets.add(int(n.rest))
    for off in fn["order"]:
        if lo <= off <= hi:
            print("%s%5d: %s" % ("*" if off in targets else " ", off, stmt(fn["nodes"][off])))


if __name__ == "__main__":
    a = sys.argv[1]
    if not a.startswith("/Game/"):
        a = "/Game/Blueprints/Widgets/" + a
    main(a, sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 0, int(sys.argv[4]) if len(sys.argv) > 4 else 10 ** 9)
