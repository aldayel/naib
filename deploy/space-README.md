---
title: Naib
emoji: ⚖️
colorFrom: green
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

# Naib (نائب)

Arabic research assistant for Saudi commercial law: a tool-using agent with a deterministic
citation gate. University project, SWE 485, King Saud University.

**Prototype. AI-assisted output; every answer requires review by a lawyer.**

- Access needs a code (Space secrets `LAWYER_ACCESS_CODE`, `STUDENT_ACCESS_CODE`).
- The model key is the Space secret `GEMINI_API_KEY`.
- Runs and traces are stored inside the container and are lost when the Space restarts.
- Questions and case facts typed here are sent to the model provider. Do not enter real
  client data.

This Space is built from the project repository by `deploy/deploy_space.py`.
