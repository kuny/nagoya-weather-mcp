# Nagoya Weather MCP

[日本語](README.ja.md)

A free Model Context Protocol (MCP) server that provides Japan Meteorological Agency (JMA) forecasts and weather overviews. It defaults to western Aichi for weather and Nagoya for temperatures.

Python 3 standard library, with MCP JSON-RPC over standard input and output. No packages or API key are required.

## Getting started

Clone the repository and replace `/absolute/path/to/nagoya-weather-mcp/weather_mcp.py` with the absolute path to your copy of the script.

For Claude Code, add the server to your project's `.mcp.json`.

```json
{
  "mcpServers": {
    "jma-weather": {
      "command": "python3",
      "args": ["/absolute/path/to/nagoya-weather-mcp/weather_mcp.py"]
    }
  }
}
```

For Codex, add the server to `~/.codex/config.toml`.

```toml
[mcp_servers.jma-weather]
command = "python3"
args = ["/absolute/path/to/nagoya-weather-mcp/weather_mcp.py"]
```

Ask the client “What's the weather in Nagoya over the next three days?” or “Show me JMA's weather overview for Aichi.”

## Configuration

| Parameter | Default | Description |
| --- | --- | --- |
| `office` | `"230000"` | JMA forecast office code for the forecast and overview tools. The default is Aichi Prefecture. |
| `area` | `"230010"` | Detailed forecast area code for `weather_forecast`. The default is western Aichi. |
| `city` | `"51106"` | Temperature observation point code for `weather_forecast`. The default is Nagoya. |
| `days` | `3` | Number of days to request from `weather_forecast`, including today. Accepts integers from 1 to 7. |

Pass codes as strings containing digits. For another location, supply the matching codes for that location. [JMA area and office codes](https://www.jma.go.jp/bosai/common/const/area.json)

## Tools

- `weather_forecast` returns daily weather, precipitation probabilities and temperatures where available. It joins the detailed and weekly forecasts by date. In the detailed series, a minimum at or above the maximum is discarded. The weekly series can fill missing temperatures for the requested observation point.
- `weather_overview` returns JMA's published overview in Japanese, with surrounding whitespace trimmed.

- `weather_open_nowcast` opens the JMA high-resolution precipitation nowcast in the default browser on the Mac running the MCP server. It uses macOS’s `/usr/bin/open` and takes no arguments. Ask your client to “open the JMA rain radar.”
- `weather_open_live_camera` opens the Nagoya live camera’s YouTube page in the default browser on the Mac running the MCP server. It uses macOS’s `/usr/bin/open` and takes no arguments. Ask your client to “open the Nagoya live camera.”

A day's `source` is `detailed:verbatim` for JMA's published wording or `weekly:code` for a weather-code reading. Codes outside the lookup table are returned as codes with a note that published wording is unavailable. The forecast and overview tools include the JMA source URL and the report timestamp. JMA's website uses these endpoints internally and may change them without notice.

## Project structure

- [weather_mcp.py](weather_mcp.py) — MCP server, JMA requests and forecast parsing
- [test_weather_mcp.py](test_weather_mcp.py) — fixture-based tests
- [fixtures/](fixtures/) — synthetic JMA responses for offline tests

## Verification

```sh
python3 -B test_weather_mcp.py
```

The fixture tests pass and cover date-based merging, suppression of duplicate low temperatures, fallback for unmapped weekly weather codes, overview text and unknown forecast areas. To run the stdio server against the bundled Aichi fixtures, start it from the repository root with `JMA_WEATHER_MCP_FIXTURE_DIR=./fixtures python3 weather_mcp.py`.

## License

This project is licensed under the [MIT License](LICENSE).
