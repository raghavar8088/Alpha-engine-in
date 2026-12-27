"""The numbers inside a rule, so that a version of a strategy can use others (27 Dec 2026).

A rule is written with its video's numbers in it: `v.ema(20)`, `v.rsi(14) < 30`, `sl=v.lo(10) - .1 * v.atr(14)`. `numbers(sid)` lists those that may
be changed, in the order they are written; `make(sid, {3: 30})` is the same rule with number 3 set to 30. Nothing else of the rule changes, and
with no changes it is the rule itself. Times of the day, weekdays, array places and the numbers behind a cached line are left alone."""

from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from btc200 import kit

SKIP_CALLS = {"_get", "kept", "line", "between", "window", "arange", "isin", "full", "range", "zeros", "astype", "reshape", "month_day"}
SERIES = {"was", "count", "always", "lag", "ema", "sma", "rma", "wma", "stdev", "highest", "lowest", "rsum", "tail"}      # (series, .., length)
CHARTS = {"htf", "on"}
CROSS = {"xup", "xdn", "xover"}                                       # crosses a level
WIDTH = {("bb", 1), ("kc", 1), ("supertrend", 1), ("chandelier", 1), ("utbot", 0), ("squeeze", 1), ("squeeze", 2)}      # a factor, even when written "2"
SCALE = re.compile(r"rsi|stoch|mfi|adx|cci|willr|aroon|tsi|cmo|_connors|_rating|demarker|roc\(|ao\(")       # indicators with a scale of their own
CLOCK = re.compile(r"\.mod|\.dow|\.e\b|\.tf|DAY|WEEK|math\.|month|arange|1440")
LEAVE = {"s02-11": (1,), "s02-20": (0, 1, 2, 3, 6, 7, 9), "s04-07": (0, 2, 4)}      # parts of a formula (Gaussian filter, pivot levels, three
                                                                      # five-minute candles in one of fifteen), not choices


@dataclass(frozen=True)
class Number:
    i: int
    x: float                                                          # the video's
    kind: str                                                         # n: a length in candles; level: compared with an indicator; f: a factor; chart
    who: str                                                          # what it belongs to, as written in the rule


def _val(n):
    if isinstance(n, ast.Constant) and type(n.value) in (int, float):
        return n.value
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub) and isinstance(n.operand, ast.Constant) and type(n.operand.value) in (int, float):
        return -n.operand.value
    return None


def _name(f):
    return f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""


class _Numbers(ast.NodeTransformer):
    """Replaces every number that may change by _K[i] and keeps the list of them."""

    def __init__(self, fn):
        self.out: list[Number] = []
        self.names: dict[str, str] = {}                               # what each name in the rule was worked out from
        for a in ast.walk(fn):
            if isinstance(a, ast.Assign):
                for t in a.targets:
                    for n in ast.walk(t):
                        if isinstance(n, ast.Name):
                            self.names[n.id] = self.names.get(n.id, "") + " " + ast.unparse(a.value)

    def means(self, text):
        """The text with what its names stand for."""
        return text + " " + " ".join(self.names.get(w, "") for w in set(re.findall(r"\b[a-z_]\w*\b", text)))

    def put(self, node, kind, who):
        who = re.sub(r"_K\[(\d+)\]", lambda m: f"{self.out[int(m[1])].x:g}", who)
        self.out.append(Number(len(self.out), _val(node), kind, who))
        new = ast.Subscript(value=ast.Name(id="_K", ctx=ast.Load()), slice=ast.Constant(value=len(self.out) - 1), ctx=ast.Load())
        return ast.copy_location(ast.fix_missing_locations(ast.copy_location(new, node)), node)

    def visit_Subscript(self, node):
        node.value = self.visit(node.value)                           # the place in an array stays
        return node

    def visit_Call(self, node):
        name, method = _name(node.func), isinstance(node.func, ast.Attribute)
        if name in SKIP_CALLS:
            return node
        node.func = self.visit(node.func) if method else node.func
        for j, a in enumerate(node.args):
            x = _val(a)
            if x is None:
                node.args[j] = self.visit(a)
            elif name in CHARTS and j == 0:
                node.args[j] = self.put(a, "chart", name)
            elif name == "pct":
                node.args[j] = self.put(a, "f", "pct")
            elif name in CROSS:
                if x not in (0, 1, -1):
                    node.args[j] = self.put(a, "level", ast.unparse(node.args[0])[:60])
            elif method and _name(node.func.value) not in ("np", "math"):      # an indicator: v.ema(20), v.bb(20, 2)
                if type(x) is int and x >= 2 or type(x) is float and x > 0:
                    node.args[j] = self.put(a, "n" if type(x) is int and (name, j) not in WIDTH else "f", f"{name}:{j}")
            elif not method and name in SERIES and j >= 1:
                if type(x) is int and x >= (4 if name == "lag" else 2):
                    node.args[j] = self.put(a, "n", f"{name}:{j}")
            elif not method and name not in {"abs", "min", "max", "round", "int", "float"} and type(x) is int and x >= 3:
                node.args[j] = self.put(a, "n", f"{name}:{j}")
        for k in node.keywords:
            x = _val(k.value)
            if k.arg in ("typ", "tx", "hidden", "fill"):
                continue
            if x is None:
                k.value = self.visit(k.value)
            elif k.arg == "bars" and x >= 2:
                k.value = self.put(k.value, "n", "bars")
            elif type(x) is int and x >= 2 or type(x) is float and x > 0:
                k.value = self.put(k.value, "n" if type(x) is int else "f", f"{name}:{k.arg}")
        return node

    def visit_Compare(self, node):
        text = ast.unparse(node)
        sides = [node.left, *node.comparators]
        done = []
        for a in sides:
            x = _val(a)
            rest = " ".join(ast.unparse(q) for q in sides if q is not a and _val(q) is None)
            if x is None:
                done.append(self.visit(a))
            elif x in (0, 1, -1) or CLOCK.search(self.means(rest)) or (type(x) is int and x >= 300):
                done.append(a)
            elif SCALE.search(self.means(rest)) and "since(" not in text and "count(" not in text:
                done.append(self.put(a, "level", rest[:60]))
            else:
                done.append(self.put(a, "n" if type(x) is int else "f", rest[:60]))
        node.left, node.comparators = done[0], done[1:]
        return node

    def visit_BinOp(self, node):
        if isinstance(node.op, (ast.Pow, ast.FloorDiv, ast.Mod)):
            return node
        for side in ("left", "right"):
            a, b = getattr(node, side), getattr(node, "right" if side == "left" else "left")
            x = _val(a)
            if x is None:
                setattr(node, side, self.visit(a))
            elif CLOCK.search(ast.unparse(b)):
                continue
            elif isinstance(node.op, ast.Mult) and x not in (0, 1, -1):
                setattr(node, side, self.put(a, "f", f"x {ast.unparse(b)[:50]}"))
            elif isinstance(node.op, (ast.Add, ast.Sub)) and type(x) is float:
                setattr(node, side, self.put(a, "f", f"+ {ast.unparse(b)[:50]}"))
        return node


