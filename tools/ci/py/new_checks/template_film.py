"""bin/vh check on a film still its engine's template (new_checks): HyperFrames' scaffold for the stand-in npx, a project's film
written over its example, the BRIEF's size put back to a blank, and what the check's record says.

usage: template_film.py scaffold <file>                            the shape hyperframes init 0.8.202 writes: one heading "Title"
       template_film.py write <project> <page|three|canvas|hf> [--keep-marker]   the example changed; the marker line gone unless kept
       template_film.py brief <project>                            the BRIEF's Output size back to {W}x{H}
       template_film.py record <check.json>                        "<verdict> <what,…> <file,…>" of its check.template findings
"""
import json, re, sys
from pathlib import Path

SCAFFOLD = """<!doctype html>
<html lang="en" data-resolution="portrait">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <style>
      :root {
        --ground: #6b6b6b;
        --ink: #ffffff;
        --font-display: sans-serif;
      }
      html, body { margin: 0; width: 1080px; height: 1920px; overflow: hidden; background: var(--ground); }
      #title { color: var(--ink); font-family: var(--font-display); font-size: 72px; }
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="10" data-width="1080" data-height="1920">
      <h1 id="title" class="clip" data-start="0" data-duration="10" data-track-index="0">Title</h1>
    </div>
    <script>
      const tl = gsap.timeline({ paused: true });
      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
"""
CHANGE = {   # the file of the film, and one change that makes it the film's own
    "page": ("film.html", 'ctx.fillStyle = "#7f7f7f"', 'ctx.fillStyle = "#335577"'),
    "three": ("film.html", 'color: "#b8b8b8"', 'color: "#aa3322"'),
    "canvas": ("src/50-shots.js", 'title: "挂在字上"', 'title: "第一章"'),
    "hf": ("index.html", ">Title</h1>", ">第一句</h1>"),
}


def main(argv):
    if argv[:1] == ["scaffold"]:
        Path(argv[1]).write_text(SCAFFOLD, encoding="utf-8")
    elif argv[:1] == ["write"]:
        name, old, new = CHANGE[argv[2]]
        f = Path(argv[1]) / name
        s = f.read_text(encoding="utf-8")
        if old not in s and new not in s:
            sys.exit(f"{f} has neither {old!r} nor {new!r}")
        s = s.replace(old, new, 1)   # (again after --keep-marker: the change is there, the marker goes)
        if "--keep-marker" not in argv:
            s = "".join(x for x in s.splitlines(True) if "OVH:PLACEHOLDER" not in x)
        f.write_text(s, encoding="utf-8")
    elif argv[:1] == ["brief"]:
        f = Path(argv[1]) / "BRIEF.md"
        s, n = re.subn(r"(?m)^(- Output: )\d+x\d+,", r"\1{W}x{H},", f.read_text(encoding="utf-8"), count=1)
        if not n:
            sys.exit(f"{f} has no Output size")
        f.write_text(s, encoding="utf-8")
    elif argv[:1] == ["record"]:
        d = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        tf = [f for f in d.get("findings") or [] if f["kind"] == "check.template"]
        print(d["verdict"], ",".join(f["evidence"]["what"] for f in tf if f["severity"] == "fail") or "-",
              ",".join(f["evidence"]["file"] for f in tf) or "-")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
