# Architecture

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false}}}%%
flowchart TD
    A["Read sent<br/>mail<br/>(Gmail)"] --> B{"Opening used<br/>3+ times?"}
    B -->|"yes"| X["Mail-merge,<br/>ignored"]
    B -->|"no"| C["Measure<br/>style and<br/>length"]
    C --> D["Name tone,<br/>write rules<br/>(Claude)"]
    D --> V["Sender's<br/>voice<br/>profile"]

    S["Contact's<br/>signals"] --> L{"Used on this<br/>contact<br/>before?"}
    L -->|"yes"| W["Held back<br/>from the AI"]
    L -->|"no"| P

    R["Pick a<br/>length<br/>(rotates)"] --> P["Write the<br/>instructions"]
    V --> P
    P --> G["Draft the<br/>email<br/>(Claude)"]
    G --> J["Keep the<br/>last full<br/>answer"]
    J --> K["Remove<br/>banned<br/>phrases"]
    K --> Q{"Right length<br/>and shape?"}
    Q -->|"yes"| O["Ready for<br/>preview"]
    Q -->|"no, first<br/>try"| P
    Q -->|"no after<br/>retry"| F["Keep, flag<br/>for review"]
    O --> T["Send<br/>confirmed"]
    T --> U["Mark the<br/>signal used<br/>(Supabase)"]
```

## Data flow

1. **Opening used 3+ times?** Each sent email is cleaned up: quoted history cut, greeting
   removed, lowercased, punctuation dropped. Its first eight words are its fingerprint. A
   fingerprint seen three or more times is a mail-merge and is ignored. Only the rest feed
   voice learning.
2. **Measure style and length.** Code measures the greeting, where the sign-off sits, the
   typical and longest-usual body length, and the paragraph count.
3. **Name tone, write rules.** Claude only names the tone and writes a few rules from those
   numbers and a handful of samples. Together they make the sender's voice profile.
4. **Pick a length.** Each draft in a batch gets a length: one-liner, two-liner, standard or
   fuller intro. Lengths rotate so a batch is not all one length. A sender can have an allowed
   set; the rotation then cycles through those only.
5. **Write the instructions.** Voice, length, shared history and the usable hooks. Signals
   already used on this contact were held back before this step, so the AI never sees them.
6. **Keep the last full answer.** If Claude's reply holds more than one answer, the last
   complete one wins.
7. **Remove banned phrases.** Fixed rules delete or unwrap banned phrases. They never reword,
   never leave a draft empty, and running them twice changes nothing.
8. **Right length and shape?** Paragraph count, sentence count, words per paragraph and an
   optional total word ceiling. One retry with the problems in the instructions. A second miss
   is kept and flagged for review.
9. **Mark the signal used.** Only after the send is confirmed is the hook recorded as used.

## Storage and adapters

| Concern | Interface | Shipped adapters |
|---|---|---|
| LLM | `llm.LLMClient` (`complete(prompt, system)`) | `MockLLM` (default); `adapters/anthropic_claude.ClaudeSonnetLLM` (Anthropic Messages API, if `ANTHROPIC_API_KEY` is set) |
| Sent mail | `sent_messages(limit)` | `adapters/fixtures.FixtureSentMail` (default); `adapters/gmail.GmailSentMail` (Gmail API, read-only, `GMAIL_ACCESS_TOKEN`) |
| Burn ledger | `signals.BurnLedger` | `signals.SignalBurnLedger` (SQLite, default); `adapters/supabase_ledger.SupabaseBurnLedger` (Supabase Postgres via PostgREST, production) |
| Email transport | not included | the caller calls `send()` after its own delivery succeeds |
