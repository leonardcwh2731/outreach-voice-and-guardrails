"""outreach_voice: make AI-drafted outreach sound like the person who sends it.

Modules:
    templates   - split hand-written sends from mail-merge blasts
    voice       - measure a sender's voice and summarise it with an LLM
    shape       - length slots, shape checks and a total word ceiling
    guardrails  - deterministic strippers for banned phrases
    signals     - signal identity and the signal-burn ledger
    llm_json    - robust JSON extraction from model replies
    llm         - LLM interface, mock adapter, optional Anthropic adapter
    drafting    - the draft pipeline that ties it together
"""

__version__ = "0.1.0"
