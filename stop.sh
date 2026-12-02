#!/bin/sh
# Stop the call agent and its tunnel, and wait until both ports are free.
for port in 47610 47611; do
  for pid in $(lsof -nP -tiTCP:$port -sTCP:LISTEN 2>/dev/null); do kill "$pid" 2>/dev/null; done
done
pkill -f "ngrok http 47610" 2>/dev/null
for i in 1 2 3 4 5 6; do
  [ -z "$(lsof -nP -tiTCP:47610 -sTCP:LISTEN 2>/dev/null)$(lsof -nP -tiTCP:47611 -sTCP:LISTEN 2>/dev/null)" ] && exit 0
  /bin/sleep 1
done
for port in 47610 47611; do
  for pid in $(lsof -nP -tiTCP:$port -sTCP:LISTEN 2>/dev/null); do kill -9 "$pid" 2>/dev/null; done
done
