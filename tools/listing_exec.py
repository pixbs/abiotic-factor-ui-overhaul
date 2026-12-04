"""Runs a function of a blueprint bytecode listing (ui_logic/cfg/<path>.txt, made by kismet-analyzer gen-cfg) with chosen inputs and
records what it does to the widgets it can reach: SetVisibility, SetActiveWidget, SetBrushFromTexture, SetText, SetColorAndOpacity,
SetIsEnabled, variable writes, and calls it does not run (listed in `calls`).

It exists so that a screen state (e.g. W_PlayerInventory_Main.RefreshInventoryMode for one EInventoryMode value) is DERIVED from the
game's own code instead of read by eye. It is not a general virtual machine: it knows the opcodes and library functions that occur in
those listings, and it STOPS (raises Unresolved) when a value it needs is not given in `facts` / the widget's class defaults, so nothing is
ever guessed.

    ex = Exec(layouts, facts)                 # layouts: asset -> parsed ui_layouts element dict (see Exec.__init__)
    ex.run("/Game/.../W_PlayerInventory_Main", "RefreshInventoryMode", vars={"InventoryMode": 8})
    ex.vis, ex.active, ex.props, ex.calls, ex.varset

Listing format: see parse_listing.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LISTING_DIR = os.path.join(ROOT, "ui_logic", "cfg")


class Unresolved(Exception):
    """A value the code needs is not known (not in the facts, not a class default)."""


class Node:
    __slots__ = ("op", "rest", "off", "kids", "extra")

    def __init__(self, op, rest, off):
        self.op, self.rest, self.off, self.kids, self.extra = op, rest, off, [], []

    def __repr__(self):
        return "<%s %s @%s %d kids>" % (self.op, self.rest, self.off, len(self.kids))


def read_text(path):
    raw = open(path, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8", "replace")


_listings = {}


def listing_path(asset):
    return os.path.join(LISTING_DIR, asset[len("/Game/"):].replace("/", os.sep) + ".txt")


def parse_listing(asset):
    """{function name: {"nodes": {offset: top-level Node}, "order": [offsets ascending]}}.
    Listing: `FunctionExport <name>`, then blocks `=== Block @ N ===` (ignored), then instructions `<offset>:<indent>EX_<op> <args>`;
    the indent is 1 + 4 x nesting depth; a nested instruction is an operand of the one above it. `case N:` / `default:` lines inside an
    EX_SwitchValue are nodes (op "case"): their operands are (value, result). Other lines belong to the previous instruction."""
    if asset in _listings:
        return _listings[asset]
    funcs, cur, stack = {}, None, []
    for line in read_text(listing_path(asset)).splitlines():
        if line.startswith("FunctionExport "):
            cur = funcs.setdefault(line[len("FunctionExport "):].strip(), {"nodes": {}, "order": [], "name": line[len("FunctionExport "):].strip()})
            stack = []
            continue
        if cur is None:
            continue
        m = re.match(r"(\d+):(\s+)(EX_\w+)(.*)$", line) or re.match(r"(\d+):(\s+)(case \d+|default):()$", line)
        if m:
            depth = (len(m.group(2)) - 1) // 4
            node = Node("case" if m.group(3).startswith(("case", "default")) else m.group(3),
                        m.group(3) if m.group(3).startswith(("case", "default")) else m.group(4).strip(), int(m.group(1)))
            del stack[depth:]
            if depth == 0:
                cur["nodes"][node.off] = node
            elif stack:
                stack[-1].kids.append(node)
            stack.append(node)
        elif stack and line.strip() and not line.startswith(("===", "    Successors")):
            stack[-1].extra.append(line.strip())
    for f in funcs.values():
        f["order"] = sorted(f["nodes"])
    _listings[asset] = funcs
    return funcs


def coerce(text):
    """Value text of a class default (`False`, `3`, `0.5`, `None`, `(...)`) -> a Python value (anything else stays text)."""
    if text in ("True", "False"):
        return text == "True"
    if text == "None":
        return None
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d*\.\d+", text):
        return float(text)
    return text


def name_in(rest):
    """`[Name]` -> Name; `import /Script/UMG->Widget->SetVisibility` -> SetVisibility; `SetVisibility` -> itself."""
    m = re.search(r"\[([^\]]+)\]", rest)
    if m:
        return m.group(1)
    if "->" in rest:
        return rest.split("->")[-1].split()[0]
    return rest.strip()


class W:
    """A widget element of some asset (the owner's widget tree)."""
    def __init__(self, asset, name):
        self.asset, self.name = asset, name

    def key(self):
        return (self.asset, self.name)

    def __repr__(self):
        return "W(%s.%s)" % (self.asset.rsplit("/", 1)[-1], self.name)


class Self:
    def __init__(self, asset):
        self.asset = asset

    def __repr__(self):
        return "Self(%s)" % self.asset.rsplit("/", 1)[-1]


class Ref:
    """An object the code reaches that is not part of the widget tree (a character, a container component ...). Its fields come from facts."""
    def __init__(self, path):
        self.path = path

    def __repr__(self):
        return "Ref(%s)" % self.path


class Zero:
    """A field of a zero-initialised struct whose type the listing does not show: compares equal to 0 / false / "" / null, is false, has length 0."""
    def __eq__(self, other):
        return other is None or other is Zero or isinstance(other, Zero) or (isinstance(other, (bool, int, float, str)) and not other)

    def __ne__(self, other):
        return not self.__eq__(other)

    def __bool__(self):
        return False

    def __hash__(self):
        return 0

    def __repr__(self):
        return "Zero"


class ZeroDict(dict):
    """A struct made with MakeStruct / defaults: the fields that were not set read as Zero."""
    def __missing__(self, key):
        return Zero()


class Bad:
    """The value of a variable whose expression could not be resolved (the reason is kept; reading it stops the run)."""
    def __init__(self, msg):
        self.msg = msg


class Done(Exception):
    pass


class Exec:
    def __init__(self, layouts, facts=None, defaults=None, descend=(), skip=(), halt=(), soft=True):
        """layouts(asset) -> {"by_name": {element name: element}} (the generator's `load`); facts: {"<Asset short>.<variable>[.<field>]": value}
        for everything outside the widget tree (None = null object, a Ref = a valid object); defaults(asset, variable) -> text of the class
        default or None; descend = {(asset short, function)} of nested widget functions that are run instead of only logged."""
        self.layouts = layouts
        self.facts = dict(facts or {})
        self.defaults = defaults or (lambda a, v: None)
        self.descend = set(descend)
        self.soft = soft        # an effect statement whose value cannot be resolved is recorded in `unresolved` and skipped (never a condition)
        self.unresolved = []
        self.halt = set(halt)   # (asset short, function, offset): the run of that function ends when it reaches this offset
        self.skip = set(skip)   # (asset short, function) of this widget's own functions that are logged instead of run
        self.vis, self.active, self.props, self.calls, self.varset, self.events = {}, {}, {}, [], {}, []
        self.vars = {}          # (asset, variable) -> value
        self.trace = []         # (asset short, function, entry) of every function run, in order
        self.steps = 0
        self.locals_by_call = {}
        self.pframe = {}

    # ------------------------------------------------------------------ running
    def run(self, asset, fname, args=(), vars=None, entry=None):
        """Runs function `fname` of `asset`. vars = instance variables to set first. entry = start offset (ExecuteUbergraph_*)."""
        for k, v in (vars or {}).items():
            self.vars[(asset, k)] = v
        return self.call_function(asset, fname, list(args), entry)

    PARAMS = {}   # (asset short, function) -> parameter names in order, when the rule of `params` cannot tell

    def params(self, asset, fname, fn):
        """Names of a function's parameters: the locals it reads but never writes (compiler temporaries `CallFunc_*`, `K2Node_*`, `Temp_*`
        excluded). A function with two or more such locals needs an entry in PARAMS (their order cannot be told from the listing)."""
        short = asset.rsplit("/", 1)[-1]
        if (short, fname) in self.PARAMS:
            return self.PARAMS[(short, fname)]
        read, written = [], set()

        def walk(n):
            for i, k in enumerate(n.kids):
                if k.op in ("EX_LocalVariable", "EX_LocalOutVariable"):
                    nm = name_in(k.rest)
                    if not nm.startswith(("CallFunc_", "K2Node_", "Temp_")) and nm != "ReturnValue":
                        if n.op.startswith("EX_Let") and n.op != "EX_LetValueOnPersistentFrame" and i == 0:
                            written.add(nm)
                        else:
                            read.append(nm)
                walk(k)
        for off in fn["order"]:
            walk(fn["nodes"][off])
        out = []
        for nm in read:
            if nm not in written and nm not in out:
                out.append(nm)
        return out

    def out_names(self, asset, fname):
        fn = parse_listing(asset)[fname]
        seen = []

        def walk(n):
            for i, k in enumerate(n.kids):
                if n.op.startswith("EX_Let") and i == 0 and k.op in ("EX_LocalVariable", "EX_LocalOutVariable"):
                    nm = name_in(k.rest)
                    if not nm.startswith(("CallFunc_", "K2Node_", "Temp_")) and nm != "ReturnValue" and nm not in seen:
                        seen.append(nm)
                walk(k)
        for off in fn["order"]:
            walk(fn["nodes"][off])
        return seen

    def last_local_of(self, asset, fname):
        return self.locals_by_call.get((asset, fname), {})

    def call_function(self, asset, fname, args, entry=None):
        fn = parse_listing(asset).get(fname)
        if fn is None:
            raise Unresolved("no function %s in %s" % (fname, asset))
        self.trace.append((asset.rsplit('/', 1)[-1], fname, entry))
        local = {}
        if args and entry is None:
            names = self.params(asset, fname, fn)
            if len(names) != len(args):
                raise Unresolved("cannot bind %d argument(s) of %s.%s to parameters %s (set Exec.PARAMS)" % (len(args), asset.rsplit("/", 1)[-1], fname, names))
            local = dict(zip(names, args))
        ret = self._run(asset, fn, local, entry)
        self.locals_by_call[(asset, fname)] = local
        return ret

    def _run(self, asset, fn, local, entry=None):
        self.last_local = local
        nodes, order = fn["nodes"], fn["order"]
        stack = []
        pc = entry if entry is not None else order[0]
        ret = None
        while True:
            self.steps += 1
            if self.steps > 200000:
                raise Unresolved("step limit")
            if (asset.rsplit("/", 1)[-1], fn["name"], pc) in self.halt:
                return ret
            n = nodes.get(pc)
            if n is None:
                raise Unresolved("no instruction at %s" % pc)
            nxt = order[order.index(pc) + 1] if order.index(pc) + 1 < len(order) else None
            op = n.op
            if op == "EX_PushExecutionFlow":
                stack.append(int(n.rest))
                pc = nxt
            elif op == "EX_PopExecutionFlow":
                if not stack:
                    return ret
                pc = stack.pop()
            elif op == "EX_PopExecutionFlowIfNot":
                if self.truth(self.ev(asset, n.kids[0], local)):
                    pc = nxt
                elif stack:
                    pc = stack.pop()
                else:
                    return ret
            elif op == "EX_Jump":
                pc = int(n.rest)
            elif op == "EX_JumpIfNot":
                pc = nxt if self.truth(self.ev(asset, n.kids[0], local)) else int(n.rest)
            elif op == "EX_Return":
                if n.kids and n.kids[0].op != "EX_Nothing":
                    ret = self.ev(asset, n.kids[0], local)
                return ret
            elif op in ("EX_Nothing", "EX_EndOfScript"):
                pc = nxt
            elif op in ("EX_Let", "EX_LetBool", "EX_LetObj", "EX_LetValueOnPersistentFrame", "EX_LetDelegate", "EX_LetMulticastDelegate"):
                self.let(asset, n, local)
                pc = nxt
            else:
                try:
                    self.ev(asset, n, local)
                except Unresolved as err:
                    if not self.soft:
                        raise
                    self.unresolved.append((asset.rsplit("/", 1)[-1], fn["name"], pc, str(err)))
                pc = nxt
            if pc is None:
                return ret

    def truth(self, v):
        if isinstance(v, bool):
            return v
        if isinstance(v, (int, float, Zero)):
            return bool(v)
        raise Unresolved("condition is not a known boolean: %r" % (v,))

    # ------------------------------------------------------------------ assignment
    def let(self, asset, n, local):
        lhs, rhs = n.kids[0], n.kids[1] if len(n.kids) > 1 else None
        if n.op == "EX_LetValueOnPersistentFrame":     # `[Name]` = persistent-frame copy of a parameter of an event (read by the ubergraph as a local)
            self.pframe[name_in(n.rest)] = self.ev(asset, n.kids[0], local)
            return
        try:
            val = self.ev(asset, rhs, local) if rhs is not None else None
        except Unresolved as err:
            val = Bad(str(err))
        self.store(asset, lhs, val, local)

    def store(self, asset, lhs, val, local):
        if lhs.op in ("EX_LocalVariable", "EX_LocalOutVariable"):
            local[name_in(lhs.rest)] = val
        elif lhs.op == "EX_InstanceVariable":
            self.vars[(asset, name_in(lhs.rest))] = val
        elif lhs.op == "EX_StructMemberContext":
            base = lhs.kids[0]
            cur = self.ev(asset, base, local) if base.op != "EX_LocalVariable" else local.get(name_in(base.rest))
            if not isinstance(cur, dict):
                cur = ZeroDict()
            cur = type(cur)(cur)
            cur[name_in(lhs.rest)] = val
            self.store(asset, base, cur, local)
        elif lhs.op == "EX_Context":
            obj = self.ev(asset, lhs.kids[0], local)
            field = name_in(lhs.kids[1].rest)
            if isinstance(obj, W):
                self.varset[(self.asset_of(obj), field)] = val
                self.vars[(self.asset_of(obj), field)] = val
            elif isinstance(obj, Self):
                self.vars[(obj.asset, field)] = val
        # anything else (delegates ...) is irrelevant to the screen

    # ------------------------------------------------------------------ expressions
    def asset_of(self, w):
        """Class asset of the nested game widget an element holds (None for plain widgets)."""
        e = self.layouts(w.asset)["by_name"].get(w.name)
        cp = e["class_path"].rsplit(".", 1)[0] if e else None
        return cp if cp and cp.startswith("/Game/") and os.path.exists(listing_path(cp)) else None

    def ev(self, asset, n, local):
        op = n.op
        if op == "EX_ByteConst" or op == "EX_IntConst" or op == "EX_Int64Const":
            return int(n.rest.split()[0])
        if op in ("EX_FloatConst", "EX_DoubleConst"):
            return float(n.rest.split()[0])
        if op == "EX_True":
            return True
        if op == "EX_False":
            return False
        if op in ("EX_NameConst", "EX_StringConst"):
            return n.rest
        if op == "EX_NoObject":
            return None
        if op == "EX_Self":
            return Self(asset)
        if op == "EX_Nothing":
            return None
        if op == "EX_TextConst":
            d = {}
            for x in n.extra:
                m = re.match(r"(\w+)\s*=\s*(.*)$", x)
                if m:
                    d[m.group(1)] = m.group(2).strip()
            return ("text", d.get("TableId"), d.get("TableKey")) if d.get("TableKey") else ("text", None, None)
        if op == "EX_ObjectConst":
            m = re.search(r"import (/\S+?)->(\S+)", n.rest)
            return ("object", m.group(1), m.group(2)) if m else ("object", n.rest, None)
        if op == "EX_StructConst":
            sname = n.rest.split("->")[-1].split()[0] if n.rest else ""
            vals = [self.ev(asset, k, local) for k in n.kids]
            if sname == "LinearColor" and len(vals) == 4:
                return dict(zip("RGBA", vals))
            return ("struct", sname, vals)
        if op in ("EX_LocalVariable", "EX_LocalOutVariable"):
            nm = name_in(n.rest)
            if nm not in local and nm in self.pframe:
                return self.pframe[nm]
            if nm not in local:
                raise Unresolved("local %s read before it is set" % nm)
            if isinstance(local[nm], Bad):
                raise Unresolved("local %s: %s" % (nm, local[nm].msg))
            return local[nm]
        if op == "EX_InstanceVariable":
            return self.instance(asset, name_in(n.rest))
        if op == "EX_StructMemberContext":
            base = self.ev(asset, n.kids[0], local)
            if isinstance(base, ZeroDict):
                return base[name_in(n.rest)]
            if isinstance(base, Zero):
                return Zero()
            if isinstance(base, dict) and name_in(n.rest) in base:
                return base[name_in(n.rest)]
            raise Unresolved("struct member %s" % name_in(n.rest))
        if op in ("EX_Context", "EX_Context_FailSilent", "EX_InterfaceContext"):
            return self.context(asset, n, local)
        if op in ("EX_PrimitiveCast", "EX_ObjToInterfaceCast", "EX_DynamicCast"):
            return self.ev(asset, n.kids[-1], local) if n.kids else None
        if op == "EX_SwitchValue":
            idx = self.ev(asset, n.kids[0], local)
            for c in n.kids[1:]:
                if c.op == "case" and c.rest.startswith("case") and len(c.kids) >= 2 and self.ev(asset, c.kids[0], local) == idx:
                    return self.ev(asset, c.kids[1], local)
            for c in n.kids[1:]:
                if c.op == "case" and c.rest == "default" and c.kids:
                    return self.ev(asset, c.kids[0], local)
            raise Unresolved("switch without a matching case")
        if op == "EX_CallMath":
            try:
                return self.math(asset, n, local)
            except TypeError as err:
                raise Unresolved("library function %s on values of the wrong kind: %s" % (name_in(n.rest), err))
        if op in ("EX_LocalVirtualFunction", "EX_LocalFinalFunction"):
            return self.call_local(asset, Self(asset), name_in(n.rest), n, local)
        if op in ("EX_VirtualFunction", "EX_FinalFunction"):
            return self.call_method(asset, Self(asset), name_in(n.rest), n, local)
        if op == "EX_SetArray":      # SetArray(array variable, items...)
            local[name_in(n.kids[0].rest)] = [self.ev(asset, k, local) for k in n.kids[1:]]
            return None
        if op in ("EX_BindDelegate", "EX_AddMulticastDelegate", "EX_RemoveMulticastDelegate", "EX_CallMulticastDelegate", "EX_SkipOffsetConst",
                  "EX_ArrayConst"):
            self.events.append((op, n.rest))
            return None
        raise Unresolved("opcode %s" % op)

    def instance(self, asset, name):
        if (asset, name) in self.vars:
            v = self.vars[(asset, name)]
            if isinstance(v, Bad):
                raise Unresolved("%s: %s" % (name, v.msg))
            return v
        if name in self.layouts(asset)["by_name"]:
            return W(asset, name)
        key = "%s.%s" % (asset.rsplit("/", 1)[-1], name)
        if key in self.facts:
            return self.facts[key]
        d = self.defaults(asset, name)
        if d is not None:
            return coerce(d)
        raise Unresolved("variable %s is not given (facts key %s)" % (name, key))

    def context(self, asset, n, local):
        return self.member_of(asset, self.ev(asset, n.kids[0], local), n.kids[1], local)

    def member_of(self, asset, obj, member, local):
        """`member` (a field read or a call) evaluated with `obj` as its object (EX_Context semantics)."""
        if member.op in ("EX_Context", "EX_Context_FailSilent"):
            return self.member_of(asset, self.member_of(asset, obj, member.kids[0], local), member.kids[1], local)
        if member.op == "EX_InstanceVariable":
            nm = name_in(member.rest)
            if isinstance(obj, W):
                inner = self.asset_of(obj)
                # a field of one particular nested instance: facts key "<owner short>.<element>.<field>"; of its class: "<class short>.<field>"
                ikey = "%s.%s.%s" % (obj.asset.rsplit("/", 1)[-1], obj.name, nm)
                if ikey in self.facts:
                    return self.facts[ikey]
                if inner and nm in self.layouts(inner)["by_name"]:
                    return W(inner, nm)
                if inner and (inner, nm) in self.vars:
                    return self.vars[(inner, nm)]
                if inner and "%s.%s" % (inner.rsplit("/", 1)[-1], nm) in self.facts:
                    return self.facts["%s.%s" % (inner.rsplit("/", 1)[-1], nm)]
                if inner:
                    d = self.defaults(inner, nm)
                    if d is not None:
                        return d
                raise Unresolved("field %s of %r" % (nm, obj))
            if isinstance(obj, Self):
                return self.instance(obj.asset, nm)
            if isinstance(obj, Ref):
                key = "%s.%s" % (obj.path, nm)
                if key in self.facts:
                    return self.facts[key]
                raise Unresolved("field %s of %r is not given (facts key %s)" % (nm, obj, key))
            if isinstance(obj, ZeroDict):
                return obj[nm]
            if isinstance(obj, Zero):
                return Zero()
            if obj is None:
                return None
            raise Unresolved("field %s of %r" % (nm, obj))
        if member.op in ("EX_VirtualFunction", "EX_FinalFunction", "EX_LocalVirtualFunction", "EX_LocalFinalFunction"):
            if obj is None:       # a call on a null object does nothing
                return None
            nm = name_in(member.rest)
            if member.op in ("EX_LocalVirtualFunction", "EX_LocalFinalFunction"):
                return self.call_local(asset, obj, nm, member, local)
            return self.call_method(asset, obj, nm, member, local)
        if member.op == "EX_CallMath":
            return self.math(asset, member, local)
        raise Unresolved("context member %s" % member.op)

    # ------------------------------------------------------------------ library functions
    def math(self, asset, n, local):
        fn = name_in(n.rest)
        a = [self.ev(asset, k, local) for k in n.kids]
        if fn == "IsValid":
            return self.valid(a[0])
        if fn.startswith("EqualEqual_"):
            return a[0] == a[1]
        if fn.startswith("NotEqual_"):
            return a[0] != a[1]
        if fn == "BooleanAND":
            return bool(a[0]) and bool(a[1])
        if fn == "BooleanOR":
            return bool(a[0]) or bool(a[1])
        if fn == "Not_PreBool":
            return not a[0]
        if fn.startswith("Add_"):
            return a[0] + a[1]
        if fn.startswith("Subtract_"):
            return a[0] - a[1]
        if fn.startswith("Less_"):
            return a[0] < a[1]
        if fn.startswith("Greater_"):
            return a[0] > a[1]
        if fn.startswith("LessEqual_"):
            return a[0] <= a[1]
        if fn.startswith("GreaterEqual_"):
            return a[0] >= a[1]
        if fn.startswith("Multiply_"):
            return a[0] * a[1]
        if fn.startswith("Divide_"):
            return a[0] / a[1]
        if fn in ("Array_Length", "Array_IsNotEmpty", "Array_IsEmpty"):
            n = len(a[0]) if isinstance(a[0], (list, tuple)) else (0 if isinstance(a[0], Zero) or a[0] is None else None)
            if n is None:
                raise Unresolved("%s of %r" % (fn, a[0]))
            return n if fn == "Array_Length" else (n > 0 if fn == "Array_IsNotEmpty" else n == 0)
        if fn == "TextIsEmpty":
            v = a[0]
            if isinstance(v, Zero) or v == "" or (isinstance(v, tuple) and v[:1] == ("text",) and v[1] is None and not v[2]):
                return True
            if isinstance(v, tuple) and v[:1] == ("text",):
                return False
            raise Unresolved("TextIsEmpty of %r" % (v,))
        if fn.startswith("Select") and len(a) == 3 and fn[6:] in ("Float", "Int", "Color", "Text", "String", "Vector", "Object"):
            return a[0] if a[2] else a[1]
        if fn in ("MakeLiteralByte", "MakeLiteralText", "MakeLiteralInt", "MakeLiteralBool", "MakeLiteralDouble", "MakeLiteralString"):
            return a[0]
        if fn.startswith("Conv_") and fn.endswith(("ToDouble", "ToFloat")):
            return float(a[0])
        if fn in ("Round", "FFloor", "Floor"):
            return int(round(a[0])) if fn == "Round" else int(a[0] // 1)
        if fn == "Format":
            return ("format", a[0], a[1])
        if fn.startswith("Conv_IntTo") and fn.endswith(("Int64", "Float", "Double")):
            return a[0]
        if fn == "HasTag":
            if isinstance(a[0], Zero) or a[0] is None:
                return False
            raise Unresolved("HasTag on %r" % (a[0],))
        if fn in ("BooleanNAND", "BooleanNOR"):
            return not (bool(a[0]) and bool(a[1])) if fn == "BooleanNAND" else not (bool(a[0]) or bool(a[1]))
        raise Unresolved("library function %s" % fn)

    def valid(self, v):
        if v is None:
            return False
        if isinstance(v, (W, Self, Ref)):
            return True
        raise Unresolved("IsValid of %r" % (v,))

    # ------------------------------------------------------------------ calls
    VIS = {0: "VISIBLE", 1: "COLLAPSED", 2: "HIDDEN", 3: "HIT_TEST_INVISIBLE", 4: "SELF_HIT_TEST_INVISIBLE"}

    def vis_byte(self, w):
        v = self.vis.get(w.key())
        if v is None:
            v = self.layouts(w.asset)["by_name"][w.name]["props"].get("visibility", "VISIBLE")
        return {s: b for b, s in self.VIS.items()}[v]

    def call_method(self, asset, obj, name, n, local):
        """Engine / UMG method on an object (the operand of a context)."""
        tracked = isinstance(obj, W) and name in ("SetVisibility", "SetActiveWidget", "SetActiveWidgetIndex", "SetBrushFromTexture", "SetText",
                                                  "SetColorAndOpacity", "SetIsEnabled", "SetContent", "GetVisibility", "IsVisible", "SetStyle", "SetBackgroundColor")
        args = []
        for k in n.kids:
            try:
                args.append(self.ev(asset, k, local))
            except Unresolved:
                if tracked:
                    raise
                args.append("?")      # an argument of a call that is only logged
        if isinstance(obj, W):
            key = obj.key()
            if name == "SetVisibility":
                self.vis[key] = self.VIS[args[0]]
                return None
            if name == "GetVisibility":
                return self.vis_byte(obj)
            if name == "IsVisible":
                v = self.vis.get(key)
                if v is None:
                    v = self.layouts(obj.asset)["by_name"][obj.name]["props"].get("visibility", "VISIBLE")
                return v in ("VISIBLE", "HIT_TEST_INVISIBLE", "SELF_HIT_TEST_INVISIBLE")
            if name in ("SetActiveWidget", "SetActiveWidgetIndex"):
                self.active[key] = args[0].name if isinstance(args[0], W) else args[0]
                return None
            if name == "SetBrushFromTexture":
                self.props.setdefault(key, {})["brush_texture"] = args[0]
                return None
            if name == "SetText":
                self.props.setdefault(key, {})["text"] = args[0]
                return None
            if name == "SetColorAndOpacity":
                self.props.setdefault(key, {})["color_and_opacity"] = args[0]
                return None
            if name == "SetStyle":
                self.props.setdefault(key, {})["style"] = args[0]
                return None
            if name == "SetBackgroundColor":
                self.props.setdefault(key, {})["background_color"] = args[0]
                return None
            if name in ("SetIsEnabled",):
                self.props.setdefault(key, {})["is_enabled"] = args[0]
                return None
            if name == "SetContent":
                self.props.setdefault(key, {})["content"] = args[0]
                return None
            self.calls.append((obj.key(), name, args))
            return None
        self.calls.append((repr(obj), name, args))
        return None

    def call_local(self, asset, obj, name, n, local):
        """A blueprint function: of this widget (obj is Self), or of a nested game widget (obj is its element). Functions of this widget are
        run; those of nested widgets only when listed in `descend` (asset short name, function), else they are logged in `calls`."""
        target = obj.asset if isinstance(obj, Self) else (self.asset_of(obj) if isinstance(obj, W) else None)
        short = target.rsplit("/", 1)[-1] if target else None
        runnable = target and name in parse_listing(target) and (short, name) not in self.skip and (isinstance(obj, Self) or (short, name) in self.descend)
        def is_out(k):      # an argument that is a local not set yet (or an out variable) receives the callee's out value
            return k.op == "EX_LocalOutVariable" or (k.op == "EX_LocalVariable" and name_in(k.rest) not in local)
        args = []
        for k in n.kids:
            try:
                args.append(None if is_out(k) else self.ev(asset, k, local))
            except Unresolved:
                if runnable:
                    raise
                args.append("?")      # only logged: the callee is not run
        if runnable:
            if name.startswith("ExecuteUbergraph"):
                return self.call_function(target, name, [], entry=args[0])
            outs = [k for k in n.kids if is_out(k)]
            ins = [a for k, a in zip(n.kids, args) if not is_out(k)]
            ret = self.call_function(target, name, ins)
            if outs:    # out parameters: the callee's written, non-temporary locals, in order of first write
                callee = self.last_local_of(target, name)
                for k, nm in zip(outs, self.out_names(target, name)):
                    if nm in callee:
                        self.store(asset, k, callee[nm], local)
            return ret
        self.calls.append((obj.key() if isinstance(obj, W) else repr(obj), name, args))
        return None
