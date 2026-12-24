"""Checks a list before it is signed: files only from where they should come, and exactly what is there today."""
import json, re, sys

import sources
from estimate import SKILLS

HOMES = (rf"{sources.HF}/(?:{sources.PUBLISHER}|Qwen)/[\w.-]+/resolve/[0-9a-f]{{40}}/[\w./-]+\.gguf",
         rf"https://github\.com/ggml-org/llama\.cpp/releases/download/b\d+/{sources.MAC}")


def problems(new):
    ids = [m["id"] for m in new["models"]]
    files = [f for m in [new["embedding"], *new["models"]] for f in [*m["files"], *filter(None, [m.get("mmproj")])]]
    yield from (f"unknown model on a ladder: {i}" for r in new["rules"] for i in r["ladder"] if i not in ids)
    yield from (f"no scores, or not how fast it is: {m['id']}" for m in new["models"]
                if not m.get("family") or not m.get("reads") or set(m.get("scores", {})) != set(SKILLS))
    yield from (f"listed twice: {i}" for i in {i for i in ids if ids.count(i) > 1})
    for f in [new["engine"]["macos_arm64"], *files]:
        if not any(re.fullmatch(home, f["url"]) for home in HOMES): yield f"not from a known place: {f['url']}"
        elif not re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) or f["bytes"] <= 0: yield f"no size or hash: {f['url']}"


def moved(new):
    """Files whose size or hash is not what Hugging Face says."""
    for m in [new["embedding"], *new["models"]]:
        for f in [*m["files"], *filter(None, [m.get("mmproj")])]:
            repo, sha, path = re.fullmatch(rf"{sources.HF}/([^/]+/[^/]+)/resolve/([0-9a-f]+)/(.+)", f["url"]).groups()
            there = {t["path"]: t for t in sources.get_json(f"{sources.HF}/api/models/{repo}/tree/{sha}?recursive=true")}.get(path)
            if not there or (there["size"], there["lfs"]["oid"]) != (f["bytes"], f["sha256"]): yield f"not what is there: {f['url']}"


if __name__ == "__main__":
    new = json.load(open(sys.argv[1]))
    found = list(problems(new)) or list(moved(new))
    print("\n".join(found) or "Every file is from a known place, with the size and hash found there today.")
    sys.exit(bool(found))
