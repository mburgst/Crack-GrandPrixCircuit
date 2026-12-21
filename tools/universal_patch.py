"""In-place patch generator and exact simulator for the universal-D64 patcher.

The op stream is interpreted by src/universal/patcher.asm. The simulator
below mirrors that 6502 code byte for byte (16-bit wrap, overhang save and
restore, chunk loads into the variant buffer, buffer clearing).
"""
import difflib
import random

END, NEXT, MOVE_UP, MOVE_DOWN, SETPTR, RESTORE = 0, 1, 2, 3, 4, 5
SKIP_BASE, SKIP_MAX = 5, 0x7f - 5          # op = 5 + n, n = 1..122
RUN_MAX = 64


def pieces(a, b, shift0):
    """Monotonic copy pieces (src, dst, n) in destination coordinates."""
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    merged = []
    for i, j, n in sm.get_matching_blocks():
        if not n:
            continue
        if merged and (j - i) == (merged[-1][1] - merged[-1][0]):
            pi, pj, _ = merged[-1]
            merged[-1] = (pi, pj, j + n - pj)
        else:
            merged.append((i, j, n))
    return [(shift0 + i, j, n) for i, j, n in merged]


def ops_for(a, la, b, lb):
    """Return (overhang, op list) turning PAL bytes a@la into b@lb in place."""
    p0 = la - lb
    assert p0 >= 0, 'source may not start before the destination'
    overhang = max(0, p0 + len(a) - len(b))
    mem = {}
    for k, v in enumerate(a):
        mem[p0 + k] = v
    ops = []
    moves = [(s, d, n) for s, d, n in pieces(a, b, p0) if s != d]
    up = sorted([m for m in moves if m[1] < m[0]], key=lambda m: m[1])
    down = sorted([m for m in moves if m[1] > m[0]], key=lambda m: -m[1])
    for s, d, n in down:
        ops.append(('move', MOVE_DOWN, s + n, d + n, n))         # pre-decrement
        for k in range(n - 1, -1, -1):
            mem[d + k] = mem.get(s + k)
    for s, d, n in up:
        ops.append(('move', MOVE_UP, s - 1, d - 1, n))           # pre-increment
        for k in range(n):
            mem[d + k] = mem.get(s + k)
    if overhang:
        ops.append(('restore',))
    # fix pass
    diffs = []
    for j, v in enumerate(b):
        cur = mem.get(j)
        if cur is None:
            diffs.append((j, 'w', v))
        elif cur != v:
            diffs.append((j, 'x', cur ^ v))
    runs = []
    for j, kind, v in diffs:
        if runs:
            start, rkind, vals = runs[-1]
            end = start + len(vals)
            gap = j - end
            if rkind == kind and 0 <= gap <= 2 and len(vals) + gap + 1 <= RUN_MAX:
                for g in range(gap):
                    pos = end + g
                    vals.append(0 if kind == 'x' else b[pos])
                vals.append(v)
                continue
            if rkind == kind and gap == 0 and len(vals) < RUN_MAX:
                vals.append(v)
                continue
        runs.append((j, kind, [v]))
    for start, kind, vals in runs:
        ops.append(('run', start, kind, bytes(vals)))
    return overhang, ops


def encode(overhang, ops, cap):
    """Split ops into chunks of at most cap bytes (header + ops + terminator)."""
    chunks = []
    cur = bytearray([overhang])
    ptr = None                    # known pointer within the current chunk

    def room():
        return cap - len(cur) - 1

    def flush():
        nonlocal cur, ptr
        cur.append(NEXT)
        chunks.append(bytes(cur))
        cur = bytearray([0])
        ptr = None

    def word(v):
        v &= 0xffff
        return bytes([v & 255, v >> 8])

    for op in ops:
        if op[0] == 'move':
            _, code, s, d, n = op
            assert 1 <= n <= 32768, n
            lo = n & 255
            hi = (n - (lo or 256)) >> 8
            assert 0 <= hi <= 127
            if room() < 7:
                flush()
            cur += bytes([code]) + word(s) + word(d) + bytes([lo, hi])
        elif op[0] == 'restore':
            if room() < 1:
                flush()
            cur.append(RESTORE)
        else:
            _, start, kind, vals = op
            pos = start
            vals = bytes(vals)
            while vals:
                # position the pointer
                if ptr is not None and 1 <= pos - ptr <= SKIP_MAX:
                    if room() < 2:
                        flush(); continue
                    cur.append(SKIP_BASE + pos - ptr)
                elif ptr != pos:
                    if room() < 4:
                        flush(); continue
                    cur += bytes([SETPTR]) + word(pos)
                ptr = pos
                take = min(len(vals), RUN_MAX, room() - 1)
                if take <= 0:
                    flush(); continue
                cur.append((0x80 if kind == 'x' else 0xc0) | (take - 1))
                cur += vals[:take]
                vals = vals[take:]
                pos += take
                ptr = pos
    cur.append(END)
    chunks.append(bytes(cur))
    assert all(len(c) <= cap for c in chunks)
    return chunks


