"""Experimental graph encodings; not an ArcLoom language specification."""
import argparse
import ctypes
import hashlib
import itertools
import json
import pathlib
import struct
import subprocess
import tempfile

# Shared ABI and instruction vocabulary. Their descriptions are not included
# in payload sizes, just as a C compiler's grammar is not included in C files.
ABI = (
    ("touch_active", "bool"),
    ("pointer_matches", "bool"),
    ("down_control", "i32"),
    ("up_control", "i32"),
    ("selected", "i32"),
)
OPS = ("param", "const", "ne", "eq", "and", "select")
ARITY = dict(zip(OPS, (1, 1, 2, 2, 2, 3)))
VERSION = 1
RESULT = 13
NODES = (
    (0, "param", 0), (1, "param", 1), (2, "param", 2),
    (3, "param", 3), (4, "param", 4), (5, "const", -1),
    (6, "ne", 2, 5), (7, "eq", 2, 3), (8, "ne", 3, 4),
    (9, "and", 0, 1), (10, "and", 6, 7), (11, "and", 9, 10),
    (12, "and", 11, 8), (13, "select", 12, 3, 5),
)
GRAPH = (VERSION, RESULT, NODES)


def validate(graph):
    version, result, nodes = graph
    if type(version) is not int or version != 1 or type(result) is not int:
        raise ValueError("invalid version or result")
    types = {}
    for node in nodes:
        ident, op, *args = node
        if type(ident) is not int or ident < 0 or ident in types:
            raise ValueError("invalid or duplicate node id")
        if op not in ARITY or len(args) != ARITY[op] or any(type(a) is not int for a in args):
            raise ValueError("invalid operation or operands")
        if op == "param":
            if not 0 <= args[0] < len(ABI):
                raise ValueError("invalid parameter")
            output = ABI[args[0]][1]
        elif op == "const":
            if not -(2**31) <= args[0] < 2**31:
                raise ValueError("integer out of range")
            output = "i32"
        else:
            if any(a not in types for a in args):
                raise ValueError("undefined or forward reference")
            ts = tuple(types[a] for a in args)
            expected = {"ne": ("i32", "i32"), "eq": ("i32", "i32"),
                        "and": ("bool", "bool"), "select": ("bool", "i32", "i32")}[op]
            if ts != expected:
                raise ValueError("operand type mismatch")
            output = "i32" if op == "select" else "bool"
        types[ident] = output
    if types.get(result) != "i32":
        raise ValueError("invalid result type or node")
    return graph


