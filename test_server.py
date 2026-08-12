"""Basic tests for taskmarket-mcp tools against the live public TaskMarket API."""
import server


def test_market_summary_shape():
    s = server.market_summary()
    assert "open_tasks_sampled" in s
    assert "total_reward_usdc" in s
    assert isinstance(s["by_mode"], dict)
    assert s["total_reward_usdc"] >= 0


def test_list_tasks_returns_slim_views():
    r = server.list_tasks(status="open", limit=5)
    assert "count" in r and "tasks" in r
    for t in r["tasks"]:
        assert "id" in t and "reward_usdc" in t and "status" in t
        assert isinstance(t["reward_usdc"], float)


def test_usdc_conversion():
    assert server._usdc("1000000") == 1.0
    assert server._usdc("500") == 0.0005
    assert server._usdc(None) == 0.0


def test_get_task_full_description_when_open_task_exists():
    r = server.list_tasks(status="open", limit=1)
    if r["tasks"]:
        g = server.get_task(r["tasks"][0]["id"])
        assert g["id"] == r["tasks"][0]["id"]
        assert "reward_usdc" in g
