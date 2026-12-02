# 落袋（Luodai）— 通用多站点视频下载器

粘贴即下 · 智能线路分流 · 四级自动排障 · 并发加速 · 本地安全鉴权（基于 `yt-dlp` + `FastAPI` + `pywebview`）。

## 核心特性

- **粘贴即下 & 批量队列**：支持 B 站、YouTube、抖音、小红书、Twitter/X、Vimeo 等主流站点及播放列表，支持并发分片下载与多任务排队。
- **智能线路分流（Auto Route）**：国内站点与 CDN 自动直连，海外站点自动走代理；支持 `自动 / 全程走代理 / 全部直连` 三种模式。
- **四级自动排障阶梯（LADDER）**：`默认线路` → `不借登录态裸下` → `换播放端点` → `切换网络通道`，无需手动折腾参数。
- **失败中文分类 + 任务日志**：自动将 `yt-dlp` 报错归类为「登录态失效」「站点改版」「原片已删或需会员」「网络问题」并给出下一步操作建议，支持单任务展开查看原始日志。
- **yt-dlp 一键热更新**：设置面板内直接检查并升级 `yt-dlp`，无需命令行手动维护。
- **本地 Token 安全鉴权**：首次启动自动生成 600 权限 `.token`，所有本地 API 均校验 `X-Luodai-Token`，防止恶意网页越权投递任务。
- **桌面窗口 + Headless + CLI 全支持**：既可双击桌面应用使用，也可 `LUODAI_HEADLESS=1` 后台常驻并用 `luodai_cli.py` 操控。

## 快速安装

### macOS / Linux（一键脚本）

```bash
git clone https://github.com/liufeng306/luodai.git
cd luodai
chmod +x install.sh
./install.sh
```

> 推荐安装 `ffmpeg` 以支持 1080P/4K 音视频自动合并（macOS：`brew install ffmpeg`）。
> macOS 运行 `./install.sh` 后会自动在 `~/Applications/落袋.app` 生成桌面应用，可在启动台 / Spotlight 直接搜索「落袋」启动。

### Windows / 手动运行

```bash
python -m venv venv
# Windows: venv\Scripts\activate  |  macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python backend/luodai.py
```

## 命令行（CLI）用法

在主程序运行期间，可直接通过 `luodai_cli.py` 操控队列：

```bash
python luodai_cli.py add "https://www.bilibili.com/video/BVxxxx"
python luodai_cli.py list
python luodai_cli.py retry <任务ID>
python luodai_cli.py cancel <任务ID>
python luodai_cli.py update
```

## 需要登录的站点（Cookies）

如需下载高画质会员或需要登录的视频，可在浏览器登录对应站点后，运行项目根目录的 `导出cookies.command`（或在「选项」中点击复制导出命令到终端执行），生成的 `cookies.txt` 仅保存在本地且权限设为 `600`。

## 环境变量（可选）

| 变量 | 说明 | 默认值 |
|---|---|---|
| `LUODAI_PORT` | 本地监听端口 | `8756` |
| `LUODAI_DATA_DIR` | 配置、任务、Token、Cookies 存放目录 | 项目根目录 |
| `LUODAI_PROXY` | 首次启动默认代理地址 | 自动读取系统 `ALL_PROXY`/`HTTPS_PROXY` 或留空 |
| `LUODAI_HEADLESS` | 设为 `1` 时仅运行后台服务不弹窗口 | 未设置 |

更多接口说明见 [API.md](API.md)。
