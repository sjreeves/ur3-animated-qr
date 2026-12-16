"""Builds the markdown tables for the timing report from the measured and emulated results."""
import json
CLK = {"m4": 120e6, "rv32": 240e6, "arm11": 1000e6}
D = {k: [json.loads(l) for l in open(f"emu_{k}.jsonl")] for k in CLK}
H = [json.loads(l) for l in open("host_results.jsonl")]
PY = json.load(open("python_e2e.json"))
def find(rows, **kw):
    for r in rows:
        if all(r.get(a) == b for a, b in kw.items()): return r
    raise KeyError(kw)
def ms(r, k):   # planning figure: 1 cycle per instruction + 1 per load + 2 per taken branch (one per basic block)
    return (r["instr"] + r["loads"] + 2 * r["blocks"]) / CLK[k] * 1e3
def f(x):
    return "%.2f" % x if x < 10 else "%.0f" % x if x >= 100 else "%.1f" % x
WL = [(3000, 30), (20000, 68), (20000, 30), (70000, 138), (70000, 68), (70000, 30)]
T = {}
# Table 1: per frame
rows = ["| Message | Fragment | Parts | 2.1 mixed part, M4 | Tables, M4 | Small tables, M4 | No tables, M4 | Small tables, ESP32-class | Small tables, Pi Zero (C) |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
for p, fr in WL:
    lt = find(D["m4"], kernel="lt_mixed_part", payload=p, frag=fr)
    e = {m: find(D["m4"], kernel="encode_repair_part", payload=p, frag=fr, method=m) for m in ("tables", "nibble", "bitwise")}
    rv = find(D["rv32"], kernel="encode_repair_part", payload=p, frag=fr, method="nibble")
    a11 = find(D["arm11"], kernel="encode_repair_part", payload=p, frag=fr, method="nibble")
    rows.append(f"| {p // 1000} KB | {fr} B | {lt['N']:,} | {f(ms(lt, 'm4'))} | {f(ms(e['tables'], 'm4'))} | {f(ms(e['nibble'], 'm4'))} | {f(ms(e['bitwise'], 'm4'))} | {f(ms(rv, 'rv32'))} | {f(ms(a11, 'arm11'))} |")
T["per_frame"] = "\n".join(rows)
# Table 2: final solve
rows = ["| Message | Fragment | Missing parts | Tables, M4 | Small tables, M4 | No tables, M4 | Small tables, ESP32-class | Small tables, Pi Zero (C) | Tables, desktop (measured) |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
for p, fr in WL:
    for loss in (0.1, 0.3):
        s = {m: find(D["m4"], kernel="final_solve", payload=p, frag=fr, method=m, loss=loss) for m in ("tables", "nibble", "bitwise")}
        rv = find(D["rv32"], kernel="final_solve", payload=p, frag=fr, method="nibble", loss=loss)
        a11 = find(D["arm11"], kernel="final_solve", payload=p, frag=fr, method="nibble", loss=loss)
        h = find(H, kernel="decode", payload=p, frag=fr, method="tables", loss=loss)
        rows.append(f"| {p // 1000} KB | {fr} B | {s['tables']['e']:,} ({int(loss * 100)}%) | {f(ms(s['tables'], 'm4'))} | {f(ms(s['nibble'], 'm4'))} | {f(ms(s['bitwise'], 'm4'))} | {f(ms(rv, 'rv32'))} | {f(ms(a11, 'arm11'))} | {f(h['final_solve_seconds'] * 1e3)} |")
T["final_solve"] = "\n".join(rows)
# Table 3: desktop measured
rows = ["| Message | Fragment | Parts | 2.1 mixed part | Repair part, tables | Repair part, small tables | Final solve, 30% missing, tables |",
        "|---:|---:|---:|---:|---:|---:|---:|"]
for p, fr in WL:
    lt = find(H, kernel="lt_mixed_part", payload=p, frag=fr)
    et = find(H, kernel="encode_repair_part", payload=p, frag=fr, method="tables")
    en = find(H, kernel="encode_repair_part", payload=p, frag=fr, method="nibble")
    so = find(H, kernel="decode", payload=p, frag=fr, method="tables", loss=0.3)
    rows.append(f"| {p // 1000} KB | {fr} B | {lt['N']:,} | {lt['seconds'] * 1e6:.1f} µs | {et['seconds'] * 1e6:.1f} µs | {en['seconds'] * 1e6:.1f} µs | {so['final_solve_seconds'] * 1e3:.2f} ms |")
T["desktop"] = "\n".join(rows)
# Table 4: Python end to end
PP = json.load(open("python_parts.json"))
rows = ["| Message | Fragment | Parts | Read rate | Frames shown, 2.1 | Frames shown, repair | Decoder CPU, 2.1 | Decoder CPU, repair | One mixed part | One repair part |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
for p, fr in [(3000, 30), (20000, 68), (20000, 30), (70000, 138), (70000, 68)]:
    pp = PP["%d/%d" % (p, fr)]
    for rate in (0.9, 0.7):
        a = find(PY, payload=p, frag=fr, read_rate=rate, schedule="ur2")
        b = find(PY, payload=p, frag=fr, read_rate=rate, schedule="repair")
        rows.append(f"| {p // 1000} KB | {fr} B | {a['N']:,} | {int(rate * 100)}% | {a['frames_shown']:,} | {b['frames_shown']:,} | {a['decode_seconds'] * 1e3:.0f} ms | {b['decode_seconds'] * 1e3:.0f} ms | {pp['mixed_part_s'] * 1e3:.2f} ms | {pp['repair_part_s'] * 1e3:.2f} ms |")
T["python"] = "\n".join(rows)
# Trade: frames saved in one simulated transfer versus compute added
rows = ["| Message | Fragment | Read rate | Frames saved | Scan time saved at 200 ms per frame | Final solve, small tables, Cortex-M4 | Final solve, tables, desktop |",
        "|---:|---:|---:|---:|---:|---:|---:|"]
for p, fr in [(20000, 68), (20000, 30), (70000, 68)]:
    for rate, loss in ((0.9, 0.1), (0.7, 0.3)):
        a = find(PY, payload=p, frag=fr, read_rate=rate, schedule="ur2"); b = find(PY, payload=p, frag=fr, read_rate=rate, schedule="repair")
        saved = a["frames_shown"] - b["frames_shown"]
        m4 = find(D["m4"], kernel="final_solve", payload=p, frag=fr, method="nibble", loss=loss)
        h = find(H, kernel="decode", payload=p, frag=fr, method="tables", loss=loss)
        rows.append(f"| {p // 1000} KB | {fr} B | {int(rate * 100)}% | {saved:,} | {saved * 0.2:.0f} s | {ms(m4, 'm4') / 1e3:.2f} s | {h['final_solve_seconds'] * 1e3:.2f} ms |")
T["trade"] = "\n".join(rows)
# Text encoders on M4
bw = find(D["m4"], kernel="bytewords_part", frag=1150); b32 = find(D["m4"], kernel="base32_part", frag=1150)
T["text"] = (f(ms(bw, "m4")), f(ms(b32, "m4")))
init = {k: find(D[k], kernel="table_init") for k in CLK}
T["init"] = {k: f(ms(init[k], k)) for k in CLK}
json.dump(T, open("timing_tables.json", "w"), indent=1)
for k, v in T.items():
    print(k); print(v if isinstance(v, str) else v); print()
