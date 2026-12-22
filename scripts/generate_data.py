"""Generate a synthetic dataset for a pre-renewal software licence review.

Everything produced here is fictional: the agency, its people, contracts and prices.
Prices are rough AUD estimates for illustration only, not vendor quotes.

Run:  python3 scripts/generate_data.py
Output: CSV files in data/
"""

import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

# ---------------------------------------------------------------------------
# Parameters (change these, then re-run)
# ---------------------------------------------------------------------------

SEED = 20261201
AS_OF = date(2026, 12, 1)
AGENCY = "Meridian State Infrastructure Agency (fictional)"
EMAIL_DOMAIN = "agency.example"

EMPLOYMENT_MIX_ACTIVE = {"Permanent": 0.80, "Contract": 0.12, "Casual": 0.08}
EMPLOYMENT_MIX_LEAVERS = {"Permanent": 0.55, "Contract": 0.30, "Casual": 0.15}
LEAVER_RATE = 0.12                   # leavers in the last 12 months, relative to active headcount
MS_ACCOUNT_DISABLED_NOT_DELETED = 0.02  # share of leavers whose Microsoft account was only disabled
NON_PERMANENT_GIVEN_E5 = 0.10        # contractors/casuals wrongly given E5 instead of E3
UNUSED_DAYS = 90

UNUSED_RATE_DEFAULT = (0.15, 0.25)   # random per product within this range
UNUSED_RATE_OVERRIDE = {"VISIO_P2": 0.35, "PROJECT_P3": 0.35,
                        "M365_E5": 0.01, "M365_E3": 0.01, "M365_F3": 0.01}  # base licences: long leave only
LEAVER_RETENTION_VENDOR_CONSOLE = (0.35, 0.50)  # share of leavers' seats still assigned
LEAVER_RETENTION_LICENCE_SERVER = 0.50

# Tier over-assignment, recorded in assignments.usage_detail
TIER_RULES = {
    "AEC_COLLECTION": ("autocad_only", 0.30, "multi_product"),
    "TABLEAU_CREATOR": ("view_only", 0.40, "publishes_content"),
    "ARCGIS_CREATOR": ("view_only", 0.25, "edits_content"),
    "SERVICENOW_FULFILLER": ("request_only", 0.10, "works_tickets"),
}
SERVICENOW_NON_ICT_FULFILLERS = 12   # requesters outside ICT wrongly given fulfiller seats

# Overlap: if a user holds A, add B with this probability.
# Rates are on top of the base shares above, so they are set lower than the target overlap.
OVERLAP_RULES = [
    ("ADOBE_CC_ALLAPPS", "ACROBAT_PRO", 0.30),     # bundle containment
    ("AEC_COLLECTION", "AUTOCAD", 0.06),           # bundle containment
    ("BLUEBEAM_REVU", "ACROBAT_PRO", 0.12),        # functional overlap
    ("ADOBE_CC_ALLAPPS", "CANVA_TEAMS", 0.30),     # functional overlap (comms branches only)
    ("TABLEAU_ANY", "POWERBI_PRO", 0.10),          # functional overlap
    ("12D_MODEL", "AEC_COLLECTION", 0.00),         # base share already gives ~30%         # partial overlap
    ("SKETCHUP_PRO", "AEC_COLLECTION", 0.25),      # partial overlap
]
COMMS_BRANCHES = {"CC-1101", "CC-1102", "CC-1002"}

SPARE_SEATS = (0.00, 0.08)           # purchased = assigned * (1 + spare)
D12_SEATS = 20
D12_PEAK_RANGE = (11, 13)
# Procurement: IT raises the purchase order, Finance pays.
# Each vendor invoices Finance directly every month (no reseller).

# ---------------------------------------------------------------------------
# Organisation: 12 divisions, 36 branches, one cost code per branch
# ---------------------------------------------------------------------------

DIVISIONS = {
    "01": "Office of the Director-General",
    "02": "Finance",
    "03": "People and Culture",
    "04": "Procurement and Contracts",
    "05": "Legal, Risk and Audit",
    "06": "Digital and ICT",
    "07": "Infrastructure Delivery",
    "08": "Planning and Land Use",
    "09": "Asset Maintenance",
    "10": "Customer and Community",
    "11": "Communications and Media",
    "12": "Data, Insights and Strategy",
}

