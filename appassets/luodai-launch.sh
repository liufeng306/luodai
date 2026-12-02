#!/usr/bin/env bash
# 落袋.app 通用启动模板（优先读取 LUODAI_DIR，默认回退到 ~/Documents/落袋）
set -euo pipefail
APP="${LUODAI_DIR:-$HOME/Documents/落袋}"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
if [ ! -x "$APP/venv/bin/python" ]; then
  osascript -e "display alert \"落袋\" message \"找不到 $APP/venv，请先在项目目录运行 ./install.sh\"" 2>/dev/null || echo "找不到 $APP/venv"
  exit 1
fi
cd "$APP"
exec "$APP/venv/bin/python" "$APP/backend/luodai.py"
