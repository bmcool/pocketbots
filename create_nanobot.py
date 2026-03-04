#!/usr/bin/env python3
"""
建立 nanobot 專案：全部在一個目錄（nanobots/）、一個 docker-compose 管理多個 bot。
Config 由 nanobot onboard 產生預設，再只把 model / api key 寫進對應欄位。
"""

import argparse
import json
import os
import re
import shutil
import subprocess

try:
    import yaml
except ImportError:
    raise SystemExit("請先安裝 PyYAML：pip install pyyaml")

# 腳本所在目錄；Docker 相關檔案從腳本同目錄的 docker/ 讀取
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DOCKER_TEMPLATE_DIR = os.path.join(SCRIPT_DIR, "docker")

BOTS_JSON = "bots.json"
DEFAULT_UNIFIED_DIR = "nanobots"
ONBOARD_IMAGE_TAG = "nanobot-onboard"


def sanitize_name(name: str) -> str:
    """只允許小寫字母、數字、連字號，適合當資料夾與 compose 服務名。"""
    return re.sub(r"[^a-z0-9-]", "-", name.lower()).strip("-") or "nanobot"


def provider_from_model(model: str) -> str:
    """從 model 字串取得 provider，例如 'openai/gpt-4o' -> 'openai'。"""
    return model.split("/")[0] if "/" in model else "openai"


def run_onboard_into(bot_config_dir: str, build_context_dir: str) -> None:
    """
    用 nanobot onboard 在 bot_config_dir 產生預設 config（與 AGENTS.md、TOOLS.md 等）。
    使用 build_context_dir 的 Dockerfile 建 image 並執行 onboard。
    """
    os.makedirs(bot_config_dir, exist_ok=True)
    abs_config = os.path.abspath(bot_config_dir)
    abs_ctx = os.path.abspath(build_context_dir)
    dockerfile = os.path.join(abs_ctx, "Dockerfile")
    if not os.path.exists(dockerfile):
        raise SystemExit(f"找不到 Dockerfile：{dockerfile}")
    subprocess.run(
        ["docker", "build", "-t", ONBOARD_IMAGE_TAG, "-f", dockerfile, abs_ctx],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "docker", "run", "--rm",
            "-v", f"{abs_config}:/root/.nanobot",
            ONBOARD_IMAGE_TAG,
            "nanobot", "onboard"
        ],
        check=True,
        capture_output=True,
    )


def patch_config(config_path: str, provider: str, model: str, api_key: str) -> None:
    """
    在 onboard 產生的 config.json 上只改：指定 provider 的 apiKey、agents.defaults.model。
    """
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)
    # 預設 config 用 apiKey（camelCase），部分版本或範例用 api_key，兩者都設
    if "providers" not in config:
        config["providers"] = {}
    if provider not in config["providers"]:
        config["providers"][provider] = {"apiKey": "", "apiBase": None, "extraHeaders": None}
    config["providers"][provider]["apiKey"] = api_key
    if "agents" not in config:
        config["agents"] = {"defaults": {}}
    defaults = config["agents"].setdefault("defaults", {})
    defaults["model"] = model
    defaults["temperature"] = 1
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)