BRANCHES = [  # (cost code, branch name, active headcount)
    ("CC-0101", "Office of the Director-General", 15),
    ("CC-0102", "Ministerial and Cabinet Services", 25),
    ("CC-0201", "Financial Accounting", 50),
    ("CC-0202", "Management Accounting and Budget", 45),
    ("CC-0203", "Payroll and Accounts Payable", 45),
    ("CC-0301", "HR Operations", 45),
    ("CC-0302", "Workforce Relations and Safety", 35),
    ("CC-0303", "Learning and Capability", 30),
    ("CC-0401", "Strategic Procurement", 40),
    ("CC-0402", "Contract Management", 30),
    ("CC-0501", "Legal Services", 35),
    ("CC-0502", "Risk and Compliance", 25),
    ("CC-0503", "Internal Audit", 20),
    ("CC-0601", "Service Desk and End User Computing", 80),
    ("CC-0602", "Infrastructure and Cloud", 60),
    ("CC-0603", "Applications and Development", 70),
    ("CC-0604", "Cyber Security", 25),
    ("CC-0605", "ICT Governance and Asset Management", 25),
    ("CC-0701", "Roads", 160),
    ("CC-0702", "Bridges and Structures", 110),
    ("CC-0703", "Water and Drainage", 90),
    ("CC-0704", "Project Management Office", 60),
    ("CC-0801", "Strategic Planning", 80),
    ("CC-0802", "Development Assessment", 110),
    ("CC-0803", "Spatial and GIS", 70),
    ("CC-0901", "North Region Operations", 90),
    ("CC-0902", "South Region Operations", 90),
    ("CC-0903", "Asset Planning and Systems", 70),
    ("CC-1001", "Contact Centre", 100),
    ("CC-1002", "Community Engagement", 50),
    ("CC-1003", "Complaints and Feedback", 30),
    ("CC-1101", "Media and Campaigns", 35),
    ("CC-1102", "Digital Content and Design", 25),
    ("CC-1201", "Data and Analytics", 60),
    ("CC-1202", "Corporate Strategy and Performance", 40),
    ("CC-1203", "Research and Evaluation", 30),
]
FIELD_BRANCHES = {"CC-0901", "CC-0902"}   # field crews get Microsoft 365 F3
ICT_BRANCHES = {"CC-0601", "CC-0602", "CC-0603", "CC-0604", "CC-0605"}

# ---------------------------------------------------------------------------
# Products: key -> (vendor, product, edition, metric, management, est. AUD per seat per year, renewal)
# management: integrated = removed automatically when the account is deleted
#             vendor_console = assigned and removed by hand in the vendor's admin portal
#             licence_server = network licence shared from a server (concurrent seats)
# ---------------------------------------------------------------------------

