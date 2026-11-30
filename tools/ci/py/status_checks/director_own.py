import re, sys; sys.path.insert(0, "tools"); import status as S; d = S.director_own
named = set(re.findall(r"`(\w+)`", next(x for x in open("playbook/01-pipeline.md", encoding="utf-8") if x.startswith("- **能点名的事**")).split("。")[0]))
sys.exit(0 if d("hook=own, stop=E1, rest=delegate") == {"hook": "1"} and d("Voice = OWN，script=own") == {"voice": "E1", "script": "E1"} and d("default") == {} and d("hook=review") == {} and d("nope=own") == {"nope": None} \
  and set(d("hook=review, rest=own")) == set(S.OWN_STOP) - {"hook"} and set(S.OWN_STOP.values()) <= set(S.ORDER) and named == set(S.OWN_STOP) else 1)
