"""Fills timing-report-template.md with the tables from timing_tables.json."""
import json
T = json.load(open("timing_tables.json"))
s = open("timing-report-template.md").read()
for k in ("per_frame", "final_solve", "desktop", "python", "trade"):
    s = s.replace("{{table:%s}}" % k, T[k])
s = s.replace("{{init_m4}}", T["init"]["m4"]).replace("{{bw}}", T["text"][0]).replace("{{b32}}", T["text"][1])
assert "{{" not in s
open("timing-report-2026-12-14.md", "w").write(s)
print(len(s.splitlines()), "lines")