_made: dict = {}                                                      # rule file -> {rule id: (factory, numbers)}


def _file(mod: str) -> dict:
    if mod in _made:
        return _made[mod]
    m = sys.modules[mod]
    tree, body, found = ast.parse(Path(m.__file__).read_text(encoding="utf-8")), [], {}
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        ids = [d.args[0].value for d in fn.decorator_list if isinstance(d, ast.Call) and _name(d.func) == "rule"]
        if not ids:
            continue
        w = _Numbers(fn)
        fn.decorator_list, inner = [], []
        for s in fn.body:                                             # the defaults of inner functions (`def f(v, trend=False)`) are visited too
            inner.append(s if isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) else w.visit(s))
        fn.body = inner
        name = f"_make_{fn.name}"
        body.append(ast.FunctionDef(name=name, args=ast.arguments(posonlyargs=[], args=[ast.arg(arg="_K")], kwonlyargs=[], kw_defaults=[], defaults=[]),
                                    body=[fn, ast.Return(value=ast.Name(id=fn.name, ctx=ast.Load()))], decorator_list=[], type_params=[]))
        for sid in ids:
            found[sid] = name, tuple(n if n.i not in LEAVE.get(sid, ()) else Number(n.i, n.x, "fixed", n.who) for n in w.out)
    code = ast.fix_missing_locations(ast.Module(body=body, type_ignores=[]))
    space = dict(vars(m))
    exec(compile(code, f"{mod} (versions)", "exec"), space)            # noqa: S102 - our own rule files, read from beside this one
    _made[mod] = {sid: (space[name], nums) for sid, (name, nums) in found.items()}
    return _made[mod]


def numbers(sid: str) -> tuple[Number, ...]:
    return _file(kit.RULES[sid][0].__module__)[sid][1]


def groups(sid: str) -> list[tuple[Number, ...]]:
    """The numbers that belong together: the EMA 20 of the entry and the EMA 20 of the exit are one choice."""
    out: dict = {}
    for n in numbers(sid):
        if n.kind != "fixed":
            out.setdefault((n.kind, n.who, n.x), []).append(n)
    return [tuple(q) for q in out.values()]


def make(sid: str, changes: dict):
    """The rule with some of its numbers changed: {number: value}."""
    factory, nums = _file(kit.RULES[sid][0].__module__)[sid]
    k = [n.x for n in nums]
    for i, x in changes.items():
        k[int(i)] = x
    return factory(tuple(k))