PRODUCTS = {
    "M365_E5": ("Microsoft", "Microsoft 365", "E5", "Named user", "integrated", 1050, "2027-07-01"),
    "M365_E3": ("Microsoft", "Microsoft 365", "E3", "Named user", "integrated", 670, "2027-07-01"),
    "M365_F3": ("Microsoft", "Microsoft 365", "F3", "Named user", "integrated", 150, "2027-07-01"),
    "POWERBI_PRO": ("Microsoft", "Power BI Pro", "Pro", "Named user", "integrated", 250, "2027-07-01"),
    "VISIO_P2": ("Microsoft", "Visio", "Plan 2", "Named user", "integrated", 280, "2027-07-01"),
    "PROJECT_P3": ("Microsoft", "Project", "Plan 3", "Named user", "integrated", 550, "2027-07-01"),
    "ACROBAT_PRO": ("Adobe", "Acrobat", "Pro", "Named user", "vendor_console", 420, "2027-03-01"),
    "ADOBE_CC_ALLAPPS": ("Adobe", "Creative Cloud", "All Apps", "Named user", "vendor_console", 1650, "2027-03-01"),
    "CANVA_TEAMS": ("Canva", "Canva", "Teams", "Per person", "vendor_console", 180, "2027-05-01"),
    "BLUEBEAM_REVU": ("Bluebeam", "Revu", "Core", "Named user", "vendor_console", 470, "2027-04-01"),
    "DOCUSIGN": ("DocuSign", "eSignature", "Business Pro", "Named user (sender)", "vendor_console", 720, "2027-06-01"),
    "AUTOCAD": ("Autodesk", "AutoCAD", "Standard", "Named user", "vendor_console", 3100, "2027-03-15"),
    "AEC_COLLECTION": ("Autodesk", "AEC Collection", "Standard", "Named user", "vendor_console", 5600, "2027-03-15"),
    "SKETCHUP_PRO": ("Trimble", "SketchUp", "Pro", "Named user", "vendor_console", 540, "2027-08-01"),
    "12D_MODEL": ("12d Solutions", "12d Model", "Network", "Concurrent (network dongle)", "licence_server", 6000, "2027-09-01"),
    "ARCGIS_CREATOR": ("Esri", "ArcGIS", "Creator", "Named user", "vendor_console", 1070, "2027-06-30"),
    "ARCGIS_VIEWER": ("Esri", "ArcGIS", "Viewer", "Named user", "vendor_console", 150, "2027-06-30"),
    "TABLEAU_CREATOR": ("Salesforce", "Tableau", "Creator", "Named user", "vendor_console", 1380, "2027-02-01"),
    "TABLEAU_EXPLORER": ("Salesforce", "Tableau", "Explorer", "Named user", "vendor_console", 770, "2027-02-01"),
    "TABLEAU_VIEWER": ("Salesforce", "Tableau", "Viewer", "Named user", "vendor_console", 280, "2027-02-01"),
    "SALESFORCE_SERVICE": ("Salesforce", "Service Cloud", "Enterprise", "Named user", "vendor_console", 3000, "2027-10-01"),
    "SERVICENOW_FULFILLER": ("ServiceNow", "ITSM", "Fulfiller", "Named user (fulfiller)", "integrated", 1800, "2027-11-01"),
    "GITHUB_ENTERPRISE": ("GitHub", "GitHub", "Enterprise Cloud", "Named user", "integrated", 390, "2027-01-15"),
    "JETBRAINS_APP": ("JetBrains", "All Products Pack", "Organisation", "Named user", "vendor_console", 1200, "2027-05-15"),
}

# Share of a branch's staff holding each specialist product
SHARES = {
    "ACROBAT_PRO": {"CC-0501": .6, "CC-0502": .4, "CC-0503": .4, "CC-0401": .5, "CC-0402": .5,
                    "CC-0101": .5, "CC-0102": .5, "CC-0801": .5, "CC-0802": .5, "CC-0704": .3,
                    "_default": .12},
    "DOCUSIGN": {"CC-0401": .4, "CC-0402": .4, "CC-0501": .3, "CC-0301": .2, "CC-0101": .2},
    "ADOBE_CC_ALLAPPS": {"CC-1102": .8, "CC-1101": .3, "CC-1002": .1},
    "CANVA_TEAMS": {"CC-1101": .3, "CC-1102": .2, "CC-1002": .3, "CC-0303": .2},
    "BLUEBEAM_REVU": {"CC-0701": .45, "CC-0702": .45, "CC-0703": .45, "CC-0704": .2,
                      "CC-0802": .3, "CC-0801": .15, "CC-0903": .2},
    "AUTOCAD": {"CC-0701": .15, "CC-0702": .15, "CC-0703": .15, "CC-0801": .1, "CC-0802": .1,
                "CC-0803": .05, "CC-0903": .1},
    "AEC_COLLECTION": {"CC-0701": .3, "CC-0702": .3, "CC-0703": .3, "CC-0704": .05, "CC-0803": .05},
    "SKETCHUP_PRO": {"CC-0801": .25, "CC-0802": .1, "CC-0702": .1, "CC-1102": .1},
    "12D_MODEL": {"CC-0701": .15, "CC-0703": .15, "CC-0702": .03},
    "ARCGIS_CREATOR": {"CC-0803": .7, "CC-0801": .2, "CC-0903": .15, "CC-1201": .1},
    "ARCGIS_VIEWER": {"CC-0802": .4, "CC-0901": .2, "CC-0902": .2, "CC-0903": .4, "CC-0801": .3,
                      "CC-1002": .1},
    "TABLEAU_CREATOR": {"CC-1201": .4, "CC-1202": .15, "CC-0202": .1},
    "TABLEAU_EXPLORER": {"CC-1201": .2, "CC-1202": .2, "CC-1203": .2},
    "TABLEAU_VIEWER": {"CC-0101": .3, "CC-0202": .2, "CC-0704": .2, "CC-1202": .3},
    "POWERBI_PRO": {"CC-0202": .3, "CC-0201": .15, "CC-1201": .3, "CC-1202": .2, "CC-0402": .2,
                    "CC-0704": .15, "CC-0605": .2},
    "VISIO_P2": {"CC-0602": .5, "CC-0603": .3, "CC-0605": .4, "CC-0601": .1, "CC-0704": .2,
                 "CC-0502": .2},
    "PROJECT_P3": {"CC-0704": .7, "CC-0701": .1, "CC-0702": .1, "CC-0703": .1, "CC-0603": .2,
                   "CC-0605": .1, "CC-0903": .1},
    "SALESFORCE_SERVICE": {"CC-1001": .95, "CC-1003": .9, "CC-1002": .4},
    "SERVICENOW_FULFILLER": {"CC-0601": 1.0, "CC-0602": .9, "CC-0603": .6, "CC-0604": .8, "CC-0605": .9},
    "GITHUB_ENTERPRISE": {"CC-0603": .9, "CC-0602": .4, "CC-1201": .3, "CC-0604": .3},
    "JETBRAINS_APP": {"CC-0603": .6, "CC-1201": .2},
}

