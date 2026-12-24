"""Fetches what the research uses: results from Epoch AI, Arena, Hugging Face and the makers of the models, model files
from Hugging Face, and llama.cpp from GitHub."""
import csv, datetime, hashlib, io, json, pathlib, re, tarfile, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

import gguf, pick

HF = "https://huggingface.co"
PUBLISHER = "unsloth"          # one maker of GGUF files, quick with new models and careful with the small sizes
EPOCH = "https://epoch.ai/data/eci_scores.csv"                  # many tests of reasoning and knowledge, in one index
ARENA = "https://datasets-server.huggingface.co/filter"        # people choosing between two answers without knowing whose
ARENA_BOARDS = {"chat": ("text_style_control", "overall", "rating"), "writing": ("text_style_control", "creative_writing", "rating"),
                "images": ("vision_style_control", "overall", "rating"), "coding": ("webdev", "overall", "rating"),
                "agents": ("agent_task_outcome", "overall", "index_score"),
                # not skills of their own, but without them the estimates for small models swing when one model more is tested
                "languages": ("text_style_control", "non_english", "rating"), "facts": ("text_factuality", "overall", "rating"),
                "documents": ("vision_style_control", "ocr", "rating")}
HF_BOARDS = {"mmlu-pro": "TIGER-Lab/MMLU-Pro", "gpqa": "Idavidrein/gpqa", "aime 2026": "MathArena/aime_2026", "mmmu-pro": "MMMU/MMMU_Pro",
             "ifbench": "allenai/IFBench_test", "swe-bench verified": "SWE-bench/SWE-bench_Verified", "swe-bench pro": "ScaleAI/SWE-bench_Pro",
             "terminal-bench 2.0": "harborframework/terminal-bench-2.0", "terminal-bench 2.1": "harborframework/terminal-bench-2.1",
             "hle": "cais/hle", "deepswe": "datacurve/deep-swe", "parsebench": "llamaindex/ParseBench"}
LLAMA = "https://api.github.com/repos/ggml-org/llama.cpp/releases"
MAC = r"llama-b\d+-bin-macos-arm64\.tar\.gz"
CACHE = pathlib.Path.home() / ".cache" / "up-research"          # the starts of model files, which never change
STEP = 4 << 20
TRIES = 5
WAIT = 25          # seconds before asking again: Arena's server sometimes never answers


def get(url, **headers):
    """Waits and asks again when a site is busy or says to slow down."""
    for wait in [2 ** n for n in range(1, TRIES)] + [None]:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "up-list-research", **headers}), timeout=WAIT) as answer:
                return answer.read()
        except (urllib.error.URLError, TimeoutError) as e:
            if wait is None or getattr(e, "code", 500) < 429: raise
            time.sleep(wait)


def get_json(url): return json.loads(get(url))


# --- results ---

def arena(board, category, figure):
    """{model name: rating}, open models only."""
    def page(offset):
        where = f"\"license\"<>'Proprietary' AND \"category\"='{category}'"
        return get_json(f"{ARENA}?" + urllib.parse.urlencode({"dataset": "lmarena-ai/leaderboard-dataset", "config": board, "split": "latest",
                                                             "where": where, "offset": offset, "length": 100}))
    first = page(0)
    rows = first["rows"] + [r for offset in range(100, first["num_rows_total"], 100) for r in page(offset)["rows"]]
    return {r["row"]["model_name"]: r["row"][figure] for r in rows}


def epoch():
    """{model name: index}, open models only."""
    rows = csv.DictReader(io.StringIO(get(EPOCH).decode()))
    return {r["Model"]: float(r["eci"]) for r in rows if r["Model accessibility"].startswith("Open weights")}


def boards():
    """{test: {model name: score}}. Stops if one looks wrong: half the evidence would give the wrong answer."""
    with ThreadPoolExecutor(3) as pool: found = {"reasoning": epoch(), **dict(zip(ARENA_BOARDS, pool.map(lambda b: arena(*b), ARENA_BOARDS.values())))}
    for test, board in found.items():
        if len(board) < 20: raise SystemExit(f"The {test} scores look wrong: only {len(board)} open models")
    return found


