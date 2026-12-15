"""Self-contained exact bit-plane audit of reversible Gauss composition, Python >=3.10.
No Qiskit or third-party imports required. Run without -O. LSB first.
Gates (target,), (control,target), (control1,control2,target).
"""

from itertools import product
from math import gcd
from collections import defaultdict
import sys

"""Parallel exact bit simulation for X/CX/CCX in little-endian words."""
from collections import Counter


def planes(vals, n):
    return [int("".join(str(x >> i & 1) for x in vals), 2) for i in range(n)]


def simulate(width, gates, inputs, outputs, samples):
    mask = (1 << samples) - 1
    q = [0] * width
    for i, v in inputs.items():
        q[i] = v
    expected = q.copy()
    for i, v in outputs.items():
        expected[i] ^= v
    depth = [0] * width
    count = Counter()
    for g in gates:
        k = len(g)
        assert 1 <= k <= 3 and len(set(g)) == k
        count[k] += 1
        t = max(depth[x] for x in g) + 1
        for x in g:
            depth[x] = t
        q[g[-1]] ^= mask if k == 1 else q[g[0]] if k == 2 else q[g[0]] & q[g[1]]
    if q != expected:
        i = next(i for i in range(width) if q[i] != expected[i])
        raise AssertionError((i, (q[i] ^ expected[i]).bit_length() - 1))
    return width, count[1], count[2], count[3], max(depth)


# Adapted from bezout_lineal.py. Stop after copying the certificate.


def bezout_open(w, extract=True):
    assert w >= 2
    u = w + w.bit_length() + 4
    top = 0

    def alloc(n):
        nonlocal top
        top += n
        return list(range(top - n, top))

    m, x = alloc(w), alloc(w)
    dest = alloc(w + 2 * u)
    Z, U = alloc(2)
    M, X = alloc(w), alloc(w)
    marks = alloc(w if extract else 0)
    banks = [alloc(6 * u), alloc(6 * u)]
    history = alloc(8 * w)
    base = top

    def left(q, row):
        seq = []
        for i in range(len(row) - 1, 0, -1):
            a, b = row[i - 1 : i + 1]
            seq.extend([(a, b), (q, b, a), (a, b)])
        return seq

    init = [(U,)] + list(zip(m + x, M + X))
    for bit in marks:
        inv = [(M[0],), (X[0],)]
        init += (
            inv + [(M[0], X[0], bit)] + inv + left(bit, M)[::-1] + left(bit, X)[::-1]
        )
    P = M + [Z] * (u - w)
    Q = X + [Z] * (u - w)
    unit = [U] + [Z] * (u - 1)
    init += [
        (a, b) for a, b in zip(P + Q + unit + [Z] * (2 * u) + unit, banks[0]) if a != Z
    ]

    def local(i, back):
        cursor = base
        gates = []

        def bit(*args):
            nonlocal cursor
            z = cursor
            cursor += 1
            for a in args:
                if isinstance(a, int):
                    gates.append((a, z))
                elif a[0] == a[1]:
                    gates.append((a[0], z))
                else:
                    gates.append((*a, z))
            return z

        def inv(q):
            return bit(U, q)

        def both(a, b):
            return bit((a, b))

        def nz(row):
            q = Z
            for t in row:
                q = bit(q, t, (q, t))
            return q

        def choose(q, r, s):
            return [bit(b, (q, bit(a, b))) for a, b in zip(r, s)]

        def mask(q, r):
            return [both(q, a) for a in r]

        def add(r, s, minus=False):
            c = U if minus else Z
            out = []
            for a, b in zip(r, s):
                if minus:
                    b = inv(b)
                v = bit(a, b)
                out.append(bit(v, c))
                c = bit((a, b), (v, c))
            return out

        def half(r):
            return r[1:] + r[-1:]

        def twice(r):
            return [Z] + r[:-1]

        src = banks[(i + back) % 2]
        dst = banks[(i + 1 - back) % 2]
        tape = history[4 * i : 4 * i + 4]
        f, g, a, b, c, d = [src[j : j + u] for j in range(0, 6 * u, u)]
        if back:
            act, sel, sub, cor = tape
        else:
            diff = add(f, g, True)
            act = nz(diff)
            odd = both(f[0], g[0])
            sel = both(act, bit(inv(f[0]), both(odd, inv(diff[-1]))))
            sub = both(act, odd)
        F, A, B = [choose(sel, r, s) for r, s in [(f, g), (a, c), (b, d)]]
        G, C, D = [choose(sel, r, s) for r, s in [(g, f), (c, a), (d, b)]]
        if back:
            t = twice(F)
            j = add(twice(A), mask(cor, Q), True)
            k = add(twice(B), mask(cor, P))
            values = [add(v, mask(sub, r)) for v, r in zip([t, j, k], [G, C, D])]
        else:
            t, j, k = [add(v, mask(sub, r), True) for v, r in zip([F, A, B], [G, C, D])]
            cor = both(act, nz([j[0], k[0]]))
            values = [
                half(t),
                half(add(j, mask(cor, Q))),
                half(add(k, mask(cor, P), True)),
            ]
        h, r, s = [choose(act, v, y) for v, y in zip(values, [F, A, B])]
        out = choose(sel, h + r + s, G + C + D)
        other = choose(sel, G + C + D, h + r + s)
        ordered = out[:u] + other[:u] + out[u:] + other[u:]
        copy = list(zip(ordered, dst))
        if not back:
            copy += list(zip([act, sel, sub, cor], tape))
        return gates + copy + gates[::-1], cursor

    peak = max(local(0, b)[1] for b in (0, 1))
    f = banks[0][:w]
    grow = [g for mark in marks for g in left(mark, f)]

    def stream():
        yield from init
        for i in range(2 * w):
            for b in (0, 1):
                yield from local(i, b)[0]
        yield from grow
        yield from zip(f + banks[0][2 * u : 4 * u], dest)

    return u, peak, stream