def make(a, la, b, lb, cap):
    overhang, ops = ops_for(a, la, b, lb)
    return overhang, encode(overhang, ops, cap)


# ---------------------------------------------------------------- simulator
def simulate(mem, base, end, chunks, buffer, ovh_addr, clear_len):
    """Run the op stream exactly as the 6502 patcher does.

    mem: bytearray(65536) with the source file already loaded.
    Returns the number of chunk loads.
    """
    def load_chunk(k):
        data = chunks[k]
        mem[buffer:buffer + len(data)] = data
    k = 0
    load_chunk(k)
    ovh = mem[buffer]
    # The overhang is saved before the source file load. The caller passes
    # the memory *before* that load through mem_before (see run_case).
    ip = buffer + 1
    ptr = 0
    w = lambda v: v & 0xffff

    def getb():
        nonlocal ip
        v = mem[ip]
        ip = w(ip + 1)
        return v

    def getw():
        lo = getb(); hi = getb()
        return w(base + (lo | hi << 8))
    loads = 1
    while True:
        op = getb()
        if op == END:
            break
        if op & 0x80:
            n = (op & 0x3f) + 1
            for _ in range(n):
                v = getb()
                if op & 0x40:
                    mem[ptr] = v
                else:
                    mem[ptr] ^= v
                ptr = w(ptr + 1)
        elif op == NEXT:
            k += 1
            load_chunk(k)
            loads += 1
            ip = buffer + 1
        elif op == SETPTR:
            ptr = getw()
        elif op in (MOVE_UP, MOVE_DOWN):
            # exact model of the indexed pre-step loop in patcher.asm
            src = getw(); dst = getw()
            x = getb(); pages = getb()
            up = op == MOVE_UP
            y = 0
            while True:
                y = (y + 1) & 255 if up else (y - 1) & 255
                if y == (0 if up else 0xff):
                    delta = 0x100 if up else -0x100
                    src = w(src + delta); dst = w(dst + delta)
                mem[w(dst + y)] = mem[w(src + y)]
                x = (x - 1) & 255
                if x:
                    continue
                pages = (pages - 1) & 255
                if pages & 0x80:
                    break
        elif op == RESTORE:
            for y in range(ovh):
                mem[w(end + y)] = mem[w(ovh_addr + y)]
        else:
            ptr = w(ptr + op - SKIP_BASE)
    for y in range(clear_len):
        mem[buffer + y] = 0
    return loads


def run_case(a, la, b, lb, chunks, buffer, ovh_addr, clear_len, offset=0, seed=1):
    """Random-memory end-to-end check, including relocation offset."""
    rnd = random.Random(seed)
    mem = bytearray(rnd.getrandbits(8) for _ in range(65536))
    before = bytes(mem)
    base = lb + offset
    end = base + len(b)
    # first chunk, then overhang save, then source load
    mem[buffer:buffer + len(chunks[0])] = chunks[0]
    ovh = chunks[0][0]
    for y in range(ovh):
        mem[ovh_addr + y] = mem[end + y]
    src = la + offset
    mem[src:src + len(a)] = a
    simulate(mem, base, end, chunks, buffer, ovh_addr, clear_len)
    assert bytes(mem[base:end]) == bytes(b), 'patched bytes differ'
    for addr in range(65536):
        if base <= addr < end:
            continue
        if buffer <= addr < buffer + max(clear_len, max(len(c) for c in chunks)):
            continue
        if ovh_addr <= addr < ovh_addr + ovh:
            continue
        assert mem[addr] == before[addr], ('memory outside destination changed', hex(addr))
    if clear_len:
        assert not any(mem[buffer:buffer + clear_len])
    return True
