#!/usr/bin/env bash
# 通用 Chrome / Edge / Brave / Firefox 浏览器 Cookie 导出脚本（用于需要登录的站点）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BROWSER="${1:-chrome}"
COOKIES_OUT="${LUODAI_COOKIE_FILE:-$SCRIPT_DIR/cookies.txt}"

if [ -x "$SCRIPT_DIR/venv/bin/yt-dlp" ]; then
  YTDLP="$SCRIPT_DIR/venv/bin/yt-dlp"
elif command -v yt-dlp >/dev/null 2>&1; then
  YTDLP="$(command -v yt-dlp)"
else
  echo "未找到 yt-dlp，请先运行 ./install.sh 安装依赖。"
  exit 1
fi

echo "正在从浏览器 ($BROWSER) 导出 cookies 到: $COOKIES_OUT"
"$YTDLP" --cookies-from-browser "$BROWSER" \
  --cookies "$COOKIES_OUT" \
  --skip-download \
  "https://www.youtube.com/watch?v=aqz-KE-bpKQ" || true

if [ -s "$COOKIES_OUT" ]; then
  chmod 600 "$COOKIES_OUT"
  echo "导出成功：$COOKIES_OUT（$(wc -l < "$COOKIES_OUT" | tr -d ' ') 行，权限已设为 600）"
else
  echo "未生成有效的 cookies.txt，请确认已在 $BROWSER 中登录目标网站并允许访问钥匙串。"
  exit 1
fi
