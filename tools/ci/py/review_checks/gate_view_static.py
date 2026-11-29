import os, re, sys
sys.path.insert(0, "tools")
import review
root, rc, err = sys.argv[1], sys.argv[2], sys.argv[3]
bad = []
def want(cond, what):
    if not cond: bad.append(what)
css, js = (open(f"tools/review_ui/{n}", encoding="utf-8").read() for n in ("ui.css", "ui.js"))
pages = {g: open(f"{root}/demo/out/review/gate-{g}.html", encoding="utf-8").read() for g in "123"}
zh = open(f"{root}/zh/out/review/gate-1.html", encoding="utf-8").read()
want(rc == "0", f"review exits: {rc}")
want("over its budget" not in err and "! " not in err, f"the demo pages warn: {err[:300]}")
for g, h in list(pages.items()) + [("zh", zh)]:
    want(css in h and js in h, f"gate {g}: ui.css and ui.js are not inlined whole")
    want(not re.search(r"<(script|link)[^>]+(src|href)=", h) and "https://" not in h and "http://" not in h, f"gate {g}: loads something from outside the page")
art = lambda h: (re.search(r'<article class="gate"[^>]*>', h) or [""])[0]   # the page's own tag (the inlined ui.css names the same attributes)
want('<input type="radio" name="dec-draft" value="FIX" checked data-rec="1"' in pages["3"] and '<code class="g-reply-v">1 FIX · 2 V1</code>' in pages["3"] and "data-settled" not in art(pages["3"]),
     "demo gate 3 (still open): the recommended option is not picked, or no reply")
want('data-settled="done"' in art(zh) and 'value="L1" disabled data-rec="1"' in zh and '<code class="g-reply-v">' not in zh and 'data-settled="done"' in art(pages["1"]),
     "zh gate 1 and demo gate 1 (decided since): not a record (said as decided, nothing picked or to pick, no reply)")
want('class="g-opts wide"' in pages["1"] and 'src="card-A.svg"' in pages["1"] and 'g-dec wide' in pages["1"], "demo gate 1: the concept cards are not wide cards with their frames")
want(pages["2"].index('class="g-board"') < pages["2"].index('class="g-side"') and 'id="shot-S04"' in pages["2"] and 'g-shot flag' in pages["2"], "demo gate 2: the storyboard is not the picture beside the decision")
want('class="g-marks"' in pages["3"] and "0:27.0–0:32.0" in pages["3"] and 'data-t="15.5"' in pages["3"], "demo gate 3: the least-sure times (t, and a time as the id)")
want(review.time_of("0–5 s") == (0.0, 5.0) and review.time_of("1:05–1:12") == (65.0, 72.0) and review.time_of("12.4 s") == (12.4, None) and review.time_of("S04") is None, "time_of")
want(review.budget_len("初版 32 s") == (3.5, True) and review.budget_len("A short line") == (12, False), f"budget_len: {review.budget_len('初版 32 s')}")
if bad:
    print("\n".join(bad))
sys.exit(1 if bad else 0)
