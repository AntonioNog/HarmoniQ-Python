"""SPECULUM v1-R+. Streaming Bloq-style adapter, optional Qualtran resources.
Python 3.10+, C compiler for the fast audit. LSB first, XOR destinations.
"""

import ctypes as ct, tempfile, subprocess, argparse, json, time
from pathlib import Path
from array import array
from dataclasses import dataclass
from math import gcd
from collections import Counter

I = lambda x: array("I", x)


# Each group contains one O(w) gate template plus a stream of wire bindings.
def fixed(seq):
    if seq:
        yield seq, (), [()]


def traversal(xs, rev):
    return reversed(xs) if rev else xs


def bez(w):
    extract = True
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
    banks = [alloc(6 * u)]
    history = alloc(8 * w)
    base = top

    def left(q, row):
        seq = []
        for i in range(len(row) - 1, 0, -1):
            a, b = row[i - 1 : i + 1]
            seq.extend([(a, b), (q, b, a), (a, b)])
        return seq

    init = [(U,)] + list(zip(m + x, M + X))

    bit = marks[0]
    inv = [(M[0],), (X[0],)]
    slide = inv + [(M[0], X[0], bit)] + inv + left(bit, M)[::-1] + left(bit, X)[::-1]

    P = M + [Z] * (u - w)
    Q = X + [Z] * (u - w)
    unit = [U] + [Z] * (u - 1)
    setup = [
        (a, b) for a, b in zip(P + Q + unit + [Z] * (2 * u) + unit, banks[0]) if a != Z
    ]

    def local():
        # Compute the first three flags, erase the comparisons, then mutate.
        cursor = base
        gates = []

        def wire(*terms):
            nonlocal cursor
            z = cursor
            cursor += 1
            for term in terms:
                gates.append((term, z) if isinstance(term, int) else (*term, z))
            return z

        f, g, a, b, c, d = [banks[0][j : j + u] for j in range(0, 6 * u, u)]
        act, sel, sub, cor = history[:4]
        neq = lt = Z
        for x, y in zip(f, g):
            v = wire(x, y)
            neq = wire(neq, v, (neq, v))
            l = wire(U, x)
            lt = wire(l, (wire(l, y), wire(l, lt)))
        odd = wire((f[0], g[0]))
        pick = wire(U, f[0], (odd, wire(U, lt)))
        record = [(neq, act), (neq, pick, sel), (neq, odd, sub)]
        G = gates + record + gates[::-1]
        tmp = list(range(base, base + u))
        carry = [base + u] + tmp[:-1]

        def add(flag, x, y):
            mask = [(flag, l, r) for l, r in zip(x, tmp) if l != Z]
            S = mask[:]
            for l, r, k in zip(tmp, y, carry):
                S.extend([(l, r), (l, k), (k, r, l)])
            for l, r, k in reversed(list(zip(tmp, y, carry))):
                S.extend([(k, r, l), (l, k), (k, r)])
            return S + mask[::-1]

        switch = []
        for x, y in zip(f + a + b, g + c + d):
            switch.extend(((x, y), (sel, y, x), (x, y)))
        G += [(sel,)] + switch + [(sel,)]
        for x, y in [(g, f), (c, a), (d, b)]:
            G += add(sub, x, y)[::-1]
        z = tmp[0]
        parity = [(a[0], z), (b[0], z), (a[0], b[0], z)]
        G += parity + [(act, z, cor)] + parity[::-1]
        G += add(cor, Q, a) + add(cor, P, b)[::-1]
        for row in (f, a, b):
            G += left(act, row)[::-1]
            G.append((act, row[-2], row[-1]))
        G += [(sel,)] + switch + [(sel,)]
        return G, cursor

    body, peak = local()
    f = banks[0][:w]

    def emit(rev=False, clean=False):
        def loops(r):
            for i in traversal(range(2 * w), r):
                yield body, history[:4], [history[4 * i : 4 * i + 4]]

        def grow(r):
            yield left(bit, f), [bit], ([x] for x in traversal(marks, r))

        # sign flag of each group denotes local reversal, independent of binding order
        def forward(r):
            if not r:
                yield from fixed(init)
                yield slide, [bit], ([x] for x in marks)
                yield from fixed(setup)
                yield from loops(False)
                yield from grow(False)
            else:
                yield from grow(True)
                yield from loops(True)
                yield from fixed(setup)
                yield slide, [bit], ([x] for x in reversed(marks))
                yield from fixed(init)

        if not rev or clean:
            for group in forward(False):
                yield False, group
        yield rev, (list(zip(f + banks[0][2 * u : 4 * u], dest)), (), [()])
        if rev or clean:
            for group in forward(True):
                yield True, group

    return u, peak, emit


