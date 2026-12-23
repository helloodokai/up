"""The daily research: matching, choosing and ordering, with made-up models."""
import json, pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "research"))
import check, machines, pick, propose

GB = 10 ** 9
MAC = machines.Machine(36, 270)


def option(id, quality, gb, active=0.15, bits=4, repo=None):
    part = lambda size: {"url": id, "bytes": int(size * GB), "sha256": id}
    skills = quality if isinstance(quality, dict) else {"reasoning": quality, "chat": quality}
    return pick.Option(id, id, repo or f"x/{id}", skills, bits, (part(gb),), part(1), 0, active, "arch", "mit")


def gguf(path, size=1): return {"path": path, "size": size, "lfs": {"oid": path}}


class Names(unittest.TestCase):
    SCORES = {"Gemma 4 26B A4B": 141, "Muse Glimmer 1.5": 156, "Qwen 3.8 27B": 151, "Gemma 4 31B IT": 146}

    def test_the_same_model_under_two_names(self):
        for name, score in (("gemma-4-26B-A4B-it-qat", 141), ("Muse-Glimmer-1.5-30B", 156), ("Qwen3.8-27B", 151)):
            self.assertEqual(pick.score_of(name, self.SCORES), score)

    def test_a_similar_name_is_not_a_match(self):
        for name in ("gemma-4-E2B-it", "Muse-Glimmer-30B", "Qwen3.8-9B", "medgemma-4-26B-A4B-it"):
            self.assertIsNone(pick.score_of(name, self.SCORES), name)


class Skills(unittest.TestCase):
    BOARDS = {"reasoning": {"A": 100, "B": 140}, "chat": {"A": 1400, "C": 1200}}

    def test_scores_from_different_tests_on_one_scale(self):
        self.assertEqual(pick.skills_of("a", self.BOARDS), {"reasoning": -1, "chat": 1})

    def test_one_kind_of_score_is_not_enough(self):
        self.assertTrue(pick.enough(pick.skills_of("A", self.BOARDS)))
        self.assertFalse(pick.enough(pick.skills_of("B", self.BOARDS)))
        self.assertFalse(pick.enough(pick.skills_of("C", self.BOARDS)))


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

    def test_how_much_each_token_reads(self):
        self.assertEqual(pick.active_share({"text_config": {"num_experts": None}}), 1)
        self.assertAlmostEqual(pick.active_share({"text_config": {"n_routed_experts": 128, "num_experts_per_tok": 8}}), 0.15625)


