"""Conversation logic, independent of how audio/text gets in and out."""
from __future__ import annotations

import re
from typing import Protocol

from .memory import MemoryStore

_REMEMBER = re.compile(r"^\s*(?:please\s+)?remember(?:\s+that)?\s+(.+?)[.!]?\s*$", re.I)
_FORGET_ALL = re.compile(r"^\s*(?:please\s+)?(?:forget|erase|delete)\s+everything\b", re.I)
_FORGET_CHATS = re.compile(r"^\s*(?:please\s+)?(?:forget|erase|delete)\s+(?:our|the|all)?\s*conversations?\b", re.I)
_LIST_FACTS = re.compile(r"^\s*what do you (?:remember|know) about me\??\s*$", re.I)
_YES = re.compile(r"^\s*(?:yes|yeah|yep|confirm|do it)\b", re.I)


class ChatModel(Protocol):
    def chat(self, messages: list[dict]) -> str: ...


class Companion:
    def __init__(self, llm: ChatModel, memory: MemoryStore, config: dict):
        self.llm = llm
        self.memory = memory
        self.cfg = config
        self._pending_wipe: str | None = None

    def respond(self, user_text: str) -> str:
        text = user_text.strip()
        if not text:
            return ""

        if self._pending_wipe:
            kind, self._pending_wipe = self._pending_wipe, None
            if _YES.match(text):
                if kind == "all":
                    self.memory.forget_all()
                    return "Done. I've erased everything I remembered."
                self.memory.forget_conversations()
                return "Done. Our past conversations are erased; I kept the facts you asked me to remember."
            return "Okay, I won't erase anything."

        if _FORGET_ALL.match(text):
            self._pending_wipe = "all"
            return "Are you sure you want me to erase all my memories? Say yes to confirm."
        if _FORGET_CHATS.match(text):
            self._pending_wipe = "chats"
            return "Should I erase our saved conversations? Say yes to confirm."
        if m := _REMEMBER.match(text):
            self.memory.add_fact(m.group(1))
            return "Got it, I'll remember that."
        if _LIST_FACTS.match(text):
            facts = self.memory.facts()
            if not facts:
                return "You haven't asked me to remember anything yet."
            return "Here's what I remember: " + "; ".join(f.text for f in facts) + "."

        reply = self.llm.chat(self._build_messages(text))
        if self.cfg["memory"]["save_conversations"]:
            self.memory.add_turn("user", text)
            self.memory.add_turn("assistant", reply)
        return reply

    def _build_messages(self, text: str) -> list[dict]:
        mcfg = self.cfg["memory"]
        system = self.cfg["persona"]["system_prompt"]
        facts = self.memory.relevant_facts(text, mcfg["max_facts_in_prompt"])
        if facts:
            system += "\n\nThings the user asked you to remember:\n" + "\n".join(f"- {f.text}" for f in facts)
        messages = [{"role": "system", "content": system}]
        if mcfg["save_conversations"]:
            messages += [{"role": t.role, "content": t.text} for t in self.memory.recent_turns(mcfg["recent_turns"])]
        messages.append({"role": "user", "content": text})
        return messages
