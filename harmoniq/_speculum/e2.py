"""Reversible direct Gauss reduction. X/CX/CCX gates, little endian, two's complement.
Rows: input (a,b,c), destination (a,b,c), then A,B,C, two mode bits, zero, one,
the history and shared temporary wires. The input is temporarily modified then restored.
"""
from .comun import planes,simulate,audit_qiskit
from math import isqrt
import sys
def reference(a,b,c):
    D=4*a*c-b*b
    assert D>0
    while True:
        b=(b+a-1)%(2*a)-a+1
        c=(D+b*b)//(4*a)
        if a<=c:return a,abs(b) if a==c else b,c
        a,b=c,-b

def compile_reducer(w):
    n=w+5
    steps=7*w
    def word(j):return list(range(j*n,(j+1)*n))
    a,b,c=map(word,range(3))
    A,B,C=map(word,range(6,9))
    up,down,Z,U=range(9*n,9*n+4)
    base=U+1+steps*8
    init=[(U,),(up,)]+list(zip(a+b+a,A+B+C))
    def round_gates(i):
        top=base
        G=[]
        def bit(*terms):
            nonlocal top
            z=top;top+=1
            for t in terms:
                if type(t)==int:G.append((t,z))
                elif t[0]==t[1]:G.append((t[0],z))
                else:G.append((*t,z))
            return z
        def Not(x):return bit(U,x)
        def And(x,y):return bit((x,y))
        def sub(x,y):
            carry=U
            result=[]
            for l,r in zip(x,y):
                v=Not(r);t=bit(l,v)
                result.append(bit(t,carry))
                carry=bit((l,v),(t,carry))
            return result
        def eq(x,y):
            q=U
            for l,r in zip(x,y):q=And(q,bit(U,l,r))
            return q
        def neg(x):return sub([Z]*n,x)
        def lt(x,y):return sub(x,y)[-1]
        def twice(x):return [Z]+x[:-1]
        # |b|>2A, b>A, b<=-A. Comparisons never overflow on valid paths.
        hi=lt(twice(A),b);lo=lt(b,neg(twice(A)))
        grow=And(up,bit(hi,lo));enter=bit(up,grow)
        plus=And(down,lt(A,b));minus=And(down,Not(lt(neg(A),b)))
        last=And(down,eq(A,a));drop=bit(down,last)
        check=And(Not(up),Not(down))
        swap=And(check,lt(c,a));tie=And(check,And(eq(a,c),b[-1]))
        flags=list(range(U+1+8*i,U+1+8*i+8))
        G=G+list(zip([grow,enter,plus,minus,last,drop,swap,tie],flags))+G[::-1]
        grow,enter,plus,minus,last,drop,swap,tie=flags
        def cs(q,x,y):return [(x,y),(q,y,x),(x,y)]
        def left(q,x,signed=False):
            seq=[]
            for j in reversed(range(1,n)):seq+=cs(q,x[j-1],x[j])
            if signed:seq.append((q,x[-1],x[0]))
            return seq
        def scale(q):return left(q,A)+left(q,B,True)+left(q,C)*2
        def add(q,x,y):
            # Cuccaro MAJ and UMA. mask x into an n-bit temporary, then restore it
            tmp=list(range(base,base+n));carry=[base+n]+tmp[:-1]
            mask=[(q,l,r) for l,r in zip(x,tmp) if l!=Z]
            seq=mask[:]
            for l,r,k in zip(tmp,y,carry):seq.extend([(l,r),(l,k),(k,r,l)])
            for l,r,k in reversed(list(zip(tmp,y,carry))):seq.extend([(k,r,l),(l,k),(k,r)])
            return seq+mask[::-1]
        G+=scale(grow)
        for sign,eps in [(plus,1),(minus,-1)]:
            for src,dst in [(B,c),(twice(A),b),(twice(C),B)]:
                seq=add(sign,src,dst)
                G+=seq[::-1] if eps==1 else seq
            G+=add(sign,C,c)
        G+=scale(drop)[::-1]
        # A=C=a at a test. Update both copies when swapping a and c.
        for x in [A,C]:G.extend((swap,l,r) for l,r in zip(a,x))
        for x,y in zip(a,c):G+=cs(swap,x,y)
        for x in [A,C]:G.extend((swap,l,r) for l,r in zip(a,x))
        for q in [tie,swap]:
            for dst in [b,B]:
                G.extend((q,x) for x in dst)
                G+=add(q,[U]+[Z]*(n-1),dst)
        G.extend([(enter,up),(enter,down),(last,down),(swap,up)])
        return G,max(top,base+n+1)
    width=round_gates(0)[1]
    def stream():
        yield from init
        for i in range(steps):yield from round_gates(i)[0]
        yield from zip(a+b+c,word(3)+word(4)+word(5))
        for i in reversed(range(steps)):yield from reversed(round_gates(i)[0])
        yield from reversed(init)
    return n,width,stream

def audit(w,examples):
    n,width,stream=compile_reducer(w)
    def pack(triples):
        return sum((planes(col,n) for col in zip(*triples)),[])
    src=pack(examples)
    mask=(1<<len(examples))-1
    initial=src+[mask*(i%2) for i in range(3*n)]
    goal=pack([reference(*x) for x in examples])
    stats=simulate(width,stream(),dict(enumerate(initial)),dict(enumerate(goal,3*n)),len(examples))
    assert stats[0]==97*w+223 and stats[3]==14*w*(85*n+10)
    if '--qiskit' in sys.argv and w==2:
        qc=audit_qiskit(width,list(stream()))
        assert qc.depth()==stats[-1] and qc.count_ops()['ccx']==stats[3]
    print(w,len(examples),*stats,flush=True)
if __name__=='__main__':
    print('w cases wires X CX CCX depth')
    for w in range(2,6):
        cases=[(a,b,c) for a in range(1,1<<w) for c in range(1,1<<w)
               for b in range(-isqrt(4*a*c-1),isqrt(4*a*c-1)+1)]
        audit(w,cases)
    audit(38,[(186840017638,156565319450,32799048575)])
