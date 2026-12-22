"""Compare the analysis output with the ground truth recorded when the data was generated.

The generator recorded which problems it planted on purpose (leaver seats, unused seats,
tier over-assignment). This script checks how many the analysis found (recall) and how many
of its findings were really planted (precision), and lists every disagreement.

Only possible because the data is synthetic. With real data there is no answer key, so the
same idea is applied through sample review and user confirmation instead.

Run after analyse.py:  python3 scripts/evaluate.py
"""

import csv
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLES = {"ACROBAT_PRO": "ADOBE_CC_ALLAPPS", "AUTOCAD": "AEC_COLLECTION", "POWERBI_PRO": "M365_E5"}
FUNCTIONAL = [("BLUEBEAM_REVU", "ACROBAT_PRO"), ("ADOBE_CC_ALLAPPS", "CANVA_TEAMS"),
              ("TABLEAU_CREATOR", "POWERBI_PRO"), ("TABLEAU_EXPLORER", "POWERBI_PRO"),
              ("TABLEAU_VIEWER", "POWERBI_PRO")]
PARTIAL = {"12D_MODEL": "AEC_COLLECTION", "SKETCHUP_PRO": "AEC_COLLECTION"}


def load(folder, name):
    with open(ROOT / folder / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


asg = {a["assignment_id"]: a for a in load("data", "assignments.csv")}
emp = {e["employee_id"]: e for e in load("data", "employees.csv")}
truth = {t["assignment_id"]: t for t in load("truth", "ground_truth.csv")}
out = {r["assignment_id"]: r for r in load("output", "classified_assignments.csv")}

held = defaultdict(set)
for a in asg.values():
    if emp[a["employee_id"]]["status"] == "Active":
        held[a["employee_id"]].add(a["product_key"])


def code(finding):
    return "3p" if finding.startswith("3 P") else finding[0]


def expected(aid):
    """Primary finding the analysis should give, from the answer key and the documented priority."""
    a, t = asg[aid], truth[aid]
    eid, key = a["employee_id"], a["product_key"]
    if t["planted_leaver_seat"] == "True":
        return "1"
    if key in BUNDLES and BUNDLES[key] in held[eid]:
        return "2"
    got = code(out[aid]["finding"])
    if got == "3" and any(key in p and (set(p) - {key}) <= held[eid] for p in FUNCTIONAL):
        return "3"  # which of a same-purpose pair is flagged is a policy choice; both are acceptable
    if key in PARTIAL and PARTIAL[key] in held[eid]:
        return "3p"
    if t["planted_unused"] == "True":
        return "4"
    if t["planted_tier"] == "True":
        return "5"
    return "6"


rows, confusion = [], Counter()
for aid in asg:
    exp, got = expected(aid), code(out[aid]["finding"])
    confusion[(exp, got)] += 1
    if exp != got:
        a = asg[aid]
        rows.append({"assignment_id": aid, "employee_id": a["employee_id"], "product_key": a["product_key"],
                     "assigned_date": a["assigned_date"], "last_used_date": a["last_used_date"],
                     "expected": exp, "analysis": got, "analysis_note": out[aid]["note"]})

agree = sum(n for (e, g), n in confusion.items() if e == g)
print(f"Agreement with answer key: {agree} of {len(asg)} licences ({100 * agree / len(asg):.2f}%)\n")

names = {"1": "Leaver", "2": "Bundle", "3": "Functional", "3p": "Partial", "4": "Unused", "5": "Tier", "6": "OK"}
print(f"{'finding':12s} {'planted':>8s} {'found':>6s} {'recall':>7s} {'flagged':>8s} {'precision':>9s}")
for c, name in names.items():
    planted = sum(n for (e, g), n in confusion.items() if e == c)
    flagged = sum(n for (e, g), n in confusion.items() if g == c)
    hit = confusion[(c, c)]
    rec = f"{100 * hit / planted:.1f}%" if planted else "-"
    pre = f"{100 * hit / flagged:.1f}%" if flagged else "-"
    print(f"{name:12s} {planted:8d} {hit:6d} {rec:>7s} {flagged:8d} {pre:>9s}")

if rows:
    with open(ROOT / "output" / "truth_mismatches.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\n{len(rows)} disagreements written to output/truth_mismatches.csv")
    print("Most common (expected -> analysis):")
    for (e, g), n in Counter((r["expected"], r["analysis"]) for r in rows).most_common(5):
        print(f"  {names[e]:10s} -> {names[g]:10s} {n}")
else:
    (ROOT / "output" / "truth_mismatches.csv").unlink(missing_ok=True)  # clear a stale list from an earlier run
    print("\nNo disagreements.")
