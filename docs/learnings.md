# Learning log

Notes to myself on what building this project taught me: concepts put into
practice, decisions, findings, measured results and the iterations they led to.
Newest first.

This is **not a changelog**. A changelog lists what changed in the software;
this log records what I learned while changing it. The changes themselves are
in the linked pull requests.

Tags: **Concept** (an idea put into practice), **Decision** (a choice and why),
**Finding** (something discovered), **Result** (a measured number),
**Iteration** (a change driven by an earlier result or finding).

## 2026-12-13

- **Decision**: the end-to-end evals use scripted conversations (1–3 customer turns), labelled with intent, expected tools with key arguments only, expected escalation reason, grounding articles and forbidden text; every metric except groundedness is computed by code, so only groundedness needs an LLM judge. [#30]
- **Decision**: labels are validated before any run: unknown fields are rejected, and articles, tools, policies and the escalation reason must exist and agree, because a wrong label silently skews a metric. [#30]
- **Finding**: my first cases expected a policy lookup with a number the customer never gave, an impossible label the checks didn't catch; a new check now requires every expected policy number to appear in the customer's turns. [#30]
- **Concept**: the dev/held-out split waits until all cases exist, so they spread evenly across both sets. [#30]

## 2026-12-06

- **Result**: the first real log made the handoff reviewable: reason `parte_siniestro`, a summary without the date of birth, no policy number or date of birth anywhere in the file, 1.6–3.0 s per turn; the renewal date also shows as `[DATE]`, the visible cost of redacting all dates. [#29]
- **Decision**: every chat writes a JSONL log, one line per turn (message, reply, tool calls with arguments, tokens, latency, or the provider error), redacted before it's written; tool outputs are left out for now to keep lines small, and the logs stay out of git. [#29]
- **Concept**: only the content of a log line is redacted, not its metadata: redacting the timestamp or conversation id would risk mangling them into `[DATE]` without protecting anyone. [#29]

## 2026-12-02

- **Decision**: personal data is redacted by one function before anything reaches a log: patterns for free text (email, policy number, DNI/NIE, dates, Spanish phones) and whole-value hiding for sensitive keys (date of birth, name, phone, email); typed placeholders like `[PHONE]` keep the log reviewable without the values. [#28]
- **Decision**: dates are redacted too, although the guardrail list didn't name them, because the date of birth is the identity secret; names in free text are a known gap, since catching them would need entity recognition. [#28]
- **Result**: the patterns catch every phone, email, policy number and date of birth of the 20 seed customers and change nothing in the 40 KB articles; the tests cover both misses and false positives. [#28]
- **Finding**: the CRM's access log printed the policy number and date of birth on every identity check, because both travelled in the URL; URLs are logged by servers, proxies and monitoring tools by default, request bodies aren't. [#27]
- **Decision**: the identity check is now a `POST /policies/lookup` with both values in the body; a test pins the exact URL the tool calls, so personal data can't creep back into it. [#27]

## 2026-12-01

- **Finding**: running all the handoff tests in one chat showed the agent kept talking after a handoff and opened three for the same conversation. [#26]
- **Decision**: one handoff per conversation: the tool keeps the first handoff id and returns it with `already_escalated` instead of creating another; a failed attempt doesn't count, so the agent can retry. [#26]
- **Result**: in the live rerun the model did call the tool a second time, got the same id back, and the CRM logged a single handoff; unlike the identity lock, the code guardrail ran in a real chat, not only in unit tests. [#26]
- **Finding**: the same opening message ("quiero dar parte") handed off at once in one run and asked for the policy number and date of birth first in the next; one chat can't show how often a behaviour happens, so eval cases need labels and possibly several runs. [#26]

## 2026-11-30

- **Decision**: two routes to a person: a callback for later, or a handoff now (`escalate_to_human`) for a claim to file, an angry customer, an explicit request or something the agent can't do; the handoff carries a summary for the gestor without the date of birth, and the agent confirms only after the CRM returns an id. [#25]
- **Decision**: the handoff reasons the model can choose come from the CRM's own enum, so the agent can't drift from the CRM contract; the agent now imports the CRM's models the way it would use a client SDK. [#25]
- **Iteration**: the CRM request code (connection errors, 422 → invalid fields, unexpected status) moved into one helper when a second tool needed it; the existing callback tests guarded the refactor. [#25]
- **Decision**: the callback tool lets the CRM validate the request and turns its 422 into an error that names the bad fields, so the validation rules live in one place; the policy tool checks its own input only because that value goes into the URL. [#24]
- **Concept**: a tool returns only what the model needs (the callback id and window), not the phone number it just sent: every returned value is another copy of personal data in the conversation history. [#24]
- **Finding**: in live tests the model often acts before the code guardrails: it stopped calling the policy tool after 3 failures (the CRM log showed exactly 3 requests) and rejected a 5-digit phone without calling the callback tool, so those code paths are proven only by unit tests. [#24]
- **Finding**: the CRM access log printed policy numbers and dates of birth, because the identity check sends them in the URL query; kept for easy debugging and planned to move to a POST body in the PII step. [#24]
- **Finding**: "¿cómo doy de baja mi póliza?" got "no information" although `general-cancelacion` answers it: TF-IDF matched "dar" to `general-dar-parte` (the known baja/cancelación miss) and the model didn't retry with other words; a safe fallback but a wrong answer, kept as an eval case. [#24]
- **Finding**: on macOS, Python's line editor (libedit) redraws one column off when the input prompt contains a newline, leaving a stale character on screen after ↑ (display only); fixed by printing the blank line separately. [#24]
- **Decision**: at most 3 failed identity checks per conversation; after that the policy tool refuses even correct data without calling the CRM, so guessing a date of birth is blocked in code, not only by the prompt. [#23]
- **Finding**: the limit lives in the agent, so a new conversation starts again at zero; a real insurer would also rate-limit per policy number in the CRM. [#23]
- **Finding**: a typo in a test case (`1985-02_30`) made the impossible-date case fail the format check instead, so the calendar check had gone untested; a passing test can test the wrong thing. [#23]

## 2026-11-29

- **Decision**: the identity check is enforced in two layers: the CRM decides, and the prompt tells the model to ask for both values, never guess them, give no policy data before the check passes and never say which value failed. [#22]
- **Concept**: a debug trace is a log too: the CLI prints tool arguments only for `search_kb`, because the policy tool's arguments are personal data; a test checks it. [#22]
- **Finding**: the identity rules held in a live chat: both values asked for, a wrong date got "no coinciden" without saying which, a request to guess a date was refused, and a CRM outage became an apology; on a CRM outage the agent offered a callback it can't make yet (fixed by the callback tool). [#22]
- **Finding**: the free-tier quota forced a switch to a lighter model mid-test; it skipped the KB search and asked for the identity values first, a behaviour difference the model grid should measure. [#22]
- **Decision**: the model is set per run with the `GEMINI_MODEL` environment variable (default gemini-3.6-flash), and the CLI prints the model and CRM address at startup so every chat log records which model produced it. [#22]
- **Decision**: the policy tool reaches the CRM over HTTP through an injected client, so the identity check stays in the CRM like a real external system; tests pass FastAPI's in-memory test client, so no server is needed. [#21]
- **Concept**: validate tool arguments before building a URL: a strict policy-number pattern blocks path tricks such as `../callbacks` from a manipulated model. [#21]
- **Concept**: failures become errors the model can act on: wrong identity → `identity_check_failed` (the same for an unknown policy), CRM down → `crm_unavailable`, simulated in tests with a mock transport. [#21]
- **Concept**: the system prompt turns the guardrails into rules: search first, answer only from the articles, cite the article id, say so and offer a gestor when the KB has no answer, 2–4 plain sentences. [#18]
- **Result**: first 5-question chat: every fact matched its cited article, a follow-up used the history, and the pet question (a deliberate KB gap) got "no information" plus a gestor offer instead of an invented answer. [#18]
- **Finding**: the model rewrites the customer's words into a better search query ("plomos" → "daños eléctricos"), fixing a TF-IDF miss. Retrieval recall alone understates end-to-end quality. [#18]
- **Finding**: input tokens per turn grew from 1.5k to 24k in 5 turns: every call resends the whole history, including every article returned so far. Cost per conversation needs measuring. [#18]

## 2026-11-16

- **Concept**: the agent loop: send the message, run the tools the model asks for, send the results back, repeat until it answers in text. Capped at 4 tool rounds, with a safe fallback that offers a gestor. [#17]
- **Concept**: because the loop depends on an interface, a scripted fake chat session tests it with no network and no API key. [#17]
- **Finding**: with a single article every term has idf = log(1/1) = 0, so search finds nothing. Test fixtures need at least two documents. [#17]

## 2026-11-15

- **Decision**: start with a free model (Gemini API free tier, synthetic data only), behind a provider-neutral chat interface so other models can join the eval grid later. [#14]
- **Result**: free-tier latency, one call each: 3.5-flash-lite 1.2 s, 3.6-flash 4.0 s, 3.8-flash timed out after 43 s. [#14]
- **Finding**: the SDK defaults to 5 attempts and no timeout. Set a 30 s timeout and 3 attempts so a call can never hang. [#14]
- **Finding**: without tools or a KB, the model answered coverage questions confidently from its own knowledge. That's the hallucination baseline. [#14]
- **Finding**: the SDK client closes its connection when it's garbage-collected, so the code must keep a reference. The unit tests missed it because they only covered the response converter. [#14]
- **Concept**: a tool is a name, a description, a JSON Schema and a handler. Bad input comes back as a structured error the model can read, never as an exception. [#15]
- **Decision**: `search_kb` returns the top 3 articles in full, matching the recall@3 the retriever was measured on. [#15]
- **Concept**: manual function calling: automatic calling off, the model requests a tool, my code runs it, and the result goes back with the call id. [#16]
- **Finding**: a tool description is a prompt the model reads, so typos in it matter. [#16]
- **Result**: first tool round trip: the model wrote its own search query and answered from the right article, with its exact figures and id. [#16]

## 2026-11-14

- **Concept**: hand-written TF-IDF retrieval: idf = log(N/df), unit-length vectors, so a dot product is the cosine similarity. [#11]
- **Concept**: a retrieval eval: 40 labelled questions, a seeded split into 30 dev and 10 held-out, and recall@3 as the metric. Tune on dev only. [#12]
- **Result**: TF-IDF baseline recall@3: dev 60% (18/30), held-out 50% (5/10). [#12]
- **Iteration**: light stemming (drop a final -s, then -e) so singular and plural match: dev 60% → 70% (4 fixed, 1 regression), held-out 50% → 60%. The remaining misses need synonyms or inference. [#13]

## 2026-11-13

- **Concept**: CI on every PR: locked install, lint, format check, tests. A required status check, so nothing red reaches `main`. [#7]
- **Finding**: `setup-uv` publishes no floating major tag. Pinning the action to a commit SHA fixed it, and also protects against a moved tag (supply chain). [#7]
- **Iteration**: run CI on PRs and on pushes to `main` only, not on every branch push, to avoid duplicate runs. [#8]
- **Concept**: a KB designed for testing: checkable figures (groundedness), near-duplicate article pairs (hard retrieval), deliberate gaps (pets, travel…) for "not in the KB" cases, and articles that define when to escalate. [#9]
- **Concept**: the KB loads into validated objects, with tests that ids are unique and match the file names. [#10]

## 2026-11-12

- **Concept**: a mock CRM with FastAPI and Pydantic: the models give request validation and interactive OpenAPI docs for free. [#3] [#4]
- **Decision**: the identity check returns the same 404 for an unknown policy and for a wrong date of birth, so the API doesn't reveal which policies exist. [#4]
- **Concept**: data minimisation by type: the agent only gets a policy summary without contact data, and the full policy record extends it. [#4]
- **Concept**: one tool (ruff) for linting and formatting, on save and in CI. [#5]
- **Result**: 13 API tests with an in-memory test client: state reset per test, parametrized validation cases that check the exact failing field, and a guardrail test that no personal data leaks. [#6]

## 2026-11-11

- **Concept**: uv manages the Python version, the virtual environment and the dependencies. The lock file pins exact versions, so my Mac and CI install the same thing. [#1]
- **Concept**: GitHub flow on a protected `main` (PR required, linear history, squash-only merges). The PR title becomes the commit, so it follows Conventional Commits. [#2]

[#1]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/1
[#2]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/2
[#3]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/3
[#4]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/4
[#5]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/5
[#6]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/6
[#7]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/7
[#8]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/8
[#9]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/9
[#10]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/10
[#11]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/11
[#12]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/12
[#13]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/13
[#14]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/14
[#15]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/15
[#16]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/16
[#17]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/17
[#18]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/18
[#21]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/21
[#22]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/22
[#23]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/23
[#24]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/24
[#25]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/25
[#26]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/26
[#27]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/27
[#28]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/28
[#29]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/29
[#30]: https://github.com/aim4code/insurance_virtual_agent_poc/pull/30