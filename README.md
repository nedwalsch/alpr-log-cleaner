# ALPR Log Cleaner

This cleans a license plate reader search log so you can share it without the personal details people typed into it.
It works on the CSV files that Flock Safety's audit pages export, and on most others with a reason column.

Officers type the search reason by hand, so names, birth dates and phone numbers can end up in it.
Deleting the whole column hides why police searched. This keeps the reasons that are safe to keep.

It runs on your own computer, and nothing gets uploaded.
You need [Python](https://www.python.org/downloads/) 3.8 or newer. There's nothing else to install.

## How it decides

It doesn't try to spot names, because that always misses some. It keeps only what's known to be fine.

- **Common phrases.** If lots of agencies typed the same thing lots of times, it's something like "stolen vehicle". A person reads that list before it's used.
- **Approved words.** A reason stays if every word in it is on the list in `safe_words.txt`. Numbers become `#`.
- **Everything else** becomes `removed`, so readers can see something was there.

| Typed in the log | In the clean file |
|---|---|
| Stolen Vehicle | stolen vehicle |
| burglary suspect 24-01877 | burglary suspect # |
| Fenwick Dobbleton dob 01/02/1903 | removed |
| stolen from T. Wigglesworth | removed |

(Those people are made up.)

## Try it on the sample

The sample is 4,000 invented searches. Open a terminal in this folder and run:

```
python clean_log.py look sample/network_audit.csv
python clean_log.py phrases sample/network_audit.csv --min-searches 50 --min-agencies 10
```

Open `phrases.csv` and read it. One line is a name, "zebulon quackenfuss", that lots of made-up agencies searched for.
Delete that line and save. Then:

```
python clean_log.py clean sample/network_audit.csv --reviewed --remove-rest --case-numbers "Case #"
python clean_log.py check sample/network_audit.csv --remove-rest --case-numbers "Case #"
```

The clean copy is `sample/network_audit-clean.csv`.

## Use it on a real log

**1. Look.** `python clean_log.py look log.csv` lists the columns and says which ones need a decision.

**2. List the common phrases.** `python clean_log.py phrases log.csv` makes two files:

- `phrases.csv` has the phrases typed at least 1,000 times by at least 25 agencies, with no numbers in them. For one month of searches, try `--min-searches 100`.
- `phrases-words.csv` has common words that aren't on the approved list. Put the good ones in a text file, one per line, and add `--words myfile.txt` to every step.

**3. Read `phrases.csv`.** Delete any line with a name in it. A wanted person's name can be typed by hundreds of agencies.

**4. Clean.** `python clean_log.py clean log.csv --reviewed` writes `log-clean.csv`.
It stops and asks about any column that could identify someone, like the officer, the plate or the case number. For each one, add:

- `--keep "Name"` to leave it alone
- `--remove "License Plate"` to replace every value
- `--case-numbers "Case #"` to keep only values that look like a case number
- `--remove-rest` to replace every column you didn't mention

**5. Check.** `python clean_log.py check log.csv` with the same options compares the two files row by row.
Then look through the clean file yourself before you share it.

If the log came in several files, list them all: `python clean_log.py phrases july.csv august.csv`.

If it only covers your own department, it may have no agency column. Skip steps 2 and 3, and add `--words-only` to the last two.

## Don't remove more than you have to

These logs show the public how the cameras get used.
The agency, the time, the number of networks and the search type don't need cleaning, so they're always kept.
Words like "immigration" and "protest" are on the approved list on purpose.

What you have to release, and what you can hold back, depends on your state's records law.
I'm not a lawyer, and this isn't legal advice.

## Keep the original

This makes a copy, and the original file is never changed. Keep the original, because records laws can still cover it.
Don't open and save a big log in Excel, because it drops everything past 1,048,576 rows.

Flock says it will start deleting audit logs more than two years old on February 1, 2027.
[Here's how to save yours first](https://maxintel.org/flock-audit-log-deletion-2027.html).

## How well it works

I ran it on three real logs that police departments had already released, 1,552,043 searches in all.
I used `--min-searches 100` and didn't add any words.

- It kept a reason on 1,054,083 of them, or 67.9%.
- No numbers were left in the reasons, apart from being shown as `#`.
- I read every common phrase that had a word off the list, plus 150 of the rarer reasons it kept, picked at random. I found no names.
- The biggest log, 783,870 rows, took about 3 seconds to clean.

## What it can miss

- **Last names that are also ordinary words.** "House" and "case" are on the list. The most common ones, like "brown" and "park", are left off.
- **A name in `phrases.csv` that you didn't delete.** That's why a person has to read it.
- **Any column you chose to keep.** A plate, an officer's name or a case number can still point to someone. A case number may also point to an open case.
- **Plain facts that add up.** A small town, an exact time and "missing juvenile" may be enough to tell who it was.

## Tests

```
python -m unittest discover tests
```

## License

MIT. You can use it, change it and share it. The full text is in `LICENSE`.

Made by [Max Intel](https://maxintel.org). It has no connection to Flock Safety.
