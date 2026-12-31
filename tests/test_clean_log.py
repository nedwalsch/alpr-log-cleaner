"""Run from the project folder:  python -m unittest discover tests"""
import contextlib
import csv
import io
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import clean_log as cl  # noqa: E402

WORDS = cl.load_words([os.path.join(ROOT, "safe_words.txt")])


class Rules(unittest.TestCase):
    def test_words(self):
        for given, want in {
            "stolen vehicle": "stolen vehicle", "burglary suspect 24-01877": "burglary suspect #",
            "robbery/assault": "robbery assault", "missing juvenile #4471": "missing juvenile #",
            "john smith": None, "stolen from smith": None, "warrant j": None, "123-45-6789": None, "": None,
            "suspect brown": None, "vehículo stolen": None, "stolen smith1990": "stolen #",
        }.items():
            self.assertEqual(cl.by_words(cl.norm(given), WORDS), want, given)

    def test_case_numbers(self):
        for ok in ("24-01877", "CR001234", "2024-012345", "24001877", "", "***"):
            self.assertEqual(cl.clean_case(ok), ok)
        for bad in ("000-12-3456", "000 12 3456", "000123456", "ssn000123456", "555-0142", "202-555-0142", "2025550142", "(202) 555-0142",
                    "01/02/1903", "1-2-1903", "01021903", "19030102", "1903-01-02", "dob 01-02-1903", "Smith", "24-01877 Smith", "a@example.com"):
            self.assertEqual(cl.clean_case(bad), cl.REMOVED, bad)

    def test_word_list_is_clean(self):
        self.assertTrue(all(w.isascii() and w.isalpha() and len(w) > 1 for w in WORDS))
        for w in ("smith", "brown", "white", "chase", "amber", "maria", "john"):
            self.assertNotIn(w, WORDS)


class WholeRun(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.log = os.path.join(self.dir.name, "log.csv")
        self.phrases = os.path.join(self.dir.name, "phrases.csv")

    def write(self, rows, name=None, enc="utf-8"):
        with open(name or self.log, "w", encoding=enc, newline="") as f:
            csv.writer(f).writerows(rows)

    def run_step(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cl.main([args[0], self.log, "--phrases", self.phrases, *args[1:]])
        return out.getvalue()

    def fails(self, *args):
        with self.assertRaises(SystemExit) as e:
            self.run_step(*args)
        return str(e.exception)

    def read(self):
        with open(cl.clean_name(self.log), encoding="utf-8-sig", errors="surrogateescape", newline="") as f:
            return list(csv.reader(f))

    def raw(self):
        with open(self.log, "rb") as f:
            return f.read()

    def big(self):
        rows = [["Org Name", "Reason", "Search Time", "License Plate"]]
        for i in range(40):
            rows.append(["Agency %d" % (i % 6), "Stolen, vehicle", "t%d" % i, "P%d" % i])
            rows.append(["Agency %d" % (i % 6), "fenwick dobbleton", "t%d" % i, "P%d" % i])
            rows.append(["Agency 1", "one agency only", "t%d" % i, "P%d" % i])
        rows += [["Agency 1", 'see "Quillfeather",\nline two', "t", "P"], ["Agency 2", "", "t", ""], ["Agency 3", "warrant 24-1", "t", "P"]]
        return rows

    LIMITS = ("--min-searches", "30", "--min-agencies", "5")

    def test_full(self):
        self.write(self.big())
        before = self.raw()
        self.run_step("phrases", *self.LIMITS)
        with open(self.phrases, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("stolen, vehicle", text)
        self.assertNotIn("one agency", text)
        self.assertIn("fenwick", text)  # a person has to catch this one
        with open(self.phrases, "w", encoding="utf-8") as f:
            f.write("\n".join(x for x in text.splitlines() if "fenwick" not in x))
        self.assertIn("License Plate", self.fails("clean", "--reviewed"))
        self.assertIn("--reviewed", self.fails("clean", "--remove-rest"))
        self.run_step("clean", "--reviewed", "--remove-rest")
        self.assertIn("The checks passed", self.run_step("check", "--remove-rest"))
        got = self.read()
        self.assertEqual(len(got), len(self.big()))
        self.assertEqual({r[1] for r in got[1:]}, {"stolen, vehicle", "removed", "", "warrant #"})
        self.assertEqual({r[3] for r in got[1:]}, {"removed", ""})
        self.assertEqual([r[2] for r in got], [r[2] for r in self.big()])
        self.assertEqual(self.raw(), before)

    def test_check_finds_a_bad_file(self):
        self.write(self.big())
        self.run_step("clean", "--words-only", "--remove-rest")
        good = self.read()
        for row, col, value in ((3, 1, "fenwick dobbleton"), (3, 3, "ABC123"), (3, 0, "Other"), (3, 2, "x")):
            bad = [list(r) for r in good]
            bad[row][col] = value
            self.write(bad, cl.clean_name(self.log))
            self.assertIn("Don't share", self.fails("check", "--words-only", "--remove-rest"))
        self.write(good[:-1], cl.clean_name(self.log))
        self.assertIn("Don't share", self.fails("check", "--words-only", "--remove-rest"))

    def test_stops_on_a_shifted_row(self):
        self.write(self.big() + [["Agency 1", "fenwick", "dobbleton", "t", "P"]])
        self.assertIn("columns near line", self.fails("clean", "--words-only", "--remove-rest"))
        self.assertEqual(os.listdir(self.dir.name), ["log.csv"])

    def test_needs_an_agency_column(self):
        self.write([["Name", "Reason"], ["x", "stolen"]])
        self.assertIn("--words-only", self.fails("phrases"))

    def test_encodings(self):
        rows = [["Org Name", "Reason"], ["Peña PD", "stolen vehicle"], ["B", "Peña"]]
        for enc in ("utf-8", "utf-8-sig", "utf-16", "latin-1"):
            self.write(rows, enc=enc)
            self.run_step("clean", "--words-only", "--overwrite")
            self.assertIn("The checks passed", self.run_step("check", "--words-only"))
            self.assertEqual([r[1] for r in self.read()], ["Reason", "stolen vehicle", "removed"])

    def test_sample(self):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        made = subprocess.run([sys.executable, os.path.join(ROOT, "sample", "make_sample.py")], env=env)
        self.assertEqual(made.returncode, 0)


if __name__ == "__main__":
    unittest.main()
