#!/usr/bin/env python3
"""Test weather_mcp.py against local fixtures (no network).

Run:  python3 test_weather_mcp.py
Checks the branches that matter: detailed/weekly merge by date,
the day-1 minimum-temperature trap, the weekly code-text fallback,
the overview tool, and the unknown-area error.
"""
import json
import os
import subprocess
import sys
from unittest.mock import patch

import weather_mcp

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "weather_mcp.py")


def run_session(requests):
    env = dict(os.environ, JMA_WEATHER_MCP_FIXTURE_DIR=os.path.join(HERE, "fixtures"))
    proc = subprocess.run(
        [sys.executable, SERVER], input="\n".join(json.dumps(r) for r in requests) + "\n",
        capture_output=True, text=True, env=env, timeout=30)
    assert proc.returncode == 0, proc.stderr
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]


def call(mid, name, args):
    return {"jsonrpc": "2.0", "id": mid, "method": "tools/call",
            "params": {"name": name, "arguments": args}}


def main():
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        call(3, "weather_forecast", {"days": 7}),
        call(4, "weather_forecast", {}),
        call(5, "weather_overview", {}),
        call(6, "weather_forecast", {"area": "999999"}),
    ]
    out = run_session(reqs)
    by_id = {r["id"]: r for r in out if "id" in r}
    assert by_id[1]["result"]["serverInfo"]["name"] == "jma-weather-mcp"
    assert [t["name"] for t in by_id[2]["result"]["tools"]] == [
        "weather_forecast", "weather_overview", "weather_open_nowcast",
        "weather_open_live_camera",
    ]

    def payload(resp):
        assert resp["result"]["isError"] is False, resp
        return json.loads(resp["result"]["content"][0]["text"])

    week = payload(by_id[3])
    assert week["report_datetime"] == "2026-12-04T17:00:00+09:00"
    assert len(week["days"]) == 7, week["days"]
    d = {x["date"]: x for x in week["days"]}

    # 12-04: detailed wording, min==max trap -> min dropped, max kept
    assert d["2026-12-04"]["weather"] == "晴れ"
    assert d["2026-12-04"]["source"] == "detailed:verbatim"
    assert d["2026-12-04"]["temp_min"] is None and d["2026-12-04"]["temp_max"] == 18, d["2026-12-04"]
    # 12-05: detailed wins over weekly; min/max from detailed temps
    assert d["2026-12-05"]["weather"] == "晴れ 時々 くもり"
    assert d["2026-12-05"]["temp_min"] == 6 and d["2026-12-05"]["temp_max"] == 18
    # 12-06: detailed, code 203 verbatim
    assert d["2026-12-06"]["weather"] == "くもり 時々 雨"
    # 12-07: weekly only; code 202 has no observed wording -> fallback, never a guessed sentence
    assert d["2026-12-07"]["source"] == "weekly:code"
    assert d["2026-12-07"]["weather"] == "天気コード 202（発表文なし）", d["2026-12-07"]
    assert d["2026-12-07"]["temp_min"] == 15 and d["2026-12-07"]["temp_max"] == 19
    assert d["2026-12-07"]["pops"] == [{"pop": "60"}]
    # 12-08: weekly code 200, reliability carried through
    assert d["2026-12-08"]["weather"] == "天気コード 200（発表文なし）"
    assert d["2026-12-08"]["reliability"] == "B"

    three = payload(by_id[4])
    assert len(three["days"]) == 3  # default days=3

    ov = payload(by_id[5])
    assert ov["target_area"] == "愛知県" and "高気圧に覆われています" in ov["text"]

    err = by_id[6]
    assert err["result"]["isError"] is True, err

    nowcast = call(7, "weather_open_nowcast", {})
    url = "https://www.jma.go.jp/bosai/nowc/"
    with patch.object(weather_mcp.sys, "platform", "darwin"), patch.object(
        weather_mcp.subprocess, "run"
    ) as run:
        assert payload(weather_mcp.handle(nowcast)) == {"opened": True, "url": url}
        run.assert_called_once_with(
            ["/usr/bin/open", url], check=True, capture_output=True, text=True, timeout=10,
        )
        run.side_effect = subprocess.CalledProcessError(1, "/usr/bin/open", stderr="launch failed")
        failure = weather_mcp.handle(nowcast)["result"]
        assert failure["isError"] is True
        assert "launch failed" in failure["content"][0]["text"]

    with patch.object(weather_mcp.sys, "platform", "linux"), patch.object(
        weather_mcp.subprocess, "run"
    ) as run:
        assert weather_mcp.handle(nowcast)["result"]["isError"] is True
        run.assert_not_called()

    camera = call(8, "weather_open_live_camera", {})
    camera_url = "https://www.youtube.com/watch?v=TJsy_Z7wgPs"
    with patch.object(weather_mcp.sys, "platform", "darwin"), patch.object(
        weather_mcp.subprocess, "run"
    ) as run:
        assert payload(weather_mcp.handle(camera)) == {"opened": True, "url": camera_url}
        run.assert_called_once_with(
            ["/usr/bin/open", camera_url], check=True, capture_output=True, text=True, timeout=10,
        )

    print("all weather_mcp tests passed")
    print(json.dumps(week["days"][:3], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
