"""The research: files, machines and proposals, with made-up models. `up` itself does the picking."""
import pathlib, sys, unittest
from dataclasses import replace
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "research"))
import check, machines, pick, picker, propose, report
from estimate import SKILLS, Score, Trust

GB = 10 ** 9
MAC = machines.Machine("M3 Max, 36 GB", 36, 300)


def option(id, quality, gb, reads=2.0, repo=None, **skills):
    part = lambda size: {"url": f"https://huggingface.co/x/{id}/resolve/1/{id}.gguf", "bytes": int(size * GB), "sha256": id}
    scores = {s: Score(skills.get(s, quality), 0, True) for s in SKILLS}
    return pick.Option(f"{id}-q4", id, repo or f"x/{id}", 4, (part(gb),), part(1), int(reads * GB), scores, "arch", "mit")


def gguf(path, size=1): return {"path": path, "size": size, "lfs": {"oid": path}}


class Files(unittest.TestCase):
    def test_the_best_size_with_all_its_parts_and_no_helpers(self):
        tree = [gguf(p) for p in ("mmproj-F32.gguf", "mmproj-F16.gguf", "A-Q4_K_M.gguf", "MTP/mtp-A-UD-Q4_K_M.gguf",
                                  "UD-Q4_K_M/A-UD-Q4_K_M-00002-of-00002.gguf", "UD-Q4_K_M/A-UD-Q4_K_M-00001-of-00002.gguf")]
        files, reader = pick.files_for(tree, 4)
        self.assertEqual([f["path"][-19:-5] for f in files], ["00001-of-00002", "00002-of-00002"])
        self.assertEqual(reader["path"], "mmproj-F16.gguf")
        self.assertIsNone(pick.files_for(tree, 3))

    def test_a_model_that_cannot_read_images_is_left_out(self):
        self.assertIsNone(pick.files_for([gguf("A-UD-Q4_K_M.gguf")], 4))

    def test_a_name_people_would_say(self):
        for name, said in (("gemma-4-26B-A4B-it-qat", "Gemma 4 26B"), ("Qwen4-35B-A3B", "Qwen4 35B"), ("gemma-4-12b-it", "Gemma 4 12B")):
            self.assertEqual(pick.title(name), said)

    def test_too_little_has_been_published_to_judge_it(self):
        self.assertFalse(pick.enough({"reasoning": 1}) or pick.enough({"chat": 1, "hle": 1}))
        self.assertTrue(pick.enough({"reasoning": 1, "hle": 1}) and pick.enough({"chat": 1, "hle": 1, "gpqa": 1}))


class Machines(unittest.TestCase):
    def test_every_machine_gets_its_own_answer_from_few_rules(self):
        wanted = lambda m: ["card" if m.card >= 16 else "fast" if not m.card and m.speed >= 270 and m.ram >= 32 else "small"]
        rules = machines.rules([(m, wanted(m)) for m in machines.OLD_ALL], "small")
        self.assertTrue(all(machines.ladder_at(rules, m) == wanted(m) for m in machines.OLD_ALL))
        self.assertLess(len(rules), len(machines.OLD_ALL) / 2)

    def test_up_knows_the_same_speeds(self):
        vow = (pathlib.Path(__file__).parent.parent / "machine.vow").read_text()
        for chip, (speed, _) in machines.CHIPS.items():
            first, *rest = chip.split(" or ")[0].split(" to ")[0].split()
            kind = " ".join(rest) or ("" if len(chip.split()) < 3 else chip.split()[-1] * (chip.split()[-1] in ("Pro", "Max", "Ultra")))
            self.assertRegex(vow, rf'mac_speed\("Apple {first}{" " + kind if kind else ""}"\) == {speed}\b|mac_speed\("Apple M\d{" " + kind if kind else ""}"\) == {speed}\b')


