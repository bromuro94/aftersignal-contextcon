"""Meko client wrapper.

Verified against Meko docs (2026-12-10):
- MCP server: https://mcp.mekodata.ai/mcp  (API key from Settings > API Keys,
  keys start with ``mko_tkn_``). Tools include ``context_search``,
  ``memory_add``, ``memory_search``, ``memory_promote``,
  ``conversation_create``, ``conversation_add_message``,
  ``knowledgebase_search``, ``artifact_put``/``artifact_get``,
  ``datapack_create``/``datapack_list``/``datapack_describe``.
  Memory search / add / conversation capture / knowledge search stay on MCP.
- REST: base https://api.mekodata.ai/api/v1 , ``Authorization: Bearer <key>``
  plus a mandatory ``User-Agent`` header. REST covers datapacks, memory
  listing/promotion (``GET /memories``, ``POST /promote-memories``,
  ``POST /keep-as-memory``) and artifacts
  (``POST/GET /datapacks/{id}/artifacts[/{content_hash}]``).
  OpenAPI: https://api.mekodata.ai/openapi.json

No key -> LocalMekoMock (file-backed, same surface) so the demo and tests
run offline. The mock is labelled as such everywhere; it is NOT Meko and
must not be presented as a live Meko integration in the submission.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import time
import urllib.request
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

MCP_URL = "https://mcp.mekodata.ai/mcp"
REST_BASE = "https://api.mekodata.ai/api/v1"
USER_AGENT = "aftersignal-contextcon/0.1"


@dataclass
class Memory:
    id: str
    text: str
    agent_id: str
    scope: str = "private"  # private | shared (promoted)
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    score: float = 0.0


class MekoClient(Protocol):
    mode: str

    def memory_add(self, text: str, agent_id: str, metadata: dict | None = None) -> Memory: ...
    def memory_search(self, query: str, agent_id: str, limit: int = 10) -> list[Memory]: ...
    def context_search(self, query: str, agent_id: str, limit: int = 10) -> dict[str, Any]: ...
    def memory_promote(self, memory_ids: list[str], agent_id: str) -> dict[str, Any]: ...
    def conversation_create(self, agent_id: str, session_id: str, title: str) -> str: ...
    def conversation_add_message(self, conversation_id: str, agent_id: str,
                                 user_input: str, output: str,
                                 reasoning: str = "", plan: list[str] | None = None) -> dict[str, Any]: ...
    def artifact_put(self, filename: str, content: bytes, content_type: str = "application/json") -> dict[str, Any]: ...
    def artifact_get(self, content_hash: str) -> bytes: ...


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


class LocalMekoMock:
    """Offline stand-in with the same surface. Keyword-overlap ranking only;
    real Meko does hybrid semantic+keyword+entity ranking on YugabyteDB."""

    mode = "local-mock (NOT live Meko)"

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None
        self.memories: list[Memory] = []
        self.conversations: dict[str, dict[str, Any]] = {}
        self.artifacts: dict[str, bytes] = {}
        if self.path and self.path.exists():
            raw = json.loads(self.path.read_text())
            self.memories = [Memory(**m) for m in raw.get("memories", [])]
            self.conversations = raw.get("conversations", {})
            self.artifacts = {k: base64.b64decode(v) for k, v in raw.get("artifacts", {}).items()}

    def _save(self) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({
            "memories": [asdict(m) for m in self.memories],
            "conversations": self.conversations,
            "artifacts": {k: base64.b64encode(v).decode() for k, v in self.artifacts.items()},
        }, indent=2))

    def memory_add(self, text, agent_id, metadata=None):
        m = Memory(id=str(uuid.uuid4()), text=text, agent_id=agent_id, metadata=metadata or {})
        self.memories.append(m); self._save(); return m

    def memory_search(self, query, agent_id, limit=10):
        q = _tokens(query)
        scored = []
        for m in self.memories:
            overlap = len(q & _tokens(m.text))
            if overlap:
                hit = Memory(**{**asdict(m), "score": overlap / max(len(q), 1)})
                scored.append(hit)
        return sorted(scored, key=lambda m: -m.score)[:limit]

    def context_search(self, query, agent_id, limit=10):
        hits = self.memory_search(query, agent_id, limit)
        return {
            "memory": [asdict(h) for h in hits],
            "knowledge_base": [asdict(h) for h in hits if h.scope == "shared"],
            "conversation": [c for c in self.conversations.values()
                             if _tokens(query) & _tokens(json.dumps(c))][:limit],
            "match_quality": "strong" if hits and hits[0].score >= 0.5 else ("weak" if hits else "none"),
            "agent_hint": "" if hits else "No stored context matched; say what is missing.",
            "mode": self.mode,
        }

    def memory_promote(self, memory_ids, agent_id):
        inserted, not_found = [], []
        for mid in memory_ids:
            m = next((x for x in self.memories if x.id == mid), None)
            if m is None or m.scope == "shared":
                not_found.append(mid)
            else:
                m.scope = "shared"; inserted.append(mid)
        self._save()
        return {"inserted_ids": inserted, "updated_ids": [], "not_found_ids": not_found}

    def conversation_create(self, agent_id, session_id, title):
        for cid, c in self.conversations.items():
            if c["session_id"] == session_id:
                return cid  # session_id is the dedup key, as in Meko
        cid = str(uuid.uuid4())
        self.conversations[cid] = {"session_id": session_id, "agent_id": agent_id,
                                   "title": title, "messages": []}
        self._save(); return cid

    def conversation_add_message(self, conversation_id, agent_id, user_input, output,
                                 reasoning="", plan=None):
        conv = self.conversations[conversation_id]
        msg = {"input": user_input, "output": output, "reasoning": reasoning,
               "plan": plan or [], "agent_id": agent_id}
        conv["messages"].append(msg); self._save()
        return {"conversation_id": conversation_id, "message_count": len(conv["messages"])}

    def artifact_put(self, filename, content, content_type="application/json"):
        h = hashlib.sha256(content).hexdigest()
        self.artifacts[h] = content; self._save()
        return {"content_hash": h, "filename": filename, "content_type": content_type,
                "size_bytes": len(content), "stored_in": "db" if len(content) < 1_000_000 else "s3"}

    def artifact_get(self, content_hash):
        return self.artifacts[content_hash]


class McpMekoClient:
    """JSON-RPC tools/call over Streamable HTTP to the Meko MCP endpoint."""
    mode = "meko-mcp (live)"

    def __init__(self, api_key: str, datapack_id: str | None = None, url: str = MCP_URL):
        if not api_key.startswith("mko_tkn_"):
            raise ValueError("MEKO_API_KEY should start with mko_tkn_ (Settings > API Keys)")
        self.api_key, self.datapack_id, self.url = api_key, datapack_id, url
        self._id = 0

    def _call(self, tool: str, arguments: dict[str, Any]) -> Any:
        self._id += 1
        if self.datapack_id and "datapack_id" not in arguments:
            arguments = {**arguments, "datapack_id": self.datapack_id}
        body = json.dumps({"jsonrpc": "2.0", "id": self._id, "method": "tools/call",
                           "params": {"name": tool, "arguments": arguments}}).encode()
        req = urllib.request.Request(self.url, data=body, headers={
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": USER_AGENT, "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream"})
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - fixed https URL
            payload = json.loads(resp.read())
        if "error" in payload:
            raise RuntimeError(f"Meko MCP {tool} error: {payload['error']}")
        result = payload.get("result", {})
        # MCP content blocks: prefer structuredContent, else parse text JSON.
        if isinstance(result, dict) and "structuredContent" in result:
            return result["structuredContent"]
        for block in result.get("content", []) if isinstance(result, dict) else []:
            if block.get("type") == "text":
                try:
                    return json.loads(block["text"])
                except (ValueError, KeyError):
                    return {"text": block.get("text", "")}
        return result

    def memory_add(self, text, agent_id, metadata=None):
        r = self._call("memory_add", {"text": text, "agent_id": agent_id,
                                      "metadata": metadata or {}})
        mid = r.get("id") or r.get("memory_id") or ""
        return Memory(id=str(mid), text=text, agent_id=agent_id, metadata=metadata or {})

    def memory_search(self, query, agent_id, limit=10):
        r = self._call("memory_search", {"query": query, "agent_id": agent_id, "limit": limit})
        rows = r.get("results", []) if isinstance(r, dict) else []
        return [Memory(id=str(x.get("id", "")), text=x.get("text") or x.get("memory", ""),
                       agent_id=agent_id, score=float(x.get("score", 0) or 0)) for x in rows]

    def context_search(self, query, agent_id, limit=10):
        return self._call("context_search", {"query": query, "agent_id": agent_id, "limit": limit})

    def memory_promote(self, memory_ids, agent_id):
        return self._call("memory_promote", {"memory_ids": memory_ids, "agent_id": agent_id})

    def conversation_create(self, agent_id, session_id, title):
        r = self._call("conversation_create", {"agent_id": agent_id, "session_id": session_id,
                                               "title": title})
        return str(r.get("conversation_id") or r.get("id") or "")

    def conversation_add_message(self, conversation_id, agent_id, user_input, output,
                                 reasoning="", plan=None):
        return self._call("conversation_add_message", {
            "conversation_id": conversation_id, "agent_id": agent_id,
            "input": user_input, "output": output, "reasoning": reasoning, "plan": plan or []})

    def artifact_put(self, filename, content, content_type="application/json"):
        return self._call("artifact_put", {
            "filename": filename, "content_type": content_type,
            "content_base64": base64.b64encode(content).decode()})

    def artifact_get(self, content_hash):
        r = self._call("artifact_get", {"content_hash": content_hash})
        return base64.b64decode(r.get("content_base64") or r.get("content_base64_large") or "")


class RestMekoClient:
    """REST datapack surface. Memory add/search are MCP-only per docs, so
    those raise with a pointer instead of inventing endpoints."""
    mode = "meko-rest (live, datapack/artifact/promote only)"

    def __init__(self, api_key: str, datapack_id: str | None = None, base: str = REST_BASE):
        self.api_key, self.datapack_id, self.base = api_key, datapack_id, base.rstrip("/")

    def _req(self, method: str, path: str, body: dict | None = None) -> Any:
        req = urllib.request.Request(
            self.base + path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {self.api_key}", "User-Agent": USER_AGENT,
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read()).get("data")

    def health(self):  # GET /health needs no key but needs a User-Agent
        req = urllib.request.Request(self.base + "/health", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())

    def datapack_create(self, name: str, description: str = ""):
        return self._req("POST", "/datapacks", {"name": name, "description": description})

    def datapack_list(self, limit: int = 100):
        return self._req("GET", f"/datapacks?limit={limit}")

    def datapack_describe(self, datapack_id: str | None = None):
        return self._req("GET", f"/datapacks/{datapack_id or self.datapack_id}")

    def memories_waiting(self, datapack_id: str | None = None):
        return self._req("GET", f"/memories?datapack_id={datapack_id or self.datapack_id}&scope=learnings")

    def memory_promote(self, memory_ids, agent_id=""):
        return self._req("POST", "/promote-memories",
                         {"datapack_id": self.datapack_id, "memory_ids": memory_ids})

    def keep_as_memory(self, memory_ids):
        return self._req("POST", "/keep-as-memory",
                         {"datapack_id": self.datapack_id, "memory_ids": memory_ids})

    def artifact_put(self, filename, content, content_type="application/json"):
        return self._req("POST", f"/datapacks/{self.datapack_id}/artifacts", {
            "filename": filename, "content_type": content_type,
            "content_base64": base64.b64encode(content).decode()})

    def artifact_get(self, content_hash):
        r = self._req("GET", f"/datapacks/{self.datapack_id}/artifacts/{content_hash}")
        return base64.b64decode(r.get("content_base64") or r.get("content_base64_large") or "")

    def memory_add(self, *a, **k):
        raise NotImplementedError("memory_add is MCP-only in Meko docs; use McpMekoClient")

    def memory_search(self, *a, **k):
        raise NotImplementedError("memory_search is MCP-only in Meko docs; use McpMekoClient")

    def context_search(self, *a, **k):
        raise NotImplementedError("context_search is MCP-only in Meko docs; use McpMekoClient")

    def conversation_create(self, *a, **k):
        raise NotImplementedError("conversation_* is MCP-only in Meko docs; use McpMekoClient")

    def conversation_add_message(self, *a, **k):
        raise NotImplementedError("conversation_* is MCP-only in Meko docs; use McpMekoClient")


def make_client(env: dict | None = None) -> MekoClient:
    """MEKO_MODE=auto|mcp|mock. Auto: live MCP if MEKO_API_KEY set, else mock."""
    env = env if env is not None else os.environ
    mode = env.get("MEKO_MODE", "auto").lower()
    key = env.get("MEKO_API_KEY", "").strip()
    if mode == "mock" or (mode == "auto" and not key):
        return LocalMekoMock(env.get("MEKO_MOCK_PATH") or None)
    if not key:
        raise RuntimeError("MEKO_MODE=mcp requires MEKO_API_KEY (Ivan: create it in "
                           "Meko portal Settings > API Keys; never commit it)")
    return McpMekoClient(key, env.get("MEKO_DATAPACK_ID") or None)
