# Upgrade notes

- Original v8 files were retained in place; the upgrade is additive except for the provider configuration cleanup and interactive setup prompt.
- Removed the legacy Gemini-Lite pseudo-provider so only Gemini, Groq and OpenAI remain.
- The existing AI fallback/cooldown code continues to use the provider list from config.
- The 20-role roster now uses the requested specialist job names. The agent system is an AI planning/review pipeline and cannot independently run an Android compiler.
- Added Godot/Unity engine adapter module, durable queue primitive, Dockerfile and persistent Render worker configuration.
- Added isolated smoke tests for the new queue and Godot scaffold.
