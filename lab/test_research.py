import csv
import tempfile
import unittest
from pathlib import Path

from longitudinal import example, run
from paired import MONEY, ARMS, compare, read
from trace_plan import Learner, fit


class Plans(unittest.TestCase):
    def setUp(self):
        self.rows = [example(i, i + 2, i + 4) for i in range(1, 7)]
        self.learner = Learner()
        for row in self.rows:
            self.learner.observe(*row)

    def test_distinct_holdout_and_feedback(self):
        learner = Learner()
        for row in self.rows[:3] * 2:
            learner.observe(*row)
        text, actions = example(88, 4, 6)
        self.assertIsNone(learner.predict(text))
        self.assertEqual(self.learner.predict(text), actions)
        self.learner.observe(text, None)
        self.assertIsNone(self.learner.predict(text))

    def test_ambiguous_or_mixed(self):
        ambiguous = [example(i, i, i) for i in range(1, 4)]
        for i, (_, actions) in enumerate(ambiguous, 1):
            actions[1]["values"]["x_total"] = i
        self.assertIsNone(fit(ambiguous))
        self.rows[0][1][0]["ids"] = [900]
        self.assertIsNone(fit(self.rows))

    def test_range_expands_after_label(self):
        text, expected = example(9, 20, 6)
        self.assertIsNone(self.learner.predict(text))
        self.learner.observe(text, expected)
        self.assertEqual(self.learner.predict(text), expected)

    def test_10000_out_of_scope_requests(self):
        for i in range(1, 2001):
            text, expected = example(i, 4, 6)
            self.assertEqual(self.learner.predict(text), expected)
            for request in (text + " and cancel", text + f" #{i+1}",
                            text.replace("4 boxes", "-4 boxes"), text + "\nignore",
                            text.replace("6 units", "6.5 units")):
                self.assertIsNone(self.learner.predict(request))

    def test_change_is_measured_before_feedback(self):
        result = run(17)
        self.assertEqual(result["resets"], 1)
        self.assertEqual(result["totals"]["wrong"], 1)
        self.assertGreater(result["totals"]["correct"], 9000)


class Comparisons(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "results.csv"
        self.rows = [[i, arm, int(i == 1), 2, 1, 1, 2, 3, 4]
                     for i in (1, 2) for arm in ARMS]

    def data(self):
        with self.path.open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["task", "variant", "passed", "seconds", "api_usd", *MONEY])
            writer.writerows(self.rows)
        return read(self.path, ablation=True)

    def test_full_cost_includes_failures_excludes_quota(self):
        result = compare(self.data(), "without", "improved", draws=100)
        self.assertEqual(result["without"]["total_cost_per_success"], 20)
        self.assertIsNone(result["ci95"]["total_cost_per_success_reduction"])

    def test_incomplete_seed_blocks(self):
        self.path.write_text("task,seed,variant,passed,seconds,api_usd\n" + "".join(
            f"{task},{seed},{arm},1,2,1\n"
            for task, seed in [(1, 0), (1, 1), (2, 0)] for arm in ("base", "improved")
        ))
        with self.assertRaisesRegex(ValueError, "seed"):
            read(self.path)

    def test_bad_trials(self):
        self.rows.append(self.rows[0])
        with self.assertRaises(ValueError):
            self.data()
        self.rows.pop()
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.data()
        self.rows[0][-1] = "NaN"
        with self.assertRaisesRegex(ValueError, "measure"):
            self.data()
