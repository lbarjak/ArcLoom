"""Offline preparation and grading of a controlled AI program-edit experiment."""
import argparse
import ctypes
import importlib.util
import itertools
import json
import pathlib
import re
import struct
import subprocess
import tempfile

ENCODING_PATH = pathlib.Path(__file__).resolve().parents[1] / "001-graph-encoding" / "experiment.py"
spec = importlib.util.spec_from_file_location("graph_encoding", ENCODING_PATH)
enc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(enc)

ARMS = ("c", "object-json", "numeric-rows", "word64-hex", "numeric-patch")
BASE_C = (
    "touch_active && pointer_matches && down_control != -1 && "
    "down_control == up_control && up_control != selected ? up_control : -1"
)
GOLD_C = (
    "touch_active && pointer_matches && down_control != -1 && "
    "down_control == up_control ? (up_control == selected ? -2 : up_control) : -1"
)
GOLD_GRAPH = (1, 14, enc.NODES[:12] + (
    (12, "const", -2), (13, "select", 8, 3, 12), (14, "select", 11, 13, 5),
))
GOLD_PATCH = {"set": [[12, 1, -2], [13, 5, 8, 3, 12], [14, 5, 11, 13, 5]],
              "delete": [], "result": 14}

TASK = """Modify one pure selection-event function, not an entire application.

Five parameters, in this order:
0 touch_active (bool)
1 pointer_matches (bool)
2 down_control (i32)
3 up_control (i32)
4 selected (i32)

Control values: -1 means no control; 0, 1 and 2 mean red, yellow and green.
An eligible release has an active touch, a matching pointer, a nonempty
down_control and up_control equal to down_control.

Previously an eligible release emitted the up_control only if it differed
from selected; every other case emitted -1 (no event).

NEW REQUIREMENT: an eligible release on the already selected control must
instead emit -2 (clear-selection event). An eligible release on a different
control still emits up_control. Every ineligible release still emits -1.
Preserve all other behavior and the five-parameter interface. There are no
side effects. Return only the requested replacement or edit, without Markdown,
explanations, test code or additional files.
"""
SCHEMA = """Graph v1 operations (opcode, name, operands -> result type):
0 param, parameter index -> parameter type
1 const, signed i32 literal -> i32
2 ne, i32 node ID, i32 node ID -> bool
3 eq, i32 node ID, i32 node ID -> bool
4 and, bool node ID, bool node ID -> bool
5 select, bool node ID, i32 true node ID, i32 false node ID -> i32
Each node has a unique integer ID 0..16383; operands refer to earlier nodes
except param indices and const literals. The designated result is i32.
Use at most 256 nodes. Remove unused computed operations.
"""


def compact(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True)


def word64_text(graph):
    raw = enc.enc_fixed_word64(graph)
    _, result, count = enc.BINARY_HEADER.unpack_from(raw)
    words = [enc.WORD64_RECORD.unpack_from(raw, enc.BINARY_HEADER.size + i * 8)[0]
             for i in range(count)]
    return f"1 {result}\n" + "\n".join(f"{word:016x}" for word in words)


def decode_word64_text(answer):
    header, *rows = answer.splitlines()
    v, result = map(int, header.split())
    if not 0 <= v < 256 or not 0 <= result < (1 << 14):
        raise ValueError("invalid word64 header")
    if len(rows) > 256 or any(not re.fullmatch(r"[0-9a-f]{16}", row) for row in rows):
        raise ValueError("expected one lowercase 16-hex-digit word per line")
    data = enc.BINARY_HEADER.pack(v, result, len(rows))
    data += b"".join(enc.WORD64_RECORD.pack(int(row, 16)) for row in rows)
    return enc.dec_fixed_word64(data)


def full_row(graph):
    return enc.enc_rows(graph).decode("ascii")


def prompt(arm):
    if arm == "c":
        return TASK + """
Use a single C expression as the function's new return value. The expression
may contain the five parameter names, integer literals -2..2, true, false,
parentheses, !, &&, ||, ==, != and ?: only. No return keyword or semicolon.
The original expression is:
""" + BASE_C + "\n"
    if arm == "object-json":
        return TASK + SCHEMA + """
Return the entire compact JSON object with the same keys: version, result,
nodes. Each node is {"id": integer, "op": operation name, "args": [operands]}.
Nodes are in topological order (references precede uses).
Original graph:
""" + enc.enc_objects(enc.GRAPH).decode("ascii") + "\n"
    if arm == "numeric-rows":
        return TASK + SCHEMA + """
Return the entire graph in numeric rows: first line version and result ID,
then one line per node: ID opcode operand1 [operand2] [operand3]. Integers
are space separated. Nodes are in topological order.
Original graph:
""" + full_row(enc.GRAPH) + "\n"
    if arm == "word64-hex":
        return TASK + SCHEMA + """
Return the entire graph as text: first line version and result ID; then
one lowercase 16-digit hexadecimal word per node, most-significant digit
first (numeric word, not little-endian byte order).
Bits 63..56 = opcode, bits 55..42 = node ID, bits 41..28 = operand A,
bits 27..14 = operand B, bits 13..0 = operand C. Unused slots are zero.
For const, the lower 42 bits hold the sign-extended i32 literal in
two's-complement. Nodes are in topological order.
Original graph:
""" + word64_text(enc.GRAPH) + "\n"
    if arm == "numeric-patch":
        return TASK + SCHEMA + """
Return only one JSON edit transaction:
{"set":[[ID,opcode,operand1,...],...],"delete":[ID,...],"result":ID}
Each set entry adds a new node or replaces an existing node with that ID.
Delete removes existing nodes. All other nodes are unchanged. The transaction
is applied atomically and nodes are sorted by ID, so references must always
point to smaller IDs. Do not list the same ID twice or in both set and delete.
Original graph:
""" + full_row(enc.GRAPH) + "\n"
    raise ValueError("unknown arm")


