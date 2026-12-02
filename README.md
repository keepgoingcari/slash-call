# /call

Type `/call` in Claude Code, say who to call and what you want, and an AI agent makes the
phone call for you. You watch the transcript live, answer its questions as they come up, and
can step onto the call yourself at any point.

```
/call Riverside Dental, move my cleaning from Tuesday to later this week
```

Claude builds a brief, asks you only for what is missing, shows it to you, and dials when you
say go. The agent works through phone menus, waits on hold, and checks with you before it
agrees to anything.

![The call window: live transcript, a decision waiting for you, and the sound wave](docs/window.png)

<img src="docs/menubar.png" alt="The menu bar panel during a call" width="368">

## What you get

- **A live call window.** Transcript, a sound wave that follows both voices, and the
  decisions the agent needs from you.
- **A menu bar panel.** The same call in a small panel: answer decisions, message the agent
  privately, hang up, or open the full window.
- **Decisions stay with you.** The agent asks before sharing personal details, agreeing to a
  payment, a booking or any commitment, and before answering a security question. Answer in
  the window, the menu bar, the terminal, or the Iterated Inbox. First answer wins.
- **Private messages.** Type "ask for a supervisor" mid-call and the agent acts on it. The
  other person never hears it.
- **Listen, take over, hand back.** Hear the call through your Mac, step in and talk using
  your Mac's microphone, then hand the call back to the agent, which still remembers the
  conversation.
- **Screeners and voicemail.** The agent listens before it speaks. It gives its name to a
  call screener and waits, and it leaves one complete message on voicemail.
- **Natural voices.** ElevenLabs voices through Twilio, with previews in the window.

## How it works

```
/call in Claude Code ──► brief ──► you confirm ──► callagent dials
                                                        │
your Twilio number ──Twilio──► the person you are calling
                      │  ConversationRelay: speech-to-text and text-to-speech
                      ▼
            wss://<tunnel>/relay/<token>          public port, Twilio routes only
                      │
                 callagent server ──► Claude decides what to say and when to ask you
                      │
        http://127.0.0.1:47611                    private port, never tunnelled
          ├─ call window and menu bar panel
          ├─ CLI: callagent watch / approve / say / hangup / takeover
          └─ Iterated Inbox (optional): each decision is filed as a ticket
```

Two listeners, both bound to 127.0.0.1. Only the Twilio-facing one is exposed through ngrok,
and every Twilio webhook is signature-checked. Call audio is used for the sound wave and for
listening in; it is not stored. Transcripts are saved locally in `calls/`.

## Setup

You need a Mac, [uv](https://docs.astral.sh/uv/), [ngrok](https://ngrok.com/), and three
accounts: Anthropic, Twilio, and optionally ElevenLabs for voice previews.

1. **Twilio.** Create an account, add funds, buy a phone number. In the console under
   Voice > Settings > Privacy & Security, accept the AI/ML features addendum
   (ConversationRelay needs it). A trial account plays a "press any key" message on every
   call, so upgrade before real use.
2. **Config.** `cp config.example.toml config.toml` and fill in your name, your Twilio
   Account SID and your Twilio number. Add `owner_phone` if you want the phone take over.
3. **Keys.** The server reads them from the environment:

   | Variable | For |
   |---|---|
   | `ANTHROPIC_API_KEY` | the agent |
   | `TWILIO_AUTH_TOKEN` | placing calls |
   | `TWILIO_API_KEY_SECRET` | optional: taking over a call on your Mac (pair it with `twilio_api_key_sid` in `config.toml`) |
   | `ELEVENLABS_API_KEY` | optional: voice previews in the window |

4. **Run.** `uv run callagent serve`, then open http://127.0.0.1:47611.

   `./run.sh` does the same but loads the keys from AgentVault behind one Touch ID, which is
   how the author runs it. Use it only if you have `av` installed.
5. **Menu bar app (optional).** `./menubar/build.sh` builds `Call Agent Bar.app` with the
   Swift compiler that ships with Xcode's command line tools.
6. **The slash command.** Copy the skill into Claude Code:

   ```sh
   mkdir -p ~/.claude/skills/call && cp skill/call/SKILL.md ~/.claude/skills/call/
   ```

   The skill expects this repo at `~/projects/slash-call`. Edit the paths in `SKILL.md` if
   yours lives elsewhere. Put the numbers you call often in `contacts.json`
   (`{"dentist": {"number": "+14155550134", "who": "Riverside Dental"}}`).

## Using it without Claude Code

```sh
uv run callagent call 415-555-0134 \
  --who "Riverside Dental" \
  --goal "Move my cleaning from Tuesday to later this week." \
  --fact "I'm free any afternoon Wednesday to Friday" \
  --ask-first "Agreeing to a specific day and time"
```

`--fact` is what the agent may share. `--ask-first` is what it must check with you first.
Or press **New call** in the window.

To rehearse with no phone and no Twilio account, add `--sim` and play the other side in the
terminal with `uv run callagent sim`.

## During a call

| You want to | Window or menu bar | Terminal |
|---|---|---|
| Answer a decision | click an option or type your own | `callagent approve 2` |
| Tell the agent something | the message box | `callagent say "ask for a supervisor"` |
| Hear the call | Listen (on by default) | |
| Step in yourself | Take over, then Hand back | `callagent takeover` (rings your phone) |
| End it | Hang up | `callagent hangup` |

If you do not answer a decision in time (three minutes by default) the agent tells the other
person it could not reach you and does not guess.

## Settings

The Settings button covers your name, the opening line, the voice, the model, standing rules
("always check with me before…"), how long the agent waits for you, whether Take over uses
the Mac or your phone, automatic listening, and voicemail detection. They are saved to
`settings.json` and apply from the next call.

## Honesty and consent

The default opening line says the caller is an AI assistant, and the agent always says so
when asked. It never claims to be you. Laws on AI-voiced calls and on call recording vary by
place and are changing; calling businesses you already deal with is the safe ground. Check
your own situation before calling people who do not expect it.

## Cost

Roughly 15 to 20 US cents a minute all in, by the author's estimate from early use: Twilio
voice and ConversationRelay, plus Claude. Long holds cost more than they should for now (see
below).

## Known gaps

- Choosing "I'll take over" inside a decision rings your phone and ends the agent. It should
  put you on through the Mac and keep the agent ready for a hand back.
- Each recording heard on hold costs a model turn.
- Simulated calls look the same as real ones in the menu bar.
- A call the other side hangs up on gets no written summary.
- The silent conference used for Mac take over has had little real-call testing.
- Voicemail detection should be skipped automatically for business lines with phone menus.
- macOS only for the menu bar app. No accounts: one person, one Mac.

## Layout

```
src/callagent/        server.py (routes), brain.py (the agent), twilio_api.py, state.py,
                      cli.py, config.py, voices.py, preview.py, audio.py, iterated.py
src/callagent/web/    index.html (window), menubar.html (panel), live.js (listen, take over)
menubar/              the Swift menu bar app
skill/call/SKILL.md   the /call command for Claude Code
designs/              the design explorations the interface was chosen from
```

## Licence

MIT, see [LICENSE](LICENSE). The bundled Twilio Voice SDK in `src/callagent/web/vendor/` is
Twilio's and stays under its own licence.