def hf_results():
    """[(test, model, percent)] from Hugging Face. Not the ones a passer-by suggested and nobody has accepted."""
    def board(test):
        rows = get_json(f"{HF}/api/datasets/{HF_BOARDS[test]}/leaderboard")
        return [(test, r["modelId"], r["value"]) for r in rows
                if not r.get("pullRequest") and isinstance(r.get("value"), (int, float)) and 0 <= r["value"] <= 100]
    return [r for test in HF_BOARDS for r in board(test)]


def card(model):
    """The page a maker writes about its model, "" when it keeps that to itself."""
    try: return get(f"{HF}/{model}/raw/main/README.md").decode(errors="replace")
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404): return ""
        raise


# --- models ---

def repos():
    """The publisher's newest models that anyone may use."""
    found = get_json(f"{HF}/api/models?author={PUBLISHER}&filter=gguf&sort=createdAt&direction=-1&limit=400&full=true")
    return [r for r in found if licence(r) in pick.LICENCES and base_of(r)]


def tagged(repo, start): return next((t.rsplit(":", 1)[-1] for t in repo["tags"] if t.startswith(start)), "")


def licence(repo): return tagged(repo, "license:")


def base_of(repo): return tagged(repo, "base_model:")


def base_name(repo): return repo["id"].split("/")[1].removesuffix("-GGUF")


def reads_images(repo): return repo.get("pipeline_tag") in ("image-text-to-text", "any-to-any")


def is_new(repo):
    made = datetime.datetime.fromisoformat(repo["createdAt"].replace("Z", "+00:00"))
    return (datetime.datetime.now(datetime.timezone.utc) - made).days <= 30


def as_file(repo_id, sha, f):
    return {"url": f"{HF}/{repo_id}/resolve/{sha}/{f['path']}", "bytes": f["size"], "sha256": f["lfs"]["oid"]}


def header(file):
    """The start of a model file: only as much as it takes, and only once."""
    kept = CACHE / file["sha256"]
    data = kept.read_bytes() if kept.exists() else b""
    while not (found := gguf.parse(data, file["bytes"])):
        data += get(file["url"], Range=f"bytes={len(data)}-{min(file['bytes'], len(data) + STEP) - 1}")
        CACHE.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(data)
    return found


def options_of(repo, scores):
    """Each size of this model worth offering, with every file pinned to today's version."""
    info = get_json(f"{HF}/api/models/{repo['id']}")
    tree = get_json(f"{HF}/api/models/{repo['id']}/tree/{info['sha']}?recursive=true")
    name = base_name(repo)
    for bits in pick.QUANTS:
        chosen = pick.files_for(tree, bits)
        if not chosen: continue
        files, reader = [as_file(repo["id"], info["sha"], f) for f in chosen[0]], as_file(repo["id"], info["sha"], chosen[1])
        yield pick.Option(f"{pick.slug(name)}-q{bits}", f"{pick.title(name)} ({bits}-bit)", repo["id"], bits, tuple(files), reader,
                          gguf.reads([header(f) for f in files]), pick.after_squeezing(scores, bits), info["gguf"]["architecture"], licence(info))


def every_option(judged):
    """Every size of the models in [(repo, scores)]."""
    def look(pair):
        try: return list(options_of(*pair))
        except urllib.error.HTTPError as e: print(f"left out {pair[0]['id']}: {e}"); return []
    with ThreadPoolExecutor(3) as pool: return [o for options in pool.map(look, judged) for o in options]


# --- llama.cpp ---

def newest_engine():
    """llama.cpp's newest release for Macs, as the list describes it."""
    for release in get_json(f"{LLAMA}?per_page=10"):
        for a in release["assets"]:
            if re.fullmatch(MAC, a["name"]) and (a.get("digest") or "").startswith("sha256:"):
                return {"build": release["tag_name"], "macos_arm64": {"url": a["browser_download_url"], "bytes": a["size"], "sha256": a["digest"][7:]}}
    raise SystemExit("No llama.cpp release with a hash")


def runs(engine_entry):
    """A test for whether this llama.cpp knows a kind of model: its name is written inside."""
    with tarfile.open(fileobj=io.BytesIO(get(engine_entry["macos_arm64"]["url"]))) as archive:
        inside = b"".join(archive.extractfile(m).read() for m in archive if m.isfile() and "libllama" in m.name)
    if b"\0gemma4\0" not in inside: raise SystemExit("Could not read which models llama.cpp knows")
    return lambda architecture: b"\0" + architecture.encode() + b"\0" in inside
