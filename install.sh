#!/usr/bin/env bash
# 落袋（Luodai）通用一键安装脚本（支持 macOS / Linux）
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"

echo "==[1/4] 检查 Python 与 ffmpeg =="
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "未找到 python3，请先安装 Python 3.10+"
  exit 1
fi
if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "提示：未检测到 ffmpeg，高画质音视频合并需要 ffmpeg（macOS 可运行 brew install ffmpeg）"
fi

echo "==[2/4] 创建虚拟环境并安装依赖 =="
if [ ! -x "$APP_DIR/venv/bin/python" ]; then
  "$PYTHON_BIN" -m venv "$APP_DIR/venv"
fi
"$APP_DIR/venv/bin/python" -m pip install --upgrade pip >/dev/null 2>&1 || true
"$APP_DIR/venv/bin/python" -m pip install -r "$APP_DIR/requirements.txt"

chmod +x "$APP_DIR/导出cookies.command" "$APP_DIR/luodai_cli.py"

if [ "$(uname -s)" = "Darwin" ]; then
  echo "==[3/4] 打包 macOS 应用 ~/Applications/落袋.app =="
  APP_BUNDLE="$HOME/Applications/落袋.app"
  CONTENTS="$APP_BUNDLE/Contents"
  mkdir -p "$CONTENTS/MacOS" "$CONTENTS/Resources"

  cat > "$CONTENTS/MacOS/落袋" <<EOF
#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:\$PATH"
cd "$APP_DIR"
exec "$APP_DIR/venv/bin/python" "$APP_DIR/backend/luodai.py"
EOF
  chmod +x "$CONTENTS/MacOS/落袋"
  cp "$APP_DIR/appassets/Info.plist" "$CONTENTS/Info.plist"
  [ -f "$APP_DIR/AppIcon.icns" ] && cp "$APP_DIR/AppIcon.icns" "$CONTENTS/Resources/AppIcon.icns"

  codesign --force --deep --sign - "$APP_BUNDLE" 2>/dev/null || true
  LSR="/System/Library/Frameworks/CoreServices.framework/Versions/A/Frameworks/LaunchServices.framework/Versions/A/Support/lsregister"
  [ -x "$LSR" ] && "$LSR" -f "$APP_BUNDLE"
  touch "$APP_BUNDLE"
  echo "==[4/4] 安装完成！可在启动台/Spotlight 搜「落袋」启动，或直接运行：open \"$APP_BUNDLE\" =="
else
  echo "==[3/4] 非 macOS 平台跳过 .app 打包 =="
  echo "==[4/4] 安装完成！运行以下命令启动：\"$APP_DIR/venv/bin/python\" \"$APP_DIR/backend/luodai.py\" =="
fi
