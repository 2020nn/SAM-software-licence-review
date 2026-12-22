"""Summarise the generated data so a person can check the numbers look realistic.

This is a sanity check of the synthetic data, not the licence review itself.
Run:  python3 scripts/check_data.py
"""

import csv
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
AS_OF = date(2026, 12, 1)
UNUSED_DAYS = 90


def load(name):
    with open(DATA / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


emp = {e["employee_id"]: e for e in load("employees.csv")}
ents = {c["product_key"]: c for c in load("entitlements.csv")}
asg = load("assignments.csv")
usage = load("licence_server_usage.csv")

active = [e for e in emp.values() if e["status"] == "Active"]
leavers = [e for e in emp.values() if e["status"] == "Left"]

print("=== People ===")
print(f"Active staff: {len(active)}   Leavers (last 12 months): {len(leavers)}")
print("Active by employment type:", dict(Counter(e["employment_type"] for e in active)))
print("Leavers by employment type:", dict(Counter(e["employment_type"] for e in leavers)))
print("Leavers whose Microsoft account was only disabled:",
      sum(e["ms_account_status"] == "Disabled" for e in leavers))

print("\n=== Seats by product ===")
print(f"{'product':22s} {'mgmt':15s} {'bought':>6s} {'assigned':>8s} {'leaver':>6s} "
      f"{'unused90':>8s} {'unused%':>7s} {'AUD/yr':>10s}")
by_prod = defaultdict(list)
for a in asg:
    by_prod[a["product_key"]].append(a)
total_cost = 0
for key, c in ents.items():
    rows = by_prod.get(key, [])
    lv = [a for a in rows if emp[a["employee_id"]]["status"] == "Left"]
    act = [a for a in rows if emp[a["employee_id"]]["status"] == "Active"]
    unused = [a for a in act if not a["last_used_date"]
              or (AS_OF - date.fromisoformat(a["last_used_date"])).days > UNUSED_DAYS]
    pct = 100 * len(unused) / len(act) if act else 0
    total_cost += int(c["annual_cost_aud"])
    print(f"{key:22s} {c['management_method']:15s} {c['quantity_purchased']:>6s} {len(rows):>8d} "
          f"{len(lv):>6d} {len(unused):>8d} {pct:>6.0f}% {int(c['annual_cost_aud']):>10,d}")
print(f"Total estimated annual spend: AUD {total_cost:,d}")

print("\n=== Leaver seats by management method ===")
lv_by_mgmt = Counter(ents[a["product_key"]]["management_method"]
                     for a in asg if emp[a["employee_id"]]["status"] == "Left")
print(dict(lv_by_mgmt))

print("\n=== Overlaps held by active staff ===")
held = defaultdict(set)
for a in asg:
    if emp[a["employee_id"]]["status"] == "Active":
        held[a["employee_id"]].add(a["product_key"])
pairs = [
    ("Bundle", "ADOBE_CC_ALLAPPS", "ACROBAT_PRO"),
    ("Bundle", "AEC_COLLECTION", "AUTOCAD"),
    ("Bundle", "M365_E5", "POWERBI_PRO"),
    ("Function", "BLUEBEAM_REVU", "ACROBAT_PRO"),
    ("Function", "ADOBE_CC_ALLAPPS", "CANVA_TEAMS"),
    ("Function", "TABLEAU_*", "POWERBI_PRO"),
    ("Partial", "12D_MODEL", "AEC_COLLECTION"),
    ("Partial", "SKETCHUP_PRO", "AEC_COLLECTION"),
]
for kind, a, b in pairs:
    def has(s, k):
        return any(x.startswith("TABLEAU") for x in s) if k == "TABLEAU_*" else k in s
    n = sum(1 for s in held.values() if has(s, a) and has(s, b))
    base = sum(1 for s in held.values() if has(s, a))
    print(f"{kind:9s} {a:18s} + {b:15s}: {n:4d} people (of {base} holding {a})")

print("\n=== Tier over-assignment (active staff) ===")
for key, low in [("AEC_COLLECTION", "autocad_only"), ("TABLEAU_CREATOR", "view_only"),
                 ("ARCGIS_CREATOR", "view_only"), ("SERVICENOW_FULFILLER", "request_only")]:
    act = [a for a in by_prod[key] if emp[a["employee_id"]]["status"] == "Active"]
    n = sum(a["usage_detail"] == low for a in act)
    print(f"{key:22s} {low:13s}: {n:4d} of {len(act)}")
non_perm_e5 = sum(1 for eid, s in held.items()
                  if "M365_E5" in s and emp[eid]["employment_type"] != "Permanent")
print(f"Contractors/casuals holding E5 instead of E3: {non_perm_e5}")

print("\n=== 12d network licence ===")
peaks = [int(u["peak_concurrent_users"]) for u in usage]
print(f"Seats owned: {usage[0]['seats_owned']}   Peak concurrent over {len(peaks)} working days: "
      f"max {max(peaks)}, average {sum(peaks)/len(peaks):.1f}")
