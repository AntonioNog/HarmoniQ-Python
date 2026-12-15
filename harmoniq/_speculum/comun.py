"""Parallel exact bit simulation for X/CX/CCX in little-endian words."""
from collections import Counter
def planes(vals,n):
    return [int(''.join(str(x>>i&1) for x in vals),2) for i in range(n)]
def simulate(width,gates,inputs,outputs,samples):
    mask=(1<<samples)-1
    q=[0]*width
    for i,v in inputs.items():q[i]=v
    expected=q.copy()
    for i,v in outputs.items():expected[i]^=v
    depth=[0]*width
    count=Counter()
    for g in gates:
        k=len(g)
        assert 1<=k<=3 and len(set(g))==k
        count[k]+=1
        t=max(depth[x] for x in g)+1
        for x in g:depth[x]=t
        q[g[-1]]^=mask if k==1 else q[g[0]] if k==2 else q[g[0]]&q[g[1]]
    if q!=expected:
        i=next(i for i in range(width) if q[i]!=expected[i])
        raise AssertionError((i,(q[i]^expected[i]).bit_length()-1))
    return width,count[1],count[2],count[3],max(depth)
def audit_qiskit(width,gates):
    from qiskit import QuantumCircuit
    c=QuantumCircuit(width)
    for g in gates:(None,c.x,c.cx,c.ccx)[len(g)](*g)
    assert len(gates)==len(c.data)
    for op,g in zip(c.data,gates):
        assert op.operation.name==('','x','cx','ccx')[len(g)]
        assert tuple(c.find_bit(q).index for q in op.qubits)==g
    return c
