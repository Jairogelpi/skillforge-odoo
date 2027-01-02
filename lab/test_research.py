import csv
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from longitudinal import example, run
from paired import MONEY, ARMS, compare, read
from trace_plan import Learner, fit

# The program's own readers. They do not need Odoo.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addons/odoo_ai_skillforge/tools"))
import reserved  # noqa: E402
import retell  # noqa: E402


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


class Wordings(unittest.TestCase):
    known = ['Pon el color 7 a los contactos de "Vigo"', 'Borra los avisos de "Vigo" con 7 días']

    def told(self, text, answer):
        return retell.rewrite(text, retell.fitting(text, self.known), answer)

    def test_values_are_copied(self):
        text = "A los de «Ávila 3» ponles 5"
        want = 'Pon el color 5 a los contactos de "Ávila 3"'
        for values in ('["V2", "V1"]', '["5", "Ávila 3"]', '["#V2", "V1"]'):
            self.assertEqual(self.told(text, f'{{"known": 1, "values": {values}}}'), want, values)
        for answer in ('{"known": 0, "values": []}', '{"known": 3, "values": ["V2", "V1"]}', '{"known": true, "values": ["V2", "V1"]}',
                       '{"known": 1, "values": ["V2"]}', '{"known": 1, "values": ["V2", "V2"]}', '{"known": 1, "values": ["6", "V1"]}',
                       '{"known": 1, "values": ["V1", "V2"]}', "nothing", "[]"):
            self.assertIsNone(self.told(text, answer), answer)

    def test_other_kinds_are_not_asked(self):
        self.assertEqual(retell.fitting("A los de «Ávila» ponles un color", self.known), [])

    def test_only_a_clear_yes(self):
        self.assertTrue(retell.agrees('```json\n{"differences": [], "same": true}\n```'))
        for answer in ('{"same": false}', '{"same": "true"}', "same", ""):
            self.assertFalse(retell.agrees(answer))
        self.assertTrue(retell.orders('{"kind": "order"}'))
        for answer in ('{"kind": "wish"}', '{"same": true}', "order", ""):
            self.assertFalse(retell.orders(answer))


class Phrases(unittest.TestCase):
    def test_value_has_its_own_number(self):
        self.assertIn("5", reserved.value_of({"task": 0, "n": 7, "v": 5}))
        self.assertIn("7", reserved.value_of({"task": 0, "n": 7}))

    def test_batches_that_fail_together_count_less(self):
        self.assertEqual(reserved.spread([[True, False]] * 50), 1)
        self.assertGreater(reserved.spread([[True] * 8] * 45 + [[False] * 8] * 5), 7)
        self.assertEqual(reserved.spread([[True] * 8] * 5), 1)

    def test_no_quota_stops(self):
        refuse = mock.Mock(side_effect=reserved.error.HTTPError("", 429, "Too Many Requests", {}, None))
        with mock.patch.object(reserved.request, "urlopen", refuse), mock.patch.object(reserved.threading, "Event"), \
                mock.patch.dict("os.environ", AI_GATEWAY_API_KEY="x"), self.assertRaisesRegex(RuntimeError, "429"):
            reserved.call("model", "", "")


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