FIRST_NAMES = """Olivia Liam Charlotte Noah Amelia Jack Isla William Mia Oliver Ava Leo Grace Thomas
Chloe Lucas Ruby Henry Sophie James Zoe Ethan Emily Lachlan Hannah Samuel Ella Daniel Matilda Joshua
Priya Arjun Mei Wei Hiroshi Yuki Minh Linh Fatima Omar Aisha Ali Maria Jose Sofia Mateo Ngozi Kwame
Ananya Rohan Ji-woo Seo-yeon Min-jun Tama Aroha Siosaia Lani Dimitri Eleni Marco Giulia""".split()
LAST_NAMES = """Smith Jones Williams Brown Wilson Taylor Johnson White Martin Anderson Thompson Nguyen
Thomas Walker Harris Lee Ryan Robinson Kelly King Davis Wright Evans Roberts Green Hall Wood Jackson
Clarke Patel Singh Chen Wang Li Zhang Tran Pham Kim Park Choi Yamamoto Tanaka Ahmed Hassan Khan Garcia
Rossi Russo Papadopoulos Kowalski Murphy OBrien Walsh Okafor Mensah Fifita Ngata Fernando Silva""".split()

FIELD_TITLES = ["Field Officer", "Maintenance Technician", "Crew Leader", "Plant Operator"]
OFFICE_TITLES = ["Officer", "Senior Officer", "Advisor", "Senior Advisor", "Coordinator",
                 "Analyst", "Team Leader", "Manager"]

# ---------------------------------------------------------------------------

rng = random.Random(SEED)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TRUTH_DIR = Path(__file__).resolve().parent.parent / "truth"


def pick_weighted(weights):
    r = rng.random()
    acc = 0.0
    for key, w in weights.items():
        acc += w
        if r <= acc:
            return key
    return list(weights)[-1]


def rand_date(start, end):
    if end <= start:
        return start
    return start + timedelta(days=rng.randint(0, (end - start).days))


def share_for(product, cost_code):
    table = SHARES.get(product, {})
    return table.get(cost_code, table.get("_default", 0.0))


