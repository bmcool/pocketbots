# Pocketbots — 多 Nanobot 管理

用一支腳本建立並管理多個 nanobot：全部在一個目錄（`nanobots/`）、一個 docker-compose。

- **專案根目錄** `requirements.txt`：給執行腳本用（如 pyyaml）。
- **`docker/`**：給腳本用的範本，內有 `Dockerfile` 與 `requirements.txt`（nanobot-ai 版本鎖定），腳本會複製到 `nanobots/` 供 build 使用；要升級或鎖版時改 `docker/` 內檔案即可。

## 使用方式

### 互動模式（依提示輸入）

```bash
python3 create_nanobot.py
# 依序輸入：專案名稱、模型 ID、API Key
```

### 指令列參數

```bash
python3 create_nanobot.py --name 我的機器人 --model openai/gpt-4o --api-key sk-xxx
```

| 參數 | 說明 |
|------|------|
| `-n, --name` | 專案/機器人名稱（會變成資料夾名與容器名） |
| `-m, --model` | 模型 ID，例如 `openai/gpt-4o`、`openrouter/anthropic/claude-sonnet-4` |
| `-k, --api-key` | 該模型對應的 API Key |
| `-p, --port` | 對外埠號（多個 bot 時會自動遞增，可指定覆寫） |
| `-o, --out-dir` | nanobots 專案要建立的目錄，預設當前目錄 |

### 範例

```bash
# 第一個 bot，port 自動 18790
python3 create_nanobot.py -n bot-openai -m openai/gpt-4o -k sk-xxx

# 第二個 bot，port 自動 18791
python3 create_nanobot.py -n bot-claude -m openrouter/anthropic/claude-sonnet-4 -k sk-or-xxx
```

產生的目錄結構（每個 bot 的 config 由 **nanobot onboard** 產生預設，再寫入 model / api key）：

```
nanobots/
├── Dockerfile           # 從 docker/ 複製
├── requirements.txt     # 從 docker/ 複製（nanobot-ai 版本鎖定）
├── docker-compose.yml   # 所有 bot 的服務（由腳本依 bots.json 產生）
├── bots.json            # 名單：name, model, port（不含 api key）
└── config/
    ├── bot-openai/      # 等同 ~/.nanobot（onboard 完整預設 + 你的 apiKey/model）
    │   ├── config.json
    │   ├── AGENTS.md, TOOLS.md, workspace/, ...
    └── bot-claude/
        └── ...
```

## 啟動與停止

```bash
cd nanobots
docker compose up -d              # 啟動全部
docker compose up -d bot_openai   # 只啟動某一個（服務名為 name 的 - 換 _）
docker compose ps
docker compose down              # 停止全部
```

## 需求

- Python 3
- Docker 與 Docker Compose（建立新 bot 時會用 `nanobot onboard` 產生預設 config，需能執行 Docker）
- 執行腳本需安裝：`pip install -r requirements.txt`（內含 pyyaml）