def run_unified(args) -> None:
    """統一模式：寫入共用目錄，更新 bots.json 並產生單一 docker-compose。"""
    root = os.path.join(args.out_dir, DEFAULT_UNIFIED_DIR)
    os.makedirs(root, exist_ok=True)
    config_root = os.path.join(root, "config")
    os.makedirs(config_root, exist_ok=True)

    name = sanitize_name(args.name)
    bots_path = os.path.join(root, BOTS_JSON)

    if os.path.exists(bots_path):
        with open(bots_path, "r", encoding="utf-8") as f:
            bots = json.load(f)
    else:
        bots = []

    if any(b["name"] == name for b in bots):
        raise SystemExit(f"錯誤：已存在名為 '{name}' 的 bot，請換名稱或編輯 {bots_path}")

    # 新 bot 的 port：若未指定則用目前最大 +1，否則 18790
    used_ports = {b["port"] for b in bots}
    if args.port != 18790:
        port = args.port
    else:
        port = max(used_ports, default=18789) + 1
    used_ports.add(port)

    provider = provider_from_model(args.model)
    bot_config_dir = os.path.join(config_root, name)

    # 從 docker/ 複製 Dockerfile、requirements.txt 到 nanobots/（onboard 需要 build）
    for fname in ("Dockerfile", "requirements.txt"):
        src = os.path.join(DOCKER_TEMPLATE_DIR, fname)
        if not os.path.exists(src):
            raise SystemExit(f"找不到 {src}，請確保專案內有 docker/Dockerfile 與 docker/requirements.txt")
        shutil.copy2(src, os.path.join(root, fname))

    # 用 nanobot onboard 產生預設 config，再只改 model / api key
    print("執行 nanobot onboard 產生預設 config…")
    run_onboard_into(bot_config_dir, root)
    patch_config(
        os.path.join(bot_config_dir, "config.json"),
        provider, args.model, args.api_key,
    )

    bots.append({"name": name, "model": args.model, "port": port})
    with open(bots_path, "w", encoding="utf-8") as f:
        json.dump(bots, f, indent=2, ensure_ascii=False)

    # 用 YAML 套件產生 docker-compose.yml，避免手拼字串的格式與跳脫問題
    services = {}
    for b in bots:
        sname = b["name"].replace("-", "_")
        services[sname] = {
            "build": {"context": ".", "dockerfile": "Dockerfile"},
            "container_name": f"nanobot-{b['name']}",
            "command": ["nanobot", "gateway"],
            "restart": "unless-stopped",
            "ports": [f"{b['port']}:18790"],
            "volumes": [f"./config/{b['name']}:/root/.nanobot"],
            "deploy": {
                "resources": {
                    "limits": {"cpus": "1", "memory": "1G"},
                    "reservations": {"cpus": "0.25", "memory": "256M"},
                }
            },
        }
    compose = {"services": services}

    compose_path = os.path.join(root, "docker-compose.yml")
    with open(compose_path, "w", encoding="utf-8") as f:
        f.write("# 多個 Nanobot（由 create_nanobot.py 產生）\n")
        f.write("# 啟動全部: docker compose up -d\n")
        f.write("# 啟動單一: docker compose up -d <服務名>\n\n")
        yaml.safe_dump(
            compose,
            f,
            allow_unicode=True,
            default_flow_style=False,
            sort_keys=False,
        )

    print(f"已加入 bot：{os.path.abspath(root)}")
    print(f"  - config/{name}/config.json")
    print(f"  - 埠號: {port}")
    print(f"  - 共 {len(bots)} 個 bot")
    print()
    print("啟動方式:")
    print(f"  cd {root}")
    print("  docker compose up -d              # 全部啟動")
    print(f"  docker compose up -d {name.replace('-', '_')}   # 只啟動此 bot")


def main():
    parser = argparse.ArgumentParser(
        description="建立 nanobot 專案資料夾（Dockerfile + docker-compose + config）"
    )
    parser.add_argument(
        "--name",
        "-n",
        help="專案/機器人名稱（會用作資料夾名與 compose 服務名）",
    )
    parser.add_argument(
        "--model",
        "-m",
        help="模型 ID，例如 openai/gpt-4o、openrouter/anthropic/claude-sonnet-4",
    )
    parser.add_argument(
        "--api-key",
        "-k",
        dest="api_key",
        help="該模型對應的 API Key",
    )
    parser.add_argument(
        "--port",
        "-p",
        type=int,
        default=18790,
        help="Gateway 對外埠號（多個 bot 時會自動遞增，可指定覆寫）",
    )
    parser.add_argument(
        "--out-dir",
        "-o",
        default=".",
        help="nanobots 專案要建立的目錄（預設當前目錄）",
    )
    args = parser.parse_args()

    # 互動模式：缺少參數時提示輸入
    if not args.name:
        args.name = input("專案名稱 (name): ").strip() or "my-nanobot"
    if not args.model:
        args.model = (
            input("模型 ID (例 openai/gpt-4o): ").strip() or "openai/gpt-4o"
        )
    if not args.api_key:
        import getpass

        args.api_key = getpass.getpass("API Key (model apikey): ").strip()
    if not args.api_key:
        raise SystemExit("錯誤：必須提供 API Key")

    run_unified(args)


if __name__ == "__main__":
    main()