def reference(a, b, c):
    D = 4 * a * c - b * b
    assert D > 0
    while True:
        b = (b + a - 1) % (2 * a) - a + 1
        c = (D + b * b) // (4 * a)
        if a <= c:
            return a, abs(b) if a == c else b, c
        a, b = c, -b


def clock(w):
    # w is the input width of a reduced pair (not the reducer port).
    return 2 * (w + 1) + 3 * (3 + (2 * w - 2) // 5)


def compile_reducer(w, general=False, port=None):
    n = w + 5
    steps = 7 * w if general else clock(w // 2)
    port = port or n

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

        def lt(x, y, borrow=Z):
            for l, r in zip(x, y):
                v = Not(l)
                borrow = bit(v, (bit(v, r), bit(v, borrow)))
            return borrow

        def eq(x, y):
            q = U
            for l, r in zip(x, y):
                q = And(q, bit(U, l, r))
            return q

        def twice(x):
            return [Z] + x[:-1]

        sign = b[-1]
        mag = []
        k = sign
        for l in b:
            v = bit(l, sign)
            mag.append(bit(v, k))
            k = And(v, k)
        grow = And(up, lt(twice(A), mag))
        enter = bit(up, grow)
        move = And(down, lt(A, mag, sign))
        plus = And(move, Not(sign))
        minus = And(move, sign)
        last = And(down, eq(A, a))
        drop = bit(down, last)
        check = And(Not(up), Not(down))
        swap = And(check, lt(c, a))
        tie = And(check, And(eq(a, c), sign))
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
        flag = base + n + 1
        G.extend([(plus, flag), (minus, flag)])
        for src, dst in [(B, c), (twice(A), b), (twice(C), B)]:
            flip = [(plus, t) for t in dst]
            G += flip + add(flag, src, dst) + flip
        G += add(flag, C, c)
        G.extend([(minus, flag), (plus, flag)])
        G += scale(drop)[::-1]
        # A=C=a at a test. Update both copies when swapping a and c.
        for x in [A, C]:
            G.extend((swap, l, r) for l, r in zip(a, x))
        for x, y in zip(a, c):
            G += cs(swap, x, y)
        for x in [A, C]:
            G.extend((swap, l, r) for l, r in zip(a, x))
        G.extend([(tie, flag), (swap, flag)])
        for dst in [b, B]:
            G.extend((flag, x) for x in dst)
            G += add(flag, [U] + [Z] * (n - 1), dst)
        G.extend([(swap, flag), (tie, flag)])
        G.extend([(enter, up), (enter, down), (last, down), (swap, up)])
        return G, max(top, base + n + 1)

    width = round_gates(0)[1]

    def emit():
        yield False, (init, (), [()])
        gates = round_gates(0)[0]

        def rounds(r):
            for i in traversal(range(steps), r):
                yield gates, range(U + 1, U + 9), [range(U + 1 + 8 * i, U + 9 + 8 * i)]

        for group in rounds(False):
            yield False, group
        yield False, (
            list(
                zip(
                    a[:port] + b[:port] + c[:port],
                    word(3)[:port] + word(4)[:port] + word(5)[:port],
                )
            ),
            (),
            [()],
        )
        for group in rounds(True):
            yield True, group
        yield True, (init, (), [()])

    return n, width, emit


def sizes(w):
    u = w + w.bit_length() + 4
    j = 2 * u + w + 2
    # Signed input lengths, inclusive of explicit sign bits.
    mul = [
        (w + 1, w + 1),
        (u, u),
        (2 * u, w + 1),
        (u, w + 1),
        (w + 1, w + 1),
        (w + 1, w + 1),
        (2 * w + 1, 2 * w + 1),
    ]
    # Remainder width (incl. sign), public quotient bits.
    div = [(w + 1, w), (w + 1, w), (w + 2, w + 2), (w + 1, j + 1), (2 * w + 1, 2 * w)]
    return u, j, mul, div


def breakdown(w):
    u, j, mul, div = sizes(w)
    # All numbers already include the inverse.
    return dict(
        bezout=2 * (4 * w * (29 * u + 4 * w + 9) + 2 * w * (3 * w - 2)),
        reducer=2 * clock(w) * (45 * (2 * w + 5) + 12),
        mul=4 * sum((a + 2) * (b + 1) for a, b in mul),
        div=4 * sum(m * (k + 2) for m, k in div),
        add=4
        * (
            2 * (w + 2)
            + w
            + u
            + (2 * u + w + 1)
            + 3 * (2 * w + 4)
            + 3 * (j + 1 + w)
            + 5 * (2 * w + 2)
            + (4 * w + 2)
        )
        + 2 * (2 * w - 1),
    )


def costs(w, shared=False):
    u, j, mul, div = sizes(w)
    L = 2 * u + 3 * w + 6
    width = sum(
        [
            6 * w + 2,
            28 * (2 * w + 5) + 18 + 8 * clock(w),
            L + 4,
            2 * (w + 2),
            w,
            w - 1,
            w,
            2 * (14 * u + 12 * w + 5),
            u,
            sum(m + k for m, k in div),
            sum(a + b + 1 for a, b in mul),
            2 * w + 4,
            j + 1 + w,
            3 * (2 * w + 2),
        ]
    )
    if shared:
        width -= 2 * (6 * u + 3) + L + 2 + 4 * w + 3 + 7
    return width, sum(breakdown(w).values())


def compile_composition(w, shared=False, partial=None):
    """Inputs a1,b1,c1,a2,b2,c2 (w,w+1,w each). Destination three 2w+5 bit words.
    Returns width, template stream factory, and logical-to-physical assignment.
    All temporary lines start and finish at zero. No data-dependent gate schedule.
    """
    assert w >= 2
    u = w + w.bit_length() + 4
    L = max(2 * u + 3 * w + 6, 6 * w + 24) if partial else 2 * u + 3 * w + 6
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
    ops = []

    def flush():
        nonlocal G
        if G:
            ops.append(("add", G, (), None))
        G = []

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

    products = []
    divisions = []
    free = []

    def mul(x, y):
        # For signed y, sum of the signed digits equals 2*y + 1.
        # Subtract x once to obtain 2*x*y and recycle the even low bit.
        flush()
        a, m = len(x), len(y)
        n = a + 2
        products.append((a, m))
        out = new(a + m + 1)
        free.append(out[0])
        xx = ext(x, n, True)
        add(xx, out[:n], True)
        ops.append(("mul", G[:], (), None))
        G.clear()
        for ids, topbit in [(range(m - 1), False), ([m - 1], True)]:
            row = list(range(-n - 1, -1))
            sign = -1
            flip = [(sign, z) for z in row]
            G.extend(flip)
            add(xx, row, not topbit)
            G.extend(flip)
            if not topbit:
                G.append((row[-1], -n - 2))

            def rows(rev, ids=ids):
                for i in traversal(ids, rev):
                    yield I([out[min(i + n, len(out) - 1)]] + out[i : i + n] + [y[i]])

            ops.append(("mul", G[:], range(-n - 2, 0), rows))
            G.clear()
        return out[1:]

    def divide(x, d, k, exact=False):
        # Nonrestoring division. Sign of the previous partial remainder
        # is the complement of the previous quotient bit.
        flush()
        m = len(d) + 1
        divisions.append((m, k))
        r = new(m)
        q = new(k)
        if exact:
            free.extend(r)
        G.extend(zip(x[k:], r[: m - 1]))
        ops.append(("div", G[:], (), None))
        G.clear()
        row = list(range(-m - 3, -3))
        prev, bit, digit = -3, -2, -1
        G.extend([(prev, row[0]), (row[0],), (bit, row[0])])
        flip = [(prev, z) for z in row]
        G.extend(flip)
        add(ext(d, m), row)
        G.extend(flip)
        G.extend([(row[-1], digit), (digit,)])
        v = I(r + r)

        def rows(rev):
            for i in traversal(range(k), rev):
                j = (-1 - i) % m
                yield v[j : j + m] + I(
                    [q[k - i] if i else one, x[k - 1 - i], q[k - 1 - i]]
                )

        ops.append(("div", G[:], range(-m - 3, 0), rows))
        G.clear()
        j = (-k) % m
        rem = r[j:] + r[:j]
        G.append((q[0],))
        add(ext(d, m), rem, False, q[0])
        G.append((q[0],))
        ops.append(("div", G[:], (), None))
        G.clear()
        return q, rem

    def bezcall(p, q):
        flush()
        size, width, emit = bez(w)
        mapping = p + q + new(width - 2 * w)
        ops.append(("bezout", mapping, emit, None))
        y = mapping[2 * w : 3 * w + 2 * u]
        return y[:w], y[w : w + u], y[w + u :]

    h, u1, v1 = bezcall(a, e)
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
    d, u2, z0 = bezcall(h, safe)  # (h,h) returns (h,1,0) if s=0
    z = negif(z0, s[-1])
    p, _ = divide(a, d, w, True)
    q, _ = divide(e, d, w, True)
    if not partial:
        A = mul(p + [Z], q + [Z])[: 2 * w]
    U = mul(u1, u2)
    T = mul(U, t)
    zc = mul(z, c + [Z])
    add(ext(zc, len(T), True), T, True)
    if partial:
        src, m, mapping, reducer = partial(locals(), lambda seq: G.extend(seq))
    else:
        # V = b + A - 1 + p*2**(w+1)
        V = copy(ext(b, 2 * w + 4, True))
        add(ext(A, len(V)), V)
        add(ext([one], len(V)), V, True)
        add(ext([Z] * (w + 1) + p, len(V)), V)
        Q, R = divide(V, [Z] + p, w + 2)
        _, j, ms, ds = sizes(w)
        # Y = T + Q - 2**w + 2**j*q
        Y = copy(ext(T, j + w + 1, True))
        add(ext(Q, len(Y)), Y)
        add(ext([Z] * w + [one], len(Y)), Y, True)
        add(ext([Z] * j + q, len(Y)), Y)
        _, r = divide(Y, q, j + 1)
        K = mul(p + [Z], r[:w] + [Z])
        B = copy(ext([Z] + K, 2 * w + 2))
        add(ext(R, len(B)), B)
        add(ext(A, len(B)), B, True)
        add(ext([one], len(B)), B)
        ac = mul(a + [Z], c + [Z])
        minus = copy(B)
        plus = copy(B)
        add(ext(b, len(B), True), minus, True)
        add(ext(b, len(B), True), plus)
        num = mul(minus[1:], plus[1:])
        add(ext(ac, len(num)), num)
        C, _ = divide(num, A, 2 * w, True)
        assert products == ms and divisions == ds
        src = copy(ext(A, n) + ext(B, n, True) + ext(C, n))
        m, wide, reducer = compile_reducer(2 * w)
        assert m == n
        mapping = src + dest + new(wide - 6 * n)

    flush()
    if not partial:
        assert cursor == costs(w)[0]
    layout = I(range(cursor))
    if shared:
        # The last wires are the reducer's private bank. Its first scratch
        # line is free until all arithmetic has finished, and again after it.
        pool = mapping[6 * n]
        cut = 14 * w + 8 * u + 2
        regions = [data[cut:] for name, data, _, _ in ops if name == "bezout"]
        regions.append([carry, ctrl] + work + free)
        dead = set()
        for region in regions:
            assert pool + len(region) <= cursor and not dead.intersection(region)
            dead.update(region)
        rank = 0
        for i in range(cursor):
            if i not in dead:
                layout[i] = rank
                rank += 1
        for region in regions:
            for j, t in enumerate(region):
                layout[t] = layout[pool + j]
        cursor = rank
        assert cursor == costs(w, True)[0], cursor

    def stream():
        for rev in (False, True):
            if rev:
                yield "reducer", I(mapping), reducer()
            for name, data, keys, rows in traversal(ops, rev):
                if name == "bezout":
                    yield name, I(data), keys(rev)
                else:
                    yield name, None, [(rev, (data, keys, rows(rev) if rows else [()]))]

    return cursor, stream, layout


def bref(m, x):
    # Independent integer calculation, no fixed clock.
    p, q = m, x
    while not (p | q) & 1:
        p //= 2
        q //= 2
    f, g = p, q
    a, b, c, d = 1, 0, 0, 1
    while f != g:
        if f % 2 == 0 or (g % 2 and f > g):
            if f % 2:
                f -= g
                a -= c
                b -= d
            if (a | b) & 1:
                a += q
                b -= p
            f //= 2
            a //= 2
            b //= 2
        else:
            if g % 2:
                g -= f
                c -= a
                d -= b
            if (c | d) & 1:
                c += q
                d -= p
            g //= 2
            c //= 2
            d //= 2
    assert m * a + x * b == gcd(m, x)
    return gcd(m, x), a, b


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
        x, y, u, v = 1, 0, 0, 1
        while b:
            k = a // b
            a, b = b, a - k * b
            x, u = u, x - k * u
            y, v = v, y - k * v
        return (a, x, y) if a >= 0 else (-a, -x, -y)

    X = Y = 0
    for x, y in cols:
        Y, i, j = eg(Y, y)
        X = i * X + j * x
    assert Y == 1 and all((x - X * y) % A == 0 for x, y in cols)
    B = (b - 2 * X + A - 1) % (2 * A) - A + 1
    C, r = divmod(B * B - D, 4 * A)
    assert not r
    return d, (A, B, C), reference(A, B, C)


C = r"""
#include <stdint.h>
typedef uint64_t U;
typedef uint32_t I;
typedef struct { U bits,depth,local,td; } Cell;
void run(Cell *v,I *p,I *g,int count,int rev,U *stats){
 int step=rev?-4:4;
 if(rev)g+=4*(count-1);
 for(int i=0;i<count;i++){ if(i)g+=step;
   I n=g[0];
   Cell *z=v+p[g[1]];
   U t=z->td;
   U d=z->depth,l=z->local,x=~(U)0;
   stats[n]++;
   if(n>1){
     Cell *a=v+p[g[2]];
     x=a->bits;
     if(t<a->td)t=a->td;
     if(d<a->depth)d=a->depth;
     if(l<a->local)l=a->local;
     if(n==3){
       Cell *b=v+p[g[3]];
       x&=b->bits;
       if(t<b->td)t=b->td;
       b->td=++t;
       if(d<b->depth)d=b->depth;
       if(l<b->local)l=b->local;
       b->depth=d+1;b->local=l+1;
     }
     a->td=t;a->depth=d+1;a->local=l+1;
   }
   z->td=t;z->bits^=x;z->depth=d+1;z->local=l+1;
 }
}
U reset(Cell *v,I w,U *stats){
 U d=0;for(I i=0;i<w;i++){if(v[i].local)stats[0]++;if(d<v[i].local)d=v[i].local;v[i].local=0;}return d;
}
"""


def kernel():
    with tempfile.TemporaryDirectory() as folder:
        src = Path(folder) / "run.c"
        src.write_text(C)
        lib = src.with_suffix(".so")
        subprocess.run(
            ["cc", "-O3", "-shared", "-fPIC", str(src), "-o", str(lib)], check=True
        )
        k = ct.CDLL(str(lib))
        P = ct.c_void_p
        k.run.argtypes = [P, P, P, ct.c_int, ct.c_int, P]
        k.run.restype = None
        k.reset.argtypes = [P, ct.c_uint, P]
        k.reset.restype = ct.c_uint64
        return k


@dataclass(frozen=True)
class Speculum:
    w: int
    name: str = "composition"
    shared: bool = False

    def __post_init__(self):
        if self.w < 2 or self.name not in ("composition", "bezout"):
            raise ValueError(self)

    @property
    def signature(self):
        w = self.w
        u = w + w.bit_length() + 4
        return (
            dict(m=w, x=w, gcd=w, A=u, B=u)
            if self.name == "bezout"
            else dict(
                a=w,
                b=w + 1,
                c=w,
                e=w,
                f=w + 1,
                g=w,
                A=2 * w + 5,
                B=2 * w + 5,
                C=2 * w + 5,
            )
        )

    def plan(self):
        if self.name == "composition":
            return compile_composition(self.w, self.shared)
        _, width, emit = bez(self.w)
        return (
            width,
            lambda: iter([("bezout", None, emit(clean=True))]),
            I(range(width)),
        )

    def groups(self):
        W, factory, layout = self.plan()
        ident = layout + I([0] * (8 * self.w + 32))
        for name, mapping, stream in factory():
            p = ident if mapping is None else I(layout[i] for i in mapping)
            for rev, (seq, keys, rows) in stream:
                start = keys[0] if keys else 0
                assert not keys or keys[-1] == start + len(keys) - 1
                start %= len(p)
                for row in rows:
                    if keys:
                        if mapping is not None:
                            row = [layout[mapping[z]] for z in row]
                        elif self.shared:
                            row = I(map(layout.__getitem__, row))
                        assert len(row) == len(keys)
                        p[start : start + len(keys)] = (
                            row if isinstance(row, array) else I(row)
                        )
                    yield name, p, seq, rev

    def gates(self):
        for name, p, seq, rev in self.groups():
            for g in traversal(seq, rev):
                yield tuple(p[i] for i in g)

    def qasm(self, file):
        with open(file, "w") as out:
            print(
                'OPENQASM 3.0;\ninclude "stdgates.inc";\nqubit[%d] q;' % self.plan()[0],
                file=out,
            )
            for g in self.gates():
                print(
                    ("", "x", "cx", "ccx")[len(g)],
                    ",".join("q[%d]" % i for i in g) + ";",
                    file=out,
                )

    def audit(self, rows=None):
        if not __debug__:
            raise RuntimeError("Enable assertions")
        w = self.w
        W = self.plan()[0]
        k = kernel()
        a = (ct.c_uint64 * (4 * W))()
        cnt = (ct.c_uint64 * 4)()
        parts = []
        r = 1 << w
        isbez = self.name == "bezout"
        if rows is None:
            h = r - 2
            rows = (
                [(1, 1), (h, h // 2), (r - 1, h)]
                if isbez
                else (
                    [
                        (1, 1, 1) * 2,
                        (h, 0, h + 1) * 2,
                        (h, 1, h + 1, h, -1, h + 1),
                        (h, 2, h + 1) * 2,
                        (h, -2, h + 1) * 2,
                    ]
                    if w >= 3
                    else [(1, 1, 1) * 2]
                )
            )
            if not isbez and w >= 4:
                t = r // 2 - 2
                rows += [(t, 0, t + 1) * 2, (t, 1, t + 1) * 2, (1, 0, h, 2, 0, h // 2)]
        if not 1 <= len(rows) <= 64:
            raise ValueError("1..64 lanes")
        mask = (1 << len(rows)) - 1
        goal = [0] * W
        for lane, row in enumerate(rows):
            if isbez:
                out = bref(*row)
            else:
                out = expected(row)[2]
            j = 0
            for idx, (v, m) in enumerate(
                zip(tuple(row) + out, self.signature.values())
            ):
                for bit in range(m):
                    y = v >> bit & 1
                    if idx < len(row):
                        a[4 * j] |= y << lane
                    else:
                        a[4 * j] |= (j % 2) << lane
                        y ^= j % 2
                    goal[j] |= y << lane
                    j += 1
        last = None
        cache = {}

        def finish():
            parts.append(
                dict(
                    block=last,
                    X=cnt[1],
                    CX=cnt[2],
                    CCX=cnt[3],
                    depth=k.reset(a, W, cnt),
                    active=cnt[0],
                )
            )
            cnt[0] = cnt[1] = cnt[2] = cnt[3] = 0

        for name, p, seq, rev in self.groups():
            if name != last:
                if last:
                    finish()
                last = name
                cache = {}
            key = id(seq)
            if key not in cache:
                if len(cache) > 7:
                    cache.clear()
                data = I([])
                for g in seq:
                    assert len(set(g)) == len(g)
                    data.extend(
                        [
                            len(g),
                            g[-1] % len(p),
                            g[0] % len(p),
                            g[1] % len(p) if len(g) == 3 else 0,
                        ]
                    )
                cache[key] = (seq, data)
            data = cache[key][1]

            k.run(a, p.buffer_info()[0], data.buffer_info()[0], len(seq), rev, cnt)
        finish()
        for i in range(W):
            if (a[4 * i] & mask) != goal[i]:
                raise AssertionError((i, a[4 * i] & mask, goal[i]))
        totals = {x: sum(s[x] for s in parts) for x in ("X", "CX", "CCX")}
        if not isbez and type(self) is Speculum:
            assert (W, totals["CCX"]) == costs(w, self.shared)
            for group, cost in breakdown(w).items():
                assert (
                    sum(r["CCX"] for r in parts if r["block"] == group) == cost
                ), group
        return dict(
            w=w,
            shared=self.shared,
            name=self.name,
            lanes=len(rows),
            W=W,
            **totals,
            D=max(a[1::4]),
            Dccx=max(a[3::4]),
            T7=7 * totals["CCX"],
            CX7=totals["CX"] + 6 * totals["CCX"],
            H7=2 * totals["CCX"],
            parts=parts
        )

    def as_bloq(self):
        """Qualtran 0.7 adapter. Each register is an array of QBits, LSB first.
        Explicit scratch must start clean. Decompose only at small widths."""
        from qualtran import Bloq, Signature, Register, QBit
        from qualtran.bloqs.basic_gates import CNOT, Toffoli, XGate
        import numpy as np
        from functools import cached_property

        @dataclass(frozen=True)
        class SpeculumBloq(Bloq):
            model: Speculum

            @cached_property
            def ports(self):
                regs = self.model.signature
                regs["scratch"] = self.model.plan()[0] - sum(regs.values())
                return regs

            @cached_property
            def signature(self):
                return Signature(
                    [Register(k, QBit(), shape=(m,)) for k, m in self.ports.items()]
                )

            @cached_property
            def resources(self):
                return self.model.audit()

            def build_call_graph(self, ssa=None):
                r = self.resources
                return {XGate(): r["X"], CNOT(): r["CX"], Toffoli(): r["CCX"]}

            def build_composite_bloq(self, bb, **soqs):
                a = [q for key in self.ports for q in soqs[key]]
                for g in self.model.gates():
                    z = g[-1]
                    if len(g) == 1:
                        a[z] = bb.add(XGate(), q=a[z])
                    elif len(g) == 2:
                        a[g[0]], a[z] = bb.add(CNOT(), ctrl=a[g[0]], target=a[z])
                    else:
                        i, j, _ = g
                        cs, a[z] = bb.add(
                            Toffoli(), ctrl=np.array([a[i], a[j]]), target=a[z]
                        )
                        a[i], a[j] = cs
                result = {}
                pos = 0
                for key, n in self.ports.items():
                    result[key] = np.array(a[pos : pos + n])
                    pos += n
                return result

        return SpeculumBloq(self)


if __name__ == "__main__":
    arg = argparse.ArgumentParser()
    arg.add_argument("w", type=int)
    arg.add_argument("--bezout", action="store_true")
    arg.add_argument("--qasm")
    arg.add_argument("--shared", action="store_true")
    args = arg.parse_args()
    obj = Speculum(args.w, "bezout" if args.bezout else "composition", args.shared)
    if args.qasm:
        obj.qasm(args.qasm)
    else:
        print(json.dumps(obj.audit(), indent=2))