def gold(arm):
    return {
        "c": GOLD_C,
        "object-json": enc.enc_objects(GOLD_GRAPH).decode("ascii"),
        "numeric-rows": full_row(GOLD_GRAPH),
        "word64-hex": word64_text(GOLD_GRAPH),
        "numeric-patch": compact(GOLD_PATCH),
    }[arm]


def pairs_unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate JSON key")
        out[key] = value
    return out


def json_strict(text):
    return json.loads(text, object_pairs_hook=pairs_unique)


def apply_patch(answer):
    patch = json_strict(answer)
    if type(patch) is not dict or set(patch) != {"set", "delete", "result"}:
        raise ValueError("invalid patch fields")
    if type(patch["set"]) is not list or type(patch["delete"]) is not list:
        raise ValueError("invalid patch lists")
    nodes = {n[0]: n for n in enc.NODES}
    changed = {}
    for row in patch["set"]:
        if type(row) is not list or len(row) < 3 or any(type(x) is not int for x in row):
            raise ValueError("invalid patch row")
        ident, op, *args = row
        if not 0 <= op < len(enc.OPS) or ident in changed:
            raise ValueError("invalid opcode or duplicate edit")
        changed[ident] = (ident, enc.OPS[op], *args)
    delete = patch["delete"]
    if any(type(x) is not int or x not in nodes or x in changed for x in delete):
        raise ValueError("invalid deletion")
    if len(set(delete)) != len(delete):
        raise ValueError("duplicate deletion")
    for ident in delete:
        del nodes[ident]
    nodes.update(changed)
    return enc.validate((1, patch["result"], tuple(nodes[k] for k in sorted(nodes))))


def graph_answer(arm, answer):
    if arm == "object-json":
        # Parse independently to reject duplicate object keys before the
        # shared experiment decoder sees the canonicalized payload.
        g = enc.dec_objects(compact(json_strict(answer)).encode("ascii"))
    elif arm == "numeric-rows":
        g = enc.dec_rows(answer.encode("ascii"))
    elif arm == "word64-hex":
        g = decode_word64_text(answer)
    elif arm == "numeric-patch":
        g = apply_patch(answer)
    else:
        raise ValueError("unknown graph arm")
    _, result, nodes = g
    if not 0 <= result < (1 << 14) or len(nodes) > 256:
        raise ValueError("graph address or node count out of range")
    if any(n[0] >= (1 << 14) for n in nodes):
        raise ValueError("node ID out of range")
    return g


# Restrict the C arm to side-effect-free expression tokens. A model answer
# cannot introduce headers, declarations, arbitrary function calls, strings,
# assignments, loops or shell commands. Compile only a fixed wrapper.
C_TOKEN = re.compile(r"\s+|&&|\|\||==|!=|[!?:()]|-?[0-2]|[A-Za-z_][A-Za-z0-9_]*")
C_NAMES = {name for name, _ in enc.ABI} | {"true", "false"}


def c_source(answer):
    if len(answer) > 2048:
        raise ValueError("C expression too long")
    pos = 0
    while pos < len(answer):
        match = C_TOKEN.match(answer, pos)
        if not match:
            raise ValueError("unsupported C token")
        token = match.group()
        if token[0].isalpha() or token.startswith("_"):
            if token not in C_NAMES:
                raise ValueError("unsupported C identifier")
        pos = match.end()
    return (
        "#include <stdbool.h>\n#include <stdint.h>\n"
        "int32_t release_event(bool touch_active, bool pointer_matches, "
        "int32_t down_control, int32_t up_control, int32_t selected) {\n"
        "    return (" + answer + ");\n}\n"
    )


def cases():
    return itertools.product((False, True), (False, True),
                             range(-1, 3), range(-1, 3), range(-1, 3))


def oracle(args, changed):
    active, matches, down, up, selected = args
    if not (active and matches and down != -1 and down == up):
        return -1
    if up == selected:
        return -2 if changed else -1
    return up


