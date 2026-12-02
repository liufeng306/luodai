#!/usr/bin/env python3
"""落袋命令行客户端：通过本地 REST API + .token 添加、查看、取消、重试任务或更新引擎。"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("LUODAI_DATA_DIR") or APP_DIR)
PORT = int(os.environ.get("LUODAI_PORT", "8756"))
BASE = f"http://127.0.0.1:{PORT}"


def _token() -> str:
    tf = DATA_DIR / ".token"
    if not tf.exists():
        raise SystemExit(f"未找到鉴权文件 {tf}，请先启动落袋主程序。")
    return tf.read_text(encoding="utf-8").strip()


def _req(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"X-Luodai-Token": _token()}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise SystemExit(f"请求失败 ({exc.code}): {detail}")
    except Exception as exc:
        raise SystemExit(f"无法连接落袋服务 ({BASE})，请确认主程序已启动：{exc}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="luodai", description="落袋视频下载器 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="添加一个或多个下载链接")
    p_add.add_argument("urls", nargs="+", help="视频或播放列表链接")

    sub.add_parser("list", help="列出当前任务队列与状态")

    p_cancel = sub.add_parser("cancel", help="取消指定任务")
    p_cancel.add_argument("id", help="任务 ID")

    p_retry = sub.add_parser("retry", help="重试指定任务")
    p_retry.add_argument("id", help="任务 ID")

    sub.add_parser("update", help="一键升级 yt-dlp 引擎")

    args = parser.parse_args()
    if args.cmd == "add":
        res = _req("POST", "/api/add", {"url": "\n".join(args.urls)})
        print(f"已添加 {len(res.get('added', []))} 个任务: {res.get('added')} (忽略重复 {res.get('ignored', 0)})")
    elif args.cmd == "list":
        res = _req("GET", "/api/state")
        print(f"yt-dlp {res.get('yt_dlp')} | 活跃任务: {res.get('n_active')}")
        for j in res.get("jobs", []):
            pct = f"{j['pct']}%" if j.get("pct") is not None else "-"
            title = (j.get("cur") or j.get("title") or j.get("url") or "")[:52]
            print(f"  [{j['id']}] {j['status']:11s} {pct:>6s}  {title}")
            if j.get("err"):
                print(f"       错误: {j['err']}")
    elif args.cmd == "cancel":
        _req("POST", "/api/cancel", {"id": args.id})
        print(f"已取消任务: {args.id}")
    elif args.cmd == "retry":
        _req("POST", "/api/retry", {"id": args.id})
        print(f"已重新入队: {args.id}")
    elif args.cmd == "update":
        res = _req("POST", "/api/ytupdate", {})
        print(res.get("msg") or res)


if __name__ == "__main__":
    main()
