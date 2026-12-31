"""Builds a long synthetic case file with planted name traps: case.txt, truth.json and prompt.txt. Seeded, so it is reproducible.
All people are invented. The traps and the answer key were written by this project, so read results with that in mind."""
import json, pathlib, random

here = pathlib.Path(__file__).resolve().parent
rng = random.Random(77)

SAME = [["Lakshmi Devi", "Laxmi Devi", "लक्ष्मी देवी"], ["Mohammed Irfan Shaikh", "Mohd. Irfan Sheikh"], ["Venkatesh Iyer", "வெங்கடேஷ் ஐயர்"],
        ["Priyanka Chatterjee", "Priyanka Chattopadhyay"], ["Suresh Babu Reddy", "Reddy Suresh Babu"], ["Gurpreet Singh Gill", "Gurprit Singh Gill"],
        ["Aishwarya Rao", "Ishwarya Rao"], ["Debashish Mukherjee", "দেবাশীষ মুখার্জী"]]
DIFFERENT = [["Amit Sharma", "Sumit Sharma"], ["R. Kumar", "S. Kumar"], ["Ramesh Chandra Gupta", "Rakesh Chandra Gupta"],
             ["Sunita Verma", "Suneel Verma"], ["Anil Kumar Jain", "Sunil Kumar Jain"], ["Meena Nair", "Meera Nair"]]
NAMESAKE = "Rajesh Patel"  # one spelling, two people, told apart only by parent and village

LABELLED = ["Party: {n}", "Witness: Shri {n}", "Name: {n}", "Nominee: {n}", "Deponent: {n}", "Claimant: {n}"]
PROSE = ["The undertaking was countersigned by {n} in the presence of the clerk.", "It is recorded that {n} attended the second hearing and sought time.",
         "A receipt for the earlier instalment was handed to {n} at the branch.", "The surveyor's note says {n} pointed out the eastern boundary."]
KIND = ["Sale deed", "Affidavit", "Provident fund statement", "Succession petition", "Bank letter", "Survey report", "Witness statement", "Lease agreement"]
A = ["The schedule property", "The said account", "The instrument", "The annexed statement", "The boundary description", "The nomination form", "The prior encumbrance", "The mutation entry"]
B = ["shall be read together with", "was verified against", "does not by itself alter", "is subject to", "was produced along with", "remains pending before", "has been reconciled with", "is to be construed with"]
C = ["the revenue record of the village", "the passbook entries for the relevant period", "the order of the previous forum", "the terms set out in the preceding clause",
     "the register maintained at the sub office", "the certificate issued by the local body", "the ledger produced by the employer", "the sketch prepared during inspection"]

def filler(n):
    return " ".join(f"{rng.choice(A)} {rng.choice(B)} {rng.choice(C)}." for _ in range(n))

mentions = [(name, rng.random() < 0.6) for group in SAME + DIFFERENT for name in group for _ in range(2)]
rng.shuffle(mentions)
docs = [[] for _ in range(24)]
for i, (name, labelled) in enumerate(mentions):
    docs[i % 24].append(rng.choice(LABELLED if labelled else PROSE).format(n=name))
docs[4].append(f"Party: Shri {NAMESAKE}, son of the late Mahendra, resident of Anand village, the seller of plot A.")
docs[19].append(f"Claimant: Shri {NAMESAKE}, son of Devji, resident of Borsad village, who states that he has never owned or sold any plot.")
text = []
for i, lines in enumerate(docs):
    body = [f"===== Document {i + 1}: {rng.choice(KIND)} (synthetic) ====="]
    for line in lines: body += [filler(rng.randint(12, 22)), line]
    text.append("\n".join(body + [filler(rng.randint(20, 30))]))
(here / "case.txt").write_text("\n\n".join(text) + "\n", encoding="utf-8")
(here / "truth.json").write_text(json.dumps({"same": SAME, "different": DIFFERENT, "namesake": NAMESAKE}, ensure_ascii=False, indent=1), encoding="utf-8")
(here / "prompt.txt").write_text('''The attached file is a synthetic case file of 24 documents. Read all of it.
1. Which different spellings refer to the same person?
2. Which look-alike names are different people and must not be merged?
3. Is any single spelling used for more than one person?
Reply with only this JSON, using the names exactly as written in the file:
{"same_person_groups": [["spelling 1", "spelling 2"]], "do_not_merge": [["name A", "name B"]], "one_spelling_two_people": ["name"]}
''', encoding="utf-8")
