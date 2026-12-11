#!/usr/bin/env python3
"""jma-weather-mcp — personal, free weather MCP server (stdio, stdlib only).

Reads the Japan Meteorological Agency forecast feed that the JMA website
itself uses — no API key, no charge — and provides these MCP tools:

  weather_forecast  today..N days for one area, merging the detailed series
                    with the weekly series by date
  weather_overview  the published overview text for the prefecture
  weather_open_nowcast  open the JMA nowcast map on macOS
  weather_open_live_camera  open the Nagoya live camera on macOS

The parsing rules come from the Glypha weather-scene experiment
(workspace/user/files/README.md), which already worked out the feed's
quirks. This server turns that experiment into a tool an AI agent can call.

Quirks encoded here (see README.md for the full pass lines):
  * The detailed series does not always cover three days; missing days are
    filled from the weekly series, indexed by date.
  * Today's minimum temperature is not a forecast: when the minimum is not
    below the maximum it is dropped, not printed.
  * Weekly days carry a weather *code* with no published sentence, so their
    wording is a code reading, never presented as JMA's wording.

Usage:
  python3 weather_mcp.py            # speaks MCP JSON-RPC over stdio
  # Test-only: point fetches at local fixture files instead of jma.go.jp
  JMA_WEATHER_MCP_FIXTURE_DIR=./fixtures python3 weather_mcp.py
"""

import json
import os
import subprocess
import sys
import urllib.request

VERSION = "0.1.0"
FORECAST_URL = "https://www.jma.go.jp/bosai/forecast/data/forecast/{office}.json"
OVERVIEW_URL = "https://www.jma.go.jp/bosai/forecast/data/overview_forecast/{office}.json"
AREA_JSON_URL = "https://www.jma.go.jp/bosai/common/const/area.json"
NOWCAST_URL = "https://www.jma.go.jp/bosai/nowc/"
LIVE_CAMERA_URL = "https://www.youtube.com/watch?v=TJsy_Z7wgPs"

# Weather-code readings taken from JMA's own published wording in live
# detailed-series data (e.g. 2026-12-04: code 203 was published as
# "くもり 時々 雨"). Only codes actually observed with their wording go
# here — the sentence cannot be recovered from the code (in one report
# code 101 appeared as both "晴れ 朝晩 くもり" and "晴れ 時々 くもり"),
# so unobserved codes fall back to "天気コード NNN（発表文なし）" rather
# than a guessed reading. Grow this table from live detailed observations.
CODE_TEXT = {
    "100": "晴れ",
    "203": "くもり 時々 雨",
}

