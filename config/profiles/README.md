# Runtime profiles

Profiles will select a model provider, budgets and permitted data sources. Plan for offline checks, opt-in Gemini development on synthetic inputs and a separate internal profile. An unavailable internal model must never trigger automatic external fallback.

The existing labs read `GEMINI_API_KEY` and `GEMINI_MODEL` directly from the environment. This directory contains no active configuration yet.
