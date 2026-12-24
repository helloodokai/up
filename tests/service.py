#!/usr/bin/env python3
"""Runs the real program against a small pretend internet: a slow file server, a signed list and a fake
llama-server. Covers what the examples in the .vow files cannot: killed downloads, two apps at once,
background servers. Needs vowc on the PATH, or VOWC set.   python3 tests/service.py"""
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import tarfile
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VOWC = os.environ.get("VOWC", "vowc")
MB = 1024 * 1024


class Internet:
    """Serves files, resuming where asked, at most `rate` bytes a second each; remembers what it sent."""

    def __init__(self):
        self.files, self.sent, self.starts, self.rate = {}, {}, {}, 200 * MB
        internet = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                name = self.path.lstrip("/")
                if name not in internet.files:
                    self.send_error(404)
                    return
                data = internet.files[name]
                start = int(re.match(r"bytes=(\d+)-", self.headers.get("Range", "bytes=0-")).group(1))
                internet.starts.setdefault(name, []).append(start)
                self.send_response(206 if start else 200)
                self.send_header("Content-Length", str(len(data) - start))
                self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
                self.end_headers()
                step = 64 * 1024
                for at in range(start, len(data), step):
                    piece = data[at:at + step]
                    try:
                        self.wfile.write(piece)
                    except OSError:
                        return
                    internet.sent[name] = internet.sent.get(name, 0) + len(piece)
                    time.sleep(len(piece) / internet.rate)

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def put(self, name, data):
        self.files[name] = data
        return {"url": f"{self.url}/{name}", "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def fake_engine():
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        info = tarfile.TarInfo("llama-b1/llama-server")
        data = (ROOT / "tests/fake_llama_server.py").read_bytes()
        info.size, info.mode = len(data), 0o755
        tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


def gguf(speed, size=MB):
    head = f"{speed}\n".encode()
    return head + os.urandom(size - len(head))


class Service(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = Path(tempfile.mkdtemp(prefix="up-test."))
        cls.net = Internet()
        cls.key = cls.work / "key"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", cls.key], check=True)
        source = cls.work / "source"
        source.mkdir()
        for f in ROOT.glob("*.vow"):
            shutil.copy(f, source)
        public = " ".join((cls.work / "key.pub").read_text().split()[:2])
        (source / "trust.vow").write_text(
            f'pub fn list_url() -> str {{ return "{cls.net.url}/models.json"; }}\n'
            f'pub fn list_key() -> str {{ return "{public}"; }}\n')
        cls.up = cls.work / "up"
        subprocess.run([VOWC, "build", source / "main.vow", "--release", "-o", cls.up], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.work)

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(dir=self.work, prefix="a home "))
        self.net.files, self.net.sent, self.net.starts, self.net.rate = {}, {}, {}, 200 * MB
        self.memory(free_gb=20)

    def tool(self, name, script):
        path = self.home / "bin" / name
        path.parent.mkdir(exist_ok=True)
        fresh = path.with_suffix(".new")
        fresh.write_text(f"#!/bin/sh\n{script}\n")
        fresh.chmod(0o755)
        fresh.rename(path)

    def memory(self, pressure=1, free_gb=20, fetching_mb=0):
        """Stands in for what macOS says of itself, so no test depends on what else is open. Pressure 1 is fine, 2 is
        tight, 4 is critical; `fetching_mb` more comes back from disk each time it is asked."""
        self.tool("sysctl", f"""case "$*" in *pressure*) echo {pressure} ;; *) exec /usr/sbin/sysctl "$@" ;; esac""")
        count = shlex.quote(str(self.home / "fetched"))
        self.tool("vm_stat", f"""n=$(($(cat {count} 2>/dev/null || echo 0) + {fetching_mb}000)); echo $n > {count}
            echo '(page size of 1000 bytes)'; echo 'Pages free: {free_gb}000000.'; echo "Swapins: $n." """)

    def tearDown(self):
        self.run_up("stop")

    def publish(self, models, issued="2026-01-01", key=None):
        for place, m in enumerate(models):
            m.setdefault("scores", dict.fromkeys(("chat", "writing", "images", "coding", "agents", "reasoning"), len(models) - place))
        catalog = {
            "issued": issued,
            "engine": {"build": "b1", "macos_arm64": self.net.put("engine.tar.gz", fake_engine())},
            "embedding": {"id": "embed", "name": "Embed", "files": [self.net.put("embed.gguf", gguf(1))]},
            "models": models,
        }
        path = self.work / "models.json"
        path.write_text(json.dumps(catalog))
        sig = self.work / "models.json.sig"
        sig.unlink(missing_ok=True)
        subprocess.run(["ssh-keygen", "-q", "-Y", "sign", "-f", key or self.key, "-n", "up-list", path],
                       check=True, stderr=subprocess.DEVNULL)
        self.net.put("models.json", path.read_bytes())
        self.net.put("models.json.sig", sig.read_bytes())

    def model(self, name, speed, size=MB, vision=True, **scores):
        """`speed` is how fast it turns out to be; to `up` they all look quick until then. In a list, the better come first
        unless `scores` say so."""
        m = {"id": name, "name": name, "family": name, "files": [self.net.put(f"{name}.gguf", gguf(speed, size))], "reads": 10 ** 6}
        if scores: m["scores"] = scores
        if vision:
            m["mmproj"] = self.net.put(f"{name}-mmproj.gguf", gguf(0))
        return m

    def start_up(self, *args):
        return subprocess.Popen([self.up, *args], env={**os.environ, "UP_HOME": str(self.home),
                                                                  "PATH": f"{self.home}/bin:{os.environ['PATH']}"},
                                stdout=subprocess.PIPE, text=True)

    def run_up(self, *args):
        p = self.start_up(*args)
        out, _ = p.communicate(timeout=90)
        return p.returncode, [json.loads(line) for line in out.splitlines()]

    def last(self, *args):
        return self.run_up(*args)[1][-1]

    def wait_for(self, test, limit=20):
        end = time.time() + limit
        while time.time() < end:
            if test():
                return
            time.sleep(0.05)
        self.fail("waited too long")

    def test_nothing_happens_without_a_yes(self):
        self.publish([self.model("good", 50)])
        code, lines = self.run_up("install")
        self.assertEqual((code, lines[-1]["state"]), (1, "failed"))
        self.assertNotIn("good.gguf", self.net.sent)
        self.assertEqual(self.last("status")["state"], "not_installed")

    def test_plan_counts_only_what_is_missing(self):
        good, small = self.model("good", 50, 3 * MB), self.model("small", 50)
        small["files"].append(good["files"][0])
        self.publish([good, small])
        plan = self.last("plan")
        engine = len(self.net.files["engine.tar.gz"])
        self.assertEqual(plan["choice"]["model"], "good")
        self.assertEqual(plan["choice"]["download_bytes"], 5 * MB + engine)
        self.assertEqual(plan["fallbacks"][0]["download_bytes"], 2 * MB)

    def test_install_leaves_a_running_service(self):
        self.publish([self.model("good", 50)])
        ready = self.last("install", "--yes")
        self.assertEqual((ready["state"], ready["vision"], ready["slow"], ready["tokens_per_sec"]),
                         ("ready", True, False, 50))
        for url in (ready["base_url"], ready["embeddings_url"]):
            self.assertEqual(urllib.request.urlopen(url.replace("/v1", "/health")).status, 200)
        self.assertEqual(self.last("status"), ready)
        self.assertEqual(self.last("install", "--yes"), ready)
        self.assertEqual(self.last("stop")["state"], "stopped")
        self.net.files = {}   # no internet: starting again must not need it
        self.assertEqual(self.last("start")["state"], "ready")

    def test_a_killed_download_carries_on(self):
        size = 12 * MB
        self.publish([self.model("good", 50, size)])
        self.net.rate = 4 * MB
        p = self.start_up("install", "--yes")
        self.wait_for(lambda: self.net.sent.get("good.gguf", 0) > size // 3)
        self.assertEqual(self.last("status")["state"], "downloading")
        p.send_signal(signal.SIGKILL)
        p.communicate()
        self.wait_for(lambda: not subprocess.run(["pgrep", "-f", f"{self.home}/files"], capture_output=True).stdout)
        kept = self.last("status")
        self.assertEqual(kept["state"], "not_installed")
        self.assertGreater(kept["downloaded_bytes"], size // 3)
        self.net.rate = 200 * MB
        self.assertEqual(self.last("install", "--yes")["state"], "ready")
        self.assertGreater(self.net.starts["good.gguf"][-1], size // 4)

    def test_stop_pauses_an_install(self):
        size = 12 * MB
        self.publish([self.model("good", 50, size)])
        self.net.rate = 4 * MB
        p = self.start_up("install", "--yes")
        self.wait_for(lambda: self.net.sent.get("good.gguf", 0) > size // 3)
        paused = self.last("stop")
        still_going = subprocess.run(["pgrep", "-f", f"^curl .*{self.home}/files"], capture_output=True).stdout
        self.assertEqual(still_going, b"")
        p.communicate(timeout=10)
        self.assertEqual(paused["state"], "not_installed")
        self.assertGreater(paused["downloaded_bytes"], size // 4)
        self.assertEqual(self.last("plan")["choice"]["model"], "good")
        self.net.rate = 200 * MB
        self.assertEqual(self.last("install", "--yes")["state"], "ready")
        starts = self.net.starts["good.gguf"]
        self.assertEqual(len(starts), 2, starts)
        self.assertGreater(starts[1], size // 4)

    def test_two_apps_share_one_download(self):
        self.publish([self.model("good", 50, 6 * MB)])
        self.net.rate = 4 * MB
        both = [self.start_up("install", "--yes") for _ in range(2)]
        ends = [json.loads(p.communicate(timeout=90)[0].splitlines()[-1]) for p in both]
        self.assertEqual(ends[0]["state"], "ready")
        self.assertEqual(ends[0], ends[1])
        self.assertEqual(self.net.starts["good.gguf"], [0])

    def test_a_slow_model_gives_way_to_the_next(self):
        big, small = self.model("big", 12, 2 * MB), self.model("small", 60)
        shared = self.net.put("shared.gguf", gguf(0))
        big["files"].append(shared)
        small["files"].append(shared)
        self.publish([big, small])
        ready = self.last("install", "--yes")
        self.assertEqual((ready["model"], ready["tokens_per_sec"]), ("small", 60))
        self.assertEqual(self.net.starts["shared.gguf"], [0])
        self.assertFalse((self.home / "files" / big["files"][0]["sha256"]).exists())
        self.assertFalse((self.home / "models/big").exists())

    def test_the_better_model_wins_when_none_is_quick(self):
        self.publish([self.model("big", 22), self.model("small", 28)])
        ready = self.last("install", "--yes")
        self.assertEqual((ready["model"], ready["slow"]), ("big", False))

    def test_a_clearly_better_model_need_only_be_comfortable(self):
        self.publish([self.model("big", 22), self.model("small", 60)])
        self.assertEqual(self.last("install", "--yes")["model"], "big")
        self.assertNotIn("small.gguf", self.net.starts)

    def test_a_little_better_must_be_quick(self):
        self.publish([self.model("big", 22, chat=1), self.model("small", 60, chat=0.9)])
        self.assertEqual(self.last("install", "--yes")["model"], "small")

    def test_a_model_that_will_not_run_is_passed_over(self):
        self.publish([self.model("big", "broken"), self.model("small", 9, vision=False)])
        ready = self.last("install", "--yes")
        self.assertEqual((ready["model"], ready["slow"], ready["vision"]), ("small", True, False))

    def test_a_full_memory_is_left_alone(self):
        good = self.model("good", 50)
        size, good["files"][0]["bytes"] = good["files"][0]["bytes"], 4 * 10 ** 9
        self.publish([good])
        self.memory(free_gb=1)
        self.assertIn("memory", self.last("plan")["error"])
        self.assertIn("memory", self.last("install", "--yes")["error"])
        self.assertNotIn("good.gguf", self.net.sent)
        good["files"][0]["bytes"] = size
        self.publish([good], issued="2026-01-02")
        self.assertEqual(self.last("install", "--yes")["state"], "ready")
        self.last("stop")
        installed = self.home / "installed.json"
        kept = json.loads(installed.read_text())
        kept["setup"]["main"]["files"][0]["bytes"] = 4 * 10 ** 9
        installed.write_text(json.dumps(kept))
        self.assertIn("memory", self.last("start")["error"])
        status = self.last("status")
        self.assertEqual((status["state"], status["name"]), ("stopped", kept["setup"]["main"]["name"]))
        self.assertIn("memory", status["why"])

    def test_the_model_steps_aside_when_other_apps_need_the_memory(self):
        self.publish([self.model("good", 50)])
        for strain in ({"pressure": 4}, {"pressure": 2, "fetching_mb": 300}):
            self.assertEqual(self.last("install", "--yes")["state"], "ready")
            self.memory(**strain)
            self.wait_for(lambda: self.last("status")["state"] == "stopped")
            self.assertIn("memory", self.last("status")["why"])
            self.memory()
        self.assertEqual(self.last("start")["state"], "ready")
        self.assertEqual(self.last("stop")["why"], "")

    def test_the_model_stays_on_when_memory_is_only_tight(self):
        self.publish([self.model("good", 50)])
        self.last("install", "--yes")
        self.memory(pressure=2, fetching_mb=20)
        time.sleep(9)
        self.assertEqual(self.last("status")["state"], "ready")

    def test_a_sleeping_model_is_left_asleep(self):
        self.publish([self.model("good", 50)])
        self.last("install", "--yes")
        (self.home / "asleep").touch()
        self.memory(pressure=4, fetching_mb=300)
        time.sleep(9)
        status = self.last("status")
        self.assertEqual((status["state"], status["asleep"]), ("ready", True))

    def offer(self, speed, size=MB, old_speed=40):
        """Installs "old", then publishes a list with "new" above it."""
        old = self.model("old", old_speed)
        self.publish([old])
        self.last("install", "--yes")
        self.assertEqual(self.last("check")["state"], "current")
        self.publish([self.model("new", speed, size), old], issued="2026-01-02")
        return old

    def test_a_better_model_is_offered_and_waits_for_a_yes(self):
        self.offer(60)
        better = self.last("check")
        self.assertEqual((better["state"], better["model"], better["replaces"], better["download_bytes"]),
                         ("better", "new", "old", 2 * MB))
        self.assertNotIn("new.gguf", self.net.sent)
        self.assertEqual(self.last("later", "new")["state"], "current")
        self.assertEqual(self.last("check")["state"], "current")
        answers = self.home / "answers.json"
        answers.write_text(re.sub(r'"again":"[^"]*"', '"again":"2026-01-01"', answers.read_text()))   # two weeks on
        self.assertEqual(self.last("check")["state"], "better")
        self.last("skip", "new")
        self.assertEqual(self.last("check")["state"], "current")
        self.assertNotIn("new.gguf", self.net.sent)

    def test_what_apps_need_decides_what_is_best(self):
        self.publish([self.model("talker", 50, chat=2, writing=2, coding=-1), self.model("coder", 50, chat=0, writing=0, coding=3), self.model("small", 50, chat=-5, coding=-5)])
        best = lambda: self.last("plan")["choice"]["model"]
        self.assertEqual(self.last("for", "editor", "coding")["state"], "noted")
        self.assertEqual(best(), "coder")
        self.last("for", "editor", "chat", "writing")            # it changed its mind
        self.assertEqual(best(), "talker")
        needs = self.home / "needs.json"
        needs.write_text(re.sub(r'"said":"[^"]*"', '"said":"2020-01-01"', needs.read_text()))
        self.assertEqual(best(), "coder")                         # long gone: a good all-rounder again

    def test_a_need_nobody_scores_is_refused(self):
        code, lines = self.run_up("for", "editor", "cooking")
        self.assertEqual(code, 1)
        self.assertIn("chat, writing, images, coding, agents, reasoning", lines[-1]["error"])
        self.assertEqual(self.run_up("for", "editor")[0], 1)
        self.assertFalse((self.home / "needs.json").exists())

    def test_the_offer_says_what_is_better_about_it(self):
        old, small = self.model("old", 50, chat=1, images=1), self.model("small", 50, chat=-5)
        self.publish([old, small])
        self.last("install", "--yes")
        self.publish([self.model("new", 50, chat=2, images=1, coding=1), old, small], issued="2026-02-01")
        self.assertEqual(self.last("check")["better_at"], "chat and coding")

    def test_a_little_better_is_not_worth_a_download(self):
        old, small = self.model("old", 50, chat=1), self.model("small", 50, chat=-5)
        self.publish([old, small])
        self.last("install", "--yes")
        self.publish([self.model("new", 50, chat=1.2), old, small], issued="2026-02-01")
        self.assertEqual(self.last("check")["state"], "current")
        self.publish([self.model("new", 50, chat=3), small], issued="2026-03-01")      # and `old` has left the list
        self.assertEqual(self.last("check")["model"], "new")

    def test_replacing_keeps_the_old_model_working_until_the_new_one_answers(self):
        old = self.offer(60, 12 * MB)
        self.net.rate = 4 * MB
        p = self.start_up("replace", "new")
        self.wait_for(lambda: self.net.sent.get("new.gguf", 0) > MB)
        status = self.last("status")
        self.assertEqual((status["state"], status["model"], status["upgrade"]["model"]), ("ready", "old", "new"))
        (self.home / "answering").touch()   # someone is waiting for the old model's answer
        self.net.rate = 200 * MB
        self.wait_for(lambda: (self.home / "files" / hashlib.sha256(self.net.files["new.gguf"]).hexdigest()).exists())
        time.sleep(2)
        self.assertEqual(self.last("status")["model"], "old")
        (self.home / "answering").unlink()
        ready = json.loads(p.communicate(timeout=60)[0].splitlines()[-1])
        self.assertEqual((ready["state"], ready["model"], ready["tokens_per_sec"]), ("ready", "new", 60))
        self.assertEqual(self.last("status"), ready)
        self.assertFalse((self.home / "files" / old["files"][0]["sha256"]).exists())
        self.assertEqual(self.last("check")["state"], "current")

    def test_a_replacement_that_disappoints_gives_the_old_one_back(self):
        for speed in ("broken", 9):
            with self.subTest(speed=speed):
                self.setUp()
                self.offer(speed)
                _, lines = self.run_up("replace", "new")
                self.assertEqual(lines[-1]["state"], "failed")
                status = self.last("status")
                self.assertEqual((status["state"], status["model"], status["upgrade"]["state"]), ("ready", "old", "failed"))
                self.assertFalse((self.home / "models/new").exists())
                self.assertEqual(self.last("check")["state"], "current")   # tried here once, so not offered again
                self.last("stop")

    def test_what_is_left_of_a_model_turned_down_is_cleared_away(self):
        self.offer(60, 12 * MB)
        self.net.rate = 4 * MB
        p = self.start_up("replace", "new")
        self.wait_for(lambda: self.net.sent.get("new.gguf", 0) > MB)
        self.last("stop")
        p.communicate(timeout=30)
        kept = lambda: sum(f.stat().st_size for f in (self.home / "files").iterdir())
        with_the_rest, old_engine = kept(), self.home / "engine/b0"
        old_engine.mkdir()
        self.assertEqual(self.last("check")["state"], "better")
        self.assertEqual(kept(), with_the_rest)            # still on offer, so it can carry on
        self.last("skip", "new")
        self.assertLess(kept(), with_the_rest - MB // 2)
        self.assertFalse(old_engine.exists())
        self.assertEqual(self.last("start")["model"], "old")

    def test_only_an_offered_model_can_replace(self):
        self.offer(60)
        self.assertEqual(self.last("replace", "nonsense")["state"], "failed")
        self.assertEqual(self.last("status")["model"], "old")

    def test_a_model_too_big_for_the_machine_is_passed_over(self):
        big = self.model("big", 90)
        big["files"][0]["bytes"] = 10 ** 13
        self.publish([big, self.model("small", 50)])
        self.assertEqual(self.last("plan")["choice"]["model"], "small")
        self.publish([big], issued="2026-01-02")
        self.assertIn("other apps", self.last("plan")["error"])

    def test_a_slow_model_is_unloaded_before_the_next_download(self):
        self.publish([self.model("big", 12), self.model("small", 60, 12 * MB)])
        self.net.rate = 4 * MB
        p = self.start_up("install", "--yes")
        self.wait_for(lambda: self.net.sent.get("small.gguf", 0) > MB)
        running = subprocess.run(["pgrep", "-f", f"{self.home}/models/big"], capture_output=True).stdout
        self.net.rate = 200 * MB
        p.communicate(timeout=90)
        self.assertEqual(running, b"")

    def test_a_model_that_never_ran_leaves_nothing_behind(self):
        bad = self.model("bad", "broken")
        self.publish([bad])
        self.assertEqual(self.last("install", "--yes")["state"], "failed")
        self.assertFalse((self.home / "files" / bad["files"][0]["sha256"]).exists())
        self.assertFalse((self.home / "models/bad").exists())

    def test_a_wrong_file_is_thrown_away(self):
        good = self.model("good", 50)
        self.publish([good])
        self.net.files["good.gguf"] = gguf(50)
        code, lines = self.run_up("install", "--yes")
        self.assertEqual((code, lines[-1]["state"]), (1, "failed"))
        self.assertIn("good.gguf", lines[-1]["error"])
        self.assertEqual(self.last("status"), lines[-1])
        self.assertFalse(list((self.home / "files").glob(f"{good['files'][0]['sha256']}*")))

    def test_a_list_signed_by_someone_else_is_refused(self):
        other = self.work / "other"
        if not other.exists():
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", other], check=True)
        self.publish([self.model("bad", 50)], key=other)
        self.assertEqual(self.last("plan")["state"], "failed")
        self.publish([self.model("good", 50)])
        self.assertEqual(self.last("plan")["choice"]["model"], "good")
        self.publish([self.model("bad", 50)], key=other)
        self.assertEqual(self.last("plan")["choice"]["model"], "good")

    def test_an_older_list_never_replaces_a_newer_one(self):
        self.publish([self.model("new", 50)], issued="2026-02-01")
        self.last("plan")
        self.publish([self.model("old", 50)], issued="2026-01-01")
        self.assertEqual(self.last("plan")["choice"]["model"], "new")


if __name__ == "__main__":
    unittest.main()