def fetch_json(url):
    """Fetch a JMA JSON document. Test-only fixture override via env var."""
    fixture_dir = os.environ.get("JMA_WEATHER_MCP_FIXTURE_DIR")
    if fixture_dir:
        # URL tail, e.g. forecast/230000.json or overview_forecast/230000.json
        tail = "/".join(url.rstrip("/").split("/")[-2:])
        with open(os.path.join(fixture_dir, tail), encoding="utf-8") as f:
            return json.load(f)
    req = urllib.request.Request(url, headers={"User-Agent": "jma-weather-mcp/0.1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def _date(ts):
    return ts[:10]


def _find_area(series, code):
    for area in series.get("areas", []):
        if area.get("area", {}).get("code") == code:
            return area
    return None


def parse_forecast(data, office, area_code, city_code):
    """Merge JMA detailed + weekly series into per-date entries.

    Returns (report_datetime, [day, ...]) with days sorted by date.
    Each day: {date, weather, weather_code, source, pops, temp_min,
    temp_max, reliability}. Missing values are None; pops is a list of
    {"time", "pop"} for detailed days and {"pop"} for weekly days.
    """
    detailed, weekly = data[0], data[1]
    report = detailed.get("reportDatetime")
    days = {}

    def day(date):
        return days.setdefault(date, {"date": date, "weather": None,
                                      "weather_code": None, "source": None,
                                      "pops": [], "temp_min": None,
                                      "temp_max": None, "reliability": None})

    # --- detailed series: detect each series by the keys its areas carry
    for series in detailed.get("timeSeries", []):
        defines = series.get("timeDefines", [])
        area = _find_area(series, area_code)
        city = _find_area(series, city_code)
        if area is not None and "weathers" in area:
            for i, ts in enumerate(defines):
                d = day(_date(ts))
                d["weather"] = area["weathers"][i]
                d["weather_code"] = area["weatherCodes"][i]
                d["source"] = "detailed:verbatim"
                if "winds" in area:
                    d["wind"] = area["winds"][i]
        elif area is not None and "pops" in area:
            for i, ts in enumerate(defines):
                d = day(_date(ts))
                d["pops"].append({"time": ts[11:16], "pop": area["pops"][i]})
        elif city is not None and "temps" in city:
            # temps arrive in timeDefine order as [min, max] per date
            # (README's premise, from gen_weather.py's reading).
            per_date = {}
            for i, ts in enumerate(defines):
                per_date.setdefault(_date(ts), []).append(city["temps"][i])
            for date, values in per_date.items():
                d = day(date)
                if len(values) >= 2:
                    lo, hi = int(values[0]), int(values[1])
                    # Today's minimum is not a forecast: JMA repeats the
                    # maximum in that slot. Drop it instead of printing
                    # "最高 18℃ / 最低 18℃".
                    d["temp_min"] = lo if lo < hi else None
                    d["temp_max"] = hi
                elif len(values) == 1:
                    d["temp_max"] = int(values[0])

    if not any(d.get("source") == "detailed:verbatim" for d in days.values()):
        raise ValueError("area %s が詳細系列に見つかりませんでした（office %s）" % (area_code, office))

    # --- weekly series: fill dates the detailed series lacks.
    # Weekly weather areas are keyed by the prefecture (office) code,
    # not the sub-area code — e.g. 230000, not 230010.
    for series in weekly.get("timeSeries", []):
        defines = series.get("timeDefines", [])
        area = _find_area(series, office)
        city = _find_area(series, city_code)
        if area is not None and "weatherCodes" in area:
            for i, ts in enumerate(defines):
                date = _date(ts)
                d = days.get(date)
                if d is None or d["weather"] is None:
                    d = day(date)
                    code = area["weatherCodes"][i]
                    d["weather_code"] = code
                    d["weather"] = CODE_TEXT.get(code, "天気コード %s（発表文なし）" % code)
                    d["source"] = "weekly:code"
                    if i < len(area.get("pops", [])) and area["pops"][i] != "":
                        d["pops"] = [{"pop": area["pops"][i]}]
                    if i < len(area.get("reliabilities", [])):
                        d["reliability"] = area["reliabilities"][i] or None
        elif city is not None and "tempsMin" in city:
            for i, ts in enumerate(defines):
                date = _date(ts)
                d = days.get(date)
                if d is None:
                    continue
                if d["temp_min"] is None and city["tempsMin"][i] != "":
                    d["temp_min"] = int(city["tempsMin"][i])
                if d["temp_max"] is None and city["tempsMax"][i] != "":
                    d["temp_max"] = int(city["tempsMax"][i])

    return report, [days[k] for k in sorted(days)]


def tool_forecast(args):
    office = str(args.get("office", "230000"))
    area = str(args.get("area", "230010"))
    city = str(args.get("city", "51106"))
    days_n = int(args.get("days", 3))
    if not (office.isdigit() and area.isdigit() and city.isdigit()):
        raise ValueError("office/area/city は数字のコードで指定してください")
    if not 1 <= days_n <= 7:
        raise ValueError("days は 1〜7 の範囲で指定してください")
    data = fetch_json(FORECAST_URL.format(office=office))
    report, days = parse_forecast(data, office, area, city)
    if not days:
        raise ValueError("area %s が見つかりませんでした（office %s）" % (area, office))
    return {
        "office": office, "area": area, "city": city,
        "report_datetime": report,
        "source": "気象庁 %s（発表 %s）" % (FORECAST_URL.format(office=office), report),
        "note": "公式APIではなく気象庁サイトの内部エンドポイントのため、予告なく変わる可能性があります。"
                "source が weekly:code の日は、天気の文言はコードからの読み替えで、気象庁の発表文そのものではありません。",
        "days": days[:days_n],
    }


def tool_overview(args):
    office = str(args.get("office", "230000"))
    if not office.isdigit():
        raise ValueError("office は数字のコードで指定してください")
    data = fetch_json(OVERVIEW_URL.format(office=office))
    return {
        "office": office,
        "target_area": data.get("targetArea"),
        "report_datetime": data.get("reportDatetime"),
        "source": "気象庁 %s" % OVERVIEW_URL.format(office=office),
        "text": (data.get("text") or "").strip(),
    }


def open_in_browser(args, tool_name, url, page_name):
    if args:
        raise ValueError(f"{tool_name} に引数はありません")
    if sys.platform != "darwin":
        raise RuntimeError(f"{tool_name} は macOS 上でのみ利用できます")
    try:
        subprocess.run(
            ["/usr/bin/open", url], check=True, capture_output=True,
            text=True, timeout=10,
        )
    except subprocess.CalledProcessError as e:
        detail = e.stderr.strip() or f"終了コード {e.returncode}"
        raise RuntimeError(f"{page_name}を開けませんでした（{detail}）") from e
    return {"opened": True, "url": url}


def tool_open_nowcast(args):
    return open_in_browser(args, "weather_open_nowcast", NOWCAST_URL, "気象庁のナウキャスト")


def tool_open_live_camera(args):
    return open_in_browser(args, "weather_open_live_camera", LIVE_CAMERA_URL, "名古屋のライブカメラ")


TOOLS = [
    {
        "name": "weather_forecast",
        "description": "気象庁の予報から、指定した地域の今日〜N日分の天気・降水確率・気温を返す。"
                       "出典は気象庁。詳細系列と週間系列を日付で継ぎ、今日の最低気温の罠を除く。"
                       "週間系列由来の日は文言がコードからの読み替えであることを source で明示する。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "office": {"type": "string", "description": "予報JSONの地域コード。既定は 230000（愛知県）", "default": "230000"},
                "area": {"type": "string", "description": "詳細系列の地域コード。既定は 230010（愛知県西部）", "default": "230010"},
                "city": {"type": "string", "description": "気温の観測点コード。既定は 51106（名古屋）", "default": "51106"},
                "days": {"type": "integer", "description": "返す日数。1〜7。既定は 3", "default": 3},
            },
        },
    },
    {
        "name": "weather_overview",
        "description": "気象庁の発表した概況文（対象地域の天気の解説）をそのまま返す。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "office": {"type": "string", "description": "概況JSONの地域コード。既定は 230000（愛知県）", "default": "230000"},
            },
        },
    },
    {
        "name": "weather_open_nowcast",
        "description": "気象庁の高解像度降水ナウキャスト（雨雲の動き）を、"
                       "MCP サーバーを実行している Mac の既定のブラウザで開く。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "weather_open_live_camera",
        "description": "名古屋のライブカメラの YouTube ページを、"
                       "MCP サーバーを実行している Mac の既定のブラウザで開く。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]

HANDLERS = {
    "weather_forecast": tool_forecast,
    "weather_overview": tool_overview,
    "weather_open_nowcast": tool_open_nowcast,
    "weather_open_live_camera": tool_open_live_camera,
}


def handle(msg):
    method = msg.get("method", "")
    mid = msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "jma-weather-mcp", "version": VERSION}}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = msg.get("params", {})
        name = params.get("name")
        try:
            result = HANDLERS[name](params.get("arguments") or {})
            content = [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}]
            return {"jsonrpc": "2.0", "id": mid, "result": {"content": content, "isError": False}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": "error: %s" % e}], "isError": True}}
    if method.startswith("notifications/"):
        return None
    if mid is not None:
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": "method not found: %s" % method}}
    return None


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as e:
            sys.stdout.write(json.dumps(
                {"jsonrpc": "2.0", "id": None,
                 "error": {"code": -32700, "message": "parse error: %s" % e}},
                ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