def make_employees():
    employees = []
    used_emails = set()
    n = 0

    def new_person(cost_code, branch_name, status, emp_type):
        nonlocal n
        n += 1
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        email = f"{first}.{last}".lower().replace("'", "")
        suffix = 2
        base = email
        while email in used_emails:
            email = f"{base}{suffix}"
            suffix += 1
        used_emails.add(email)
        start = rand_date(date(2008, 1, 1), AS_OF - timedelta(days=30))
        end = ""
        ms_status = "Active"
        if status == "Left":
            end_d = rand_date(AS_OF - timedelta(days=365), AS_OF - timedelta(days=7))
            start = rand_date(date(2010, 1, 1), end_d - timedelta(days=120))
            end = end_d.isoformat()
            ms_status = "Disabled" if rng.random() < MS_ACCOUNT_DISABLED_NOT_DELETED else "Deleted"
        title = rng.choice(FIELD_TITLES if cost_code in FIELD_BRANCHES else OFFICE_TITLES)
        div = cost_code[3:5]
        return {
            "employee_id": f"E{n:05d}",
            "first_name": first,
            "last_name": last,
            "email": f"{email}@{EMAIL_DOMAIN}",
            "division_code": div,
            "division_name": DIVISIONS[div],
            "cost_code": cost_code,
            "branch_name": branch_name,
            "job_title": title,
            "employment_type": emp_type,
            "start_date": start.isoformat(),
            "end_date": end,
            "status": status,
            "ms_account_status": ms_status,
        }

    for cost_code, branch_name, headcount in BRANCHES:
        for _ in range(headcount):
            employees.append(new_person(cost_code, branch_name, "Active",
                                        pick_weighted(EMPLOYMENT_MIX_ACTIVE)))
        for _ in range(round(headcount * LEAVER_RATE)):
            employees.append(new_person(cost_code, branch_name, "Left",
                                        pick_weighted(EMPLOYMENT_MIX_LEAVERS)))

    # managers: first "Manager"/"Team Leader" in branch, else first person
    by_branch = {}
    for e in employees:
        by_branch.setdefault(e["cost_code"], []).append(e)
    for staff in by_branch.values():
        active = [e for e in staff if e["status"] == "Active"]
        mgr = next((e for e in active if e["job_title"] == "Manager"), active[0])
        mgr["job_title"] = "Manager"
        for e in staff:
            e["manager_id"] = "" if e is mgr else mgr["employee_id"]
    return employees


def make_assignments(employees):
    unused_rate = {p: UNUSED_RATE_OVERRIDE.get(p, rng.uniform(*UNUSED_RATE_DEFAULT)) for p in PRODUCTS}
    retention = {p: rng.uniform(*LEAVER_RETENTION_VENDOR_CONSOLE) for p in PRODUCTS}

    holdings = {}  # employee_id -> set(products) before leaver clean-up
    for e in employees:
        held = set()
        if e["cost_code"] in FIELD_BRANCHES:
            held.add("M365_F3")
        elif e["employment_type"] == "Permanent":
            held.add("M365_E5")
        else:
            if rng.random() < NON_PERMANENT_GIVEN_E5:
                held.add("M365_E5")
                e["_e5_planted"] = True
            else:
                held.add("M365_E3")
        for product in SHARES:
            if rng.random() < share_for(product, e["cost_code"]):
                held.add(product)
        holdings[e["employee_id"]] = held

    # requesters outside ICT wrongly holding ServiceNow fulfiller seats
    non_ict_active = [e for e in employees if e["status"] == "Active" and e["cost_code"] not in ICT_BRANCHES]
    for e in rng.sample(non_ict_active, SERVICENOW_NON_ICT_FULFILLERS):
        holdings[e["employee_id"]].add("SERVICENOW_FULFILLER")
        e["_forced_request_only"] = True

    # overlaps (applied to everyone; leaver clean-up happens afterwards)
    for e in employees:
        held = holdings[e["employee_id"]]
        for a, b, p in OVERLAP_RULES:
            has_a = any(x.startswith("TABLEAU") for x in held) if a == "TABLEAU_ANY" else a in held
            if a == "ADOBE_CC_ALLAPPS" and b == "CANVA_TEAMS" and e["cost_code"] not in COMMS_BRANCHES:
                continue
            if has_a and b not in held and rng.random() < p:
                held.add(b)

    rows = []
    n = 0
    for e in employees:
        start = date.fromisoformat(e["start_date"])
        end = date.fromisoformat(e["end_date"]) if e["end_date"] else None
        for product in sorted(holdings[e["employee_id"]]):
            management = PRODUCTS[product][4]
            if end:  # leaver: is the seat still assigned today?
                if management == "integrated":
                    keep = e["ms_account_status"] == "Disabled"
                elif management == "licence_server":
                    keep = rng.random() < LEAVER_RETENTION_LICENCE_SERVER
                else:
                    keep = rng.random() < retention[product]
                if not keep:
                    continue
            assign_from = max(start, date(2021, 1, 1))
            assign_to = (end or AS_OF) - timedelta(days=1)
            assigned = rand_date(assign_from, assign_to)
            planted_unused = False
            if end:
                last_used = rand_date(max(assigned, end - timedelta(days=60)), end)
            elif (rng.random() < unused_rate[product]
                  and assign_from <= AS_OF - timedelta(days=UNUSED_DAYS + 30)):
                # only plant "unused" where the seat can be older than the 90-day window
                planted_unused = True
                assigned = rand_date(assign_from, AS_OF - timedelta(days=UNUSED_DAYS + 30))
                if rng.random() < 0.25:
                    last_used = None  # never used
                else:
                    last_used = rand_date(assigned, AS_OF - timedelta(days=UNUSED_DAYS + 1))
            else:
                last_used = rand_date(max(assigned, AS_OF - timedelta(days=60)), AS_OF)

            detail = ""
            if product in TIER_RULES:
                low, p, high = TIER_RULES[product]
                if product == "SERVICENOW_FULFILLER" and e.get("_forced_request_only"):
                    detail = low
                else:
                    detail = low if rng.random() < p else high
            n += 1
            rows.append({
                "assignment_id": f"A{n:06d}",
                "employee_id": e["employee_id"],
                "product_key": product,
                "assigned_date": assigned.isoformat(),
                "last_used_date": last_used.isoformat() if last_used else "",
                "usage_detail": detail,
                "_truth_leaver": bool(end),
                "_truth_unused": planted_unused,
                "_truth_tier": (product in TIER_RULES and detail == TIER_RULES[product][0])
                               or (product == "M365_E5" and bool(e.get("_e5_planted"))),
                "source": {"integrated": "Entra ID licence report",
                           "vendor_console": f"{PRODUCTS[product][0]} admin console export",
                           "licence_server": "12d licence server authorised users"}[management],
            })
    return rows


