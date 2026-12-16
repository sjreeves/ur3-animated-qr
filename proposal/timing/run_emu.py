"""Counts instructions for every kernel and workload on one emulated target. Output: JSON lines."""
import sys, json
from emu import Target

kind = sys.argv[2]
t = Target(sys.argv[1], kind)
PAYLOADS, FRAGS, LOSSES = (3000, 20000, 70000), (30, 68, 138, 465, 1150), (0.10, 0.30)
METHODS = ("tables", "nibble", "bitwise")
def emit(**kw):
    print(json.dumps(dict(target=kind, **kw)), flush=True)

ret, c = t.call("t_tables")
emit(kernel="table_init", instr=c[0], loads=c[1], stores=c[2], blocks=c[3])
for frag in FRAGS:
    for which, name in ((0, "bytewords_part"), (1, "base32_part")):
        ret, c = t.call("t_text", which, frag + 12)
        emit(kernel=name, frag=frag, ret=ret, instr=c[0], loads=c[1], stores=c[2], blocks=c[3])
for payload in PAYLOADS:
    for frag in FRAGS:
        N, nsym = -(-payload // frag), (frag + 1) // 2
        if N < 2:
            continue
        t.call("t_lt_setup", N, frag)
        tot = [0, 0, 0, 0]; rets = []
        for k in range(20):
            ret, c = t.call("t_lt", k); rets.append(ret)
            tot = [a + b for a, b in zip(tot, c)]
        emit(kernel="lt_mixed_part", payload=payload, frag=frag, N=N, parts=20, ret=sum(rets),
             instr=tot[0] / 20, loads=tot[1] / 20, stores=tot[2] / 20, blocks=tot[3] / 20)
        for li, loss in enumerate(LOSSES):
            e = max(1, int(N * loss + 0.5))
            t.call("t_setup", N, nsym, e)
            for m, mname in enumerate(METHODS):
                if li == 0:
                    t.call("t_clear"); ret, c = t.call("t_encode", m)
                    emit(kernel="encode_repair_part", method=mname, payload=payload, frag=frag, N=N, ret=ret,
                         instr=c[0], loads=c[1], stores=c[2], blocks=c[3])
                t.call("t_clear"); ret, c = t.call("t_rowupdate", m)
                emit(kernel="row_update", method=mname, payload=payload, frag=frag, N=N, loss=loss, e=e, ret=ret,
                     instr=c[0], loads=c[1], stores=c[2], blocks=c[3])
                ret, c = t.call("t_solve", m)
                emit(kernel="final_solve", method=mname, payload=payload, frag=frag, N=N, loss=loss, e=e, ret=ret,
                     instr=c[0], loads=c[1], stores=c[2], blocks=c[3])
