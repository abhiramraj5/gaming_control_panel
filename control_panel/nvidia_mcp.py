"""Pure-stdlib Streamable HTTP MCP client for the local NVIDIA App server (127.0.0.1:13508/mcp).

Read-only by default: mutating tools (game presets, launch, capture, Battery Boost/Whisper Mode)
require explicit allow_mutate=True / user confirmation. Gracefully reports offline when unavailable.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

DEFAULT_NVIDIA_MCP_URL = "http://127.0.0.1:13508/mcp"
PROTOCOL_VERSION = "2025-11-25"

READ_ONLY_TOOLS = frozenset(
    {
        "nvapp_overlay_get_status",
        "nvapp_overlay_get_current_game_info",
        "nvapp_client_get_applications",
        "nvapp_client_get_driver_status",
        "nvapp_client_get_driver_release_notes",
        "nvapp_client_get_laptop_features",
    }
)

MUTATING_TOOLS = frozenset(
    {
        "nvapp_overlay_capture",
        "nvapp_overlay_configure_filters",
        "nvapp_overlay_configure_stats",
        "nvapp_client_launch_application",
        "nvapp_client_set_game_optimization",
        "nvapp_client_set_laptop_feature",
    }
)


def parse_streamable_http_body(raw_text: str) -> dict[str, Any]:
    """Decode either a plain JSON response or an SSE ('data: {...}') Streamable HTTP response."""
    text = raw_text.strip()
    if not text:
        return {}
    if text.startswith("{"):
        return json.loads(text)
    # SSE fallback: take the last JSON data payload line
    last_obj: dict[str, Any] = {}
    for line in text.splitlines():
        if line.startswith("data:"):
            payload = line[5:].strip()
            if payload and payload.startswith("{"):
                try:
                    last_obj = json.loads(payload)
                except json.JSONDecodeError:
                    continue
    return last_obj


class NvidiaAppMcpClient:
    """Minimal Streamable HTTP JSON-RPC 2.0 client for NVIDIA App MCP."""

    def __init__(self, url: str = DEFAULT_NVIDIA_MCP_URL, timeout_sec: float = 8.0) -> None:
        self.url = url
        self.timeout_sec = timeout_sec
        self.session_id = ""
        self._req_id = 0

    def _post(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        hdrs = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            hdrs["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(
            self.url,
            data=json.dumps(body).encode("utf-8"),
            method="POST",
            headers=hdrs,
        )
        with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
            sid = resp.headers.get("Mcp-Session-Id") or resp.headers.get("mcp-session-id")
            if sid:
                self.session_id = sid
            raw = resp.read().decode("utf-8", errors="ignore")
            return resp.status, parse_streamable_http_body(raw) if raw.strip() else {}

    def initialize(self) -> dict[str, Any]:
        self._req_id += 1
        _, data = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._req_id,
                "method": "initialize",
                "params": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "GamingControlPanel", "version": "1.0.0"},
                },
            }
        )
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except Exception:
            pass
        return data

    def list_tools(self) -> list[dict[str, Any]]:
        if not self.session_id:
            self.initialize()
        self._req_id += 1
        _, data = self._post({"jsonrpc": "2.0", "id": self._req_id, "method": "tools/list", "params": {}})
        return list(data.get("result", {}).get("tools", []))

    def call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        allow_mutate: bool = False,
    ) -> dict[str, Any]:
        if tool_name not in READ_ONLY_TOOLS and tool_name not in MUTATING_TOOLS:
            raise ValueError(f"Unknown NVIDIA App MCP tool: {tool_name}")
        if tool_name in MUTATING_TOOLS and not allow_mutate:
            raise PermissionError(
                f"Tool '{tool_name}' modifies NVIDIA App / system state. Re-run with explicit user confirmation (--confirm)."
            )
        if not self.session_id:
            self.initialize()
        self._req_id += 1
        _, data = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._req_id,
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": arguments or {}},
            }
        )
        if "error" in data:
            return {"ok": False, "tool": tool_name, "error": data["error"]}
        res = data.get("result", {})
        structured = res.get("structuredContent")
        if structured is not None:
            return {"ok": not bool(res.get("isError")), "tool": tool_name, "data": structured}
        content = res.get("content", [])
        if content and isinstance(content, list) and content[0].get("type") == "text":
            txt = content[0].get("text", "")
            try:
                return {"ok": not bool(res.get("isError")), "tool": tool_name, "data": json.loads(txt)}
            except json.JSONDecodeError:
                return {"ok": not bool(res.get("isError")), "tool": tool_name, "data": txt}
        return {"ok": not bool(res.get("isError")), "tool": tool_name, "data": res}


def get_nvidia_mcp_snapshot(url: str = DEFAULT_NVIDIA_MCP_URL, include_apps: bool = False, timeout_sec: float = 12.0) -> dict[str, Any]:
    """Perform a safe, read-only health & runtime snapshot against the local NVIDIA App MCP server."""
    last_exc: Exception | None = None
    for _ in range(2):
        client = NvidiaAppMcpClient(url=url, timeout_sec=timeout_sec)
        try:
            init = client.initialize()
            srv = init.get("result", {}).get("serverInfo", {})
            out: dict[str, Any] = {
                "available": True,
                "url": url,
                "server": srv,
                "overlay_status": client.call_tool("nvapp_overlay_get_status"),
                "current_game": client.call_tool("nvapp_overlay_get_current_game_info"),
                "driver_status": client.call_tool("nvapp_client_get_driver_status"),
                "laptop_features": client.call_tool("nvapp_client_get_laptop_features", {"game": "global"}),
            }
            if include_apps:
                out["applications"] = client.call_tool("nvapp_client_get_applications")
            return out
        except urllib.error.HTTPError as exc:
            return {"available": False, "url": url, "reason": f"HTTP {exc.code}"}
        except Exception as exc:
            last_exc = exc
            if "Timeout" not in type(exc).__name__ and "timed out" not in str(exc).lower():
                break
    return {
        "available": False,
        "url": url,
        "reason": f"{type(last_exc).__name__ if last_exc else 'Error'}: {last_exc}. Open NVIDIA App -> Settings -> enable 'Allow AI agents to control NVIDIA App'.",
    }