def grade(arm, answer, cc="cc", changed=True):
    if not 0 < len(answer.encode("utf-8")) <= 16384:
        raise ValueError("empty or oversized answer")
    if arm == "c":
        source = c_source(answer)
        graph = None
    else:
        graph = graph_answer(arm, answer.strip())
        source = enc.emit_c(graph)
    with tempfile.TemporaryDirectory() as tmp:
        base = pathlib.Path(tmp)
        src = base / "candidate.c"
        src.write_text(source, encoding="utf-8")
        out = base / "candidate.so"
        build = subprocess.run(
            [cc, "-std=c17", "-Wall", "-Wextra", "-Werror", "-pedantic",
             "-shared", "-fPIC", str(src), "-o", str(out)],
            capture_output=True, text=True, timeout=15,
        )
        if build.returncode:
            return {"compiled": False, "cases": 0, "passed": 0,
                    "diagnostic": build.stderr[-2000:]}
        native = ctypes.CDLL(str(out)).release_event
        native.argtypes = [ctypes.c_bool, ctypes.c_bool] + [ctypes.c_int32] * 3
        native.restype = ctypes.c_int32
        total = passed = 0
        first = None
        for args in cases():
            expected = oracle(args, changed)
            actual = native(*args)
            agrees = actual == expected
            if graph is not None:
                agrees = agrees and enc.evaluate(graph, args) == expected
            total += 1
            if agrees:
                passed += 1
            elif first is None:
                first = {"inputs": args, "expected": expected, "actual": actual}
        return {"compiled": True, "cases": total, "passed": passed,
                "first_counterexample": first}


def prepare(out):
    out.mkdir(parents=True, exist_ok=True)
    paths = {arm: out / (arm + ".txt") for arm in ARMS}
    for path in paths.values():
        if path.exists():
            raise FileExistsError(path)
    for arm, path in paths.items():
        message = prompt(arm)
        path.write_text(message, encoding="utf-8")
        print(f"{arm:15s} {len(message.encode('utf-8')):5d} prompt bytes")


def self_test(cc):
    enc.validate(GOLD_GRAPH)
    base = grade("c", BASE_C, cc, changed=False)
    assert base["passed"] == 256
    assert all(enc.evaluate(enc.GRAPH, a) == oracle(a, False) for a in cases())
    print("C and graph baseline agree on all 256 original cases")
    for arm in ARMS:
        answer = gold(arm)
        result = grade(arm, answer, cc)
        assert result["compiled"] and result["passed"] == 256, (arm, result)
        print(f"{arm:15s} {len(prompt(arm).encode('utf-8')):5d} prompt bytes; "
              f"{len(answer.encode('utf-8')):4d} fixture answer bytes; 256/256 PASS")
    unchanged = {
        "c": BASE_C,
        "object-json": enc.enc_objects(enc.GRAPH).decode("ascii"),
        "numeric-rows": full_row(enc.GRAPH),
        "word64-hex": word64_text(enc.GRAPH),
        "numeric-patch": compact({"set": [], "delete": [], "result": enc.RESULT}),
    }
    for arm, answer in unchanged.items():
        result = grade(arm, answer, cc)
        assert result["compiled"] and result["passed"] == 253, (arm, result)
    print("Unchanged solutions correctly fail the three changed cases in all five arms")
    negatives = [
        ("c", "system(0)"),
        ("object-json", '{"version":1,"version":1,"result":0,"nodes":[]}'),
        ("numeric-rows", "1 13\n13 5 1 11 12"),
        ("word64-hex", "1 13\n0123"),
        ("numeric-patch", '{"set":[[12,1,-2],[12,1,-2]],"delete":[],"result":13}'),
    ]
    for arm, answer in negatives:
        try:
            grade(arm, answer, cc)
        except (ValueError, TypeError, KeyError, IndexError, UnicodeError):
            pass
        else:
            raise AssertionError(f"invalid answer accepted: {arm}")
    print("Invalid and out-of-scope answer checks: 5/5 PASS")
    print("These are authored fixtures; no model invocation or token measurement occurred.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--out", type=pathlib.Path, required=True)
    test = sub.add_parser("self-test")
    test.add_argument("--cc", default="cc")
    judge = sub.add_parser("judge")
    judge.add_argument("arm", choices=ARMS)
    judge.add_argument("answer", type=pathlib.Path)
    judge.add_argument("--cc", default="cc")
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.out)
    elif args.command == "self-test":
        if not __debug__:
            raise RuntimeError("Run self-test without -O")
        self_test(args.cc)
    else:
        try:
            result = grade(args.arm, args.answer.read_text(encoding="utf-8"), args.cc)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, UnicodeError,
                OverflowError, struct.error, subprocess.TimeoutExpired) as exc:
            result = {"compiled": False, "cases": 0, "passed": 0, "diagnostic": str(exc)}
        print(json.dumps(result, indent=2))
        if not result["compiled"] or result["passed"] != 256:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
