#!/bin/sh
# Start the call agent. One Touch ID prompt covers every key: av reads them all
# behind a single approval that names this command and each variable it gets.
cd "$(dirname "$0")" || exit 1
TWILIO_SERVICE=call-agent-auth-token-twilio
KEYS=anthropic
set -- uv run callagent serve "$@"
# Optional: ElevenLabs key, for playing voice previews in the interface.
for svc in elevenlabs eleven-labs elevenlabs-api-key; do
  if av info "$svc" >/dev/null 2>&1; then KEYS="$KEYS,$svc"; break; fi
done
# Optional: Twilio API key secret, for taking over a call from this Mac.
if av info twilio-api-key-secret >/dev/null 2>&1; then KEYS="$KEYS,twilio-api-key-secret"; fi
if av info "$TWILIO_SERVICE" >/dev/null 2>&1; then
  KEYS="$KEYS,$TWILIO_SERVICE"
else
  echo "No Twilio token in the vault (av save $TWILIO_SERVICE). Real calls are off; simulation still works."
  set -- "$@" --no-tunnel
fi
# The menu bar companion, if it has been built (menubar/build.sh). It waits for the server.
[ -d "menubar/Call Agent Bar.app" ] && open -g "menubar/Call Agent Bar.app"
exec av lane "$KEYS" -- "$@"
