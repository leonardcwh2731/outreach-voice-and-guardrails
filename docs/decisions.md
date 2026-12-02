# Design decisions

## 1. Detect templates by repetition, not by keywords
**Choice:** an opening (greeting removed, first eight normalised words) seen three or more
times is a mail-merge. Three is the threshold from the production analysis; eight words is this
repo's example window.
**Why:** a keyword list of known campaign phrases misses typo variants and every new
campaign. Repetition is the definition of a template, so it needs no upkeep.
**Trade-off:** a sender with a habitual personal opener ("Been a minute since ...") can be
flagged if they use the exact same eight words three times. Putting a name or project early in
the fingerprint window keeps this rare; the threshold and window are tunable.

## 2. Measure the voice in code, let the model only describe it
**Choice:** greeting form, sign-off placement and length percentiles are computed. The LLM
writes the tone line and rules from those numbers.
**Why:** models summarising "how this person writes" round toward generic business email.
Numbers do not drift, and they double as the word ceiling for the shape check.
**Trade-off:** the measured features are coarse. Subtle style (humour, rhythm) still relies on
the model reading the samples.

## 3. Enforce bans twice: in the prompt and in code
**Choice:** each banned phrase is named in the prompt and stripped after generation.
**Why:** a prompt-only ban drifts. In production about 150 of ~3,900 generated drafts carried
a "no pitch" style disclaimer against 17 of ~1,050 real sends. The prompt reduces how often
the phrase appears; the stripper makes the rule hold.
**Trade-off:** phrase strippers can only delete or unwrap (dashes become commas). They never
rewrite, so a sentence that is
nothing but the banned phrase is dropped, and a draft that is only the phrase is returned
unchanged and flagged rather than emptied.

## 4. Shape is checked in code with one retry
**Choice:** four length slots with paragraph, sentence and per-paragraph caps (the
production values: 1/2/3/4 paragraphs, 1/2/3-5/4-8 sentences, 45/45/60/70 words per paragraph), plus an optional
total word ceiling and per-sender allowed slots. One retry, then keep and flag.
**Why:** "keep it short" produces one length for everyone. Per-paragraph caps alone let three
legal paragraphs add up to twice what the sender writes, hence the total ceiling.
**Trade-off:** a retry costs a second model call. A second miss is not retried again: a
slightly off real email beats no email, and unbounded retries burn budget.

## 5. Burn a signal on send, and withhold it from the prompt
**Choice:** a SQLite ledger keyed by (sender, contact, signal key), written only after a
confirmed send. Burned signals are removed before the prompt is built.
**Why:** telling the model "do not reuse this hook" still shows it the hook. Withholding makes
reuse impossible. Writing on send (not on preview) means previews cost nothing.
**Trade-off:** the model reports its hook as free text, so the used signal is inferred by type
mention. Every named type is burned (over-burning costs one hookless email; under-burning
repeats copy). The ledger fails open: if it cannot be read, nothing is treated as burned.

## 6. Parse model JSON by decoding, last object wins
**Choice:** scan for `{`/`[`, confirm with `json.JSONDecoder.raw_decode`, resume after each
decoded value, return the last one.
**Why:** a greedy regex spanning first `{` to last `}` fails on a reply that answers, reconsiders
in prose, and answers again. The failure is silent: the caller sees "no answer" and drops data.
**Trade-off:** a model that puts its preferred answer first would be misread. In practice the
correction comes last, and `prefer="first"` exists for callers that need it.
