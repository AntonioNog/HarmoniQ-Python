import pytest
import harmoniq as h
from harmoniq.class_groups import tuples


def bits(values, sizes):
    return [v >> j & 1 for v, n in zip(values, sizes) for j in range(n)]


@pytest.mark.parametrize("variant", ["v1", "r_plus", "reduction"])
def test_clean(variant):
    w = 3
    if variant == "reduction":
        c = h.gauss_reduction(w)
        source = bits((3, 5, 4), [8] * 3)
        dest = bits((2, 1, 3), [8] * 3)
    else:
        c = h.class_group_multiply(w, variant)
        source = bits((6, 1, 7) * 2, [3, 4, 3] * 2)
        dest = bits((2, -1, 21), [11] * 3)
    mask = [i % 2 for i in range(len(dest))]
    tail = [0] * (c.qubit_count - len(source) - len(dest))
    assert (
        h.ReversiblePermutationEngine().run(c, source + mask + tail)
        == source + [x ^ y for x, y in zip(dest, mask)] + tail
    )
    assert h.resources(w, variant).ccx == sum(len(g) == 3 for g in tuples(c))


@pytest.mark.parametrize("version", [2, 3])
def test_qasm(version):
    c = h.class_group_multiply(2)
    text = h.export_reversible(c, version)
    assert list(tuples(h.import_reversible(text))) == list(tuples(c))
    with pytest.raises(ValueError):
        h.import_reversible(text + "h q[0];")


def test_reject():
    with pytest.raises(ValueError):
        h.ReversiblePermutationEngine().run(h.QuantumCircuit(1).h(0), [0])
    with pytest.raises(ValueError):
        h.class_group_multiply(1024)
    with pytest.raises(ValueError):
        h.gauss_reduction(1)


def test_symbolic():
    for w, W, N in [(1024, 177406, 989208026), (2048, 354160, 3941211780)]:
        r = h.resources(w)
        assert (r.wires, r.ccx) == (W, N)
