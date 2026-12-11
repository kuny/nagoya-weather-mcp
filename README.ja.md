# 名古屋天気 MCP

[English](README.md)

気象庁の天気予報と概況を取得する無料の Model Context Protocol（MCP）サーバーです。既定では愛知県西部の天気と名古屋の気温を取得します。

Python 3 の標準ライブラリだけで動作し、標準入出力で MCP の JSON-RPC を処理します。パッケージの追加や API キーは不要です。

## 起動

リポジトリをクローンし、`/absolute/path/to/nagoya-weather-mcp/weather_mcp.py` を手元のスクリプトの絶対パスに置き換えます。

Claude Code では、プロジェクトの `.mcp.json` にサーバーを追加します。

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

Codex では、`~/.codex/config.toml` にサーバーを追加します。

```toml
[mcp_servers.jma-weather]
command = "python3"
args = ["/absolute/path/to/nagoya-weather-mcp/weather_mcp.py"]
```

クライアントで「今日から3日間の名古屋の天気を教えて」や「愛知県の気象庁の概況を表示して」と聞くと利用できます。

## 設定

| パラメータ | 初期値 | 範囲・意味 |
| --- | --- | --- |
| `office` | `"230000"` | 予報と概況のツールで使う気象庁の予報区域コード。既定は愛知県。 |
| `area` | `"230010"` | `weather_forecast` の詳細系列の地域コード。既定は愛知県西部。 |
| `city` | `"51106"` | `weather_forecast` の気温観測点コード。既定は名古屋。 |
| `days` | `3` | `weather_forecast` で取得する日数。今日を含めて1〜7の整数。 |

各コードは数字だけの文字列で指定します。ほかの地域を調べるときは、対象地域に対応するコードを組み合わせて指定します。 [気象庁の地域コード一覧](https://www.jma.go.jp/bosai/common/const/area.json)

## ツール

- `weather_forecast` は日ごとの天気・降水確率・気温を、取得できる範囲で返します。詳細系列と週間系列は日付でつなぎます。詳細系列で最低気温が最高気温以上の場合は、その最低気温を除外します。指定観測点の気温に欠損があれば、週間系列から補える場合があります。
- `weather_overview` は気象庁が発表した概況文を返します。前後の空白は取り除きます。

- `weather_open_nowcast` は、MCP サーバーを実行している Mac の既定のブラウザで、気象庁の高解像度降水ナウキャスト（雨雲の動き）を開きます。macOS の `/usr/bin/open` を使い、引数は不要です。クライアントで「気象庁の雨雲レーダーを開いて」と指定できます。
- `weather_open_live_camera` は、MCP サーバーを実行している Mac の既定のブラウザで、名古屋のライブカメラの YouTube ページを開きます。macOS の `/usr/bin/open` を使い、引数は不要です。クライアントで「名古屋のライブカメラを開いて」と指定できます。

日ごとの `source` は、気象庁の発表文なら `detailed:verbatim`、天気コードからの読み替えなら `weekly:code` です。対応表にないコードは「天気コード NNN（発表文なし）」と表示します。予報と概況の返り値に気象庁の出典 URL と発表時刻が含まれます。取得先は気象庁サイトの内部エンドポイントで、予告なく変更される場合があります。

## 構成

- [weather_mcp.py](weather_mcp.py) — MCP サーバー、気象庁データの取得と予報の解析
- [test_weather_mcp.py](test_weather_mcp.py) — フィクスチャを使ったテスト
- [fixtures/](fixtures/) — オフラインテスト用の合成レスポンス

## 実施済み検証

```sh
python3 -B test_weather_mcp.py
```

日付での系列の結合、最高気温と重複した最低気温の除外、対応表にない週間天気コードの表示、概況文、存在しない地域コードのエラーをフィクスチャで確認しています。付属の愛知県フィクスチャで標準入出力のサーバーを起動するには、リポジトリのルートで `JMA_WEATHER_MCP_FIXTURE_DIR=./fixtures python3 weather_mcp.py` を実行します。

## ライセンス

このプロジェクトは [MIT ライセンス](LICENSE)で公開しています。