class Ladders(unittest.TestCase):
    small = option("small", 0, 3)

    def ladder(self, options, ram=36, speed=270): return pick.ladder([*options, self.small], machines.Machine(ram, speed), GB // 2, "small")

    def test_best_quality_first_among_the_quick_ones(self):
        self.assertEqual(self.ladder([option("good", 1.0, 14), option("better", 2.0, 16)]), ["better", "good", "small"])

    def test_a_better_model_that_would_crawl_is_left_out(self):
        self.assertEqual(self.ladder([option("crawls", 2.5, 16, active=1), option("good", 1.0, 14)]), ["good", "small"])

    def test_no_model_takes_the_room_other_apps_need(self):
        self.assertEqual(self.ladder([option("huge", 3.0, 30)]), ["small"])
        self.assertEqual(self.ladder([option("huge", 3.0, 30)], ram=64), ["huge", "small"])

    def test_the_smaller_size_only_where_the_bigger_does_not_fit(self):
        both = [option("m-q4", 2.0, 24, repo="x/M"), option("m-q3", 2.0, 17, bits=3, repo="x/M")]
        self.assertEqual((self.ladder(both), self.ladder(both, 64)), (["m-q3", "small"], ["m-q4", "small"]))

    def test_nobody_swaps_models_over_a_wobble_in_the_scores(self):
        near, far = option("near", 1.1, 14), option("far", 1.4, 14)
        good = option("good", 1.0, 14)
        self.assertEqual(pick.ladder([good, near, self.small], MAC, GB // 2, "small", ["good"])[0], "good")
        self.assertEqual(pick.ladder([good, far, self.small], MAC, GB // 2, "small", ["good"])[0], "far")

    def test_a_model_that_gives_something_up_does_not_replace_one(self):
        good = option("good", {"reasoning": 0.6, "chat": 1.1, "images": 1.0, "coding": -0.7}, 14)
        trade = option("trade", {"reasoning": 1.6, "chat": 0.6, "images": 0.4, "coding": 0.8}, 16)
        gain = option("gain", {"reasoning": 1.6, "chat": 1.0, "images": 0.9, "coding": 0.8}, 16)
        self.assertEqual(pick.ladder([good, trade, self.small], MAC, GB // 2, "small", ["good"]), ["good", "trade", "small"])
        self.assertEqual(pick.ladder([good, trade, gain, self.small], MAC, GB // 2, "small", ["good"])[0], "gain")

    def test_a_slower_chip_with_the_same_memory_gets_a_quicker_model(self):
        both = [option("big", 2.0, 16, active=0.3), option("quick", 1.0, 14)]
        self.assertEqual((self.ladder(both)[0], self.ladder(both, speed=150)[0]), ("quick", "quick"))
        self.assertEqual(self.ladder(both, speed=400)[0], "big")

    def test_a_table_that_is_only_looked_up_costs_no_speed(self):
        o = option("m", 1.0, 30)
        self.assertGreater(pick.speed_on(pick.replace(o, table=12 * GB), MAC), 1.5 * pick.speed_on(o, MAC))
        parts = lambda *ids: [{"size": 5, "lfs": {"oid": i}} for i in ids]
        self.assertEqual((pick.table_of([parts("a", "t"), parts("b", "t")]), pick.table_of([parts("a")])), (5, 0))


class Machines(unittest.TestCase):
    def test_a_graphics_card_shares_with_the_memory_but_slower(self):
        pc = machines.Machine(32, 600, 16)
        self.assertTrue(pc.fits(25 * GB) and not machines.Machine(32, 270).fits(25 * GB))
        self.assertGreater(pc.tokens_per_second(14 * GB, 0.15), 3 * pc.tokens_per_second(25 * GB, 0.15))

    def test_every_machine_gets_its_own_answer_from_few_rules(self):
        wanted = lambda m: ["card" if m.card >= 16 else "fast" if not m.card and m.speed >= 270 and m.ram >= 32 else "small"]
        rules = machines.rules(wanted, "small")
        self.assertTrue(all(machines.ladder_at(rules, m) == wanted(m) for m in machines.ALL))
        self.assertLess(len(rules), len(machines.ALL) / 2)


class Proposals(unittest.TestCase):
    """What a day's research does to the list."""
    small = option("small", 0, 3)
    first = {"issued": "2025-01-01", "engine": {"build": "b1"}, "embedding": {"id": "e", "files": [{"bytes": GB // 2}], "mmproj": None},
           "models": [propose.as_model(option("good", 1.0, 14)), propose.as_model(small)],
           "rules": [{"apple": True, "min_ram_gb": 32, "ladder": ["good", "small"]}, {"gpu_gb": 16, "ladder": ["small"]}, {"ladder": ["small"]}]}

    def setUp(self): self.old = self.today([option("good", 1.0, 14)])

    def today(self, options): return propose.new_list(self.first, options, "2026-01-01", lambda a: True, None)

    def propose(self, options, known=("arch",)):
        return propose.new_list(self.old, options, "2026-02-02", known.__contains__, lambda: {"build": "b2"})

    def test_a_better_model_goes_on_top_and_the_rest_stays(self):
        new = self.propose([option("good", 1.0, 14), option("better", 2.0, 16)])
        self.assertEqual(machines.ladder_at(new["rules"], MAC), ["better", "good", "small"])
        self.assertEqual(new["rules"][-1], {"ladder": ["small"]})
        self.assertEqual([m["id"] for m in new["models"]], ["better", "good", "small"])
        self.assertEqual((new["issued"], new["engine"], new["embedding"]), ("2026-02-02", {"build": "b1"}, self.old["embedding"]))

    def test_a_day_with_no_news_changes_nothing(self):
        self.assertEqual(self.propose([option("good", 1.0, 14)]), self.old)

    def test_a_model_already_listed_keeps_its_id_and_its_files(self):
        o = option("good-q4", 1.0, 14, repo="x/Good-GGUF")
        listed = pick.replace(o, files=({"url": "https://hf/x/Good-GGUF/resolve/1/a.gguf", "bytes": 14 * GB, "sha256": "1"},))
        found = pick.replace(o, id="the-good-q4", files=({"url": "https://hf/x/Good-GGUF/resolve/2/b.gguf", "bytes": 15 * GB, "sha256": "2"},))
        settled, = propose.settle_ids([found], {"models": [propose.as_model(listed)]})
        self.assertEqual((settled.id, settled.files), ("good-q4", listed.files))

    def test_llama_cpp_moves_only_for_a_model_that_needs_it(self):
        self.assertEqual(self.propose([option("better", 2.0, 16)], known=())["engine"], {"build": "b2"})


class BeforeSigning(unittest.TestCase):
    def test_a_file_from_anywhere_else_is_refused(self):
        good = json.loads((pathlib.Path(__file__).parent.parent / "docs/models.json").read_text())
        self.assertEqual(list(check.problems(good)), [])
        for url in ("https://huggingface.co/someone/x/resolve/" + "a" * 40 + "/x.gguf", "https://huggingface.co.evil.com/unsloth/x/resolve/" + "a" * 40 + "/x.gguf",
                    "https://huggingface.co/unsloth/x/resolve/main/x.gguf"):
            good["models"][0]["files"][0]["url"] = url
            self.assertEqual(len(list(check.problems(good))), 1, url)


if __name__ == "__main__": unittest.main()
