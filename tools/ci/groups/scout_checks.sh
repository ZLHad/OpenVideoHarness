# shellcheck shell=bash

scout_checks() {   # bin/vh scout and ref (tools/scout) from recorded responses, no network: YouTube through yt-dlp's recorded
  # JSON, X through fxtwitter, Bilibili's view endpoint, the hot lists; the records, the outliers, a platform that asks
  # for a verification stopping the run, rows added by hand, the references as asset records, doctor's keyless probes
  local t p r a b c rc rc2 rc3 F=tools/scout/fixtures/responses
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); r="$t/research"
  a=$(vh scout topic doppler effect -n 5 --baseline 2 --dir "$r" --offline "$F" --csv "$t/topic.csv" 2>&1); rc=$?
  b=$(vh scout channel @examplephysics -n 15 --dir "$r" --offline "$F" 2>&1); rc2=$?
  c=$(vh scout channel https://x.com/exampleacct --dir "$r" --offline "$F" 2>&1); rc3=$?
  if [ "$rc:$rc2:$rc3" = 0:0:0 ] && python3 - "$r/scout.jsonl" "$t/topic.csv" <<'PY'
import csv, json, sys
recs = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
topic = [x for x in recs if x["via"] == "topic"]
by = {x["key"]: x for x in topic}
ok = len(topic) == 5 and all(x["v"] == 1 and x["fetched_at"] and x["method"].startswith("yt-dlp") and x["date_approx"] for x in topic)
ok = ok and by["youtube:AAAAAAAAAA1"]["multiple"] == 23.41 and by["youtube:AAAAAAAAAA1"]["baseline"] == {"of": "views", "over": "the channel's latest 15", "n": 8, "median": 102500.0}
ok = ok and by["youtube:AAAAAAAAAA2"]["multiple"] == 3.46 and "multiple" not in by["youtube:AAAAAAAAAA3"]   # only the first 2 channels
ok = ok and by["youtube:AAAAAAAAAA1"]["followers"] == 512000 and all(isinstance(x.get("z"), float) for x in topic)
ok = ok and by["youtube:AAAAAAAAAA3"]["z"] < -1 < by["youtube:AAAAAAAAAA1"]["z"] - 1
ch = [x for x in recs if x["via"] == "channel" and x["platform"] == "youtube"]
ok = ok and len(ch) == 8 and next(x for x in ch if x["metrics"]["views"] == 400000)["multiple"] == 3.9
xs = [x for x in recs if x["via"] == "channel" and x["platform"] == "x"]
ok = ok and len(xs) == 5 and xs[0]["multiple"] == 18.64 and xs[0]["followers"] == 25000 and xs[0]["metrics"]["shares"] == 650
rows = list(csv.DictReader(open(sys.argv[2], encoding="utf-8")))
ok = ok and len(rows) == 5 and rows[0]["platform"] == "youtube" and rows[0]["views"] == "2400000" and rows[0]["multiple"] == "23.41"
sys.exit(0 if ok else 1)
PY
  then case "$a|$b|$c" in *"★ 23.4×"*"★ 2 at 3× its channel's median"*"5 records onto"*"|"*"512K followers · latest 8 · median 102.5K views"*"posts about every 7 days"*"|"*"25K followers · latest 5 · median 22K views"*)
      ok "scout topic and channel from recordings: the top results with z against their age band, --baseline's channel medians and multiples (★ at 3×), a channel's and an X account's latest against their own median, how often they post; JSONL records and the CSV" ;;
    *) bad "scout topic and channel, their lines: $(printf '%s' "$a$b$c" | tail -c 600)" ;; esac
  else bad "scout topic and channel (exits $rc:$rc2:$rc3): $(printf '%s' "$a$b$c" | tail -c 600)"; fi
  # post: three platforms, then a block (Bilibili's -352) stops the run before the next URL; HTTP 412 is a block too;
  # Douyin is said to be read in the browser; a URL with no recording fails, never goes online
  a=$(vh scout post https://www.bilibili.com/video/BV1Ab4y1C7De https://x.com/exampleacct/status/1000000000000000001 "https://www.youtube.com/watch?v=AAAAAAAAAA1" --topic T05 --score 72 --dir "$r" --offline "$F" 2>&1); rc=$?
  b=$(vh scout post https://www.bilibili.com/video/BV1Zz4y1Bk00 https://www.bilibili.com/video/BV1Ab4y1C7De --dir "$t/r2" --offline "$F" 2>&1); rc2=$?
  c=$(vh scout post https://www.douyin.com/video/7000000000000000001 "https://www.youtube.com/watch?v=BBBBBBBBBB1" https://x.com/a/status/1000000000000000099 --dir "$t/r3" --offline "$F" 2>&1); rc3=$?
  if [ "$rc:$rc2:$rc3" = 0:1:1 ] && [ ! -e "$t/r2/scout.jsonl" ] && [ ! -e "$t/r3/scout.jsonl" ] && python3 - "$r/scout.jsonl" <<'PY'
import json, sys
recs = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
post = {x["platform"]: x for x in recs if x["via"] == "post"}
b, x, y = post["bilibili"], post["x"], post["youtube"]
ok = set(post) == {"bilibili", "x", "youtube"} and all(r["topic"] == "T05" and r["score"] == 72 for r in post.values())
ok = ok and b["metrics"] == {"views": 128000, "likes": 9400, "comments": 640, "shares": 950, "favorites": 3100, "coins": 1800, "danmaku": 210}
ok = ok and b["followers"] == 41000 and b["copyright"] == "original" and "license" not in b and b["method"] == "bilibili view endpoint"
ok = ok and y["date"] == "2024-04-10" and "date_approx" not in y and y["metrics"]["likes"] == 81200 and y["license"].startswith("Creative Commons")
ok = ok and x["metrics"]["views"] == 410000 and x["age_days"] >= 0 and x["per_follower"] == 16.4
sys.exit(0 if ok else 1)
PY
  then case "$a|$b|$c" in *"your films on record (3)"*"3 scored with views: 4 or more"*"|"*"✗ blocked: bilibili /x/web-interface/view: code -352 (risk control)"*"nothing was retried"*"|"*"douyin has no interface scout may read without a login"*"no recorded response"*"✗ blocked:"*"HTTP 412"*)
      if [ "$(printf '%s' "$b" | grep -c '多普勒效应')" = 0 ]; then
        ok "scout post from recordings: Bilibili (its counts, followers, original as the uploader's claim, not a licence), X and YouTube with the topic and score; a -352 and an HTTP 412 stop the run unretried, Douyin points to the browser, a URL with no recording fails offline" 
      else bad "scout post: the URL after a block was looked up: $b"; fi ;;
    *) bad "scout post, its lines: $(printf '%s' "$a$b$c" | tail -c 700)" ;; esac
  else bad "scout post (exits $rc:$rc2:$rc3, want 0:1:1; nothing written after a block): $(printf '%s' "$a$b$c" | tail -c 700)"; fi
  # add: a row by flags as the page writes its counts (1.2万), rows from a CSV, a bad count refused; --post joins the
  # report, and with 4 scored films it ranks score against views
  a=$(vh scout add https://www.douyin.com/video/7000000000000000001 --title 抖音那支 --likes 1.2万 --favorites 5600 --followers 8.1万 --date 2026-10-19 --post --score 80 --dir "$r" 2>&1); rc=$?
  printf 'platform,url,title,views,likes,date\nyoutube,https://www.youtube.com/watch?v=CCCCCCCCCC1,手填一支,90000,1200,2026-10-01\nxiaohongshu,https://www.xiaohongshu.com/explore/650000000000000000000001,笔记,,3.4K,2026-10-20\n' > "$t/rows.csv"
  b=$(vh scout add --from "$t/rows.csv" --dir "$r" 2>&1); rc2=$?
  printf 'platform,url,likes\ndouyin,https://www.douyin.com/video/7000000000000000003,lots\n' > "$t/bad.csv"
  c=$(vh scout add --from "$t/bad.csv" --dir "$r" 2>&1); rc3=$?
  d=$(vh scout add "https://www.youtube.com/watch?v=CCCCCCCCCC2" --views 50000 --likes 900 --date 2026-10-10 --post --score 60 --dir "$r" 2>&1) || rc3=9
  if [ "$rc:$rc2:$rc3" = 0:0:2 ] && python3 - "$r/scout.jsonl" <<'PY'
import json, sys
recs = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
d = next(x for x in recs if x["platform"] == "douyin")
xhs = next(x for x in recs if x["platform"] == "xiaohongshu")
ok = d["via"] == "post" and d["metrics"] == {"likes": 12000, "favorites": 5600} and d["followers"] == 81000 and d["method"] == "built-in browser, read by hand"
ok = ok and xhs["via"] == "add" and xhs["key"] == "xiaohongshu:650000000000000000000001" and xhs["metrics"] == {"likes": 3400}
ok = ok and not any(x.get("platform") == "douyin" and x["url"].endswith("0003") for x in recs)
sys.exit(0 if ok else 1)
PY
  then case "$a|$c|$d" in *"your films on record (4)"*"3 scored with views"*"|"*"bad.csv:2: likes 'lots' is not a count"*"|"*"your films on record (5)"*"score against views, Spearman ρ = +"*"over 4 films"*)
      ok "scout add: rows read by hand (flags or a CSV, counts as the page writes them), a bad count refused with its row; --post joins your films" ;;
    *) bad "scout add, its lines: $(printf '%s' "$a$c" | tail -c 500)" ;; esac
  else bad "scout add (exits $rc:$rc2:$rc3, want 0:0:2): $(printf '%s' "$a$b$c" | tail -c 500)"; fi
  # a later look at a film without --topic or --score keeps the ones given before (it stays in the rank correlation);
  # a block on the uploader's follower count is said, the video's own numbers kept, the run stopped there, exit 1
  a=$(vh scout post https://x.com/exampleacct/status/1000000000000000001 --dir "$r" --offline "$F" 2>&1); rc=$?
  b=$(vh scout post https://www.bilibili.com/video/BV1Cd4y1F7Gh https://www.bilibili.com/video/BV1Ab4y1C7De --dir "$t/r4" --offline "$F" 2>&1); rc2=$?
  case "$rc:$rc2|$a|$b" in "0:1|"*"your films on record (5)"*"Spearman ρ = +"*"over 4 films"*"|"*"BV1Cd4y1F7Gh: no follower count, blocked: bilibili /x/relation/stat: code -352"*"✗ blocked:"*"(not asked again this run)"*"→ 1 record onto"*)
      if [ "$(wc -l < "$t/r4/scout.jsonl" | tr -d ' ')" = 1 ] && ! grep -q '"followers"' "$t/r4/scout.jsonl"; then
        ok "scout post again without --topic or --score keeps the film's topic and score; a blocked follower count is said, the video's numbers kept, the run stopped there (exit 1)"
      else bad "scout post with its follower count blocked: $(cat "$t/r4/scout.jsonl")"; fi ;;
    *) bad "scout post again, or with its follower count blocked (exits $rc:$rc2, want 0:1): $(printf '%s' "$a$b" | tail -c 700)" ;; esac
  # hot: four lists into today's snapshot, a second run appended to it; an unknown list is a usage error
  a=$(vh scout hot --dir "$r" --offline "$F" -n 3 2>&1); rc=$?
  b=$(vh scout hot --source baidu --dir "$r" --offline "$F" --json 2>/dev/null); rc2=$?
  c=$(vh scout hot --source baidu,weibo --dir "$r" --offline "$F" 2>&1); rc3=$?
  if [ "$rc:$rc2:$rc3" = 0:0:2 ] && python3 - "$r/hot" "$b" <<'PY'
