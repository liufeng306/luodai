# 落袋（Luodai）本地 REST API 文档

服务默认监听 `http://127.0.0.1:8756`（仅本机回环可达）。

## 鉴权

除 `GET /` 外，所有 `/api/*` 接口均需携带请求头：

```http
X-Luodai-Token: <DATA_DIR/.token 中的随机 32 位 hex>
```

缺少或错误时返回 `401 Unauthorized`。

## 接口列表

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/state` | 获取任务列表、设置、总速度、活跃数、`yt_dlp` 版本与导出 cookies 命令 |
| `GET` | `/api/log?id=<job_id>` | 获取指定任务最近 50 行 `yt-dlp` 日志 |
| `POST` | `/api/add` | 添加一个或多个链接：`{"url": "https://..."}`（支持换行/空格分隔多个） |
| `POST` | `/api/cancel` | 取消任务：`{"id": "<job_id>"}` |
| `POST` | `/api/retry` | 重试任务：`{"id": "<job_id>"}` |
| `POST` | `/api/remove` | 移除单条记录：`{"id": "<job_id>"}` |
| `POST` | `/api/clear` | 清空全部已完成/失败/已取消任务 |
| `POST` | `/api/reveal` | 在系统文件管理器中定位下载文件：`{"id": "<job_id>"}` |
| `POST` | `/api/pickdir` | 弹出系统目录选择器并更新下载目录 |
| `POST` | `/api/settings` | 更新设置：`outdir`, `quality`, `proxy`, `proxy_mode`, `parallel`, `conns`, `subs` |
| `POST` | `/api/ytupdate` | 升级当前环境中的 `yt-dlp`（有活跃任务时返回 `409`） |

## 示例

```bash
TOKEN=$(cat .token)
curl -H "X-Luodai-Token: $TOKEN" http://127.0.0.1:8756/api/state
curl -X POST -H "X-Luodai-Token: $TOKEN" -H "Content-Type: application/json" \
  -d '{"url":"https://www.bilibili.com/video/BV1xx411c7mD"}' \
  http://127.0.0.1:8756/api/add
```
