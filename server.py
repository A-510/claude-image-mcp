#!/usr/bin/env python3
"""
Image Generation MCP Server for Claude Code.
Provides a `generate_image` tool that calls any OpenAI-compatible image generation API.

安全说明（分享此项目时不会泄露你的 API Key）：
- 凭证可来自 ① 环境变量 或 ② ~/.claude/mcp-image-gen-config.json
- 两种方式都保证凭证不在本项目文件夹内
- 示例配置 mcp-image-gen-config.example.json 中不包含真实密钥
"""

import base64
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Optional

import httpx
from fastmcp import FastMCP

# ---------------------------------------------------------------------------
# 配置加载（优先级：环境变量 > 配置文件）
# ---------------------------------------------------------------------------
# 环境变量名（可在 Claude Code settings.json 的 "env" 中设置）
ENV_BASE_URL = "MCP_IMAGE_GEN_BASE_URL"
ENV_API_KEY = "MCP_IMAGE_GEN_API_KEY"
ENV_MODEL = "MCP_IMAGE_GEN_MODEL"

# 配置文件路径（在用户 home 目录下，不在项目内）
CONFIG_PATH = Path.home() / ".claude" / "mcp-image-gen-config.json"


def load_config() -> dict:
    """加载配置，环境变量优先级高于配置文件。"""
    config = {}

    # 1) 从配置文件读取
    if CONFIG_PATH.exists():
        try:
            config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass

    # 2) 环境变量覆盖（优先级更高）
    env_overrides = {
        "base_url": os.environ.get(ENV_BASE_URL),
        "api_key": os.environ.get(ENV_API_KEY),
        "model": os.environ.get(ENV_MODEL),
    }
    for key, value in env_overrides.items():
        if value:
            config[key] = value

    return config


# ---------------------------------------------------------------------------
# MCP Server
# ---------------------------------------------------------------------------
mcp = FastMCP("image-generator")


@mcp.tool(
    description="""Generate or edit an image using AI image generation.

Two modes:
1. Text-to-image (no image_path): Create a new image from a text description.
2. Image-to-image (with image_path): Modify an existing image based on instructions.

Use this tool when the user wants to:
- Create an image, illustration, or visual content from scratch
- Edit/modify/variate an existing image based on text instructions
- Generate a variation of an existing image

The generated image is saved to disk and the file path is returned.

IMPORTANT - output_dir logic:
- If the user is working on a project, pass the project root directory as output_dir.
- If no specific context, pass the Desktop path as output_dir.

Examples: "画一只猫", "把这张图改成蓝色调", "create an image of...", "设计一个logo", "make this image more vibrant".
"""
)
def generate_image(
    prompt: str,
    image_path: Optional[str] = None,
    output_dir: Optional[str] = None,
    size: str = "1024x1024",
) -> str:
    """生成或修改图片并保存到本地。

    Args:
        prompt: 图片描述文字，或在修改模式下描述要做的改动。
        image_path: （可选）参考图片的路径。提供此参数时为图生图模式，
            模型会根据 prompt 的描述对图片进行修改。
        output_dir: 图片保存目录。不传则使用当前工作目录。
        size: 图片尺寸，格式为 WxH，如 "1024x1024"、"1792x1024"。默认 "1024x1024"。
    """
    config = load_config()
    api_key = config.get("api_key")
    base_url = config.get("base_url", "https://api.openai.com/v1").rstrip("/")
    model = config.get("model", "dall-e-3")

    if not api_key:
        return (
            "错误：未检测到 API 凭证。请通过以下任一方式配置：\n\n"
            "  方式一（推荐）：在 Claude Code settings.json 的 \"env\" 中添加\n"
            f"    \"{ENV_API_KEY}\": \"你的API Key\"\n"
            f"    \"{ENV_BASE_URL}\": \"https://...\"\n"
            f"    \"{ENV_MODEL}\": \"模型名\"\n\n"
            "  方式二：运行配置脚本\n"
            "    python setup_config.py"
        )

    # 确定输出目录
    out_dir = Path(output_dir) if output_dir else Path.cwd()
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return f"错误：无法创建输出目录 {out_dir}：{e}"

    # 图生图模式：读取参考图片
    reference_image = None
    if image_path:
        try:
            img_file = Path(image_path)
            if not img_file.exists():
                return f"错误：找不到图片文件 {image_path}"
            reference_image = base64.b64encode(img_file.read_bytes()).decode()
        except OSError as e:
            return f"错误：无法读取图片文件 {image_path}：{e}"

    # 生成安全的文件名
    safe_prompt = "".join(c if c.isalnum() or c in " _-" else "_" for c in prompt).strip()
    safe_prompt = safe_prompt[:60] if safe_prompt else "generated"
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    short_hash = hashlib.md5(prompt.encode()).hexdigest()[:8]
    prefix = "edit_" if reference_image else ""
    filename = f"{prefix}{safe_prompt}_{timestamp}_{short_hash}.png"
    filepath = out_dir / filename

    # 调用 OpenAI 兼容的生图 API
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "prompt": prompt,
        "n": 1,
        "size": size,
        "response_format": "b64_json",
    }

    if reference_image:
        payload["image"] = reference_image

    url = f"{base_url}/images/generations"

    try:
        with httpx.Client(timeout=180) as client:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            result = response.json()

            image_data = result["data"][0]

            if "b64_json" in image_data:
                img_bytes = base64.b64decode(image_data["b64_json"])
            elif "url" in image_data:
                img_resp = client.get(image_data["url"])
                img_resp.raise_for_status()
                img_bytes = img_resp.content
            else:
                return (
                    f"错误：API 返回了无法识别的格式。\n"
                    f"{json.dumps(result, indent=2, ensure_ascii=False)[:500]}"
                )

            filepath.write_bytes(img_bytes)

            mode = "图片编辑" if reference_image else "图片生成"
            return (
                f"✅ {mode}成功！\n"
                f"📁 保存位置：{filepath.resolve()}\n"
                f"🎨 提示词：{prompt}\n"
                f"📐 尺寸：{size}"
                + (f"\n🖼️ 参考图片：{image_path}" if reference_image else "")
            )

    except httpx.HTTPStatusError as e:
        detail = ""
        try:
            detail = e.response.json().get("error", {}).get("message", str(e))
        except Exception:
            detail = str(e)
        return f"❌ API 请求失败 (HTTP {e.response.status_code})：{detail}"
    except httpx.RequestError as e:
        return f"❌ 网络请求失败：{e}"
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        return f"❌ API 返回格式异常：{e}"
    except OSError as e:
        return f"❌ 文件写入失败：{e}"
    except Exception as e:
        return f"❌ 未知错误：{e}"


if __name__ == "__main__":
    mcp.run()
