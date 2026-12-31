#!/usr/bin/env python3
"""Clean a license plate reader search log so it can be shared without the
personal details people typed into it.

Works on CSV files, including the ones Flock Safety's audit pages export.
Needs Python 3.8 or newer and nothing else. Nothing leaves your computer.

    python clean_log.py look    log.csv               what is in the file
    python clean_log.py phrases log.csv               lists the common reasons for you to read
    python clean_log.py clean   log.csv --reviewed --remove-rest    writes log-clean.csv
    python clean_log.py check   log.csv --remove-rest               compares the two files

The rule is to keep only what is known to be fine. A search reason stays when
many agencies typed the same thing, or when every word in it is on an approved
list. Everything else becomes "removed". It never tries to spot names.

The original file is only read, never changed.
MIT License. https://maxintel.org
"""
import argparse
import csv
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REMOVED = "removed"

# Columns with fixed values the system writes itself. These are kept.
KNOWN_OK = {
    "org name", "organization", "agency", "total networks searched",
    "total devices searched", "networks searched", "devices searched",
    "networkcount", "devicecount", "time frame", "search time", "searchdate",
    "search date", "search type", "searchtype", "offensetype", "offense type",
}
REASON_NAMES = {"reason", "search reason", "download reason"}
AGENCY_NAMES = {"org name", "org_name", "organization", "agency", "agency name"}
# Every other column has to be named with --keep, --remove or --case-numbers.
WHY_ASK = {
    "name": "who ran the search",
    "user": "who ran the search",
    "userid": "who ran the search",
    "license plate": "the plates that were searched",
    "plate": "the plates that were searched",
    "case #": "typed by hand, so names end up in it",
    "case number": "typed by hand, so names end up in it",
    "filters": "can hold plates and typed text",
    "text prompt": "typed by hand",
    "moderation": "can repeat typed text",
    "client ip": "the computer the search came from",
    "session id": "ties one person's searches together",
}
LEFTOVERS = (
    ("a number", re.compile(r"[0-9]")),
    ("an @ sign", re.compile(r"@")),
    ("dob, ssn, social or birth", re.compile(r"\b(dob|d\.o\.b|ssn|social|birth)", re.I)),
)


def stop(message):
    sys.exit("Stopped: " + message)


def norm(text):
    return " ".join(text.lower().split())


# ---------- reading and writing ----------

