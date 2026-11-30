import subprocess, sys, textwrap, time
sys.path.insert(0, "tools")
from assets import budget, ledger
b, local = sys.argv[1:]
P = budget.parse
bad = []
cases = {"$5": {"USD": 5.0}, "每支片子 20 美元": {"USD": 20.0}, "$5, ¥30": {"USD": 5.0, "CNY": 30.0}, "30 元": {"CNY": 30.0}, "0": {}, "none": {}, "无": {},
         "500 tripo-credits": {"TRIPO-CREDITS": 500.0}, "5 USD (drafts)": {"USD": 5.0}, "€2.5": {"EUR": 2.5}, "$1,000": {"USD": 1000.0}, "$1,000.50, ¥30": {"USD": 1000.5, "CNY": 30.0}}
for v, want in cases.items():
    got = P(v)
    if not got or got["error"] or got["amounts"] != want:
        bad.append(f"parse {v!r}: {got}")
for v in ("default", "{例如每支片子 20 美元}", ""):
    if P(v) is not None:
        bad.append(f"parse {v!r} should say nothing")
for v in ("5", "20 for drafts", "$5 per film, $20 total"):
    if not (P(v) or {}).get("error"):
        bad.append(f"parse {v!r} should be an error")
if not (P("不限") or {}).get("unlimited") or not (P("unlimited") or {}).get("unlimited"):
    bad.append("不限 / unlimited is no cap")
s = budget.spent(b)
if s != {"USD": 0.54}:
    bad.append(f"spent {s}")
for amount, cur, want in ((0.5, "USD", "$0.04 short"), (3, "CNY", "has no CNY")):
    try:
        with budget.hold(b, amount, cur, "image gen"):
            bad.append(f"{amount} {cur} was held")
    except budget.Refused as e:
        if want not in str(e) or not str(e).startswith("image gen: paid call refused"):
            bad.append(f"refusal: {e}")
if budget.check(b, 0.5, "USD")["short"] != 0.04 or not budget.check(b, 0.46, "USD")["ok"]:
    bad.append("check: $0.04 short for 0.50, 0.46 fits")
with budget.hold(b, 0.2, "USD", "a call", asset="img1") as h:   # settled below its estimate, then registered at that cost
    if budget.tally(b)[1] != {"USD": 0.2}:
        bad.append(f"held while in flight: {budget.tally(b)}")
    h.settle(0.1)
try:
    with budget.hold(b, 0.1, "USD", "a call that fails"):
        raise RuntimeError("the vendor is down")
except RuntimeError:
    pass
with budget.hold(b, 0.05, "USD", "a call not billed") as h:
    h.settle(0)
if budget.spent(b) != {"USD": 0.74} or budget.tally(b)[1]:   # 0.54 + 0.1 + 0.1 (an exception: its estimate) + 0
    bad.append(f"after the holds: {budget.tally(b)}")
open(f"{b}/assets/img/img1.png", "wb").write(b"x")
_, _, pay = ledger.add(b, f"{b}/assets/img/img1.png", id="img1", license_class="own", cost={"amount": 0.1, "currency": "USD"})
_, _, pay2 = ledger.add(b, f"{b}/assets/img/img1.png", update=True, cost={"amount": 0.15, "currency": "USD"})
if pay is not None or not pay2 or pay2["amount"] != 0.05 or budget.spent(b) != {"USD": 0.79}:
    bad.append(f"ledger.add's cost: what the log lacks for the id ({pay}, {pay2}, {budget.spent(b)})")
# two processes hold at once: $1 left, each wants 0.6: one is refused
open(f"{b}/BRIEF.md", "w").write("# BRIEF\n\n## Spec\n- Budget: $1.79\n")
racer = textwrap.dedent("""
    import sys, time; sys.path.insert(0, "tools"); from assets import budget
    time.sleep(max(0, float(sys.argv[2]) - time.time()))
    try:
        with budget.hold(sys.argv[1], 0.6, "USD", "racing") as h:
            time.sleep(0.4); h.settle(0.6)
        print("held")
    except budget.Refused:
        print("refused")""")
go = time.time() + 0.5
ps = [subprocess.Popen([sys.executable, "-c", racer, b, str(go)], stdout=subprocess.PIPE, text=True) for _ in range(2)]
got = sorted(p.communicate()[0].strip() for p in ps)
if got != ["held", "refused"] or budget.spent(b) != {"USD": 1.39}:
    bad.append(f"two holds at once: {got}, spent {budget.spent(b)}")
# one line each: an empty Budget or Assets line does not read the next one
open(f"{b}/BRIEF.md", "w").write("# BRIEF\n\n## Spec\n- Budget:\n- Output: 1080p, $5 test\n- Assets:\n- Pace: record\n")
if budget.budget_of(b)["from"] is not None or ledger.policy_of(b) != ("strict", "the default"):
    bad.append(f"an empty line read the next one: {budget.budget_of(b)} {ledger.policy_of(b)}")
open(f"{b}/BRIEF.md", "w").write("# BRIEF\n\n## Spec\n- Budget: default\n")
try:
    with budget.hold(b, 0.1, "USD", "x"):
        bad.append("no budget allowed a call")
except budget.Refused as e:
    if "no budget" not in str(e) or "Budget: $0.10" not in str(e):
        bad.append(f"no-budget refusal: {e}")
open(local, "w").write("- 默认预算：每支片子 20 美元\n")
if not budget.check(b, 0.1, "USD")["ok"] or budget.budget_of(b)["from"] != "LOCAL.md":
    bad.append("LOCAL.md's 默认预算 not read")
budget.spend(b, 18.65, "USD", "a test")
sm = budget.summary(b)
if sm["limit"] != {"USD": 20.0} or sm["left"] != {"USD": -0.04} or sm["over"] != ["USD"] or "over: USD" not in budget.line(b):
    bad.append(f"summary {sm} / {budget.line(b)}")
open(local, "w").write("- 默认预算：不限\n")
if not budget.check(b, 1000, "USD")["ok"] or not budget.summary(b)["unlimited"]:
    bad.append("不限: no cap")
print("\n".join(bad)); sys.exit(1 if bad else 0)
