# Outreach Voice and Guardrails: AI-drafted emails that sound like the sender

> Part of Relationship Digest, a system I built and run in production for B2B creative agencies. See the [hub repo](https://github.com/leonardcwh2731/relationship-digest).

## The problem

AI-written outreach sounds generic, and generic emails get ignored. A reconnection note only
works if it sounds like the specific person who sends it. Three things break that: learning
the voice from all sent mail teaches the campaign voice (mass mail-merges outnumber personal
notes), rules written only into the prompt drift, and reusing the same hook produces the same
email twice.

## What this does

- **Separates** hand-written notes from mail-merges by finding openings repeated 3+ times, so
  voice is learned from the personal notes only.
- **Measures** the sender's voice in code (greeting form, sign-off placement, median and p90
  length) and asks an LLM only to name the tone and write a few rules.
- **Enforces** length with four rotating slots, a shape check, a total word ceiling, optional
  per-sender allowed slots, and exactly one retry.
- **Strips** banned clichés deterministically after generation ("no pitch" disclaimers,
  em-dashes, "I've been meaning to reach out"), never emptying a draft.
- **Burns** each signal on real send and withholds burned signals from the next prompt, so a
  hook never opens two emails to the same person.

## How it works

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false}}}%%
flowchart LR
    A["Read sent<br/>mail<br/>(Gmail)"] --> B["Set aside<br/>mail-merges"]
    B -->|"hand-written"| C["Learn the<br/>voice<br/>(Claude)"]
    S["Contact's<br/>signals"] --> L{"Used on this<br/>contact<br/>before?"}
    L -->|"no"| P["Write the<br/>instructions"]
    C --> P
    R["Pick a<br/>length"] --> P
    P --> G["Draft the<br/>email<br/>(Claude)"]
    G --> K["Remove<br/>banned<br/>phrases"]
    K --> Q{"Right length<br/>and shape?"}
    Q -->|"no, retry<br/>once"| P
    Q -->|"yes, or<br/>flagged"| O["Draft ready"]
    O -->|"after a<br/>real send"| M["Mark the<br/>signal used<br/>(Supabase)"]
    M -.-> L
```

1. **Set aside mail-merges.** Samples of the sender's sent mail come from Gmail (read-only).
   For each email the greeting is dropped and the first eight words are compared. An opening
   seen 3+ times is a mail-merge and is left out of voice learning.
2. **Learn the voice.** Code measures the hand-written notes (greeting, sign-off,
   typical length); Claude names the tone and writes a few rules. If Claude's reply holds more
   than one answer, the last complete one is used.
3. **Write the instructions.** Each contact gets a length and only the signals never used on
   them before (tracked in Supabase) as possible hooks.
4. **Draft the email.** Claude writes each email from those instructions.
5. **Remove banned phrases.** Banned phrases are deleted or unwrapped and dashes become commas.
   Nothing else is reworded, running it twice changes nothing, and a draft is never left empty.
6. **Right length and shape?** Paragraphs, sentences, words per paragraph and a total word
   ceiling are checked. One retry with the problems listed; a second miss is kept and flagged.
7. **Mark the signal used.** Only a confirmed send marks the hook as used. Previews mark
   nothing.

More detail: [docs/architecture.md](docs/architecture.md).

## Where this repo simplifies production

- **Mail-merge split.** In production the 3+ repeat test was a measured analysis, used to
  rebuild a sender's voice rules from their hand-written notes. The nightly voice step does not
  run it: it hands Claude Sonnet the sender's newest real sends (the ones the outreach ledger
  just logged, else mail the sender copied to the shared inbox, else their own sent mail from
  the last 365 days), and Claude writes the rules, including the length rule. A new sender's
  first voice is seeded from their own sent mail with bulk, internal-only and very short mail
  removed. This repo automates the split with the repeat test.
- **Voice numbers.** Here code measures greeting, sign-off and length percentiles. In
  production Claude reads them from the samples, and the total word ceiling is set per sender
  from their own sent notes.
- **Strippers.** Production also removes apologies and some per-sender banned lines. This repo
  adds an explicit never-empty fallback; production relies on narrow patterns.
- **Shape retry.** Production keeps the retried draft and logs the miss; this repo also flags it.
- **JSON extractor.** Production uses it for many model calls (journey classification,
  follow-up staging and others); its nightly voice step parses a plain JSON list.

## Results in production

- One sender's hand-written notes had a median of **49 words**; including mail-merges pushed
  the measured median to **114**. Learning from all sent mail would have taught the model to
  write emails more than twice as long as the sender's own.
- About **150 of ~3,900** generated drafts carried a "no pitch" style disclaimer, against
  **17 of ~1,050** real sends. The prompt rule alone did not hold; the code stripper does.
- A greedy regex once parsed a model reply that contained a draft answer, prose, and a
  corrected answer. It failed silently and dropped a contact's data. The extractor here exists
  because of that.

## Run it in 2 minutes

```bash
pip install -e . && python examples/run_demo.py
```

No API keys needed: mocks stand in for Claude Sonnet, the Gmail API and Supabase, running on
synthetic data in `data/sample/` (regenerate with `python scripts/make_sample_data.py`). The
real adapters live in `src/outreach_voice/adapters/` (`anthropic_claude.py`, `gmail.py`,
`supabase_ledger.py`) and read keys from the env vars in `.env.example`. Tests never touch the
network.

```text