def encoding_of(path):
    with open(path, "rb") as f:
        head = f.read(4)
    if head[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "utf-16"
    return "utf-8-sig"


def open_csv(path):
    # Bytes that aren't valid UTF-8 are carried through unchanged.
    enc = encoding_of(path)
    errors = "strict" if enc == "utf-16" else "surrogateescape"
    return open(path, encoding=enc, errors=errors, newline="")


def rows_of(path):
    """Yields the header, then every row. Stops on a row that doesn't fit the
    header, because a shifted row could put a reason in a column we keep."""
    with open_csv(path) as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if not header:
            stop("%s is empty." % os.path.basename(path))
        header = [h.strip() for h in header]
        yield header
        for row in reader:
            if not row:
                continue
            if len(row) != len(header):
                stop("%s has %d columns near line %d, and the header has %d. Fix that row first." % (
                    os.path.basename(path), len(row), reader.line_num, len(header)))
            yield row


def find(header, names, wanted=None):
    low = [h.lower() for h in header]
    if wanted:
        if wanted.lower() not in low:
            stop("there is no column called %r. The columns are: %s" % (wanted, ", ".join(header)))
        return low.index(wanted.lower())
    for i, h in enumerate(low):
        if h in names:
            return i
    return None


def same_layout(paths):
    first = None
    for p in paths:
        rows = rows_of(p)
        header = next(rows)
        rows.close()
        low = [h.lower() for h in header]
        if len(set(low)) != len(low):
            stop("%s has two columns with the same name. Rename one first." % os.path.basename(p))
        if first is None:
            first = header
        elif low != [h.lower() for h in first]:
            stop("%s has different columns from the first file. Run it by itself." % os.path.basename(p))
    return first


def clean_name(path):
    base, ext = os.path.splitext(path)
    return base + "-clean" + ext


# ---------- what a reason may contain ----------

def load_words(paths):
    words = set()
    for p in paths:
        with open(p, encoding="utf-8-sig") as f:
            for line in f:
                line = line.split("#", 1)[0].strip().lower()
                if line:
                    words.add(line)
    return words


def load_phrases(path):
    with open(path, encoding="utf-8-sig", errors="surrogateescape", newline="") as f:
        rows = csv.DictReader(f)
        if not rows.fieldnames or "reason" not in rows.fieldnames:
            stop("%s has no 'reason' column." % path)
        return {norm(r["reason"]) for r in rows if (r["reason"] or "").strip()}


def by_words(key, words):
    """A reason made only of approved words comes back without punctuation, and
    with every number as '#'. Anything else gives None."""
    if not key.isascii():
        return None
    tokens = re.findall(r"[a-z0-9]+", key.replace("'", ""))
    plain = [t for t in tokens if t.isalpha()]
    if not plain or any(t not in words for t in plain):
        return None
    out = " ".join(t if t.isalpha() else "#" for t in tokens)
    return re.sub(r"#( #)+", "#", out)


class Reasons:
    def __init__(self, phrases, words):
        self.phrases, self.words, self.seen = phrases, words, {}

    def clean(self, value):
        key = norm(value)
        if not key:
            return ""
        if key in self.phrases:
            return key
        if key not in self.seen:
            if len(self.seen) > 500000:
                self.seen.clear()
            self.seen[key] = by_words(key, self.words) or REMOVED
        return self.seen[key]

    def allowed(self, value):
        if value in ("", REMOVED) or value in self.phrases:
            return True
        return all(t == "#" or t in self.words for t in value.split())


CASE = re.compile(r"[A-Za-z]{0,4}[ -]?[0-9][0-9 -]*[A-Za-z]{0,2}")
NOT_CASE = re.compile(
    r"[A-Za-z]{0,4}[ -]?("
    r"[0-9]{3}[ -]?[0-9]{2}[ -]?[0-9]{4}"                     # Social Security number
    r"|1?[ -]?[0-9]{3}[ -]?[0-9]{3}[ -]?[0-9]{4}|[0-9]{3}[ -][0-9]{4}"  # phone
    r"|(0?[1-9]|1[0-2])[ -](0?[1-9]|[12][0-9]|3[01])[ -]((19|20)?[0-9]{2})"  # date
    r"|(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])(19|20)[0-9]{2}"
    r"|(19|20)[0-9]{2}[ -]?(0[1-9]|1[0-2])[ -]?(0[1-9]|[12][0-9]|3[01])"
    r")[A-Za-z]{0,2}")


def clean_case(value):
    v = value.strip()
    if not v or set(v) <= {"*"}:
        return value
    return value if CASE.fullmatch(v) and not NOT_CASE.fullmatch(v) else REMOVED


# ---------- the four steps ----------

def plan(header, args):
    """Decides what happens to each column, and stops if one is undecided."""
    low = [h.lower() for h in header]
    reason = find(header, REASON_NAMES, args.reason)
    if reason is None:
        stop("no reason column found. Name it with --reason.")
    todo = {reason: "reason"}
    for names, what in ((args.also_reason, "reason"), (args.case_numbers, "case"),
                        (args.keep, "keep"), (args.remove, "remove")):
        for n in names:
            i = find(header, (), n)
            if i in todo and todo[i] != what:
                stop("%r was given two different instructions." % header[i])
            todo[i] = what
    undecided = []
    for i, h in enumerate(low):
        if i not in todo:
            if h in KNOWN_OK:
                todo[i] = "keep"
            elif args.remove_rest:
                todo[i] = "remove"
            else:
                undecided.append("  %-16s %s" % (header[i], WHY_ASK.get(h, "not a column this tool knows")))
    if undecided:
        stop("these columns need a decision from you.\n%s\n"
             "Add --keep \"NAME\" or --remove \"NAME\" for each, or --remove-rest for all of them.\n"
             "--case-numbers \"NAME\" keeps only values that look like a case number.\n"
             "What you may or must release depends on your state's records law." % "\n".join(undecided))
    return todo


def do_look(args):
    for p in args.files:
        rows = rows_of(p)
        header = next(rows)
        filled, n = [0] * len(header), 0
        for row in rows:
            n += 1
            for i, v in enumerate(row):
                if v.strip():
                    filled[i] += 1
        reason = find(header, REASON_NAMES, args.reason)
        print("%s: %s rows" % (os.path.basename(p), format(n, ",")))
        for i, h in enumerate(header):
            low = h.lower()
            note = "cleaned" if i == reason else "kept" if low in KNOWN_OK else "you decide: " + WHY_ASK.get(low, "not a column this tool knows")
            print("  %-26s %12s filled   %s" % (h, format(filled[i], ","), note))


def do_phrases(args):
    header = same_layout(args.files)
    reason = find(header, REASON_NAMES, args.reason)
    agency = find(header, AGENCY_NAMES, args.agency)
    if reason is None:
        stop("no reason column found. Name it with --reason.")
    if agency is None:
        stop("no agency column found, so common phrases can't be counted. This is normal for a log of\n"
             "one department's own searches. Skip this step and run clean with --words-only.")
    count, new = Counter(), Counter()
    words = load_words(args.words)
    for p in args.files:
        rows = rows_of(p)
        next(rows)
        for row in rows:
            key = norm(row[reason])
            if key and not re.search(r"[0-9]", key):
                count[key] += 1
    often = {k for k, n in count.items() if n >= args.min_searches}
    for k, n in count.items():
        for t in set(re.findall(r"[a-z]+", k)):
            if len(t) > 1 and t not in words:
                new[t] += n
    new = {t: n for t, n in new.items() if n >= args.min_searches}
    who, who_word = {k: set() for k in often}, {t: set() for t in new}
    for p in args.files:
        rows = rows_of(p)
        next(rows)
        for row in rows:
            key = norm(row[reason])
            if key not in count:
                continue
            a = norm(row[agency])
            if key in who and len(who[key]) < args.min_agencies:
                who[key].add(a)
            for t in re.findall(r"[a-z]+", key):
                if t in who_word and len(who_word[t]) < args.min_agencies:
                    who_word[t].add(a)
    keep = sorted((k for k in often if len(who[k]) >= args.min_agencies), key=lambda k: (-count[k], k))
    more = sorted((t for t in new if len(who_word[t]) >= args.min_agencies), key=lambda t: (-new[t], t))
    if os.path.exists(args.phrases) and not args.overwrite:
        stop("%s already exists. If you've read it, go on to clean. To make it again, add --overwrite." % args.phrases)
    with open(args.phrases, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        w = csv.writer(f)
        w.writerow(["reason", "searches"])
        w.writerows((k, count[k]) for k in keep)
    side = os.path.splitext(args.phrases)[0] + "-words.csv"
    with open(side, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["word", "searches"])
        w.writerows((t, new[t]) for t in more)
    print("%s common phrases saved to %s" % (format(len(keep), ","), args.phrases))
    print("%s common words that aren't on the approved list saved to %s" % (format(len(more), ","), side))
    print("Read the phrases and delete any line with a name in it. Then run clean with --reviewed.")


def rules(args):
    words = load_words(args.words)
    if args.words_only:
        return Reasons(set(), words)
    if not os.path.exists(args.phrases):
        stop("%s doesn't exist yet. Run the phrases step first, or add --words-only." % args.phrases)
    return Reasons(load_phrases(args.phrases), words)


def do_clean(args):
    header = same_layout(args.files)
    todo = plan(header, args)
    if not args.words_only and not args.reviewed:
        stop("read %s first and delete any line with a name in it. Then add --reviewed." % args.phrases)
    reasons = rules(args)
    for p in args.files:
        out = clean_name(p)
        if os.path.exists(out) and not args.overwrite:
            stop("%s already exists. Add --overwrite to replace it." % out)
        part = out + ".part"
        n, gone = 0, Counter()
        rows = rows_of(p)
        next(rows)
        enc = "utf-8" if encoding_of(p) == "utf-16" else "utf-8-sig"
        with open(p, "rb") as f:
            if f.read(3) != b"\xef\xbb\xbf":
                enc = "utf-8"
        try:
            with open(part, "w", encoding=enc, errors="surrogateescape", newline="") as f:
                w = csv.writer(f)
                w.writerow(header)
                for row in rows:
                    n += 1
                    for i, what in todo.items():
                        v = row[i]
                        if what == "keep" or not v.strip():
                            continue
                        row[i] = reasons.clean(v) if what == "reason" else clean_case(v) if what == "case" else REMOVED
                        if row[i] == REMOVED:
                            gone[i] += 1
                    w.writerow(row)
            os.replace(part, out)
        finally:
            if os.path.exists(part):
                os.remove(part)
        print("%s: %s rows" % (os.path.basename(out), format(n, ",")))
        for i in sorted(todo):
            if todo[i] != "keep":
                print("  %-26s %12s marked removed" % (header[i], format(gone[i], ",")))
    print("Now run check with the same options.")


def do_check(args):
    header = same_layout(args.files)
    todo = plan(header, args)
    reasons = rules(args)
    bad_total = 0
    for p in args.files:
        out = clean_name(p)
        if not os.path.exists(out):
            stop("%s doesn't exist. Run clean first." % out)
        a, b = rows_of(p), rows_of(out)
        problems, left, kept, filled, n = Counter(), Counter(), Counter(), Counter(), 0
        if next(a) != next(b):
            problems["different header"] += 1
        end = object()
        while True:
            x, y = next(a, end), next(b, end)
            if x is end and y is end:
                break
            if x is end or y is end:
                problems["different number of rows"] += 1
                break
            n += 1
            for i, what in todo.items():
                if what == "keep":
                    if x[i] != y[i]:
                        problems["changed value in " + header[i]] += 1
                    continue
                if x[i].strip():
                    filled[i] += 1
                    kept[i] += y[i] != REMOVED
                elif y[i].strip():
                    problems["new value in " + header[i]] += 1
                if what == "remove" and y[i].strip() not in ("", REMOVED):
                    problems["value left in " + header[i]] += 1
                elif what == "case" and clean_case(y[i]) != y[i] and y[i] != REMOVED:
                    problems["value left in " + header[i]] += 1
                elif what == "reason":
                    if not reasons.allowed(y[i]):
                        problems["reason that isn't allowed in " + header[i]] += 1
                    for label, rx in LEFTOVERS:
                        if rx.search(y[i]):
                            left[label] += 1
        print("%s: %s rows compared" % (os.path.basename(out), format(n, ",")))
        for i in sorted(filled):
            print("  %-26s %.1f%% of filled values kept" % (header[i], 100.0 * kept[i] / filled[i]))
        for label, _ in LEFTOVERS:
            print("  reasons with %-28s %s" % (label, format(left[label], ",")))
        for k, v in problems.items():
            print("  PROBLEM: %s (%s)" % (k, format(v, ",")))
        bad_total += sum(problems.values())
    if bad_total:
        sys.exit("Don't share this file yet.")
    print("The checks passed. Look through the clean file yourself before you share it.")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("look", "phrases", "clean", "check"))
    ap.add_argument("files", nargs="+", metavar="FILE", help="one or more CSV files with the same columns")
    ap.add_argument("--keep", action="append", default=[], metavar="COLUMN", help="leave this column as it is")
    ap.add_argument("--remove", action="append", default=[], metavar="COLUMN", help="replace every value in this column")
    ap.add_argument("--remove-rest", action="store_true", help="replace every value in the columns you haven't named and the tool doesn't know")
    ap.add_argument("--case-numbers", action="append", default=[], metavar="COLUMN", help="keep only values that look like a case number")
    ap.add_argument("--reason", metavar="COLUMN", help="the reason column, if it has another name")
    ap.add_argument("--also-reason", action="append", default=[], metavar="COLUMN", help="a second column to clean the same way")
    ap.add_argument("--agency", metavar="COLUMN", help="the agency column, if it has another name")
    ap.add_argument("--min-searches", type=int, default=1000, metavar="N", help="a common phrase was typed at least this often (1000)")
    ap.add_argument("--min-agencies", type=int, default=25, metavar="N", help="and by at least this many agencies (25)")
    ap.add_argument("--phrases", default="phrases.csv", metavar="FILE", help="the phrase list (phrases.csv)")
    ap.add_argument("--words", action="append", default=[], metavar="FILE", help="your own approved words, one per line, on top of the built-in list")
    ap.add_argument("--words-only", action="store_true", help="use only the word list, for logs with no agency column")
    ap.add_argument("--reviewed", action="store_true", help="you have read the phrase list")
    ap.add_argument("--overwrite", action="store_true", help="replace files from an earlier run")
    args = ap.parse_args(argv)
    csv.field_size_limit(10 ** 9)
    for p in args.files:
        if not os.path.exists(p):
            stop("can't find %s" % p)
    args.words = [os.path.join(HERE, "safe_words.txt")] + args.words
    {"look": do_look, "phrases": do_phrases, "clean": do_clean, "check": do_check}[args.step](args)


if __name__ == "__main__":
    main()
