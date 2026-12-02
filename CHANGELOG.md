# Changelog

Anonymised lessons from running this in production. Dates are when the change shipped.

## 2026-09-02: Code-enforced ban on "no pitch" disclaimers
About 150 of ~3,900 generated drafts carried a "not looking to sell anything" style line,
against 17 of ~1,050 real sends. Naming the objection invites it. Added a deterministic
stripper that deletes the disclaimer and keeps the rescue clause ("No pitch, just checking
in." becomes "Just checking in."). The prompt rule stays.

## 2026-08-17: Robust JSON extraction from model replies
A model answered, wrote a paragraph reconsidering, then answered again. A greedy
`\{.*\}` regex spanned both answers, `json.loads` failed, and one contact's data was silently
dropped with no error anywhere. Every module that used that regex now calls one decode-based
scan where the last complete object wins.

## 2026-08-14: Learn voice from hand-written sends only
One sender's hand-written notes had a median of 49 words; including mail-merges pushed the
measured median to 114. The learned rules had copied the campaign greeting, the own-line
sign-off and the campaign length. That sender's rules were rebuilt from the hand-written subset
(a template is an opening repeated 3+ times). This repo automates that split.

## 2026-08-14: Total word ceiling and per-sender allowed slots
Per-paragraph caps let three legal paragraphs add up to far more than the sender writes, so a
total word ceiling was added (off by default). One sender kept rewriting two-liners into longer
notes, so tight slots were removed from that sender's rotation instead of costing them edits.

## 2026-08-12: Signal-burn ledger
The prompt already asked the model not to reuse earlier angles, and it still reused them.
Signals are now burned on send and withheld from the prompt, so the same hook cannot open two
emails to the same person.

## 2026-08-11: Length label measured from the draft
The label shown next to a draft is measured from its text, not taken from the slot it was
asked for.

## 2026-08-04: Length slots instead of "keep it short"
Drafts had converged on one length. Introduced four length slots with a shape check and one
retry.
