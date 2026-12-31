#!/usr/bin/env python3
"""Makes sample/network_audit.csv: 4,000 invented searches in the layout of a
Flock Safety network audit export. Every agency, officer, plate, name and number
is made up. No real Social Security number starts with 000, and 555-01xx phone
numbers are set aside for fiction."""
import csv
import os
import random

r = random.Random(7)
AGENCIES = ["%s %s" % (a, b) for a in ("Maple Falls", "Cedar Point", "Stonebrook", "Harbor View", "Pine Hollow", "Red Mesa")
            for b in ("OH PD", "TX PD", "GA SO", "IL PD", "CA PD")]
COMMON = ["stolen vehicle"] * 9 + ["Stolen Vehicle"] * 4 + ["investigation"] * 8 + ["welfare check"] * 3 + ["warrant"] * 3 + \
         ["hit and run"] * 4 + ["burglary"] * 3 + ["immigration"] * 2 + ["AMBER Alert"]
# Typed often and by many agencies, but it's a name: the reason a person has to read the list.
FAMOUS = "zebulon quackenfuss"
WORDS_ONLY = ["burglary suspect 24-01877", "stolen veh, silver sedan", "robbery/assault", "missing juvenile #4471", "traffic stop"]
PRIVATE = ["Fenwick Dobbleton dob 01/02/1903", "ssn 000-12-3456", "looking for Marigold Pennyfeather", "call 555-0142 re warrant",
           "ex wife of Ofc Bramblewick", "stolen from T. Wigglesworth", "fdobbleton@example.com", "suspect Quillfeather"]
CASES = ["24-%05d", "CR%06d", "2024-%06d"]
BAD_CASES = ["000-12-3456", "01/02/1903", "Pennyfeather", "555-0142"]
HEAD = ["Name", "Org Name", "Total Networks Searched", "Total Devices Searched", "Time Frame", "License Plate", "Reason", "Case #",
        "Filters", "Search Time", "Search Type", "Text Prompt", "Moderation"]


def reason():
    x = r.random()
    if x < .80:
        return r.choice(COMMON)
    if x < .83:
        return FAMOUS
    if x < .90:
        return r.choice(WORDS_ONLY)
    return r.choice(PRIVATE) if x < .97 else ""


with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "network_audit.csv"), "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(HEAD)
    for i in range(4000):
        x = r.random()
        case = "" if x < .5 else r.choice(BAD_CASES) if x > .95 else r.choice(CASES) % r.randint(1, 99999)
        w.writerow(["Officer %03d" % r.randint(1, 240), r.choice(AGENCIES), r.randint(800, 6000), r.randint(9000, 80000),
                    "Last %d days" % r.choice((1, 7, 30)), "SMPL%03d" % r.randint(0, 999), reason(), case, "",
                    "%02d/%02d/2026, %02d:%02d:00 PM UTC" % (r.randint(1, 12), r.randint(1, 28), r.randint(1, 12), r.randint(0, 59)),
                    "lookup", "", ""])
