---
name: call
description: |
  Place a phone call with the AI call agent in ~/projects/slash-call. Use when: (1) The user types /call followed by who to call and what they want, (2) They say "call X and ask/tell/get them to Y", (3) They want the agent to wait on hold or deal with a company by phone, (4) They ask to redo or follow up an earlier call.
---

# call

Place a real phone call through the call agent at `~/projects/slash-call`. The agent speaks for
the user, announces itself as an AI assistant, and checks with the user before any decision.

The arguments are the subject and the goal, for example:
`/call Acme Internet, get the double charge on my bill refunded`

## 1. Work out the brief

A call needs five things. Take what the request gives you, look the rest up, and only then ask.

| Needed | Where to find it |
|---|---|
| Number | `~/projects/slash-call/contacts.json` (names to numbers). Never guess a number. |
| Who is being called | The request. Phrase it the way the agent should address them: "Sam, my cousin", "Acme Internet support". |
| Goal | The request. One or two sentences, stating the outcome the user wants. |
| What the agent may share | Facts the other side will need: account numbers, reference numbers, dates, availability. |
| What it must check first | Anything the user would want a say in. |

Check project memory, the conversation, and `~/projects/slash-call/calls/` (earlier transcripts)
for facts such as account numbers and reference numbers before asking the user for them.

## 2. Interview, only if something is missing

Ask in one short message, at most three questions, each with your best guess as the default so
the user can answer "yes". Ask about:

- A missing or ambiguous number.
- A goal that does not say what counts as done ("call Acme about my bill": to get what?).
- Facts the other side will certainly ask for and you could not find.
- Whether the agent may agree to things (a time, a price, a callback) or should check first.

Do not ask about things with a sensible default. The agent already checks before sharing
unlisted personal details, agreeing to payments or commitments, and answering security questions.
Never put a password, PIN, card number or verbal password in the brief. If the other side will
need one, plan for the user to take over the call instead.

## 3. Confirm before dialing

A call reaches a real person, so always show the brief and wait for a clear yes:

```
Calling: Acme Internet support, 1-800-555-0199
Goal: get last month's double charge refunded
May share: account 12345678; reference AB-1234567
Checks with you before: accepting any new charge
Voice: Marco
Go?
```

Do not dial on anything short of a clear yes. If the user changes something, show the brief again.

## 4. Place the call

Make sure the server is running, then dial:

```sh
curl -s -m 3 http://127.0.0.1:47611/api/health || (cd ~/projects/slash-call && ./run.sh)   # run.sh needs one Touch ID; start it in the background
cd ~/projects/slash-call && uv run callagent call "<number>" --no-watch \
  --who "<who>" --goal "<goal>" \
  --fact "<one fact>" --fact "<another>" \
  --ask-first "<one thing to check>"
```

`--voice <id>` picks a voice (`uv run callagent voices`); leave it off for the default.
The command prints a call id. Tell the user the call is going out and that the menu bar panel
and http://127.0.0.1:47611 show it live. Save a new number to `contacts.json` once the user has
confirmed it.

## 5. Follow the call

Poll `curl -s http://127.0.0.1:47611/api/calls/<id>` every few seconds until `status` is
`ended` or `failed`. While it runs:

- **Decisions belong to the user.** They answer in the menu bar panel, the window or the
  Iterated Inbox. If they answer in chat instead, pass it on with
  `uv run callagent approve "<their answer>"`. Never answer a decision yourself.
- **Private instructions:** `uv run callagent say "<text>"` if the user asks you to tell the agent something.
- **Hang up:** `uv run callagent hangup` if the user asks.

## 6. Report

When the call ends, give the outcome in a few lines: what was agreed, any reference numbers,
and what is left for the user to do. Use the call's `summary` and the transcript in `events`.
If it failed, say why (`error`) and whether a retry makes sense. Say plainly if the goal was
not met.

## Notes

- Calls cost about 12 cents a minute. Mention the cost only for calls likely to run long.
- The agent cannot hold or speak secrets. For identity checks, the user presses Take over in
  the call window to talk on their Mac, then Hand back.
- Full details: `~/projects/slash-call/README.md`.
