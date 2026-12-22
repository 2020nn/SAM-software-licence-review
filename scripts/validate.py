"""Automated checks on the inputs and on the analysis output.

Each check prints PASS or FAIL with a count of problem rows. These checks test that the
numbers are internally consistent and that each finding obeys its rule. They cannot show
that the rules themselves are right; that needs human review.

Run after analyse.py:  python3 scripts/validate.py
"""

import csv
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AS_OF = date(2026, 12, 1)
UNUSED_DAYS = 90
BUNDLES = {"ACROBAT_PRO": "ADOBE_CC_ALLAPPS", "AUTOCAD": "AEC_COLLECTION", "POWERBI_PRO": "M365_E5"}
FUNCTIONAL = [("BLUEBEAM_REVU", "ACROBAT_PRO"), ("ADOBE_CC_ALLAPPS", "CANVA_TEAMS"),
              ("TABLEAU_CREATOR", "POWERBI_PRO"), ("TABLEAU_EXPLORER", "POWERBI_PRO"),
              ("TABLEAU_VIEWER", "POWERBI_PRO")]


def load(folder, name):
    with open(ROOT / folder / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


emp = {e["employee_id"]: e for e in load("data", "employees.csv")}
ent = {c["product_key"]: c for c in load("data", "entitlements.csv")}
asg = {a["assignment_id"]: a for a in load("data", "assignments.csv")}
cls = load("output", "classified_assignments.csv")
elp = load("output", "elp_by_product.csv")
branch = load("output", "value_by_cost_code.csv")

results = []


def check(name, bad_rows):
    results.append((name, len(bad_rows)))
    status = "PASS" if not bad_rows else "FAIL"
    print(f"[{status}] {name}" + ("" if not bad_rows else f"  ({len(bad_rows)} rows, e.g. {bad_rows[:3]})"))


def d(s):
    return date.fromisoformat(s) if s else None


print("--- Input data ---")
check("Every assignment points to a known employee",
      [a["assignment_id"] for a in asg.values() if a["employee_id"] not in emp])
check("Every assignment points to a known product",
      [a["assignment_id"] for a in asg.values() if a["product_key"] not in ent])
check("Assignment IDs are unique", [k for k, n in Counter(
      a["assignment_id"] for a in load("data", "assignments.csv")).items() if n > 1])
check("No last-used date after the review date",
      [a["assignment_id"] for a in asg.values() if a["last_used_date"] and d(a["last_used_date"]) > AS_OF])
check("Leavers did not use a licence after leaving",
      [a["assignment_id"] for a in asg.values() if emp[a["employee_id"]]["end_date"]
       and a["last_used_date"] and d(a["last_used_date"]) > d(emp[a["employee_id"]]["end_date"])])
check("No licence assigned before the person started",
      [a["assignment_id"] for a in asg.values() if d(a["assigned_date"]) < d(emp[a["employee_id"]]["start_date"])])

print("\n--- Completeness: every licence classified exactly once ---")
ids = Counter(r["assignment_id"] for r in cls)
check("Every assignment appears in the output", [k for k in asg if k not in ids])
check("No assignment appears twice", [k for k, n in ids.items() if n > 1])

print("\n--- Each finding obeys its rule ---")
held = defaultdict(set)
for a in asg.values():
    if emp[a["employee_id"]]["status"] == "Active":
        held[a["employee_id"]].add(a["product_key"])

check("All leaver licences are classified as Leaver",
      [r["assignment_id"] for r in cls if r["employee_status"] == "Left" and not r["finding"].startswith("1")])
check("No active person is classified as Leaver",
      [r["assignment_id"] for r in cls if r["employee_status"] == "Active" and r["finding"].startswith("1")])
check("Bundle duplicates: the person also holds the bundle that includes it",
      [r["assignment_id"] for r in cls if r["finding"].startswith("2")
       and BUNDLES.get(r["product_key"]) not in held[r["employee_id"]]])
check("Functional overlaps: the person also holds a same-purpose tool",
      [r["assignment_id"] for r in cls if r["finding"] == "3 Functional overlap"
       and not any(r["product_key"] in pair and (set(pair) - {r["product_key"]}) <= held[r["employee_id"]]
                   for pair in FUNCTIONAL)])
pair_flags = Counter()
for r in cls:
    if r["finding"] == "3 Functional overlap":
        for pair in FUNCTIONAL:
            if r["product_key"] in pair:
                pair_flags[(r["employee_id"], pair)] += 1
check("Functional overlaps: at most one licence flagged per person per pair",
      [k for k, n in pair_flags.items() if n > 1])


def unused(a):
    last = d(a["last_used_date"])
    if last is None:  # never used: only counts once the seat is older than the window
        return (AS_OF - d(a["assigned_date"])).days > UNUSED_DAYS
    return (AS_OF - last).days > UNUSED_DAYS


check("Unused: last use over 90 days ago, or never used on a seat older than 90 days",
      [r["assignment_id"] for r in cls if r["finding"].startswith("4") and not unused(asg[r["assignment_id"]])])
check("OK: active, and used in the last 90 days or a seat newer than 90 days",
      [r["assignment_id"] for r in cls if r["finding"].startswith("6") and unused(asg[r["assignment_id"]])])

print("\n--- Money ---")
check("No negative values", [r["assignment_id"] for r in cls if int(r["annual_value_aud"]) < 0])
check("OK and partial-overlap rows carry no value",
      [r["assignment_id"] for r in cls if r["finding"].startswith(("6", "3 P")) and int(r["annual_value_aud"])])
total_cls = sum(int(r["annual_value_aud"]) for r in cls)
total_branch = sum(int(r["total_annual_value_aud"]) for r in branch)
check(f"Branch totals add up to the overall total (AUD {total_cls:,d})",
      [] if total_cls == total_branch else [f"{total_cls} vs {total_branch}"])
check("ELP purchased quantities match the contracts",
      [r["product_key"] for r in elp if int(r["purchased"]) != int(ent[r["product_key"]]["quantity_purchased"])])
check("ELP: recommended quantity is not below what is needed",
      [r["product_key"] for r in elp if int(r["recommended_at_renewal"]) < int(r["needed"])])

failed = sum(1 for _, n in results if n)
print(f"\n{len(results) - failed} of {len(results)} checks passed.")
sys.exit(1 if failed else 0)
