"""Regenerate the synthetic fixtures in data/sample/ (Faker, fixed seed).

Everything here is invented: names come from Faker, companies from a fixed list of fictional
names, and every address is @example.com.

Files written:
    sent_mail.json    one sender's sent folder: hand-written notes mixed with mail-merges
    contacts.json     contacts to draft for, each with signals (possible hooks)
    mock_quirks.json  habits the mock LLM shows on a first attempt, per contact
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from faker import Faker

SEED = 7
OUT = Path(__file__).resolve().parent.parent / "data" / "sample"

SENDER = {"id": "sender-001", "first_name": "Alex", "email": "alex@example.com"}

COMPANIES = [
    "Northwind Outfitters", "Bluehollow Coffee", "Acme Studio", "Lumen Pet Co",
    "Harbor & Pine", "Copperleaf Skincare", "Tallgrass Foods", "Juniper Mobility",
    "Fieldnote Audio", "Saltline Swim", "Orchard Health", "Brightwell Bikes",
]
PROJECTS = [
    "holiday spot", "product launch film", "founder interview series", "spring campaign",
    "retail pop-up shoot", "brand anthem", "social cutdowns", "packaging reveal",
]

OPENERS = [
    "The {project} for {company} back in {year} still comes up in our reviews.",
    "{company} and our {year} {project} came up in a meeting today.",
    "Been a minute since the {company} {project} in {year}.",
    "Your {year} {project} at {company} is still the fastest turnaround we have done.",
    "Ran into a {company} alum who still talks about the {project}.",
    "That {project} note from {company} is still pinned on my desk.",
    "Loved the new {company} site, a long way from our {year} {project}.",
    "Rewatched the {company} {project} last night and it holds up.",
    "Congrats on the {company} move, big step after the {project}.",
    "Pulled the {company} {project} files today for a new pitch.",
]
ASKS = [
    "Would love to hear what is on your plate this year.",
    "Up for a quick coffee in the next few weeks?",
    "Any chance you are around for a call next week?",
    "Curious what you are building now.",
    "Want to grab lunch when you are next in town?",
]
MIDDLES = [
    "",
    "We have been doing a lot more short-form work since then.",
    "The team has grown a bit and we finally have a proper edit suite.",
    "I kept the outtakes, they are still some of my favourite frames.",
]
GREETINGS_HAND = ["Hi {first}!", "Hey {first} -", "Hi {first}!", "Hi {first}!", "{first}!"]
SIGNOFFS_HAND = [" Talk soon! - Alex", " Talk soon! - Alex", " Cheers, Alex", " - Alex"]

CAMPAIGNS = [
    ("Spring reel from our studio", 26, (
        "I hope this note finds you well. I wanted to share our new spring reel with you, "
        "which brings together a year of work across product launches, brand films and "
        "social content for consumer brands. Our studio partners with in-house creative "
        "teams to take ideas from a rough brief to finished film, and we handle casting, "
        "production and post under one roof. If you have anything coming up this season "
        "where video could help, I would welcome the chance to walk you through the reel "
        "and talk about how we might support your team."
    )),
    ("Still here, still making films", 14, (
        "A quick update from our team as the year winds down. We have spent the last few "
        "months producing campaigns for brands in food, travel and wellness, and we have "
        "a few open production slots in the new year. We work with marketing leaders who "
        "need a nimble partner that can move quickly without cutting corners. If that "
        "sounds useful, reply here and I will send over a few recent case studies along "
        "with some ideas tailored to your brand."
    )),
    ("Studio + your brand", 9, (
        "Our studio has been thinking about ways your brand could show up on video this "
        "year, from short social series to a flagship launch film. We have helped several "
        "consumer brands build a steady rhythm of content without growing their internal "
        "team. I would be glad to put together a few concepts for you at no cost so you "
        "can see how we think. Let me know a good time to connect."
    )),
]
# A typo variant of the first campaign: a keyword list would miss it, the repeat test does not.
TYPO_VARIANT = ("Spring reel from our studio", 4, CAMPAIGNS[0][2].replace(
    "I hope this note finds you well. I wanted to share our new",
    "I hope this note find you well. I want to share our new"))


def _hand_written(fake: Faker, rng: random.Random, n: int) -> list:
    notes = []
    for i in range(n):
        first = fake.first_name()
        opener = rng.choice(OPENERS).format(
            project=rng.choice(PROJECTS), company=rng.choice(COMPANIES),
            year=rng.choice([2019, 2020, 2021, 2022, 2023]))
        middle = rng.choice(MIDDLES)
        ask = rng.choice(ASKS)
        greeting = rng.choice(GREETINGS_HAND).format(first=first)
        if rng.random() < 0.6 and middle:
            body = f"{greeting}\n\n{opener} {middle}\n\n{ask}{rng.choice(SIGNOFFS_HAND)}"
        else:
            body = f"{greeting}\n\n{opener} {ask}{rng.choice(SIGNOFFS_HAND)}"
        if i % 7 == 0:
            body = body.replace("\n", "\r\n")  # some mail clients store CRLF
        notes.append({"to": f"{first.lower()}@example.com",
                      "subject": f"{first}, quick hello", "body": body})
    return notes


def _merges(fake: Faker) -> list:
    out = []
    for subject, copies, text in CAMPAIGNS + [TYPO_VARIANT]:
        for _ in range(copies):
            first = fake.first_name()
            body = f"Hello {first},\n\n{text}\n\nBest,\nAlex"
            out.append({"to": f"{first.lower()}.{fake.last_name().lower()}@example.com",
                        "subject": subject, "body": body})
    return out


def _contacts(fake: Faker) -> list:
    specs = [
        ("job_change", "Joined Lumen Pet Co as Head of Brand",
         "company_news", "Lumen Pet Co opened its first flagship store",
         "the product launch film in 2022"),
        ("company_news", "Bluehollow Coffee announced a national retail rollout",
         "linkedin_post", "Posted about rebuilding their content team",
         "the founder interview series"),
        ("hiring", "Tallgrass Foods is hiring a Video Producer",
         "linkedin_post", "Shared a recap of the spring campaign results",
         "the spring campaign shoot in 2023"),
        ("linkedin_post", "Wrote about moving more budget into short-form video",
         "job_change", "Promoted to VP Marketing at Saltline Swim",
         "the retail pop-up shoot"),
    ]
    contacts = []
    for i, (t1, s1, t2, s2, history) in enumerate(specs, start=1):
        first, last = fake.first_name(), fake.last_name()
        contacts.append({
            "id": f"contact-{i:03d}",
            "first_name": first,
            "name": f"{first} {last}",
            "email": f"{first.lower()}.{last.lower()}@example.com",
            "shared_history": history,
            "signals": [
                {"type": t1, "date": f"2026-11-{10 + i:02d}", "summary": s1},
                {"type": t2, "date": f"2026-10-{20 + i:02d}", "summary": s2},
            ],
        })
    return contacts


def main() -> None:
    """Write every fixture file."""
    fake = Faker("en_US")
    Faker.seed(SEED)
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)

    notes = _hand_written(fake, rng, 42)
    sent = notes + _merges(fake)
    rng.shuffle(sent)
    contacts = _contacts(fake)
    names = [c["first_name"] for c in contacts]
    quirks = {
        names[0]: ["no_sell", "em_dash"],
        names[1]: ["meaning_to"],
        names[2]: ["overlong"],
    }

    (OUT / "sent_mail.json").write_text(
        json.dumps({"sender": SENDER, "sends": sent}, indent=2) + "\n")
    (OUT / "contacts.json").write_text(json.dumps(contacts, indent=2) + "\n")
    (OUT / "mock_quirks.json").write_text(json.dumps(quirks, indent=2) + "\n")
    print(f"wrote {len(sent)} sends, {len(contacts)} contacts to {OUT}")


if __name__ == "__main__":
    main()
