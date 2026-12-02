"""Bridge to Iterated: decisions appear in the Inbox and answers come back.

Active only when the server is started from an Iterated agent pane, which is where
the ITERATED_QA_* paths exist.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

from .state import Decision, Hub


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


class IteratedBridge:
    def __init__(self, hub: Hub) -> None:
        self.hub = hub
        self.inbox = os.environ.get("ITERATED_QA_INBOX", "")
        self.recent = os.environ.get("ITERATED_QA_RECENT", "")
        self.receipt = os.environ.get("ITERATED_QA_RECEIPT", "")
        self.enabled = bool(self.inbox and self.recent and Path(self.inbox).is_dir())
        self.watching: dict[str, Decision] = {}
        self._poller: asyncio.Task | None = None
        if self.enabled:
            hub.decision_listeners.append(self.on_decision)

    def _write(self, payload: dict, tag: str) -> str:
        name = f"{int(time.time() * 1000)}-callagent-{tag}.json"
        path = Path(self.inbox) / name
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload))
        tmp.rename(path)
        return name

    async def _receipt_id(self, filename: str) -> str:
        """Each action gets its own receipt file next to the latest one."""
        if not self.receipt:
            return ""
        own = Path(self.receipt).parent / f"receipt-{filename}"
        for _ in range(12):
            await asyncio.sleep(0.5)
            for candidate in (own, Path(self.receipt)):
                try:
                    data = json.loads(candidate.read_text())
                except (OSError, ValueError):
                    continue
                if data.get("filename") == filename:
                    return data.get("id", "") if data.get("ok") else ""
        return ""

    async def on_decision(self, decision: Decision, kind: str) -> None:
        if kind == "created":
            call = self.hub.calls.get(decision.call_id)
            who = (call.who or call.to) if call else "the call"
            payload: dict = {
                "action": "write",
                "title": _clip(decision.question, 90),
                "summary": [_clip(f"Live call with {who}. The line is waiting on your answer.", 120)]
                + ([_clip(decision.context, 120)] if decision.context else []),
                "recommendation": _clip(decision.recommendation or "No recommendation given.", 200),
                "priority": "blocking",
            }
            options = [_clip(o, 60) for o in decision.options][:5]
            if len(options) >= 2:
                payload["options"] = options
            else:
                payload["type"] = "short_answer"
            filename = self._write(payload, f"ask-{decision.id}")
            decision.qa_id = await self._receipt_id(filename)
            if decision.qa_id and decision.status == "pending":
                self.watching[decision.qa_id] = decision
                if not self._poller or self._poller.done():
                    self._poller = asyncio.create_task(self._poll())
            elif decision.qa_id:
                self._close(decision)
        elif kind == "resolved" and decision.qa_id:
            self.watching.pop(decision.qa_id, None)
            if decision.answered_via != "iterated":
                self._close(decision)

    def _close(self, decision: Decision) -> None:
        via = {"cli": "the terminal", "interface": "the call window"}.get(decision.answered_via, decision.answered_via)
        reason = f"answered in {via}" if decision.status == "answered" else "the call moved on"
        self._write({"action": "close", "ticket": decision.qa_id, "reason": reason}, f"close-{decision.id}")

    async def _poll(self) -> None:
        while self.watching:
            self._write({"action": "read", "state": "all"}, "read")
            await asyncio.sleep(3)
            try:
                tickets = json.loads(Path(self.recent).read_text()).get("tickets", [])
            except (OSError, ValueError):
                continue
            for ticket in tickets:
                decision = self.watching.get(ticket.get("qa_id", ""))
                if not decision:
                    continue
                answer = ticket.get("answer") or ticket.get("selected_option_label") or ""
                if answer:
                    self.watching.pop(decision.qa_id, None)
                    self.hub.resolve(decision.id, str(answer), "iterated")
                elif ticket.get("state") == "closed":
                    # Closed without an answer: stop watching, leave the decision for another channel.
                    self.watching.pop(decision.qa_id, None)
