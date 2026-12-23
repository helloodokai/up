"""Where the research comes from: Epoch AI and Arena for quality, Hugging Face for files, GitHub for llama.cpp."""
import csv, datetime, io, json, re, tarfile, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

import pick

EPOCH = "https://epoch.ai/data/eci_scores.csv"                  # many tests of reasoning and knowledge, in one index
ARENA = "https://datasets-server.huggingface.co/filter"        # people choosing between two answers without knowing whose
ARENA_BOARDS = {"chat": "text", "images": "vision", "coding": "webdev"}
HF = "https://huggingface.co"
PUBLISHER = "unsloth"          # one maker of GGUF files, quick with new models and careful with the small sizes
LLAMA = "https://api.github.com/repos/ggml-org/llama.cpp/releases"
MAC = r"llama-b\d+-bin-macos-arm64\.tar\.gz"


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "up-list-research"})
    with urllib.request.urlopen(request, timeout=60) as answer: return answer.read()


def get_json(url, tries=3):
    try: return json.loads(get(url))
    except (urllib.error.URLError, TimeoutError) as e:
        if tries == 1 or getattr(e, "code", 500) < 500: raise
        time.sleep(2)
        return get_json(url, tries - 1)


def arena(board):
    """{model name: rating}, open models only."""
    def page(offset):
        return get_json(f"{ARENA}?" + urllib.parse.urlencode({"dataset": "lmarena-ai/leaderboard-dataset", "config": board, "split": "latest",
                                                             "where": "\"category\"='overall'", "offset": offset, "length": 100}))
    first = page(0)
    rows = first["rows"] + [r for offset in range(100, first["num_rows_total"], 100) for r in page(offset)["rows"]]
    return {r["row"]["model_name"]: r["row"]["rating"] for r in rows if r["row"]["license"] != "Proprietary"}


def epoch():
    """{model name: index}, open models only."""
    rows = csv.DictReader(io.StringIO(get(EPOCH).decode()))
    return {r["Model"]: float(r["eci"]) for r in rows if r["Model accessibility"].startswith("Open weights")}


def boards():
    """{skill: {model name: score}}. Stops if one looks wrong: half the evidence would give the wrong answer."""
    with ThreadPoolExecutor(3) as pool: found = {"reasoning": epoch(), **dict(zip(ARENA_BOARDS, pool.map(arena, ARENA_BOARDS.values())))}
    for skill, board in found.items():
        if len(board) < 20: raise SystemExit(f"The {skill} scores look wrong: only {len(board)} open models")
    return found


def repos():
    """The publisher's newest models that read images and that anyone may use."""
    found = get_json(f"{HF}/api/models?author={PUBLISHER}&filter=gguf&sort=createdAt&direction=-1&limit=400&full=true")
    return [r for r in found if r.get("pipeline_tag") in ("image-text-to-text", "any-to-any") and licence(r) in pick.LICENCES]


def tagged(repo, start): return next((t.rsplit(":", 1)[-1] for t in repo["tags"] if t.startswith(start)), "")


def licence(repo): return tagged(repo, "license:")


def base_name(repo): return repo["id"].split("/")[1].removesuffix("-GGUF")


def as_file(repo_id, sha, f):
    return {"url": f"{HF}/{repo_id}/resolve/{sha}/{f['path']}", "bytes": f["size"], "sha256": f["lfs"]["oid"]}


def options_of(repo, name, skills):
    """Each size of this model worth offering, with every file pinned to today's version."""
    info = get_json(f"{HF}/api/models/{repo['id']}")
    tree = get_json(f"{HF}/api/models/{repo['id']}/tree/{info['sha']}?recursive=true")
    config = get_json(f"{HF}/{tagged(info, 'base_model:')}/raw/main/config.json")
    chosen = {bits: found for bits in pick.QUANTS if (found := pick.files_for(tree, bits))}
    table = pick.table_of([files for files, _ in chosen.values()])
    out = []
    for bits, (files, reader) in chosen.items():
        slug = re.sub(r"[^a-z0-9.]+", "-", base_name(repo).lower())
        out.append(pick.Option(f"{slug}-q{bits}", f"{name} ({bits}-bit)", repo["id"], skills, bits,
                               tuple(as_file(repo["id"], info["sha"], f) for f in files), as_file(repo["id"], info["sha"], reader),
                               table, pick.active_share(config), info["gguf"]["architecture"], licence(info)))
    return out


def research():
    """Every option with enough published scores, and the new models still waiting for theirs."""
    known = boards()
    names = {pick.squash(k): k for k in known["reasoning"]}
    judged = [(repo, pick.skills_of(base_name(repo), known)) for repo in repos()]
    def look(pair):
        repo, skills = pair
        name = names.get(pick.squash(base_name(repo))) or names[pick.squash(base_name(repo), sizes=False)]
        try: return options_of(repo, name, skills)
        except urllib.error.HTTPError as e: print(f"left out {repo['id']}: {e}"); return []
    with ThreadPoolExecutor(6) as pool: found = pool.map(look, [p for p in judged if pick.enough(p[1])])
    return [o for options in found for o in options], [repo for repo, skills in judged if not pick.enough(skills)]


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


def is_new(repo):
    made = datetime.datetime.fromisoformat(repo["createdAt"].replace("Z", "+00:00"))
    return (datetime.datetime.now(datetime.timezone.utc) - made).days <= 30