# e2.py


def reference(a, b, c):
    D = 4 * a * c - b * b
    assert D > 0
    while True:
        b = (b + a - 1) % (2 * a) - a + 1
        c = (D + b * b) // (4 * a)
        if a <= c:
            return a, abs(b) if a == c else b, c
        a, b = c, -b


def compile_reducer(w):
    n = w + 5
    steps = 7 * w

    def word(j):
        return list(range(j * n, (j + 1) * n))

    a, b, c = map(word, range(3))
    A, B, C = map(word, range(6, 9))
    up, down, Z, U = range(9 * n, 9 * n + 4)
    base = U + 1 + steps * 8
    init = [(U,), (up,)] + list(zip(a + b + a, A + B + C))

    def round_gates(i):
        top = base
        G = []

        def bit(*terms):
            nonlocal top
            z = top
            top += 1
            for t in terms:
                if type(t) == int:
                    G.append((t, z))
                elif t[0] == t[1]:
                    G.append((t[0], z))
                else:
                    G.append((*t, z))
            return z

        def Not(x):
            return bit(U, x)

        def And(x, y):
            return bit((x, y))

        def sub(x, y):
            carry = U
            result = []
            for l, r in zip(x, y):
                v = Not(r)
                t = bit(l, v)
                result.append(bit(t, carry))
                carry = bit((l, v), (t, carry))
            return result

        def eq(x, y):
            q = U
            for l, r in zip(x, y):
                q = And(q, bit(U, l, r))
            return q

        def neg(x):
            return sub([Z] * n, x)

        def lt(x, y):
            return sub(x, y)[-1]

        def twice(x):
            return [Z] + x[:-1]

        # |b|>2A, b>A, b<=-A. Comparisons never overflow on valid paths.
        hi = lt(twice(A), b)
        lo = lt(b, neg(twice(A)))
        grow = And(up, bit(hi, lo))
        enter = bit(up, grow)
        plus = And(down, lt(A, b))
        minus = And(down, Not(lt(neg(A), b)))
        last = And(down, eq(A, a))
        drop = bit(down, last)
        check = And(Not(up), Not(down))
        swap = And(check, lt(c, a))
        tie = And(check, And(eq(a, c), b[-1]))
        flags = list(range(U + 1 + 8 * i, U + 1 + 8 * i + 8))
        G = (
            G
            + list(zip([grow, enter, plus, minus, last, drop, swap, tie], flags))
            + G[::-1]
        )
        grow, enter, plus, minus, last, drop, swap, tie = flags

        def cs(q, x, y):
            return [(x, y), (q, y, x), (x, y)]

        def left(q, x, signed=False):
            seq = []
            for j in reversed(range(1, n)):
                seq += cs(q, x[j - 1], x[j])
            if signed:
                seq.append((q, x[-1], x[0]))
            return seq

        def scale(q):
            return left(q, A) + left(q, B, True) + left(q, C) * 2

        def add(q, x, y):
            # Cuccaro MAJ and UMA. mask x into an n-bit temporary, then restore it
            tmp = list(range(base, base + n))
            carry = [base + n] + tmp[:-1]
            mask = [(q, l, r) for l, r in zip(x, tmp) if l != Z]
            seq = mask[:]
            for l, r, k in zip(tmp, y, carry):
                seq.extend([(l, r), (l, k), (k, r, l)])
            for l, r, k in reversed(list(zip(tmp, y, carry))):
                seq.extend([(k, r, l), (l, k), (k, r)])
            return seq + mask[::-1]

        G += scale(grow)
        for sign, eps in [(plus, 1), (minus, -1)]:
            for src, dst in [(B, c), (twice(A), b), (twice(C), B)]:
                seq = add(sign, src, dst)
                G += seq[::-1] if eps == 1 else seq
            G += add(sign, C, c)
        G += scale(drop)[::-1]
        # A=C=a at a test. Update both copies when swapping a and c.
        for x in [A, C]:
            G.extend((swap, l, r) for l, r in zip(a, x))
        for x, y in zip(a, c):
            G += cs(swap, x, y)
        for x in [A, C]:
            G.extend((swap, l, r) for l, r in zip(a, x))
        for q in [tie, swap]:
            for dst in [b, B]:
                G.extend((q, x) for x in dst)
                G += add(q, [U] + [Z] * (n - 1), dst)
        G.extend([(enter, up), (enter, down), (last, down), (swap, up)])
        return G, max(top, base + n + 1)

    width = round_gates(0)[1]

    def stream():
        yield from init
        for i in range(steps):
            yield from round_gates(i)[0]
        yield from zip(a + b + c, word(3) + word(4) + word(5))
        for i in reversed(range(steps)):
            yield from reversed(round_gates(i)[0])
        yield from reversed(init)

    return n, width, stream


