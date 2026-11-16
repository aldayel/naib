<!--
prompt: citation_repair
version: v1
source: AGENT-PROMPTS.md, Part C, R3 (copied; the per-claim loop is filled by
  agent/citation_gate.py::repair_message into {FAILED_CLAIMS})
-->
Your answer was checked automatically. These claims could not be verified:

{FAILED_CLAIMS}

For each claim, either (a) retrieve the source and quote it exactly, (b) replace the quote
with an exact span from a source you already retrieved, or (c) remove the claim. Do not
rephrase a claim to keep it without evidence. Then call finish again. This is your only
retry; claims that still fail will be removed.
