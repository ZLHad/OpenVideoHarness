"""Place packed recordings through bin/vh and compare every sample with the existing recording path."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PACK = "@ovh/cc0-starter-sounds"
OFFICIAL = ROOT / "packs" / "ovh" / "cc0-starter-sounds"


def document(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def main():
    with tempfile.TemporaryDirectory(prefix="ovh pack placement ") as tmp:
        root = Path(tmp).resolve()
        project, cwd = root / "events project", root / "working directory"
        for d in (project, cwd):
            d.mkdir()
            (d / "BRIEF.md").write_text("# BRIEF\n\n- Assets: strict\n", encoding="utf-8")
        env = dict(os.environ, OVH_PACKS_DIR=str(root / "store"), PYTHONUTF8="1")
        entry = sys.argv[1:] or [os.environ.get("VH_BASH", "bash"), str(ROOT / "bin/vh")]

        def vh(*args, rc=0):
            result = subprocess.run([*entry, *map(str, args)],
                                    cwd=cwd, env=env, capture_output=True, encoding="utf-8", timeout=60)
            assert result.returncode == rc, f"{args}: exit {result.returncode}, wanted {rc}\n{result.stdout}\n{result.stderr}"
            return result

        manifest = document(OFFICIAL / "pack.json")
        sounds = document(OFFICIAL / "sounds/index.json")["sounds"]
        sound = next(row for row in sounds if row["id"] == "whoosh-2")
        original = OFFICIAL / "sounds" / sound["file"]
        # Only this wrong project provides its own whoosh-2. The caller's cwd must never select it.
        shadow = cwd / ".ovh/packs/ovh/cc0-starter-sounds"
        other = next(row for row in sounds if row["id"] == "chime-1")
        write(shadow / "pack.json", dict(manifest, pack_version="2.0.0"))
        write(shadow / "sounds/index.json", {"version": 1, "sounds": [dict(other, id="whoosh-2")]})
        shutil.copyfile(OFFICIAL / "sounds" / other["file"], shadow / "sounds" / other["file"])
        assert f"{PACK}:whoosh-2  chime" in vh("sfx", "lib", "--packs").stdout

        events = [{"sfx": "whoosh-2", "t": 1.0}, {"sfx": f"{PACK}:whoosh-2", "t": 2.0},
                  {"sfx": "whoosh-2", "t": 3.0, "hit": 0, "role": "ambience"}, {"sfx": "click", "t": 4.0, "variant": 0}]
        src = write(project / "audio/events.json", events)
        expected = [dict(e, sfx=original.as_posix()) if i < 3 else e for i, e in enumerate(events)]
        direct = write(root / "direct.json", expected)
        out, baseline = root / "pack.wav", root / "direct.wav"
        vh("sfx", "place", src, out, 5)
        vh("sfx", "place", direct, baseline, 5)
        assert out.read_bytes() == baseline.read_bytes(), "pack names and the raw recording must place sample-identically"

        # The first pack hit is on t to the sample. The third event starts on t because its own hit is zero.
        with wave.open(str(out), "rb") as wav:
            frame_bytes = wav.getnchannels() * wav.getsampwidth()
            level = wav.readframes(wav.getnframes())
        sr = 48000
        start = sr - round(sound["hit"] * sr)
        span = round(sound["duration"] * sr)
        assert level[:start * frame_bytes] == bytes(start * frame_bytes)
        cue = level[start * frame_bytes:(start + span) * frame_bytes]
        assert any(cue) and level[(sr + start) * frame_bytes:(sr + start + span) * frame_bytes] == cue
        assert level[3 * sr * frame_bytes:(3 * sr + span) * frame_bytes] == cue

        rows = document(out.with_suffix(".events.json"))["events"]
        pack = {"id": PACK, "pack_version": "1.0.0", "sound_id": "whoosh-2",
                **{k: sound[k] for k in ("sha256", "license", "source_url")}}
        assert [r["pack"] for r in rows[:3]] == [pack] * 3, rows
        assert [r["hit"] for r in rows[:3]] == [sound["hit"], sound["hit"], 0], rows
        assert [r["class"] for r in rows[:3]] == [sound["role"], sound["role"], "ambience"], rows
        assert rows[0]["why"] == "role" and "pack" not in rows[3] and rows[3]["variant"] == 0, rows
        assert rows[0]["start"] == round(start / sr, 4), rows[0]
        assert [r["sfx"] for r in rows] == [e["sfx"] for e in events], rows

        ledger = project / "assets/ledger.json"
        asset, = document(ledger)["assets"]
        assert asset["pack"] == pack and asset["sha256"] == sound["sha256"], asset
        assert (asset["license"]["name"], asset["license"]["class"]) == ("CC0-1.0", "cc0"), asset
        assert asset["source"] == {"origin": "library", "library": PACK, "url": sound["source_url"],
                                   "author": sound["creator"], "title": sound["title"]}, asset
        assert asset["path"].startswith("audio/sfx/") and (project / asset["path"]).read_bytes() == original.read_bytes()
        vh("assets", "check", project)
        lock = project / ".ovh/packs.lock"
        locked, = document(lock)["packs"]
        assert (locked["id"], locked["pack_version"], locked["layer"], locked["used_for"]) == (
            PACK, "1.0.0", "bundled", ["sounds:whoosh-2"]), locked
        assert not (cwd / "assets/ledger.json").exists() and not (cwd / ".ovh/packs.lock").exists()

        first = (out.read_bytes(), ledger.read_bytes(), lock.read_bytes())
        vh("sfx", "place", src, out, 5)
        assert (out.read_bytes(), ledger.read_bytes(), lock.read_bytes()) == first
        for name in ("missing-pack-sound", f"{PACK}:missing-pack-sound"):
            bad = write(project / "audio/missing.json", [{"sfx": name, "t": 1.0}])
            result = vh("sfx", "place", bad, out, 5, rc=1)
            assert "unknown" in result.stderr and name in result.stderr, result.stderr
            assert (out.read_bytes(), ledger.read_bytes(), lock.read_bytes()) == first
    print("packed names place sample-exactly with hit and role overrides, project provenance and locks")


if __name__ == "__main__":
    main()