def enc_objects(g):
    v, result, nodes = g
    x = {"version": v, "result": result,
         "nodes": [{"id": n[0], "op": n[1], "args": n[2:]} for n in nodes]}
    return json.dumps(x, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def dec_objects(data):
    x = json.loads(data)
    if set(x) != {"version", "result", "nodes"}:
        raise ValueError("invalid graph keys")
    if any(set(n) != {"id", "op", "args"} for n in x["nodes"]):
        raise ValueError("invalid node keys")
    return validate((x["version"], x["result"],
                     tuple((n["id"], n["op"], *n["args"]) for n in x["nodes"])))


def enc_tuples(g):
    return json.dumps(g, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def dec_tuples(data):
    v, result, nodes = json.loads(data)
    return validate((v, result, tuple(tuple(n) for n in nodes)))


def enc_rows(g):
    v, result, nodes = g
    lines = [f"{v} {result}"]
    for ident, op, *args in nodes:
        lines.append(" ".join(map(str, (ident, OPS.index(op), *args))))
    return "\n".join(lines).encode("ascii")


def dec_rows(data):
    header, *rows = data.decode("ascii").splitlines()
    v, result = map(int, header.split())
    nodes = []
    for row in rows:
        ident, opcode, *args = map(int, row.split())
        if not 0 <= opcode < len(OPS):
            raise ValueError("invalid opcode")
        nodes.append((ident, OPS[opcode], *args))
    return validate((v, result, tuple(nodes)))


def enc_binary(g):
    # Fixed-width IDs and operands, little endian. Deliberately simple,
    # not a proposed production format or a compression method.
    v, result, nodes = g
    buf = bytearray(struct.pack("<BII", v, result, len(nodes)))
    for ident, op, *args in nodes:
        buf.extend(struct.pack("<IB" + "i" * len(args), ident, OPS.index(op), *args))
    return bytes(buf)


def dec_binary(data):
    v, result, count = struct.unpack_from("<BII", data)
    pos = struct.calcsize("<BII")
    nodes = []
    for _ in range(count):
        ident, opcode = struct.unpack_from("<IB", data, pos)
        pos += 5
        if not 0 <= opcode < len(OPS):
            raise ValueError("invalid opcode")
        op = OPS[opcode]
        fmt = "<" + "i" * ARITY[op]
        args = struct.unpack_from(fmt, data, pos)
        pos += struct.calcsize(fmt)
        nodes.append((ident, op, *args))
    if pos != len(data):
        raise ValueError("trailing bytes")
    return validate((v, result, tuple(nodes)))


# Fixed-record experiments. The header is identical to the existing binary
# encoding; the full-size variant retains its entire field domain.
BINARY_HEADER = struct.Struct("<BII")
FULL_RECORD = struct.Struct("<IBiii")  # 4-byte ID, 1-byte opcode, 3 x i32
WORD_RECORD = struct.Struct("<I")     # 32-bit word, little endian
WORD64_RECORD = struct.Struct("<Q")   # 64-bit word, little endian


def enc_fixed_full(g):
    v, result, nodes = g
    buf = bytearray(BINARY_HEADER.pack(v, result, len(nodes)))
    for ident, op, *args in nodes:
        if len(args) != ARITY[op]:
            raise ValueError("invalid arity")
        args += [0] * (3 - len(args))
        buf.extend(FULL_RECORD.pack(ident, OPS.index(op), *args))
    return bytes(buf)


def read_fixed_header(data, record):
    if len(data) < BINARY_HEADER.size:
        raise ValueError("truncated header")
    v, result, count = BINARY_HEADER.unpack_from(data)
    if len(data) != BINARY_HEADER.size + count * record.size:
        raise ValueError("record count or length mismatch")
    return v, result, count


def dec_fixed_full(data):
    v, result, count = read_fixed_header(data, FULL_RECORD)
    nodes = []
    for i in range(count):
        pos = BINARY_HEADER.size + i * FULL_RECORD.size
        ident, opcode, *args = FULL_RECORD.unpack_from(data, pos)
        if not 0 <= opcode < len(OPS):
            raise ValueError("invalid opcode")
        op = OPS[opcode]
        arity = ARITY[op]
        if any(args[arity:]):
            raise ValueError("nonzero unused operand field")
        nodes.append((ident, op, *args[:arity]))
    return validate((v, result, tuple(nodes)))


def enc_fixed_word(g):
    # 3 opcode bits | 5 explicit node-ID bits | 24 operand bits.
    # Constants use a signed 24-bit immediate. Other operations use three
    # 8-bit slots; unused slots must be zero. This toy encoding intentionally
    # has a smaller domain than the full i32 graph format.
    v, result, nodes = g
    buf = bytearray(BINARY_HEADER.pack(v, result, len(nodes)))
    for ident, op, *args in nodes:
        opcode = OPS.index(op)
        if type(ident) is not int or not 0 <= ident < 32 or opcode >= 8:
            raise ValueError("node ID or opcode not representable in 32-bit word")
        if len(args) != ARITY[op] or any(type(a) is not int for a in args):
            raise ValueError("invalid operands")
        if op == "const":
            value = args[0]
            if not -(2**23) <= value < 2**23:
                raise ValueError("constant not representable as signed 24-bit immediate")
            payload = value & 0xFFFFFF
        else:
            if any(not 0 <= a < 256 for a in args):
                raise ValueError("operand not representable in 8-bit slot")
            args += [0] * (3 - len(args))
            payload = (args[0] << 16) | (args[1] << 8) | args[2]
        word = (opcode << 29) | (ident << 24) | payload
        buf.extend(WORD_RECORD.pack(word))
    return bytes(buf)


def dec_fixed_word(data):
    v, result, count = read_fixed_header(data, WORD_RECORD)
    nodes = []
    for i in range(count):
        pos = BINARY_HEADER.size + i * WORD_RECORD.size
        word, = WORD_RECORD.unpack_from(data, pos)
        opcode = word >> 29
        ident = (word >> 24) & 31
        if not 0 <= opcode < len(OPS):
            raise ValueError("invalid opcode")
        op = OPS[opcode]
        payload = word & 0xFFFFFF
        if op == "const":
            immediate = payload - (1 << 24) if payload & (1 << 23) else payload
            args = [immediate]
        else:
            slots = [(payload >> 16) & 255, (payload >> 8) & 255, payload & 255]
            arity = ARITY[op]
            if any(slots[arity:]):
                raise ValueError("nonzero unused operand field")
            args = slots[:arity]
        nodes.append((ident, op, *args))
    return validate((v, result, tuple(nodes)))


def enc_fixed_word64(g):
    # 8-bit opcode | 14-bit explicit node ID | 3 x 14-bit operands.
    # Constants use the 42-bit payload, but the language's i32 semantic
    # domain is still enforced. No extra constant bits change the type.
    v, result, nodes = g
    buf = bytearray(BINARY_HEADER.pack(v, result, len(nodes)))
    for ident, op, *args in nodes:
        opcode = OPS.index(op)
        if type(ident) is not int or not 0 <= ident < (1 << 14) or opcode >= 256:
            raise ValueError("node ID or opcode not representable in 64-bit word")
        if len(args) != ARITY[op] or any(type(a) is not int for a in args):
            raise ValueError("invalid operands")
        if op == "const":
            value = args[0]
            if not -(2**31) <= value < 2**31:
                raise ValueError("constant is outside the i32 semantic domain")
            payload = value & ((1 << 42) - 1)
        else:
            if any(not 0 <= a < (1 << 14) for a in args):
                raise ValueError("operand not representable in 14-bit slot")
            args += [0] * (3 - len(args))
            payload = (args[0] << 28) | (args[1] << 14) | args[2]
        word = (opcode << 56) | (ident << 42) | payload
        buf.extend(WORD64_RECORD.pack(word))
    return bytes(buf)


def dec_fixed_word64(data):
    v, result, count = read_fixed_header(data, WORD64_RECORD)
    nodes = []
    for i in range(count):
        pos = BINARY_HEADER.size + i * WORD64_RECORD.size
        word, = WORD64_RECORD.unpack_from(data, pos)
        opcode = word >> 56
        ident = (word >> 42) & ((1 << 14) - 1)
        if not 0 <= opcode < len(OPS):
            raise ValueError("invalid opcode")
        op = OPS[opcode]
        payload = word & ((1 << 42) - 1)
        if op == "const":
            immediate = payload - (1 << 42) if payload & (1 << 41) else payload
            # validate() enforces the full, but only, i32 range afterward.
            args = [immediate]
        else:
            mask = (1 << 14) - 1
            slots = [(payload >> 28) & mask, (payload >> 14) & mask, payload & mask]
            arity = ARITY[op]
            if any(slots[arity:]):
                raise ValueError("nonzero unused operand field")
            args = slots[:arity]
        nodes.append((ident, op, *args))
    return validate((v, result, tuple(nodes)))



def test_fixed_records():
    def rejected(operation):
        try:
            operation()
        except ValueError:
            return
        raise AssertionError("invalid fixed-record encoding accepted")

    # Exact layout and direct record addressing via the common header.
    assert FULL_RECORD.size == 17 and WORD_RECORD.size == 4 and WORD64_RECORD.size == 8
    for encode, decode, record, opcode_offset, padding_offset in (
        (enc_fixed_full, dec_fixed_full, FULL_RECORD, 4, 9),
        (enc_fixed_word, dec_fixed_word, WORD_RECORD, 3, 0),
        (enc_fixed_word64, dec_fixed_word64, WORD64_RECORD, 7, 0),
    ):
        raw = encode(GRAPH)
        assert len(raw) == BINARY_HEADER.size + len(NODES) * record.size
        rejected(lambda: decode(raw[:-1]))
        rejected(lambda: decode(raw + b"\0"))
        malformed = bytearray(raw)
        offset = BINARY_HEADER.size + padding_offset
        malformed[offset] = 1  # first param node has unused operand slots
        rejected(lambda: decode(malformed))
        malformed = bytearray(raw)
        offset = BINARY_HEADER.size + opcode_offset
        malformed[offset] = 255
        rejected(lambda: decode(malformed))

    # Full size preserves full i32 constants; compact word rejects rather
    # than truncating values outside its explicit signed 24-bit domain.
    for value in (-(2**31), 2**31 - 1):
        variant = (1, RESULT, NODES[:5] + ((5, "const", value),) + NODES[6:])
        assert dec_fixed_full(enc_fixed_full(variant)) == variant
        assert dec_fixed_word64(enc_fixed_word64(variant)) == variant
        rejected(lambda: enc_fixed_word(variant))
    for value in (-(2**23), 2**23 - 1):
        variant = (1, RESULT, NODES[:5] + ((5, "const", value),) + NODES[6:])
        assert dec_fixed_word(enc_fixed_word(variant)) == variant

    # Upper 64-bit-word ID boundary and out-of-range rejection.
    for delta in ((1 << 14) - 1 - RESULT, (1 << 14) - RESULT):
        shifted = tuple((n[0] + delta, n[1], *(n[2:] if n[1] in ("param", "const")
                                              else (a + delta for a in n[2:]))) for n in NODES)
        variant = (VERSION, RESULT + delta, shifted)
        if variant[1] == (1 << 14) - 1:
            assert dec_fixed_word64(enc_fixed_word64(variant)) == variant
        else:
            rejected(lambda: enc_fixed_word64(variant))

    # Reject i32 overflow even if the 42-bit binary immediate can hold it.
    for value in (-(2**31) - 1, 2**31):
        variant = (VERSION, RESULT, NODES[:5] + ((5, "const", value),) + NODES[6:])
        rejected(lambda: enc_fixed_word64(variant))
        raw = bytearray(enc_fixed_word64(GRAPH))
        pos = BINARY_HEADER.size + 5 * WORD64_RECORD.size
        word, = WORD64_RECORD.unpack_from(raw, pos)
        word = (word & ~((1 << 42) - 1)) | (value & ((1 << 42) - 1))
        WORD64_RECORD.pack_into(raw, pos, word)
        rejected(lambda: dec_fixed_word64(raw))

    # A separate synthetic graph demonstrates more than 32 actual nodes.
    # Each appended selection returns its predecessor on either branch.
    nodes = NODES + tuple((i, "select", 0, i - 1, i - 1)
                          for i in range(len(NODES), 1024))
    large = (VERSION, 1023, nodes)
    decoded = dec_fixed_word64(enc_fixed_word64(large))
    assert decoded == large
    rejected(lambda: enc_fixed_word(large))
    for inputs in ((True, True, 0, 0, 1), (False, True, 2, 2, 1)):
        assert evaluate(decoded, inputs) == evaluate(GRAPH, inputs)

    # A graph with explicit IDs above 31 remains valid in the full record
    # format. Compact words must reject it.
    shifted = tuple((n[0] + 19, n[1], *(n[2:] if n[1] in ("param", "const")
                                       else (a + 19 for a in n[2:]))) for n in NODES)
    variant = (VERSION, RESULT + 19, shifted)
    assert dec_fixed_full(enc_fixed_full(variant)) == variant
    rejected(lambda: enc_fixed_word(variant))
    # ID 31 is representable without any change in record size.
    shifted = tuple((n[0] + 18, n[1], *(n[2:] if n[1] in ("param", "const")
                                       else (a + 18 for a in n[2:]))) for n in NODES)
    variant = (VERSION, RESULT + 18, shifted)
    assert dec_fixed_word(enc_fixed_word(variant)) == variant

    # Upper 64-bit-word ID boundary and out-of-range rejection.
    for delta in ((1 << 14) - 1 - RESULT, (1 << 14) - RESULT):
        shifted = tuple((n[0] + delta, n[1], *(n[2:] if n[1] in ("param", "const")
                                              else (a + delta for a in n[2:]))) for n in NODES)
        variant = (VERSION, RESULT + delta, shifted)
        if variant[1] == (1 << 14) - 1:
            assert dec_fixed_word64(enc_fixed_word64(variant)) == variant
        else:
            rejected(lambda: enc_fixed_word64(variant))

    # Reject i32 overflow even if the 42-bit binary immediate can hold it.
    for value in (-(2**31) - 1, 2**31):
        variant = (VERSION, RESULT, NODES[:5] + ((5, "const", value),) + NODES[6:])
        rejected(lambda: enc_fixed_word64(variant))
        raw = bytearray(enc_fixed_word64(GRAPH))
        pos = BINARY_HEADER.size + 5 * WORD64_RECORD.size
        word, = WORD64_RECORD.unpack_from(raw, pos)
        word = (word & ~((1 << 42) - 1)) | (value & ((1 << 42) - 1))
        WORD64_RECORD.pack_into(raw, pos, word)
        rejected(lambda: dec_fixed_word64(raw))

    # A separate synthetic graph demonstrates more than 32 actual nodes.
    # Each appended selection returns its predecessor on either branch.
    nodes = NODES + tuple((i, "select", 0, i - 1, i - 1)
                          for i in range(len(NODES), 1024))
    large = (VERSION, 1023, nodes)
    decoded = dec_fixed_word64(enc_fixed_word64(large))
    assert decoded == large
    rejected(lambda: enc_fixed_word(large))
    for inputs in ((True, True, 0, 0, 1), (False, True, 2, 2, 1)):
        assert evaluate(decoded, inputs) == evaluate(GRAPH, inputs)



FORMATS = {
    "object JSON": (enc_objects, dec_objects),
    "tuple JSON": (enc_tuples, dec_tuples),
    "numeric rows": (enc_rows, dec_rows),
    "variable-record binary": (enc_binary, dec_binary),
    "fixed 17-byte record": (enc_fixed_full, dec_fixed_full),
    "fixed 32-bit word": (enc_fixed_word, dec_fixed_word),
    "fixed 64-bit word": (enc_fixed_word64, dec_fixed_word64),
}


def evaluate(graph, inputs):
    _, result, nodes = validate(graph)
    val = {}
    for ident, op, *a in nodes:
        if op == "param":
            val[ident] = inputs[a[0]]
        elif op == "const":
            val[ident] = a[0]
        elif op == "ne":
            val[ident] = val[a[0]] != val[a[1]]
        elif op == "eq":
            val[ident] = val[a[0]] == val[a[1]]
        elif op == "and":
            val[ident] = val[a[0]] and val[a[1]]
        elif op == "select":
            val[ident] = val[a[1]] if val[a[0]] else val[a[2]]
    return val[result]


def emit_c(graph):
    _, result, nodes = validate(graph)
    expr = {}
    ct = {"bool": "bool", "i32": "int32_t"}
    params = ", ".join(f"{ct[t]} {n}" for n, t in ABI)
    lines = ["#include <stdbool.h>", "#include <stdint.h>", "",
             f"int32_t release_event({params}) {{"]
    for ident, op, *a in nodes:
        if op == "param":
            expr[ident] = ABI[a[0]][0]
            continue
        if op == "const":
            expr[ident] = str(a[0])
            continue
        name = f"v{ident}"
        left = expr[a[0]]
        right = expr[a[1]]
        if op == "select":
            value = f"{left} ? {right} : {expr[a[2]]}"
            typ = "int32_t"
        else:
            sign = {"ne": "!=", "eq": "==", "and": "&&"}[op]
            value = f"{left} {sign} {right}"
            typ = "bool"
        lines.append(f"    {typ} {name} = {value};")
        expr[ident] = name
    lines.extend([f"    return {expr[result]};", "}", ""])
    return "\n".join(lines)


def build_shared(cc, src, path):
    subprocess.run([cc, "-std=c17", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    "-shared", "-fPIC", str(src), "-o", str(path)], check=True)
    return ctypes.CDLL(str(path))


class ReferenceModel(ctypes.Structure):
    _fields_ = [("width", ctypes.c_int32), ("height", ctypes.c_int32),
                ("selected", ctypes.c_int), ("active_control", ctypes.c_int),
                ("pointer_id", ctypes.c_int32), ("touch_active", ctypes.c_int)]


def reference_event(lib, args):
    active, matches, down, up, selected = args
    model = ReferenceModel(300, 600, selected, down, 7 if active else -1, active)
    pointer = model.pointer_id if matches else 8
    point = {-1: (0, 0), 0: (50, 50), 1: (50, 250), 2: (50, 500)}[up]
    hit = lib.hmi_model_touch_up
    hit.argtypes = [ctypes.POINTER(ReferenceModel), ctypes.c_int32,
                    ctypes.c_int32, ctypes.c_int32]
    hit.restype = ctypes.c_int
    answer = hit(ctypes.byref(model), pointer, *point)
    return answer, model.selected


def verify_reference(path):
    expected = {
        "hmi_model.h": "01fbd09d22dae3468568f92d38c981dea79afce0",
        "hmi_model.c": "ae47b2cb23071899b5ca421c4ecc8489a61c4745",
    }
    for name, sha in expected.items():
        data = (path / name).read_bytes()
        header = f"blob {len(data)}\0".encode("ascii")
        if hashlib.sha1(header + data).hexdigest() != sha:
            raise ValueError(f"{name} does not match the pinned v1.3.0 Git blob")


def run(cc, reference_dir):
    if not __debug__:
        raise RuntimeError("Run without -O: assertions are experiment checks")
    if reference_dir:
        verify_reference(reference_dir)
    validate(GRAPH)
    decoded = []
    for name, (encode, decode) in FORMATS.items():
        raw = encode(GRAPH)
        graph = decode(raw)
        assert graph == GRAPH
        assert encode(graph) == raw
        decoded.append(graph)
        print(f"{name:20s} {len(raw):4d} bytes")
    source = emit_c(GRAPH)
    assert all(emit_c(g) == source for g in decoded)
    print(f"Round trips: {len(FORMATS)}/{len(FORMATS)}; generated C: byte-identical")
    # Negative tests exercise the common structural/type validator.
    invalid = [(1, 99, NODES), (1, 13, NODES + (NODES[-1],)),
               (1, 13, NODES[:9] + ((9, "and", 0, 2),) + NODES[10:]),
               (1, 13, NODES[:9] + ((9, "and", 0, 99),) + NODES[10:])]
    for graph in invalid:
        for encode, decode in FORMATS.values():
            try:
                decode(encode(graph))
            except ValueError:
                pass
            else:
                raise AssertionError("invalid graph accepted")
    print(f"Invalid graphs rejected: {len(invalid) * len(FORMATS)}/{len(invalid) * len(FORMATS)}")
    test_fixed_records()
    print("Fixed-record layout, malformed payload and boundary tests: PASS")
    print("Fixed 64-bit word: 1024-node synthetic graph round trip PASS")
    with tempfile.TemporaryDirectory() as tmp:
        base = pathlib.Path(tmp)
        src = base / "generated.c"
        src.write_text(source, encoding="utf-8")
        lib = build_shared(cc, src, base / "generated.so")
        native = lib.release_event
        native.argtypes = [ctypes.c_bool, ctypes.c_bool] + [ctypes.c_int32] * 3
        native.restype = ctypes.c_int32
        ref = None
        if reference_dir:
            ref = build_shared(cc, reference_dir / "hmi_model.c", base / "reference.so")
        cases = itertools.product((False, True), (False, True), range(-1, 3),
                                  range(-1, 3), range(-1, 3))
        count = 0
        for args in cases:
            active, matches, down, up, selected = args
            expected = up if active and matches and down != -1 and down == up and up != selected else -1
            assert all(evaluate(g, args) == expected for g in decoded)
            assert native(*args) == expected
            if ref:
                event, new_selected = reference_event(ref, args)
                assert event == expected, (args, event, expected)
                assert new_selected == (expected if expected != -1 else selected)
            count += 1
        print(f"Finite input combinations: {count}; evaluator and compiled C PASS")
        print(f"Pinned reference event/selection comparison: {count}/PASS" if ref else
              "Reference comparison: SKIPPED (supply --reference-dir)")
    print("\nGenerated C:\n" + source)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="cc")
    parser.add_argument("--reference-dir", type=pathlib.Path,
                        help="Directory holding pinned reference hmi_model.c and .h")
    opts = parser.parse_args()
    run(opts.cc, opts.reference_dir)
