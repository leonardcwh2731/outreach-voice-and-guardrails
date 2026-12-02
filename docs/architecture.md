# Architecture

```mermaid
flowchart TD
    A[Sender's sent mail<br/>Gmail API] --> B[templates.split_templates<br/>normalise, drop greeting,<br/>opening repeated 3+ times = mail-merge]
    B -->|mail-merges| X[ignored for voice]
    B -->|hand-written notes| C[voice.measure_voice<br/>greeting, sign-off, median / p90 words]
    C --> D[Claude Sonnet: tone + rules<br/>parsed by llm_json.extract_json_dict]
    D --> V[VoiceProfile]

    S[Contact signals] --> L{Burn ledger, Supabase Postgres<br/>burned for this contact?}
    L -->|burned| W[withheld: never reaches the prompt]
    L -->|usable| P

    R[shape.assign_slots<br/>rotation + allowed slots] --> P[Prompt]
    V --> P
    P --> G[Claude Sonnet draft<br/>Anthropic API]
    G --> J[llm_json: last complete object]
    J --> K[guardrails.apply_guardrails<br/>em-dash, no-sell, meaning-to]
    K --> Q{shape.check_shape<br/>paragraphs, sentences,<br/>words per paragraph, total ceiling}
    Q -->|fits| O[Draft ready for preview]
    Q -->|miss, first attempt| P
    Q -->|miss after retry| F[Kept, flagged for review]
    O --> T[Real send confirmed]
    T --> U[ledger.record_send: burn the hook<br/>Supabase Postgres]
```

## Data flow

1. **Template split** (`templates.py`). Each sent body is normalised: quoted history cut,
   greeting removed, lowercased, punctuation dropped. The first eight words are its
   fingerprint. A fingerprint seen three or more times is a mail-merge. Only the rest feed
   voice learning.
2. **Voice profile** (`voice.py`). Code measures the greeting pattern, sign-off placement,
   median and 90th-percentile body length, and paragraph count. The LLM only names the tone
   and writes a few rules from those numbers and a handful of samples.
3. **Slot assignment** (`shape.py`). Each draft in a batch gets a length slot: one-liner,
   two-liner, standard or fuller intro. Slots rotate so a batch is not all one length. A sender
   can have an allowed set; the rotation then cycles through those only.
4. **Prompt** (`drafting.py`). Voice, slot, shared history and the usable hooks. Burned
   signals were removed before this step, so the model never sees them.
5. **Parse** (`llm_json.py`). The last complete JSON object in the reply wins.
6. **Guardrails** (`guardrails.py`). Deterministic strippers remove banned phrases. They
   delete or unwrap, never paraphrase, never return an empty draft, and are idempotent.
7. **Shape check** (`shape.py`). Paragraph count, sentence count, words per paragraph and an
   optional total ceiling. One retry with the violations in the prompt. A second miss is kept
   and flagged.
8. **Send** (`DraftPipeline.send`). Only after the transport confirms delivery does the
   ledger record the signals the draft used.

## Storage and adapters

| Concern | Interface | Shipped adapters |
|---|---|---|
| LLM | `llm.LLMClient` (`complete(prompt, system)`) | `MockLLM` (default); `adapters/anthropic_claude.ClaudeSonnetLLM` (Anthropic Messages API, if `ANTHROPIC_API_KEY` is set) |
| Sent mail | `sent_messages(limit)` | `adapters/fixtures.FixtureSentMail` (default); `adapters/gmail.GmailSentMail` (Gmail API, read-only, `GMAIL_ACCESS_TOKEN`) |
| Burn ledger | `signals.BurnLedger` | `signals.SignalBurnLedger` (SQLite, default); `adapters/supabase_ledger.SupabaseBurnLedger` (Supabase Postgres via PostgREST, production) |
| Email transport | not included | the caller calls `send()` after its own delivery succeeds |
