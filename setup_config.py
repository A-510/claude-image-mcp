#!/usr/bin/env python3
"""
Configuration installer for the Image Generation MCP Server.
Prompts user for API credentials and optionally registers with Claude Code.
"""

import json
import sys
from pathlib import Path

# 配置文件路径（在用户 home 目录，不在项目内）
CONFIG_PATH = Path.home() / ".claude" / "mcp-image-gen-config.json"
CLAUDE_SETTINGS_PATH = Path.home() / ".claude" / "settings.json"
SERVER_PATH = Path(__file__).resolve().parent / "server.py"

# 环境变量名（与 server.py 保持一致，优先级高于配置文件）
ENV_BASE_URL = "MCP_IMAGE_GEN_BASE_URL"
ENV_API_KEY = "MCP_IMAGE_GEN_API_KEY"
ENV_MODEL = "MCP_IMAGE_GEN_MODEL"


def print_header():
    print("=" * 60)
    print("  🎨  图片生成 MCP 服务器  —  配置安装")
    print("=" * 60)
    print()
    print("本工具将引导你完成以下配置：")
    print("  1. API 地址（base_url）")
    print("  2. API 密钥（api_key）")
    print("  3. 模型名称（model）")
    print("  4. （可选）注册到 Claude Code")
    print()


def get_user_input(label: str, default: str = "", secret: bool = False) -> str:
    prompt_text = f"{label}"
    if default:
        prompt_text += f" [{default}]"
    prompt_text += ": "

    if secret:
        # Simple input for API key
        value = input(prompt_text).strip()
    else:
        value = input(prompt_text).strip()

    return value if value else default


