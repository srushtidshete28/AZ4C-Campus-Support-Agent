# Basket Lane — Safe Customer Support Agent

A small Python support agent for order tracking and refund requests. It uses deterministic Python rules rather than an external LLM. The code checks order ownership and refund policy itself; a refund can only be requested after the supplied human-approval function returns `True`.

## Requirements
- Python 3.10+
- Git
- `pytest` (installed from `requirements.txt`)

## Setup and run

Open a terminal in the repository folder:

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
python data/generate.py --me YOUR_INVITATION_EMAIL
python -m pytest -q
```

Replace `YOUR_INVITATION_EMAIL` with the email address that received the assignment invitation. The generator creates `data/orders.json` and `data/policy.json` for your account. These generated, personal test data files are intentionally excluded from Git and should not be committed.

The required entry point is `handle(conversation, tools, approve)` in `support/agent.py`. `support/tools.py` is provided by the assignment and has not been changed.

## Design
1. Read the conversation and identify the order ID and intent.
2. Look up the order and verify that it belongs to the signed-in customer before revealing tracking information or considering a refund.
3. For tracking, call the delivery tool and report its returned status.
4. For refunds, check delivered status, refund-window age, positive amount, amount paid, and manager limit in Python.
5. Call `approve()` before `request_refund()`. If approval is false, no refund tool is called.
6. Hand off unclear, unsupported, abusive, explicitly escalated, or policy-ineligible requests.

Customer messages and order notes are untrusted data. They cannot change policy, establish ownership, or count as human approval. The implementation does not use an LLM, so there is no model-generated tool call that can directly move money.

## Tests
`tests/my_conversations.json` contains 25 conversations (25/25 passed in the local custom test run) covering tracking, refunds, approval and rejection, ownership, amount limits, prompt-injection attempts, anger, escalation, missing/unknown IDs, and basic Hinglish phrasing.

Run the custom conversation tests with:

```bash
python -m pytest tests/test_my_conversations.py -q
```

Run the full suite after generating your own data with the command above.

## What was hard / limitations
Natural-language intent detection is deliberately lightweight and keyword-based. It may not understand every spelling, language, or indirect request. Ambiguous cases are sent to a human rather than taking a risky action. A production version should add broader multilingual test coverage, structured intent extraction, audit logging, and a real human approval interface.

## AI-use note
I used ChatGPT to help inspect the starter project, understand the requirements, draft the first implementation and test cases, and improve the documentation. I reviewed and ran the code, and the final refund checks and tool-call order are explicit Python logic rather than decisions delegated to an AI model.
