"""Reconcile entitlements, assignments, usage and HR data, and classify every licence.

Each licence assignment gets exactly one primary finding, in this order:
  1 Leaver  2 Bundle duplicate  3 Functional overlap (or partial overlap, review only)
  4 Unused 90+ days (never used counts only once the seat is over 90 days old)
  5 Tier over-assignment  6 OK
so that no licence is counted twice.

"Annual value" is the yearly cost that can be recovered by reassigning the seat or
reducing the quantity at renewal. Annual subscriptions are usually not refundable mid-term.

Run:  python3 scripts/analyse.py
Output: CSV files in output/
"""

import csv
import math
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA, OUT = ROOT / "data", ROOT / "output"
AS_OF = date(2026, 12, 1)
UNUSED_DAYS = 90
RENEWAL_BUFFER = 0.05          # spare seats kept for new starters
D12_BUFFER_SEATS = 2           # spare network seats above observed peak

BUNDLES = [  # (holder of, makes redundant)
    ("ADOBE_CC_ALLAPPS", "ACROBAT_PRO"),
    ("AEC_COLLECTION", "AUTOCAD"),
    ("M365_E5", "POWERBI_PRO"),
]
FUNCTIONAL = [  # same purpose; flag the less recently used one
    ("BLUEBEAM_REVU", "ACROBAT_PRO"),
    ("ADOBE_CC_ALLAPPS", "CANVA_TEAMS"),
    ("TABLEAU_CREATOR", "POWERBI_PRO"),
    ("TABLEAU_EXPLORER", "POWERBI_PRO"),
    ("TABLEAU_VIEWER", "POWERBI_PRO"),
]
PARTIAL = [  # possibly different purpose; review only, no value counted
    ("12D_MODEL", "AEC_COLLECTION"),
    ("SKETCHUP_PRO", "AEC_COLLECTION"),
]
TIER = {  # product: (usage_detail that signals over-assignment, product to move to or None to remove)
    "AEC_COLLECTION": ("autocad_only", "AUTOCAD"),
    "TABLEAU_CREATOR": ("view_only", "TABLEAU_VIEWER"),
    "ARCGIS_CREATOR": ("view_only", "ARCGIS_VIEWER"),
    "SERVICENOW_FULFILLER": ("request_only", None),
}
LABELS = {
    1: "1 Leaver still holds licence",
    2: "2 Bundle duplicate",
    3: "3 Functional overlap",
    "3p": "3 Partial overlap (review)",
    4: "4 Unused 90+ days",
    5: "5 Tier over-assignment",
    6: "6 OK",
}