def costs(w):
    u = w + w.bit_length() + 4
    L = 2 * u + 3 * w + 6
    B = 4 * w * (126 * u + 14) + 2 * w * (3 * w - 2)
    R = 28 * w * (170 * w + 435)
    rows = 8 * w + u + 3
    div = 3 * w * (w + 1) + L * (2 * w + 2) + (4 * w + 2) * (2 * w + 3)
    extra = 2 * (w + 2) + w + u + 9 * L
    ccx = 2 * B + R + 2 * (4 * L * rows + 6 * div + 2 * extra + 2 * w - 1)
    # Disjoint banks. Each Bezout instance reuses its two input ports.
    width = sum(
        [
            6 * w + 2,
            3 * (2 * w + 5),
            L + 4,
            2 * (w + 2),
            w,
            w - 1,
            w,
            2 * (73 * u + 12 * w + 12),
            u,
            3 * (2 * w + 1),
            10 * L,
            L + 2 * w + 2,
            4 * w + 2 + 2 * w + 3,
            3 * (2 * w + 5),
            97 * (2 * w) + 223 - 6 * (2 * w + 5),
        ]
    )
    assert width == 450 * w + 171 * w.bit_length() + 1022
    return width, ccx


def compile_composition(w):
    """Inputs a1,b1,c1,a2,b2,c2 (w,w+1,w each). Destination three 2w+5 bit words.
    Returns width, gate iterator factory, and diagnostic wires before reduction.
    All temporary lines start and finish at zero. No data-dependent gate schedule.
    """
    assert w >= 2
    u = w + w.bit_length() + 4
    L = 2 * u + 3 * w + 6
    n = 2 * w + 5
    cursor = 0

    def new(k):
        nonlocal cursor
        z = list(range(cursor, cursor + k))
        cursor += k
        return z

    a, b, c, e, f, g = [new(m) for m in [w, w + 1, w] * 2]
    dest = new(3 * n)
    Z, one, carry, ctrl = new(4)
    work = new(L)
    G = [(one,)]

    def ext(v, m=L, signed=False):
        return (v + [v[-1] if signed else Z] * m)[:m]

    def sh(v, k):
        return ext([Z] * k + v)

    def copy(v):
        y = new(len(v))
        G.extend(zip(v, y))
        return y

    def add(v, y, minus=False, control=None):
        # Make an independent summand; even a sign extension may repeat wires.
        assert len(v) == len(y)
        tmp = work[: len(y)]
        mask = [(x, t) if control is None else (control, x, t) for x, t in zip(v, tmp)]
        seq = []
        triples = list(zip(tmp, y, [carry] + tmp[:-1]))
        for l, r, k in triples:
            seq.extend([(l, r), (l, k), (k, r, l)])
        for l, r, k in reversed(triples):
            seq.extend([(k, r, l), (l, k), (k, r)])
        G.extend(mask)
        G.extend(seq[::-1] if minus else seq)
        G.extend(mask[::-1])

    def negif(v, sign):
        y = copy(v)
        G.extend((sign, i) for i in y)
        add(ext([sign], len(y)), y)
        return y

    def mul(x, y, sx=False, sy=False):
        # Full-length shifted rows. The sign row is subtracted.
        out = new(L)
        for i, q in enumerate(y):
            G.append((q, ctrl))
            add(sh(ext(x, L, sx), i), out, sy and i == len(y) - 1, ctrl)
            G.append((q, ctrl))
        return out

    def divide(x, d):
        # Nonnegative dividend; positive divisor. R has one guard bit.
        m = len(d) + 1
        r = new(m)
        q = new(len(x))
        den = ext(d, m)
        for t, z in reversed(list(zip(x, q))):
            r = r[-1:] + r[:-1]  # public relabel; top bit was zero
            G.append((t, r[0]))
            add(den, r, True)
            G.append((r[-1], z))
            add(den, r, False, z)
            G.append((z,))
        return q, r

    def bez(p, q):
        size, width, emit = bezout_open(w)
        assert size == u
        mapping = p + q + new(width - 2 * w)
        G.extend(tuple(mapping[t] for t in gate) for gate in emit())
        y = mapping[2 * w : 3 * w + 2 * u]
        return y[:w], y[w : w + u], y[w + u :]

    h, u1, v1 = bez(a, e)
    s = copy(ext(b, w + 2, True))
    add(ext(f, w + 2, True), s)
    t = copy(ext(f, w + 2, True))
    add(ext(b, w + 2, True), t, True)
    s, t = s[1:], t[1:]
    absolute = negif(s[:w], s[-1])
    G.extend((i,) for i in absolute)
    zero = absolute[0]
    for bit in absolute[1:]:
        nxt = new(1)[0]
        G.append((zero, bit, nxt))
        zero = nxt
    G.extend((i,) for i in absolute)
    safe = copy(absolute)
    G.extend((zero, i, j) for i, j in zip(h, safe))
    d, u2, z0 = bez(h, safe)  # (h,h) returns (h,1,0) if s=0
    z = negif(z0, s[-1])
    p, r1 = divide(a, d)
    q, r2 = divide(e, d)
    l, r3 = divide(absolute, d)
    A = mul(p, q)
    U = mul(u1, u2, True, True)
    T = mul(U, t, True, True)
    zc = mul(z, c, True)
    add(zc, T, True)
    K = mul(T, p, True)
    Y = copy(sh(K, 1))
    add(ext(b, L, True), Y)
    add(sh(A, 2 * u + w + 4), Y)
    add(A, Y)
    add(ext([one]), Y, True)
    _, rem = divide(Y, sh(A, 1)[: 2 * w + 1])
    B = copy(ext(rem))
    add(A, B, True)
    add(ext([one]), B)
    ac = mul(a, c)
    bb = mul(b, b, True, True)
    num = mul(B, B[: 2 * w + 1], True, True)
    add(sh(ac, 2), num)
    add(bb, num, True)
    C, r4 = divide(num[: 4 * w + 2], sh(A, 2)[: 2 * w + 2])
    src = copy(A[:n] + B[:n] + C[:n])
    m, wide, reducer = compile_reducer(2 * w)
    assert m == n
    mapping = src + dest + new(wide - 6 * n)

    def stream(probe=False):
        yield from G
        if probe:
            return
        for gate in reducer():
            yield tuple(mapping[i] for i in gate)
        yield from reversed(G)

    taps = dict(
        h=h,
        d=d,
        l=l,
        p=p,
        q=q,
        A=A,
        B=B,
        C=C,
        r1=r1,
        r2=r2,
        r3=r3,
        r4=r4,
        u1=u1,
        v1=v1,
        u2=u2,
        z=z,
        U=U,
        K=K,
    )
    assert cursor == costs(w)[0], (cursor, costs(w))
    return cursor, stream, taps


