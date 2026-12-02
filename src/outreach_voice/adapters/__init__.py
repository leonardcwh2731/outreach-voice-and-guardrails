"""Adapters for the external tools this package talks to in production.

- Anthropic API, Claude Sonnet (drafting, voice profiling):
  ``anthropic_claude.ClaudeSonnetLLM``; mock: ``outreach_voice.llm.MockLLM``.
- Gmail API (sender's sent-mail samples):
  ``gmail.GmailSentMail``; mock: ``fixtures.FixtureSentMail``.
- Supabase Postgres (signal-burn ledger):
  ``supabase_ledger.SupabaseBurnLedger``; mock: ``outreach_voice.signals.SignalBurnLedger``
  (SQLite).

Real adapters read credentials from environment variables only and use the standard library
HTTP client. Tests exercise their request builders and parsers, never the network.
"""