import json, sys
from pathlib import Path
fs = sorted(Path(sys.argv[1]).glob("*.json"))
doc = json.loads(fs[-1].read_text(encoding="utf-8")) if fs else {}
srcs = [s["source"] for s in doc.get("snapshots", [])]
b = [s for s in doc["snapshots"] if s["source"] == "baidu"][0]["items"]
g = [s for s in doc["snapshots"] if s["source"] == "google"][0]["items"]
ok = len(fs) == 1 and srcs == ["baidu", "toutiao", "google", "x", "baidu"] and b[0]["pinned"] and b[1] == {"rank": 1, "title": "救护车为什么变调", "score": 4920000, "url": "https://www.baidu.com/s?wd=b", "desc": "一个合成的热搜"}
ok = ok and g[0]["score"] == 2000 and g[0]["news"][0]["url"] == "https://example.com/radar" and json.loads(sys.argv[2])["snapshots"][0]["source"] == "baidu"
sys.exit(0 if ok else 1)
PY
  then ok "scout hot from recordings: Baidu, Toutiao, Google Trends and X into hot/<date>.json, a later run appended to the day; an unknown list refused"
  else bad "scout hot (exits $rc:$rc2:$rc3): $(printf '%s' "$a$c" | tail -c 500)"; fi
  # list: the latest look at each key, filtered, as CSV; nowhere to read is a usage error; topic with nowhere to write says so
  a=$(vh scout list --dir "$r" --via post --csv "$t/posts.csv" 2>&1); rc=$?
  b=$(cd "$t" && OVH_SCOUT="" "$VH_BASH" "$ROOT/bin/vh" scout list 2>&1); rc2=$?
  c=$(cd "$t" && OVH_SCOUT="" "$VH_BASH" "$ROOT/bin/vh" scout topic doppler effect -n 5 --offline "$ROOT/$F" 2>&1); rc3=$?
  case "$rc:$rc2:$rc3|$a|$b|$c" in "0:2:0|"*"5 records (the latest look at each)"*"|"*"no research folder"*"|"*"not written: no research folder"*)
      if [ "$(wc -l < "$t/posts.csv" | tr -d ' ')" = 6 ]; then ok "scout list: the latest look at each, filtered, as CSV; with no research folder list refuses and topic prints without writing"
      else bad "scout list --csv: $(cat "$t/posts.csv")"; fi ;;
    *) bad "scout list (exits $rc:$rc2:$rc3): $(printf '%s' "$a$b$c" | tail -c 500)" ;; esac
  # ref: references as asset records in research/refs.json, out of the project's ledger; a CC licence the platform
  # names is classified, anything else unknown (a platform's "original" is never "own"); a duplicate refused; a block exits 1
  OVH_PROJECTS="$t" vh new short refs >/dev/null 2>&1; p=$(ls -d "$t"/*-refs)
  cp "$F/cover-1.jpg" "$p/frame.jpg"
  a=$(vh ref add "$p" "https://www.youtube.com/watch?v=AAAAAAAAAA1" --why 慢放的开场 --thumb --offline "$F" 2>&1); rc=$?
  b=$(vh ref add "$p" https://youtu.be/AAAAAAAAAA1 --offline "$F" 2>&1; vh ref add "$p" https://www.bilibili.com/video/BV1Ab4y1C7De --offline "$F" 2>&1; vh ref add "$p" https://www.bilibili.com/video/BV1Zz4y1Bk00 --offline "$F" 2>&1); rc2=$?
  c=$(vh ref add "$p" "https://example.com/a?id=3" --title 一篇文章 --type page 2>&1; vh ref add "$p" frame.jpg --why 构图 2>&1; vh ref list "$p" 2>&1); rc3=$?
  if [ "$rc" = 0 ] && [ -s "$p/research/refs/yt-AAAAAAAAAA1/thumb.jpg" ] && [ ! -e "$p/assets/ledger.json" ] && python3 - "$p" <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, "tools/assets")
import ledger
p = Path(sys.argv[1])
d = json.loads((p / "research/refs.json").read_text(encoding="utf-8"))
by = {r["id"]: r for r in d["assets"]}
ok = list(by) == ["yt-AAAAAAAAAA1", "bili-BV1Ab4y1C7De", "example.com-a", "frame"] and not any(ledger.validate(r) for r in d["assets"])
ok = ok and [e["event"] for e in d["events"]] == ["add"] * 4
y, b, w, f = by["yt-AAAAAAAAAA1"], by["bili-BV1Ab4y1C7De"], by["example.com-a"], by["frame"]
ok = ok and y["license"] == {"class": "cc-by", "name": "Creative Commons Attribution license (reuse allowed)", "by": "classifier"}
ok = ok and y["path"] == "research/refs/yt-AAAAAAAAAA1/" and y["ref"]["why"] == "慢放的开场" and y["ref"]["metrics"]["views"] == 2400311
ok = ok and b["license"]["class"] == "unknown" and b["source"]["provider_id"] == "BV1Ab4y1C7De" and b["ref"]["followers"] == 41000
ok = ok and w["source"]["url"] == "https://example.com/a?id=…" and w["ref"]["type"] == "page" and w["license"]["class"] == "unknown"
ok = ok and f["path"] == "frame.jpg" and f["kind"] == "image" and f["source"]["origin"] == "user"
meta = json.loads((p / "research/refs/yt-AAAAAAAAAA1/meta.json").read_text(encoding="utf-8"))
ok = ok and meta["title"] == "The Doppler effect, slowed down" and meta["description"].startswith("A siren")
sys.exit(0 if ok else 1)
PY
  then case "$b|$c" in *"is on record already as yt-AAAAAAAAAA1"*"✓ bili-BV1Ab4y1C7De"*"✗ blocked: bilibili"*"|"*"4 references (studied, not shown)"*"why: 构图"*)
      if [ "$rc2" = 1 ] && [ "$rc3" = 0 ]; then ok "ref add and list: a YouTube video (CC BY as it says, its cover fetched), a Bilibili BV (all rights reserved: unknown), a page as given, a file where it is; asset records in research/refs.json, none in the project's ledger; a duplicate refused, a block exits 1"
      else bad "ref: exits $rc2:$rc3, want 1:0"; fi ;;
    *) bad "ref add and list, their lines: $(printf '%s' "$b$c" | tail -c 600)" ;; esac
  else bad "ref add (exit $rc): $(printf '%s' "$a$b$c" | tail -c 600)"; fi
  # status reads the project's research/: the scout records, the days with a hot-list snapshot, the references; then a
  # reference whose uploader's follower count is blocked is kept, said, and exits 1; ref fetch is a name kept, not built
  vh scout add https://www.douyin.com/video/7000000000000000005 --likes 300 --post --project "$p" >/dev/null 2>&1
  vh scout hot --source baidu --project "$p" --offline "$F" >/dev/null 2>&1
  a=$(vh status "$p" --json 2>/dev/null); b=$(vh status "$p" 2>&1)
  c=$(vh ref add "$p" https://www.bilibili.com/video/BV1Cd4y1F7Gh --offline "$F" 2>&1); rc=$?
  d=$(vh ref fetch 2>&1); rc2=$?
  if python3 - "$a" <<'PY'
import json, sys
r = json.loads(sys.argv[1])["research"]
ok = r["scout"]["file"] == "research/scout.jsonl" and (r["scout"]["records"], r["scout"]["latest"], r["scout"]["films"]) == (1, 1, 1) and r["scout"]["last"]
ok = ok and r["hot"]["days"] == 1 and r["hot"]["first"] == r["hot"]["last"] and r["refs"] == {"file": "research/refs.json", "records": 4, "error": None}
sys.exit(0 if ok else 1)
PY
  then case "$rc:$rc2|$b|$c|$d" in "1:2|"*"research: 1 scout record (1 looked at, 1 your own) · hot lists on 1 day (the last "*"· 4 references (bin/vh scout, bin/vh ref, bin/vh web)"*"|"*"! no follower count, blocked: bilibili /x/relation/stat: code -352"*"✓ bili-BV1Cd4y1F7Gh"*"|"*"references/fetch.sh"*)
      ok "status --json and its lines: the project's research/ (scout records, hot-list days, references); ref add keeps a reference whose follower count is blocked and says so (exit 1); ref fetch is kept as a name" ;;
    *) bad "status's research, or ref add with its follower count blocked (exits $rc:$rc2, want 1:2): $(printf '%s' "$b$c$d" | tail -c 700)" ;; esac
  else bad "status --json, its research: $(printf '%s' "$a" | tail -c 500)"; fi
  # doctor's probes of the public services that take no key, from recordings: a JSON path that must be there, an RSS text
  mkdir -p "$t/rec"; printf '{"code": 200, "status": {"id": "20"}}' > "$t/rec/fx.json"; printf '<rss version="2.0"></rss>' > "$t/rec/g.xml"
  printf '{"code": 0, "message": "0", "data": null}' > "$t/rec/bi.json"; printf '{"code": -352, "message": "-352"}' > "$t/rec/bv.json"
  printf '{"v": 1, "responses": [{"url": "https://api.fxtwitter.com/2/status/20", "status": 200, "body": "fx.json"}, {"url": "https://trends.google.com/trending/rss?geo=US", "status": 200, "body": "g.xml"}, {"url": "https://top.baidu.com/api/board?platform=pc&tab=realtime", "status": 200, "body": "bi.json"}, {"url": "https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc", "status": 403}, {"url": "https://api.bilibili.com/x/web-interface/view?bvid=BV1xx411c7mD", "status": 200, "body": "bv.json"}]}' > "$t/rec/responses.json"
  a=$(python3 tools/doctor.py --json --probe --only fxtwitter,google-trends,baidu-top,toutiao-hot,bilibili-view --offline "$t/rec" 2>&1); rc=$?
  b=$(python3 tools/doctor.py --probe --only nosuch 2>&1); rc2=$?; c=$(python3 tools/doctor.py --only fxtwitter 2>&1); rc3=$?
  if [ "$rc:$rc2:$rc3" = 0:2:2 ] && python3 - "$a" <<'PY'
import json, sys
pr = {m["name"]: m["probe"] for m in json.loads(sys.argv[1])["modules"] if m["probe"]}
ok = set(pr) == {"fxtwitter", "google-trends", "baidu-top", "toutiao-hot", "bilibili-view"}
ok = ok and pr["fxtwitter"] == {"state": "ok", "note": "answers (HTTP 200, no key)"} and pr["google-trends"]["state"] == "ok"
ok = ok and pr["baidu-top"]["state"] == "failed" and "no data.cards" in pr["baidu-top"]["note"]
ok = ok and pr["toutiao-hot"] == {"state": "failed", "note": "HTTP 403"} and pr["bilibili-view"] == {"state": "failed", "note": "api.bilibili.com refused: status_code -352"}
sys.exit(0 if ok else 1)
PY
  then ok "doctor --probe of the keyless services from recordings: an answer the adapter reads, one without its path, an RSS feed, an HTTP error, a refusal code (named by its host); --only picks the probes, a name it lacks and --only without --probe are usage errors"
  else bad "doctor's keyless probes (exits $rc:$rc2:$rc3): $(printf '%s' "$a$b$c" | tail -c 500)"; fi
  # topic's titles of the ★ results against the rest's, and --covers: each cover with its caption, one sheet beside them
  # (bin/vh sheet's folder form: pillow through uv); a folder with no pictures is refused
  a=$(vh scout topic doppler effect -n 5 --baseline 2 --covers --dir "$t/cov" --offline "$F" 2>&1); rc=$?
  case "$rc|$a" in "0|"*"titles"*"★ 2: 27.5 characters · 1/2 a question · 0/2 a number"*"the rest 3: 24 characters · 0/3 a question · 1/3 a number"*)
      if ! command -v uv >/dev/null 2>&1; then skip "scout topic --covers: the sheet" "no uv"
      elif [ "$(find "$t/cov/covers" -mindepth 2 -name '*.jpg' | wc -l | tr -d ' ')" = 5 ] && [ -n "$(find "$t/cov/covers" -maxdepth 1 -name '*.png')" ] \
          && grep -q '"01-AAAAAAAAAA1.jpg": "#1 · 2.4M · 23.4× · The Doppler effect, slowed down"' "$t"/cov/covers/*/captions.json; then
        mkdir -p "$t/empty"; b=$(vh sheet "$t/empty" 2>&1); rc2=$?
        if [ "$rc2" != 0 ] && printf '%s' "$b" | grep -q "no pictures"; then
          ok "scout topic: the ★ results' titles against the rest's; --covers fetches each cover with its caption and draws one sheet beside them (bin/vh sheet <folder>); a folder with no pictures is refused"
        else bad "bin/vh sheet on an empty folder (exit $rc2): $b"; fi
      else bad "scout topic --covers: $(find "$t/cov/covers" | head -12)"; fi ;;
    *) bad "scout topic's titles and covers (exit $rc): $(printf '%s' "$a" | tail -c 500)" ;; esac
  # usage errors exit 2 and print to stderr only
  rc=0; for x in "scout" "scout bogus" "scout topic" "ref" "ref add" "scout channel https://www.bilibili.com/video/BV1Ab4y1C7De"; do
    # shellcheck disable=SC2086
    a=$(vh $x 2>/dev/null); b=$?; [ "$b" = 2 ] && [ -z "$a" ] || { rc=1; bad "bin/vh $x: exit $b, stdout ${a:0:80}"; }
  done
  [ "$rc" = 1 ] || ok "scout and ref: usage errors exit 2, nothing on stdout"
  rm -rf "$t"
}