def save_config(config: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(
        json.dumps(config, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"  ✅ 配置已保存：{CONFIG_PATH}")
    print()


def register_mcp_server() -> bool:
    """Ask and register with Claude Code settings. Returns True if registered."""
    print("是否将 MCP 服务器注册到 Claude Code 全局设置？")
    print("  - 注册后 Claude Code 启动时自动加载图片生成功能")
    print("  - 你也可以稍后手动配置")
    choice = input("注册到 Claude Code？(Y/n): ").strip().lower()

    if choice in ("n", "no"):
        return False

    mcp_entry = {
        "command": sys.executable,
        "args": [str(SERVER_PATH)],
    }

    settings = {}
    if CLAUDE_SETTINGS_PATH.exists():
        try:
            settings = json.loads(CLAUDE_SETTINGS_PATH.read_text(encoding="utf-8"))
        except Exception:
            settings = {}

    if "mcpServers" not in settings:
        settings["mcpServers"] = {}

    settings["mcpServers"]["image-generator"] = mcp_entry

    CLAUDE_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    CLAUDE_SETTINGS_PATH.write_text(
        json.dumps(settings, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(f"  ✅ 已注册到：{CLAUDE_SETTINGS_PATH}")
    print()
    print("  ⚠️  请在 Claude Code 中执行 /reload 或重启 Claude Code 使配置生效。")
    return True


def print_manual_instructions():
    """Print manual setup instructions if user declined auto-registration."""
    print()
    print("=" * 60)
    print("  手动配置说明（二选一即可）")
    print("=" * 60)
    print()
    print("--- 方式 A：在 ~/.claude/settings.json 中设置环境变量 ---")
    print("（更安全，API Key 不落盘到独立文件）")
    print()
    env_config = {
        "mcpServers": {
            "image-generator": {
                "command": sys.executable,
                "args": [str(SERVER_PATH)],
            }
        },
        "env": {
            ENV_API_KEY: "你的 API Key",
            ENV_BASE_URL: "https://api.openai.com/v1",
            ENV_MODEL: "dall-e-3",
        },
    }
    print(json.dumps(env_config, indent=2, ensure_ascii=False))
    print()
    print("--- 方式 B：使用独立的配置文件 ---")
    print()
    manual_config = {
        "mcpServers": {
            "image-generator": {
                "command": sys.executable,
                "args": [str(SERVER_PATH)],
            }
        }
    }
    print(json.dumps(manual_config, indent=2, ensure_ascii=False))
    print()
    print("配置文件方式还需额外运行 `python setup_config.py` 来写入凭证。")
    print()
    print("添加后重启 Claude Code 或执行 /reload。")


def test_connection(config: dict) -> bool:
    """Test the API connection by listing models (lightweight check)."""
    import httpx
    print()
    print("正在测试 API 连接...", end=" ")
    sys.stdout.flush()

    headers = {"Authorization": f"Bearer {config['api_key']}"}
    url = f"{config['base_url'].rstrip('/')}/models"

    try:
        with httpx.Client(timeout=10) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code == 200:
                models = resp.json().get("data", [])
                model_names = [m["id"] for m in models[:5]]
                print("✅ 连接成功！")
                if model_names:
                    print(f"  可用模型：{', '.join(model_names)}{'...' if len(models) > 5 else ''}")
                return True
            elif resp.status_code == 401:
                print("❌ API Key 无效（401 Unauthorized）")
                return False
            elif resp.status_code == 404:
                print("⚠️  连接成功（API 未提供 /models 接口，这不影响生图功能）")
                return True
            else:
                print(f"⚠️  收到状态码 {resp.status_code}，配置可能正确")
                return True
    except httpx.ConnectError:
        print(f"❌ 无法连接到 {config['base_url']}，请检查 base_url")
        return False
    except httpx.TimeoutException:
        print("❌ 连接超时，请检查网络和 base_url")
        return False
    except Exception as e:
        print(f"⚠️  测试时出现异常：{e}")
        return True


def main():
    print_header()

    # 读取现有配置（如果有）
    existing = {}
    if CONFIG_PATH.exists():
        try:
            existing = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            print(f"  📄 检测到现有配置，直接回车可保留原值。")
            print()
        except Exception:
            pass

    # 1. Base URL
    base_url = get_user_input(
        "API 地址 (base_url)",
        existing.get("base_url", "https://api.openai.com/v1"),
    )

    # 2. Model
    model = get_user_input(
        "模型名称 (model)",
        existing.get("model", "dall-e-3"),
    )

    # 3. API Key
    api_key = get_user_input("API 密钥 (api_key)")
    if not api_key:
        api_key = existing.get("api_key", "")
    if not api_key:
        print()
        print("错误：API Key 是必填项。")
        print("如果已有配置，可编辑文件手动修改：")
        print(f"  {CONFIG_PATH}")
        sys.exit(1)

    config = {
        "base_url": base_url.rstrip("/"),
        "api_key": api_key,
        "model": model,
    }

    # 4. 测试连接
    print()
    print("是否测试 API 连接？")
    test_choice = input("测试连接？(Y/n): ").strip().lower()
    if test_choice not in ("n", "no"):
        test_connection(config)

    # 5. 保存配置
    print()
    save_config(config)

    # 6. 注册到 Claude Code
    registered = register_mcp_server()
    if not registered:
        print_manual_instructions()

    print()
    print("=" * 60)
    print("  🎉  配置完成！")
    print("=" * 60)
    print()
    print("有两种配置方式可选：")
    print()
    print("  ✅ 方式一（当前已配置）：~/.claude/mcp-image-gen-config.json")
    print("     凭证存储在 home 目录，分享项目时不会泄露。")
    print()
    print("  ✅ 方式二（更安全）：环境变量")
    print("     在 Claude Code settings.json 的 \"env\" 中添加：")
    print(f"       \"{ENV_API_KEY}\": \"你的API Key\"")
    print(f"       \"{ENV_BASE_URL}\": \"https://...\"")
    print(f"       \"{ENV_MODEL}\": \"模型名\"")
    print("     环境变量优先级高于配置文件。")
    print()
    print("使用方法：")
    print("  在 Claude Code 中，只需说")
    print("    「画一只猫」")
    print("    「生成一张赛博朋克风格的城市夜景图」")
    print("    「design a logo for my startup」")
    print("  Claude 会自动调用图片生成工具。")
    print()


if __name__ == "__main__":
    main()