class Proposals(unittest.TestCase):
    """What a day's research does to the list."""
    small = option("small", -2, 3, 1)
    first = {"issued": "2025-01-01", "engine": {"build": "b1"}, "embedding": {"id": "e", "files": [{"bytes": GB // 2}], "mmproj": None},
             "models": [{k: v for k, v in pick.as_model(small).items() if k not in ("scores", "reads", "family")}],
             "rules": [{"ladder": ["small-q4"]}]}

    def today(self, old, options, known=("arch",), day="2026-02-02"):
        return propose.new_list(old, propose.settle([*options, self.small], old), day, known.__contains__, lambda: {"build": "b2"})

    def setUp(self): self.old = self.today(self.first, [option("good", 1.0, 14)], day="2026-01-01")

    def best(self, listed, machine=MAC, **ask): return picker.picks(listed, [picker.Ask(machine, **ask)])[0].ladder

    def test_the_first_list_with_scores_still_serves_copies_of_up_that_need_rules(self):
        self.assertEqual(self.best(self.old), ["good-q4", "small-q4"])
        self.assertEqual(self.old["models"][0]["scores"]["coding"], 1.0)
        old_mac = next(m for m in machines.OLD_MACS if (m.ram, m.speed) == (36, 270))
        self.assertEqual(machines.ladder_at(self.old["rules"], old_mac), ["good-q4", "small-q4"])
        self.assertEqual(machines.ladder_at(self.old["rules"], machines.OLD_MACS[0]), ["small-q4"])

    def test_a_better_model_goes_on_top_and_the_rest_stays(self):
        new = self.today(self.old, [option("good", 1.0, 14), option("better", 2.0, 16)])
        self.assertEqual(self.best(new), ["better-q4", "good-q4", "small-q4"])
        self.assertEqual([m["id"] for m in new["models"]], ["better-q4", "good-q4", "small-q4"])
        self.assertEqual((new["issued"], new["engine"], new["embedding"]), ("2026-02-02", {"build": "b1"}, self.old["embedding"]))

    def test_a_day_with_no_news_changes_nothing(self):
        self.assertEqual(self.today(self.old, [option("good", 1.0, 14)]), self.old)

    def test_nobody_swaps_models_over_a_wobble_in_the_scores(self):
        self.assertEqual(self.today(self.old, [option("good", 1.0, 14), option("near", 1.1, 14)]), self.old)

    def test_a_model_better_at_one_thing_is_listed_for_the_apps_that_need_it(self):
        new = self.today(self.old, [option("good", 1.0, 14), option("coder", 0.5, 14, coding=2.0)])
        self.assertEqual((self.best(new)[0], self.best(new, needs=("coding",))[0]), ("good-q4", "coder-q4"))

    def test_lighter_files_of_a_listed_model_take_over_its_id(self):
        lighter = option("good-qat", 1.0, 12, 1.5)
        settled = propose.settle([option("good", 1.0, 14), lighter], self.old)
        self.assertEqual([(o.id, o.files) for o in settled], [("good-q4", lighter.files)])

    def test_a_listed_model_keeps_its_files_while_they_are_the_best(self):
        moved = replace(option("good", 1.0, 14), files=({"url": "https://huggingface.co/x/good/resolve/2/b.gguf", "bytes": 14 * GB, "sha256": "2"},))
        self.assertEqual(propose.settle([moved], self.old)[0].files, option("good", 1.0, 14).files)

    def test_llama_cpp_moves_only_for_a_model_that_needs_it(self):
        self.assertEqual(self.today(self.old, [option("better", 2.0, 16)], known=())["engine"], {"build": "b2"})

    def test_the_report_says_what_is_best_and_how_sure(self):
        unsure = replace(option("maybe", 0.9, 14), scores={s: Score(1.2, 0.5, False) for s in SKILLS})
        options = propose.settle([option("good", 1.0, 14), unsure, self.small], self.old)
        new = self.today(self.old, options[:-1])
        text = report.write(self.old, new, options, (Trust(9, 0.5, 1, 0.8), Trust(9, 0.6, 1, 0.8)), ["Newcomer"], ["a new test"])
        self.assertIn("| M3 Max, 36 GB | good |", text)
        self.assertIn("Newcomer", text)
        self.assertLess(report.surer(option("good", 1.0, 14), unsure), 0.5)
        self.assertGreater(report.surer(option("better", 2.0, 14), option("good", 1.0, 14)), 0.99)


class BeforeSigning(unittest.TestCase):
    PLACE = "https://huggingface.co/unsloth/x/resolve/" + "a" * 40 + "/x.gguf"

    def listed(self, url=PLACE, **changed):
        file = {"url": url, "bytes": 1, "sha256": "b" * 64}
        engine = {**file, "url": "https://github.com/ggml-org/llama.cpp/releases/download/b1/llama-b1-bin-macos-arm64.tar.gz"}
        model = {**pick.as_model(option("good", 1.0, 14)), "files": [file], "mmproj": None, **changed}
        return {"engine": {"build": "b1", "macos_arm64": engine}, "embedding": {"id": "e", "files": []}, "models": [model], "rules": [{"ladder": ["good-q4"]}]}

    def test_a_file_from_anywhere_else_is_refused(self):
        self.assertEqual(list(check.problems(self.listed())), [])
        for url in (self.PLACE.replace("unsloth", "someone"), self.PLACE.replace(".co/", ".co.evil.com/"), self.PLACE.replace("a" * 40, "main")):
            self.assertEqual(len(list(check.problems(self.listed(url)))), 1, url)

    def test_a_list_that_lost_its_scores_is_refused(self):
        for damage in ({"reads": 0}, {"scores": {}}, {"family": ""}):
            self.assertEqual(len(list(check.problems(self.listed(**damage)))), 1, damage)


if __name__ == "__main__": unittest.main()