== 1. Split hand-written notes from mail-merges ==============================
sent emails:        95
mail-merge copies:  53 (56%)
hand-written notes: 42
templates found (opening repeated 3+ times):
   26x  "i hope this note finds you well i ..."
   14x  "a quick update from our team as the ..."
    9x  "our studio has been thinking about ways your ..."
    4x  "i hope this note find you well i ..."
median body words, all sent mail:      72
median body words, hand-written only:  28

== 2. Voice profile: all mail vs hand-written only ===========================
                      all sent mail     hand-written      
greeting              Hello [First],    Hi [First]!       
sign-off              own_line          inline            
median words          72                28                
p90 words             94                39                
tone (LLM):  warm, brief, direct; sounds like a note to someone already known
  rule: Open on one dated piece of shared history.
  rule: One sentence of what you want, then a soft question.
  rule: Put the sign-off on the same line as the last sentence.
  rule: No company boilerplate; say something true and specific instead.

== 3. Parsing the model reply ================================================
the mock reply answers, reconsiders in prose, then answers again:
  | {"tone": "formal and long-winded", "greeting": "Dear [First],", "rules": ["Sign off on its own line."]}

  | Wait, that does not match the samples: they are short and casual. ...
greedy regex:     FAILED (JSONDecodeError: Extra data: line 3 column 1 (char 105)) -> data dropped
extract_json_dict: tone = "warm, brief, direct; sounds like a note to someone already known"

== 4. Draft a batch: slots, guardrails, shape check, one retry ===============
total word ceiling for this sender: 39 (their p90)

-- Matthew Baker  [asked Standard, reads as Standard]  attempts=2
   first attempt failed shape: 40 words in the body (sender ceiling 39); cut words, do not just re-split paragraphs
   stripped after generation:  em_dash, no_sell_disclaimer
   hook used: job_change   final shape: still off after retry: kept, flagged for review
   | Hi Matthew!

   | Been a while since the product launch film in 2022.

   | Saw this come up: Joined Lumen Pet Co as Head of Brand, great to see.

   | Just curious what you are working on next. Worth a quick call to catch up? Talk soon! - Alex

-- Maria Martin  [asked Fuller intro, reads as Fuller intro]  attempts=1
   stripped after generation:  meaning_to_reach_out
   hook used: company_news   final shape: fits
   | Hi Maria!

   | It has been a while since the founder interview series.

   | Saw this come up: Bluehollow Coffee announced a national retail rollout.

   | We just wrapped a short film series for a hospitality brand.

   | Worth a quick call to catch up? Talk soon! - Alex

   ...
== 5. Signal burn: preview burns nothing, send burns the hook ================
burned after drafting/preview: 0
burned after sending 4 emails: 4
re-draft for Matthew Baker: 1 signal withheld from the prompt, new hook = company_news

== 6. Per-sender allowed slots ===============================================
default rotation:          One-liner, Two-liner, Standard, Fuller intro, One-liner, Two-liner
agency-side production client (standard + fuller only): Standard, Fuller intro, Standard, Fuller intro, Standard, Fuller intro

mock LLM calls: 10   (demo output, synthetic data)
```

Run the tests with `pytest -q`.

## Design decisions

- **Repetition, not keywords, defines a template.** No list to maintain and typo variants are
  caught; a sender who reuses the exact same personal opener 3+ times could be misread.
  ([decision 1](docs/decisions.md#1-detect-templates-by-repetition-not-by-keywords))
- **Bans live in the prompt and in code.** The prompt lowers the rate, the stripper makes it
  hold; strippers only delete or unwrap, so they cannot introduce new wording.
  ([decision 3](docs/decisions.md#3-enforce-bans-twice-in-the-prompt-and-in-code))
- **Burn on send, withhold from the prompt.** The model cannot reuse what it never sees;
  inferring the used hook from free text means over-burning sometimes.
  ([decision 5](docs/decisions.md#5-burn-a-signal-on-send-and-withhold-it-from-the-prompt))

## What I'd do next

- Ask the model to return the hook as a signal key instead of free text, so the burn ledger
  records exactly what was used rather than inferring it by type.
- Bring the production comparison of each draft against the sender's real send (words kept,
  words added, rule fixes checked against recent sends) into this repo; see
  [llm-draft-evaluation](https://github.com/leonardcwh2731/llm-draft-evaluation).
- Learn the word ceiling per slot from the sender's own notes instead of one overall p90.

## Stack

- **Python 3.9+**, standard library HTTP for all adapters
- **Anthropic API, Claude Sonnet**: drafting and voice profiling
- **Gmail API** (Google OAuth, verified for restricted scopes; read-only Gmail): sender's sent-mail samples
- **Supabase Postgres** (PostgREST): signal-burn ledger in production; **SQLite** in this repo
- pytest, ruff, Faker (synthetic sample data), GitHub Actions
