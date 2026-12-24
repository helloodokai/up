"""Reading published results, estimating the missing ones, and reading a model's header. All made up."""
import pathlib, struct, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "research"))
import estimate, evidence, gguf


class Names(unittest.TestCase):
    def test_one_model_under_many_names(self):
        for name in ("gemma-4-26B-A4B-it-qat", "google/gemma-4-26B-A4B-it", "Gemma 4 26B A4B (high)"):
            self.assertEqual(evidence.squash(name), "gemma426ba4b", name)
        self.assertEqual(evidence.squash("Gemma 4 12B Unified"), evidence.squash("gemma-4-12B-it"))

    def test_a_name_without_its_size_is_that_model_only_when_there_is_one(self):
        self.assertEqual(evidence.same_names(["Muse Glimmer 1.5", "Muse-Glimmer-1.5-30B"])["museglimmer1.5"], "museglimmer1.530b")
        self.assertNotIn("qwen3.5", evidence.same_names(["Qwen3.5", "Qwen3.5-9B", "Qwen3.5-27B"]))


class Cards(unittest.TestCase):
    """The table of results a maker prints for its own model."""
    MARKDOWN = "| Benchmark | Mine 9B | Other 9B |\n|:--|--:|--:|\n| **GPQA Diamond** | 81.7% | 90 |\n| MMLU-Pro | 0.825 | 70 |\n| Layers | 32 | 40 |\n"
    HTML = "<table><tr><th></th><th>Mine-9B</th></tr><tr><td colspan=2>Reasoning</td></tr><tr><td>GPQA</td><td>81.7</td></tr><tr><td>Terminal-Bench 2.1</td><td>--</td></tr></table>"

    def test_only_its_own_column_and_only_tests_we_know(self):
        self.assertEqual(evidence.own_results(self.MARKDOWN, "maker/Mine-9B"), {"gpqa": 81.7, "mmlu-pro": 82.5})
        self.assertEqual(evidence.own_results(self.HTML, "maker/Mine-9B"), {"gpqa": 81.7})
        self.assertEqual(evidence.own_results(self.HTML, "maker/Mine-4B"), {})

    def test_how_makers_write_the_same_test(self):
        for name, test in (("Agentic coding<br>SWE-bench Pro", "swe-bench pro"), ("DeepSWE v1.1 (mini_swe_agent_v2)", "deepswe"), ("HLE (no tools)", "hle"),
                           ("Terminal Bench 2.1 (Terminus)", "terminal-bench 2.1"), ("SuperGPQA", None), ("HLE (with tools)", None), ("HLE (w/ tools)", None), ("GPQA (AA)", None)):
            card = f"| | Mine 1.5 (xhigh) | Other |\n|--|--|--|\n| {name} | 50 | 60 |\n| x | 1 | 2 |"
            self.assertEqual(evidence.own_results(card, "maker/Mine-1.5-30B"), {test: 50} if test else {}, name)

    def test_tests_we_do_not_know_yet_are_named(self):
        self.assertEqual(evidence.unknown_tests(self.MARKDOWN, "maker/Mine-9B"), {"layers"})


class Scale(unittest.TestCase):
    def test_every_test_counts_from_its_own_average(self):
        table = {"chat": {f"M{i}": 1000 + 10 * i for i in range(10)}, "gpqa": {f"M{i}": 50 for i in range(10)}}
        on = evidence.one_scale(table)
        self.assertAlmostEqual(sum(row["chat"] for row in on.values()), 0)
        self.assertGreater(on["M9"]["chat"], on["M8"]["chat"])

    def test_yesterdays_models_do_not_set_the_scale(self):
        old = {f"Old{i}": 500 for i in range(10)}
        new = {f"New{i}": 1000 + i for i in range(12)}      # one more than half
        self.assertFalse(any(m.startswith("Old") for m in evidence.one_scale({"chat": old | new, "gpqa": old | new})))


class Estimates(unittest.TestCase):
    """Four tests that all follow one hidden talent, and one model that has not taken them all."""
    def setUp(self):
        talent = [i / 10 - 1 for i in range(21)]
        self.rows = {f"m{i}": {"chat": t, "coding": -t, "gpqa": t, "hle": t, "ifbench": t} for i, t in enumerate(talent)}
        del self.rows["m20"]["chat"], self.rows["m0"]["chat"]
        self.model = estimate.fit(self.rows)

    def test_a_missing_score_is_worked_out_from_the_others(self):
        high, low = (self.model.guess(self.rows[m], "chat") for m in ("m20", "m0"))
        self.assertGreater(high.mean, 0.6)
        self.assertLess(low.mean, -0.6)

    def test_the_less_there_is_to_go_on_the_less_sure(self):
        self.assertGreater(self.model.guess({"hle": 1.0}, "chat").sd, self.model.guess(self.rows["m20"], "chat").sd)

    def test_a_measured_score_is_taken_as_it_is_and_an_estimate_is_careful(self):
        found = estimate.skills(self.model, self.rows["m20"])
        self.assertEqual((found["coding"].mean, found["coding"].measured), (-1.0, True))
        self.assertFalse(found["chat"].measured)
        self.assertLess(found["chat"].careful, found["chat"].mean)

    def test_hiding_what_is_known_shows_how_good_the_estimates_are(self):
        result = estimate.trust(self.rows)
        self.assertLess(result.error, 0.5 * result.knowing_nothing)


def header(tensors, meta):
    text = lambda s: struct.pack("<Q", len(s)) + s.encode()
    out = b"GGUF" + struct.pack("<IQQ", 3, len(tensors), len(meta))
    for k, v in meta.items(): out += text(k) + (struct.pack("<I", 8) + text(v) if isinstance(v, str) else struct.pack("<II", 4, v))
    at = 0
    for name, size in tensors: out += text(name) + struct.pack("<IQIQ", 1, size, 0, at); at += size
    out += b"\0" * (-len(out) % 32)
    return out, len(out) + at


class Headers(unittest.TestCase):
    def reads(self, tensors, **meta):
        data, total = header(tensors, {"general.architecture": "a", **{f"a.{k}": v for k, v in meta.items()}})
        return gguf.reads([gguf.parse(data, total)])

    def test_all_of_an_ordinary_model_is_read_for_each_token(self):
        self.assertEqual(self.reads([("blk.0.x", 320), ("token_embd.weight", 64)]), 384)

    def test_tables_that_are_only_looked_things_up_in_are_not_read_through(self):
        self.assertEqual(self.reads([("blk.0.x", 320), ("token_embd.weight", 64), ("output.weight", 96), ("per_layer_token_embd.weight", 640)]), 416)

    def test_only_the_experts_asked_are_read(self):
        self.assertEqual(self.reads([("blk.0.ffn_up_exps.weight", 320), ("blk.0.x", 32)], expert_count=10, expert_used_count=2), 96)

    def test_layers_that_run_three_times_are_read_three_times(self):
        self.assertEqual(self.reads([("blk.0.x", 32), ("blk.1.x", 32), ("blk.2.x", 32)], **{"loop.start": 1, "loop.end": 2, "loop.count": 3}), 160)

    def test_half_a_header_asks_for_more(self):
        data, total = header([("blk.0.x", 320)], {"general.architecture": "a"})
        self.assertIsNone(gguf.parse(data[:40], total))


if __name__ == "__main__": unittest.main()