def make_entitlements(assignments):
    assigned_count = {}
    for a in assignments:
        assigned_count[a["product_key"]] = assigned_count.get(a["product_key"], 0) + 1
    rows = []
    for i, (key, (vendor, product, edition, metric, mgmt, price, renewal)) in enumerate(PRODUCTS.items(), 1):
        if key == "12D_MODEL":
            qty = D12_SEATS
        else:
            qty = math.ceil(assigned_count.get(key, 0) * (1 + rng.uniform(*SPARE_SEATS)))
        term_end = date.fromisoformat(renewal)
        rows.append({
            "contract_id": f"C{i:03d}",
            "product_key": key,
            "vendor": vendor,
            "product": product,
            "edition": edition,
            "licence_metric": metric,
            "management_method": mgmt,
            "quantity_purchased": qty,
            "unit_price_aud_per_year": price,
            "annual_cost_aud": qty * price,
            "term_start": date(term_end.year - 1, term_end.month, term_end.day).isoformat(),
            "term_end": renewal,
            "po_number": f"PO-{term_end.year - 1}-{4100 + i:05d}",
            "billing": "Vendor invoices Finance directly, monthly",
            "cost_allocation": "Finance allocates cost to each user's cost code",
            "price_basis": "Estimate for illustration",
        })
    return rows


def make_12d_usage():
    rows = []
    d = AS_OF - timedelta(days=180)
    while d < AS_OF:
        if d.weekday() < 5:
            lo, hi = D12_PEAK_RANGE
            peak = rng.randint(lo - 4, hi) if rng.random() < 0.9 else hi
            rows.append({"date": d.isoformat(), "product_key": "12D_MODEL",
                         "seats_owned": D12_SEATS, "peak_concurrent_users": peak})
        d += timedelta(days=1)
    return rows


def write_csv(name, rows, folder=None):
    folder = folder or DATA_DIR
    folder.mkdir(parents=True, exist_ok=True)
    fields = [k for k in rows[0] if not k.startswith("_")]
    with open(folder / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"{name:32s} {len(rows):6d} rows")


def main():
    employees = make_employees()
    assignments = make_assignments(employees)
    entitlements = make_entitlements(assignments)
    write_csv("employees.csv", employees)
    write_csv("entitlements.csv", entitlements)
    write_csv("assignments.csv", assignments)
    write_csv("licence_server_usage.csv", make_12d_usage())
    # Ground truth: what was deliberately planted. Kept out of data/ so the analysis never reads it.
    truth = [{"assignment_id": a["assignment_id"],
              "planted_leaver_seat": a["_truth_leaver"],
              "planted_unused": a["_truth_unused"],
              "planted_tier": a["_truth_tier"]} for a in assignments]
    write_csv("ground_truth.csv", truth, TRUTH_DIR)
    print(f"\nAgency: {AGENCY}\nAs of: {AS_OF}  Seed: {SEED}")


if __name__ == "__main__":
    main()
