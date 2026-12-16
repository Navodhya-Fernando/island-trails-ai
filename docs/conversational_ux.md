# Conversational UX refinement

## Design basis

- Google Conversation Design: error recovery and concise reprompts (https://developers.google.com/assistant/conversation-design/errors).
- Microsoft HAX Toolkit: capability boundaries, efficient correction and graceful degradation (https://www.microsoft.com/en-us/haxtoolkit/ai-guidelines/).
- Nielsen Norman Group: direct, useful chatbot interaction (https://www.nngroup.com/articles/chatbots/).

This is a comparison against published design guidance, not a certification or a live benchmark of commercial assistants.

## Behaviour

The public UI distinguishes idle, searching, grounded answer, missing evidence, transient error, routing, estimated routing, clarification, social and informational responses. Simple exact greetings, thanks, help and farewells do not use an LLM. A missing-evidence reply only names an attraction when its exact name occurs in the question and local metadata. Other questions receive a neutral scope-aware refusal; the system does not guess that a question is off-topic. The extractive backup is disclosed as related excerpts, not guaranteed answers. Failed requests restore the input for a manual retry. Sources and maps clear during a new request. Estimated routes use a dashed line and explicitly lack road directions. The guide's reaction follows the response state. Backend refusal string, route clarification marker and response schema remain compatible with the benchmark. No corpus changes.

## Human UX evaluation

Score each criterion 1–5 using actual displayed responses: clarity (20%), usefulness (20%), uncertainty and factual transparency (20%), actionable recovery (15%), professional tone (15%), Guide Aiya consistency (10%). Weighted score = sum(weight * rating / 5). This proposed rubric is not yet validated or scored. Evaluate normal, multi-hop, missing evidence, greetings, unsupported scope, timeout, connection failure, fallback, route clarification, unknown location, estimate, and retry. Record examples and at least two independent reviewers; treat invented facts, leaked technical details or misleading road guidance as blockers regardless of score.

## Validation

Run Ruff, pytest and npm developer-console tests. Restart backend and UI and check each scenario. The LLM prompt change needs a fresh live grounded-answer sample; automated tests cannot prove generated tone or semantic accuracy. No new provider calls for messaging or social responses. Do not merge until CI and live smoke tests pass.

AI assistance: ChatGPT supported the audit, design, implementation and test drafting. Review and live validation remain with the team.
