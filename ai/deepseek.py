"""Explicit opt-in DeepSeek vision request. Only the supplied PNG is sent."""
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import time

from cloud import PROMPT, SCHEMA

MODEL = "deepseek-flash"


def predict(crop: Path, *, on_usage=None, key=None, prompt=PROMPT, schema=SCHEMA):
    key = (os.environ.get("DEEPSEEK_API_KEY", "") if key is None else key).strip()
    if not key:
        raise RuntimeError("请先设置 DEEPSEEK_API_KEY，再使用 DeepSeek 识别。")
    if not key.isascii() or not key.isprintable() or " " in key:
        raise RuntimeError("DEEPSEEK_API_KEY 格式无效。")

    image = crop.read_bytes()
    if not image.startswith(b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError("请提供 PNG 格式的试卷正文裁剪图。")
    content = [
        {"type": "text", "text": prompt + "\nJSON schema:\n" + json.dumps(schema)},
        {"type": "image_url", "image_url": {
            "url": "data:image/png;base64," + base64.b64encode(image).decode("ascii")
        }},
    ]
    body = json.dumps({
        "model": MODEL,
        "thinking": {"type": "disabled"},
        "messages": [{"role": "user", "content": content}],
        "response_format": {"type": "json_object"},
        "max_tokens": 16384,
        "stream": False,
    }, ensure_ascii=False).encode("utf-8")
    if len(body) > 48 * 1024 * 1024:
        raise RuntimeError("请求超过 48 MiB，请缩小裁剪图后重试。")

    start = time.monotonic()
    # http.client never follows redirects. Never expose remote error bodies.
    conn = http.client.HTTPSConnection("api.deepseek.com", timeout=300)
    try:
        conn.request("POST", "/chat/completions", body, {
            "Authorization": "Bearer " + key, "Content-Type": "application/json",
        })
        response = conn.getresponse()
        if 300 <= response.status < 400:
            raise RuntimeError("已拒绝 DeepSeek 接口重定向。")
        if response.status in (401, 403):
            raise RuntimeError(f"DeepSeek 拒绝访问（HTTP {response.status}），请检查 API Key 和权限。")
        if response.status == 402:
            raise RuntimeError("DeepSeek 余额不足（HTTP 402），请检查账户余额。")
        if response.status != 200:
            raise RuntimeError(f"DeepSeek 请求失败（HTTP {response.status}）。")
        data = json.loads(response.read())
        usage = data.get("usage") or {}
        choice = data["choices"][0]
        reason = choice.get("finish_reason")
        meta = dict(
            requested=MODEL, provider="deepseek", model=data.get("model") or MODEL,
            created=data.get("created"), thinking="disabled", finish_reason=reason,
            usage={name: value for name, value in usage.items()
                   if isinstance(value, (int, float)) and
                   (name.endswith("tokens") or name in ("cost", "total_cost"))},
            elapsed=round(time.monotonic() - start, 1), sha256=hashlib.sha256(image).hexdigest(),
        )
        if on_usage:
            on_usage(meta)
        if reason not in (None, "stop"):
            raise RuntimeError("DeepSeek 未完成输出，请查看用量记录中的 finish_reason。")
        result = json.loads(choice["message"]["content"])
        if not isinstance(result, dict):
            raise ValueError
    except (OSError, http.client.HTTPException):
        raise RuntimeError("DeepSeek 连接失败或超时，请检查网络。") from None
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise RuntimeError("DeepSeek 返回的识别结果为空或格式异常。") from None
    finally:
        conn.close()
    result["run"] = meta
    return result