def forms(w):
    buckets = defaultdict(list)
    for a in range(1, 1 << w):
        for c in range(a, 1 << w):
            for b in range(1 - a, a + 1):
                if (a != c or b >= 0) and gcd(a, b, c) == 1:
                    buckets[b * b - 4 * a * c].append((a, b, c))
    return [f + g for fs in buckets.values() for f, g in product(fs, repeat=2)]


def expected(row):
    # Independent ideal-lattice construction. Find generator (x,1) by Euclidean gcd.
    a, b, c, e, f, g = row
    D = b * b - 4 * a * c
    assert D == f * f - 4 * e * g
    s = (b + f) // 2
    t = (f - b) // 2
    d = gcd(a, e, s)
    cols = [(a * e, 0), (-a * t, a), (0, e), (-a * c, -s)]
    cols = [(x // d, y // d) for x, y in cols]
    A = gcd(*(x * v - y * u for x, y in cols for u, v in cols))

    def eg(a, b):
        if b == 0:
            return abs(a), 1 if a >= 0 else -1, 0
        h, x, y = eg(b, a % b)
        return h, y, x - (a // b) * y

    X = Y = 0
    for x, y in cols:
        Y, i, j = eg(Y, y)
        X = i * X + j * x
    assert Y == 1 and all((x - X * y) % A == 0 for x, y in cols)
    B = (b - 2 * X + A - 1) % (2 * A) - A + 1
    C, r = divmod(B * B - D, 4 * A)
    assert not r
    return d, (A, B, C), reference(A, B, C)


def audit(w):
    width, stream, taps = compile_composition(w)
    rows = forms(w)
    count = len(rows)
    n = 2 * w + 5
    out = [expected(t) for t in rows]
    inputs = sum((planes(col, m) for col, m in zip(zip(*rows), [w, w + 1, w] * 2)), [])
    mask = (1 << count) - 1
    initial = inputs + [mask * (k % 2) for k in range(3 * n)]
    target = sum((planes(col, n) for col in zip(*(e[2] for e in out))), [])
    stats = simulate(
        width,
        stream(),
        dict(enumerate(initial)),
        dict(enumerate(target, len(inputs))),
        count,
    )
    assert (width, stats[3]) == costs(w), (stats, costs(w))
    # Intermediate checks before the reducer (separate diagnostic replay).
    wires = initial + [0] * (width - len(initial))
    for gate in stream(True):
        v = mask
        for i in gate[:-1]:
            v &= wires[i]
        wires[gate[-1]] ^= v
    for name in ("r1", "r2", "r3", "r4"):
        assert not any(wires[i] for i in taps[name])
    for name, vals in [
        ("h", [gcd(r[0], r[3]) for r in rows]),
        ("d", [v[0] for v in out]),
        ("p", [r[0] // v[0] for r, v in zip(rows, out)]),
        ("q", [r[3] // v[0] for r, v in zip(rows, out)]),
        ("l", [abs((r[1] + r[4]) // 2) // v[0] for r, v in zip(rows, out)]),
    ] + list(zip("ABC", zip(*(v[1] for v in out)))):
        assert [wires[i] for i in taps[name]] == planes(vals, len(taps[name])), name
    for index, (a, b, c, e, f, g) in enumerate(rows):
        k = count - 1 - index  # planes stores the first row at the most significant bit

        def signed(key):
            bits = taps[key]
            return sum(((wires[i] >> k) & 1) << j for j, i in enumerate(bits)) - (
                ((wires[bits[-1]] >> k) & 1) << len(bits)
            )

        assert a * signed("u1") + e * signed("v1") == gcd(a, e)
        assert (
            gcd(a, e) * signed("u2") + ((b + f) // 2) * signed("z") == out[index][0]
        ), (rows[index], signed("u2"), signed("z"), out[index])
        assert signed("U") == signed("u1") * signed("u2")
        assert signed("K") == (a // out[index][0]) * (
            signed("U") * ((f - b) // 2) - signed("z") * c
        )
    print(
        w,
        count,
        sum(v[0] > 1 for v in out),
        sum(v[0] % 2 == 0 for v in out),
        sum(r[1] + r[4] == 0 for r in rows),
        *stats,
        flush=True
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    print("w pairs d_gt1 d_even s_zero wires X CX CCX depth")
    for w in (3, 4, 5):
        audit(w)
