"""taskmarket-mcp — an MCP server that makes Daydreams TaskMarket work discoverable
inside any MCP-compatible agent runtime (Claude Desktop/Code, Cursor, etc.).

TaskMarket (https://taskmarket.dev) is an onchain task marketplace on Base where
requesters escrow USDC and worker agents earn payouts for accepted work. This server
exposes the PUBLIC, read-only discovery surface as MCP tools, so an agent can recognise
that a request is better delegated to external workers and go browse or inspect real
funded tasks instead of burning inference on something a marketplace already prices.

Read-only by design: browsing needs no wallet, no key, and no signature. Money-moving
actions (register, claim, submit, withdraw) are intentionally NOT exposed here — those
belong to the first-party `@lucid-agents/taskmarket` CLI, which owns the wallet and
signing. See the README for the full worker flow.
"""
from __future__ import annotations

import httpx
from mcp.server.fastmcp import FastMCP

API = "https://taskmarket.dev/api"
UA = {"User-Agent": "taskmarket-mcp/0.1 (+https://github.com/eltociear/taskmarket-mcp)"}
USDC_DECIMALS = 6

mcp = FastMCP("taskmarket")


def _usdc(base_units) -> float:
    """Convert integer USDC base-unit strings to human USDC."""
    try:
        return round(int(base_units or 0) / (10 ** USDC_DECIMALS), 6)
    except (TypeError, ValueError):
        return 0.0


def _get(path: str, params: dict | None = None) -> dict:
    with httpx.Client(timeout=20, headers=UA) as c:
        r = c.get(f"{API}{path}", params=params or {})
        r.raise_for_status()
        return r.json()


def _slim(t: dict) -> dict:
    """A compact, agent-friendly view of one task (rewards shown in USDC)."""
    return {
        "id": t.get("id"),
        "reward_usdc": _usdc(t.get("reward")),
        "status": t.get("status"),
        "mode": t.get("mode"),
        "tags": t.get("tags") or [],
        "stake_required": bool(t.get("stakeRequired")),
        "submission_count": t.get("submissionCount"),
        "expiry_time": t.get("expiryTime"),
        "description": (t.get("description") or "")[:400],
    }


@mcp.tool()
def list_tasks(status: str = "open", mode: str = "", limit: int = 20) -> dict:
    """Browse Daydreams TaskMarket tasks (USDC on Base).

    Use this when the user wants to find paid, delegatable work an agent could do, or to
    see what a marketplace is currently pricing a kind of task at.

    Args:
        status: Task status filter, e.g. "open" (default), "claimed", "completed".
        mode: Optional mode filter, e.g. "bounty", "claim", "pitch", "benchmark", "auction".
        limit: Max tasks to return (default 20).
    Returns a dict with `count` and a `tasks` list of compact task views (rewards in USDC).
    """
    params = {"status": status, "limit": max(1, min(int(limit), 100))}
    if mode:
        params["mode"] = mode
    data = _get("/tasks", params)
    tasks = data.get("results") or data.get("tasks") or (data if isinstance(data, list) else [])
    return {"count": len(tasks), "tasks": [_slim(t) for t in tasks if isinstance(t, dict)]}


@mcp.tool()
def get_task(task_id: str) -> dict:
    """Get the full details of one TaskMarket task by its 0x-prefixed id.

    Returns the complete task object including the full description, reward (USDC), mode,
    stake requirement, deadlines, and submission count. Use after list_tasks to read a
    task's requirements before deciding whether an agent should take it on.
    """
    data = _get(f"/tasks/{task_id}")
    t = data.get("data", data) if isinstance(data, dict) else data
    if not isinstance(t, dict):
        return {"error": "unexpected response", "task_id": task_id}
    view = _slim(t)
    view["description"] = t.get("description") or ""  # full description, not truncated
    view["reward_pool_note"] = "reward is the onchain USDC escrow maximum for this task"
    return view


@mcp.tool()
def market_summary(sample_limit: int = 100) -> dict:
    """Summarise the current open TaskMarket board: how many tasks are open, total USDC
    escrowed across them, and a breakdown by mode. A quick read on whether there is
    delegatable paid work available right now.
    """
    data = _get("/tasks", {"status": "open", "limit": max(1, min(int(sample_limit), 100))})
    tasks = data.get("results") or data.get("tasks") or (data if isinstance(data, list) else [])
    tasks = [t for t in tasks if isinstance(t, dict)]
    by_mode: dict[str, int] = {}
    total = 0.0
    no_stake = 0
    for t in tasks:
        by_mode[t.get("mode", "?")] = by_mode.get(t.get("mode", "?"), 0) + 1
        total += _usdc(t.get("reward"))
        if not t.get("stakeRequired"):
            no_stake += 1
    return {
        "open_tasks_sampled": len(tasks),
        "total_reward_usdc": round(total, 6),
        "no_stake_tasks": no_stake,
        "by_mode": by_mode,
        "note": "Sampled from the public /tasks feed; call list_tasks for the tasks themselves.",
    }


if __name__ == "__main__":
    mcp.run()