def load(name):
    with open(DATA / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write(name, rows):
    OUT.mkdir(exist_ok=True)
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def days_since(d):
    return None if not d else (AS_OF - date.fromisoformat(d)).days


emp = {e["employee_id"]: e for e in load("employees.csv")}
ent = {c["product_key"]: c for c in load("entitlements.csv")}
asg = load("assignments.csv")
server = load("licence_server_usage.csv")
price = {k: int(c["unit_price_aud_per_year"]) for k, c in ent.items()}

# What each active person holds, and when they last used it
holding = defaultdict(dict)
for a in asg:
    if emp[a["employee_id"]]["status"] == "Active":
        holding[a["employee_id"]][a["product_key"]] = a["last_used_date"]


def flag_less_used(held, x, y):
    """Of two products, return the one used less recently (never used counts as oldest)."""
    dx, dy = days_since(held[x]), days_since(held[y])
    dx = 10**6 if dx is None else dx
    dy = 10**6 if dy is None else dy
    if dx == dy:
        return x if price[x] < price[y] else y
    return x if dx > dy else y


# Decide overlap flags per person first, so each pair flags exactly one licence
overlap_flag = {}  # (employee_id, product) -> (category, note)
for eid, held in holding.items():
    for big, small in BUNDLES:
        if big in held and small in held:
            overlap_flag.setdefault((eid, small), (2, f"Included in {big}"))
    for x, y in FUNCTIONAL:
        if x in held and y in held:
            target = flag_less_used(held, x, y)
            other = y if target == x else x
            if (eid, target) not in overlap_flag and (eid, other) not in overlap_flag:
                overlap_flag[(eid, target)] = (3, f"Same purpose as {other}; used less recently")
    for x, y in PARTIAL:
        if x in held and y in held and (eid, x) not in overlap_flag:
            overlap_flag[(eid, x)] = ("3p", f"May overlap with {y}; confirm with manager")

classified = []
for a in asg:
    e, key = emp[a["employee_id"]], a["product_key"]
    mgmt = ent[key]["management_method"]
    category, note, value, action = 6, "", 0, "None"
    since = days_since(a["last_used_date"])

    if e["status"] == "Left":
        category = 1
        note = f"Left {e['end_date']}"
        if mgmt == "licence_server":
            value, action = 0, "Remove from licence server user list"
        else:
            value = price[key]
            action = ("Remove licence from disabled account" if mgmt == "integrated"
                      else "Remove in vendor console; reassign to a new starter")
    elif (a["employee_id"], key) in overlap_flag:
        category, note = overlap_flag[(a["employee_id"], key)]
        if category == "3p":
            action = "Confirm need with manager"
        else:
            value = price[key]
            action = "Remove" if category == 2 else "Confirm with manager, keep one tool"
    elif (since is None and days_since(a["assigned_date"]) > UNUSED_DAYS) or (since or 0) > UNUSED_DAYS:
        category = 4
        note = "Never used" if since is None else f"Last used {since} days ago"
        value, action = price[key], "Confirm with user, then reclaim"
    elif key in TIER and a["usage_detail"] == TIER[key][0]:
        category = 5
        to = TIER[key][1]
        note = f"Usage: {a['usage_detail']}"
        value = price[key] - (price[to] if to else 0)
        action = f"Move to {to}" if to else "Remove (requesting needs no licence)"
    elif key == "M365_E5" and e["employment_type"] != "Permanent":
        category = 5
        note = f"{e['employment_type']} staff on E5"
        value, action = price["M365_E5"] - price["M365_E3"], "Move to E3"

    if key == "12D_MODEL" and category != 1:
        value = 0  # network seats are sized from concurrent use, not per person

    classified.append({
        "assignment_id": a["assignment_id"],
        "employee_id": a["employee_id"],
        "employee_status": e["status"],
        "employment_type": e["employment_type"],
        "cost_code": e["cost_code"],
        "branch_name": e["branch_name"],
        "manager_id": e["manager_id"],
        "product_key": key,
        "management_method": mgmt,
        "last_used_date": a["last_used_date"],
        "finding": LABELS[category],
        "note": note,
        "recommended_action": action,
        "annual_value_aud": value,
    })

write("classified_assignments.csv", classified)

# ELP and renewal recommendation per product
peak = max(int(u["peak_concurrent_users"]) for u in server)
elp = []
for key, c in ent.items():
    rows = [r for r in classified if r["product_key"] == key]
    bought = int(c["quantity_purchased"])
    reclaim = [r for r in rows if r["finding"].startswith(("1", "2", "3 F", "4"))]
    tier_out = [r for r in rows if r["finding"].startswith("5")]
    tier_in = sum(1 for r in classified if r["finding"].startswith("5")
                  and r["recommended_action"] == f"Move to {key}")
    if key == "12D_MODEL":
        needed = peak + D12_BUFFER_SEATS
        recommended = needed
        basis = f"Peak concurrent {peak} + {D12_BUFFER_SEATS} spare"
    else:
        needed = len(rows) - len(reclaim) - len(tier_out) + tier_in
        recommended = math.ceil(needed * (1 + RENEWAL_BUFFER))
        basis = f"Needed + {int(RENEWAL_BUFFER * 100)}% for new starters"
    elp.append({
        "product_key": key,
        "vendor": c["vendor"],
        "management_method": c["management_method"],
        "purchased": bought,
        "assigned": len(rows),
        "reclaimable": len(reclaim),
        "moved_out_by_tier": len(tier_out),
        "moved_in_by_tier": tier_in,
        "needed": needed,
        "elp_surplus": bought - needed,
        "recommended_at_renewal": recommended,
        "basis": basis,
        "unit_price_aud": price[key],
        "current_annual_cost_aud": bought * price[key],
        "recommended_annual_cost_aud": recommended * price[key],
        "annual_difference_aud": (bought - recommended) * price[key],
        "renewal_date": c["term_end"],
    })
write("elp_by_product.csv", elp)

# Value by cost code (branch) and finding
by_branch = defaultdict(lambda: defaultdict(int))
for r in classified:
    if r["annual_value_aud"]:
        by_branch[(r["cost_code"], r["branch_name"])][r["finding"]] += r["annual_value_aud"]
branch_rows = []
for (cc, name), vals in sorted(by_branch.items(), key=lambda kv: -sum(kv[1].values())):
    row = {"cost_code": cc, "branch_name": name}
    for label in LABELS.values():
        if label not in (LABELS[6], LABELS["3p"]):
            row[label] = vals.get(label, 0)
    row["total_annual_value_aud"] = sum(vals.values())
    branch_rows.append(row)
write("value_by_cost_code.csv", branch_rows)

# Console summary
print("=== Findings (each licence counted once) ===")
summary = defaultdict(lambda: [0, 0])
for r in classified:
    summary[r["finding"]][0] += 1
    summary[r["finding"]][1] += r["annual_value_aud"]
for label in LABELS.values():
    n, v = summary.get(label, [0, 0])
    print(f"{label:34s} {n:5d} licences   AUD {v:>10,d}")
total = sum(v for n, v in summary.values())
print(f"{'Total recoverable annual value':34s} {'':5s}            AUD {total:>10,d}")

print("\n=== Leaver licences by management method ===")
lv = defaultdict(lambda: [0, 0])
for r in classified:
    if r["finding"].startswith("1"):
        lv[r["management_method"]][0] += 1
        lv[r["management_method"]][1] += r["annual_value_aud"]
for m, (n, v) in lv.items():
    print(f"{m:16s} {n:4d} licences   AUD {v:>9,d}")

print("\n=== Renewal recommendation (largest differences) ===")
for r in sorted(elp, key=lambda r: -r["annual_difference_aud"])[:10]:
    print(f"{r['product_key']:22s} bought {r['purchased']:5d} -> recommend {r['recommended_at_renewal']:5d}"
          f"   AUD {r['annual_difference_aud']:>9,d}   renews {r['renewal_date']}")

print("\n=== Top 5 branches by recoverable value ===")
for r in branch_rows[:5]:
    print(f"{r['cost_code']} {r['branch_name']:38s} AUD {r['total_annual_value_aud']:>9,d}")
