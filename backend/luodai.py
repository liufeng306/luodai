#!/usr/bin/env python3
# 落袋 v2 — 粘贴即下 · 智能线路 · 自动排障 · 并发加速（yt-dlp 内核）
import glob, json, os, platform, re, secrets, shutil, subprocess, sys, threading, time, uuid, webbrowser
from pathlib import Path

# Finder 双击启动时 PATH 极简，补上常见包管理器路径以便 yt-dlp 找到 ffmpeg / deno / node
os.environ["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + os.environ.get("PATH", "")

APP_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("LUODAI_DATA_DIR") or APP_DIR)
DATA_DIR.mkdir(parents=True, exist_ok=True)
for _sp in sorted(glob.glob(str(APP_DIR / "venv" / "lib" / "python*" / "site-packages"))):
    if _sp not in sys.path:
        sys.path.insert(0, _sp)
import yt_dlp                       # noqa: E402
from yt_dlp.utils import DownloadCancelled  # noqa: E402
from fastapi import FastAPI, Request # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse  # noqa: E402

PORT = int(os.environ.get("LUODAI_PORT", "8756"))
JOBS_F = DATA_DIR / "jobs.json"
SET_F = DATA_DIR / "settings.json"
CN_HOSTS = ("bilibili.com", "b23.tv", "douyin.com", "iesdouyin.com", "weibo.com",
            "xiaohongshu.com", "youtube.com", "youtu.be", "googlevideo.com",
            "twitter.com", "x.com", "instagram.com", "facebook.com",
            "reddit.com", "twitch.tv", "soundcloud.com", "vimeo.com", "dailymotion.com")
CN_ONLY = ("bilibili", "hdslb", "douyin", "iesdouyin", "weibo", "xiaohongshu",
           "gtimg", "qq.com", "myqcloud", "kwai", "kuaishou", "aliyuncs", "alicdn",
           "csdn", "bcebos", "126.net", "163.com", "youku", "mgtv", "iqiyi", "pptv",
           "migu", "sohu", "le.com", "acfun", "huya", "douyu")  # 国内站/CDN 直连更快


def route_needs_proxy(url):
    m = STATE["settings"].get("proxy_mode", "auto")
    if m == "always":
        return True
    if m == "never":
        return False
    dom = (re.sub(r"https?://", "", url).split("/")[0] or "").lower()
    if dom.endswith(".cn"):
        return False
    return not any(h in dom for h in CN_ONLY)  # 国内站直连，其余走代理
def _detect_default_proxy():
    for k in ("LUODAI_PROXY", "ALL_PROXY", "all_proxy", "HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        v = (os.environ.get(k) or "").strip()
        if v:
            return v
    return ""


DEFAULTS = {"outdir": str(Path.home() / "Downloads" / "落袋"),
            "quality": "720", "proxy": _detect_default_proxy(),
            "proxy_mode": "auto", "parallel": 2, "conns": 8,
            "subs": False, "cookiefile": str(DATA_DIR / "cookies.txt")}
QFORMAT = {
    "best":  {"format": "bv*+ba/b", "merge_output_format": "mp4"},
    "1080":  {"format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]/bv*[height<=1080]/b",
              "merge_output_format": "mp4"},
    "720":   {"format": "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720]/bv*[height<=720]/b",
              "merge_output_format": "mp4"},
    "480":   {"format": "bv*[height<=480][ext=mp4]+ba[ext=m4a]/b[height<=480]/bv*[height<=480]/b",
              "merge_output_format": "mp4"},
    "audio": {"format": "ba[ext=m4a]/ba/b[ext=m4a]/ba/b/b", "merge_output_format": "m4a"},
}
LADDER = ["默认线路", "不借登录态裸下", "换播放端点", "切换网络通道"]
_COOKIE_BOOT = False

app = FastAPI()
LOCK = threading.RLock()
STATE = {"jobs": [], "settings": dict(DEFAULTS), "show_log": None}
YTDLP_VER = None  # 磁盘上的 yt-dlp 版本：启动时读一次，引擎更新后刷新


def load():
    if SET_F.exists():
        try:
            STATE["settings"].update(json.loads(SET_F.read_text()))
        except Exception:
            pass
    if JOBS_F.exists():
        try:
            for j in json.loads(JOBS_F.read_text()):
                if j.get("status") in ("downloading", "queued", "merging", "starting"):
                    j["status"] = "interrupted"
                j["cancel"] = False
                STATE["jobs"].append(j)
        except Exception:
            pass


def save_jobs():
    keep = [{k: v for k, v in j.items() if k not in ("cancel", "log")}
            for j in STATE["jobs"]
            if j["status"] in ("done", "error", "cancelled", "interrupted")][-300:]
    JOBS_F.write_text(json.dumps(keep, ensure_ascii=False, indent=1))


def save_set():
    SET_F.write_text(json.dumps(STATE["settings"], ensure_ascii=False, indent=1))


def needs_login(url):
    dom = (re.sub(r"https?://", "", url).split("/")[0] or "").lower()
    return any(h in dom for h in ("youtube.com", "youtu.be", "twitter.com", "x.com",
                                  "instagram.com", "facebook.com", "bilibili.com",
                                  "douyin.com", "xiaohongshu.com", "reddit.com",
                                  "soundcloud.com", "vimeo.com", "twitch.tv"))


def _find_ytdlp_bins():
    cands = []
    venv_bin = APP_DIR / "venv" / "bin" / "yt-dlp"
    if venv_bin.exists():
        cands.append(str(venv_bin))
    which_bin = shutil.which("yt-dlp")
    if which_bin and which_bin not in cands:
        cands.append(which_bin)
    for extra in ("/opt/homebrew/bin/yt-dlp", "/usr/local/bin/yt-dlp"):
        if Path(extra).exists() and extra not in cands:
            cands.append(extra)
    return cands


def try_bootstrap_cookies():
    """cookies.txt 缺失时，尝试用本机可用的 yt-dlp 自动补导一次（每进程只试一次）"""
    global _COOKIE_BOOT
    _COOKIE_BOOT = True
    cf = STATE["settings"].get("cookiefile") or ""
    if not cf:
        return
    for b in _find_ytdlp_bins():
        try:
            subprocess.run([b, "-q", "--no-warnings", "--skip-download",
                            "--cookies-from-browser", "chrome", "--cookies", cf,
                            "https://www.youtube.com/watch?v=aqz-KE-bpKQ"],
                           timeout=100, capture_output=True)
        except Exception:
            continue
        if Path(cf).exists():
            try:
                os.chmod(cf, 0o600)
            except Exception:
                pass
            return


ERR_NEXT = {
    "登录态失效": "下一步：双击项目目录下的「导出cookies.command」（或点选项→复制导出命令）重新导出 cookies，再点重试",
    "站点改版": "下一步：打开「选项」点「检查更新」升级引擎，或换一条源链接重试",
    "原片已删或需会员": "下一步：去原站确认视频是否还在、是否需会员/付费，再决定是否重试",
    "网络问题": "下一步：检查代理是否开着（选项→线路），或等自动排障换线路后重试",
}


def friendly_err(e):
    """把 yt-dlp 英文报错分成四类中文 + 一句下一步；已分类文案原样返回（幂等）"""
    e = (e or "").strip()
    if not e or e.startswith("【"):
        return e
    low = e.lower()
    if "cookie" in low:  # macOS 拦浏览器 cookie 导出，保留专用补救文案
        return ("【登录态失效】浏览器登录态被系统拦截，已自动尝试补救一次。"
                "仍不行：双击项目目录下的「导出cookies.command」（或点选项→复制导出命令），再点重试")
    if any(k in low for k in ("unsupported url", "failed to extract", "unable to extract",
                              "extractor", "no video formats")):
        cat = "站点改版"
    elif any(k in low for k in ("private", "removed", "deleted", "video unavailable",
                                "no longer available", "login required", "member",
                                "premium", "付费", "会员")):
        cat = "原片已删或需会员"
    elif any(k in low for k in ("login", "sign in", "signin", "credentials",
                                "authentication", "凭据", "登录")):
        cat = "登录态失效"
    elif (any(k in low for k in ("timeout", "timed out", "connection", "proxy",
                                 "network", "unreachable", "unable to download"))
          or re.search(r"\b(?:403|404|429|5\d{2})\b", low)):
        cat = "网络问题"
    else:
        return e
    return f"【{cat}】{ERR_NEXT[cat]}"


class JobLog:
    """yt-dlp logger：最近约 50 行输出收进 job 内存（quiet 保持开，不打印）"""
    def __init__(self, job):
        self.job = job

    def _put(self, level, msg):
        with LOCK:
            log = self.job.setdefault("log", [])
            log.append(f"[{level}] {str(msg).rstrip()}")
            if len(log) > 50:
                del log[:-50]

    def debug(self, msg):
        self._put("info", msg)

    def warning(self, msg):
        self._put("warn", msg)

    def error(self, msg):
        self._put("error", msg)
        with LOCK:
            self.job["fails"] = self.job.get("fails", 0) + 1
            self.job["err"] = str(msg)[:280]


def _ydl_opts(job, attempt):
    s = STATE["settings"]
    use_proxy = route_needs_proxy(job["url"])
    if attempt >= 3:
        use_proxy = not use_proxy  # 最后手段才翻转通道（海外站直连=死路）
    o = {"quiet": True, "noprogress": True, "ignoreerrors": True, "retries": 3,
         "socket_timeout": 30, "fragment_retries": 10, "logger": JobLog(job),
         "concurrent_fragment_downloads": int(s.get("conns", 8)),
         "outtmpl": str(Path(s["outdir"]) / "%(title).100B.%(ext)s"),
         "progress_hooks": [lambda d: hook(d, job)],
         "post_hooks": [lambda i: post(i, job)]}
    o.update(QFORMAT.get(s.get("quality", "720"), QFORMAT["720"]))
    if s.get("subs"):
        o.update({"writesubtitles": True, "writeautomaticsub": True,
                  "subtitleslangs": ["zh-Hans", "zh-CN", "zh", "zh-Hant", "en"]})
    if use_proxy and s.get("proxy"):
        o["proxy"] = s["proxy"]
    cf = s.get("cookiefile") or ""
    if needs_login(job["url"]) and attempt != 1:
        if Path(cf).exists():
            o["cookiefile"] = cf
        else:
            o["cookiesfrombrowser"] = ("chrome",)
    if attempt >= 2:
        o["extractor_args"] = {"youtube": {"player_client": ["android", "web"]}}
    job["line"] = ("代理" if use_proxy else "直连") + "·" + LADDER[min(attempt, 3)]
    return o


def post(x, job):
    # yt-dlp 契约：post_hooks 收到的是最终文件的 str 路径
    fp = None
    if isinstance(x, str):
        fp = x
    elif isinstance(x, dict):
        try:
            rd = x.get("requested_downloads") or [{}]
            fp = rd[0].get("_filepath") or rd[0].get("filepath") or x.get("filepath")
        except Exception:
            fp = None
    with LOCK:
        job.setdefault("files", [])
        if fp and fp not in job["files"]:
            job["files"].append(fp)
        job["entries_done"] = len(job["files"])


def hook(d, job):
    if job.get("cancel"):
        raise DownloadCancelled("用户取消")
    st = d.get("status")
    with LOCK:
        if st == "downloading":
            info = d.get("info_dict") or {}
            vid = info.get("video_id") or info.get("id")
            if vid:
                job.setdefault("seen", [])
                if vid not in job["seen"]:
                    job["seen"].append(vid)
            job["status"] = "downloading"
            job["cur"] = info.get("title") or job["url"]
            pi, pc = info.get("playlist_index"), info.get("playlist_count")
            job["pos"] = f"第 {pi}/{pc} 集" if (pi and pc) else ""
            got = d.get("downloaded_bytes") or 0
            tot = d.get("total_bytes") or d.get("total_bytes_estimate")
            job.update(pct=round(got / tot * 100, 1) if tot else None,
                       speed=d.get("speed"), eta=d.get("eta"), size=got, total=tot)
        elif st == "finished":
            job["status"] = "merging"


def run_job(job):
    try:
        Path(STATE["settings"]["outdir"]).mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    cf = STATE["settings"].get("cookiefile") or ""
    if (needs_login(job["url"]) and cf and not Path(cf).exists()
            and not _COOKIE_BOOT):
        try_bootstrap_cookies()
    for attempt in range(len(LADDER)):
        with LOCK:
            job.update(status="starting", fails=0, err=None, attempt=attempt)
        try:
            with yt_dlp.YoutubeDL(_ydl_opts(job, attempt)) as ydl:
                ydl.download([job["url"]])
        except DownloadCancelled:
            with LOCK:
                job.update(status="cancelled", speed=None, eta=None)
            save_jobs()
            return
        except Exception as e:
            with LOCK:
                job["err"] = friendly_err(str(e)[:280])
        with LOCK:
            ok = job.get("entries_done", 0)
            fl = job.get("fails", 0)
        if ok and not fl:
            with LOCK:
                job.update(status="done", pct=100.0, speed=None, eta=None)
            save_jobs()
            return
        if ok and fl:
            with LOCK:
                job.update(status="done", pct=100.0, speed=None, eta=None,
                           err=f"{fl} 个条目失败（原片可能已删/需会员），其余已入库")
            save_jobs()
            return
        if attempt + 1 >= len(LADDER) or job.get("cancel"):
            break
        time.sleep(1.2)
    with LOCK:
        job.update(status="error", speed=None, eta=None)
        if job.get("err"):
            job["err"] = friendly_err(job["err"])
        elif job.get("seen"):
            job["err"] = "线路被站点拒绝（403/超时类），试过关掉代理或换「全程走代理」再重试"
        else:
            job["err"] = "取不到播放信息：站点改版/需登录/原片已删，非工具问题"
    save_jobs()


def supervisor():
    while True:
        with LOCK:
            active = sum(1 for j in STATE["jobs"]
                         if j["status"] in ("starting", "downloading", "merging"))
            cap = max(1, int(STATE["settings"].get("parallel", 2)))
            slots = cap - active
            if slots > 0:
                for j in STATE["jobs"]:
                    if slots <= 0:
                        break
                    if j["status"] == "queued":
                        j["status"] = "starting"
                        slots -= 1
                        threading.Thread(target=run_job, args=(j,), daemon=True).start()
        time.sleep(1)


def add_url(url):
    with LOCK:
        for j in STATE["jobs"]:
            if j["url"] == url and j["status"] in ("queued", "starting", "downloading", "merging"):
                return j, False
        j = {"id": uuid.uuid4().hex[:8], "url": url, "status": "queued",
             "title": url[:90], "cur": "", "pct": None, "created": time.time(),
             "files": [], "entries_done": 0, "cancel": False}
        STATE["jobs"].insert(0, j)
        return j, True


TOKEN_F = DATA_DIR / ".token"
GUARDED = {"/api/state", "/api/log", "/api/add", "/api/cancel", "/api/retry",
           "/api/remove", "/api/clear", "/api/settings", "/api/ytupdate",
           "/api/reveal", "/api/pickdir"}


def _load_token():
    """本地接口鉴权 token：首次启动随机生成存 .token（600），之后复用"""
    try:
        t = TOKEN_F.read_text().strip()
        if t:
            return t
    except Exception:
        pass
    t = secrets.token_hex(16)
    fd = os.open(str(TOKEN_F), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.write(fd, t.encode())
    os.close(fd)
    return t


TOKEN = _load_token()


@app.middleware("http")
async def token_guard(request, call_next):
    if request.url.path in GUARDED and request.headers.get("x-luodai-token") != TOKEN:
        return JSONResponse({"error": "缺少或错误的 X-Luodai-Token"}, status_code=401)
    return await call_next(request)


def _cookie_export_cmd():
    bins = _find_ytdlp_bins()
    ytbin = bins[0] if bins else "yt-dlp"
    cf = STATE["settings"].get("cookiefile") or str(DATA_DIR / "cookies.txt")
    return f'"{ytbin}" --cookies-from-browser chrome --cookies "{cf}" --skip-download https://www.youtube.com/watch?v=aqz-KE-bpKQ'


@app.get("/api/state")
def api_state():
    with LOCK:
        jobs = [{k: v for k, v in j.items() if k not in ("cancel", "log")} for j in STATE["jobs"]]
        tot_speed = sum(j.get("speed") or 0 for j in jobs if j["status"] == "downloading")
        n_act = sum(1 for j in jobs if j["status"] in ("starting", "downloading", "merging"))
    return JSONResponse({"jobs": jobs, "settings": STATE["settings"],
                         "tot_speed": tot_speed, "n_active": n_act,
                         "cookie_cmd": _cookie_export_cmd(),
                         "yt_dlp": YTDLP_VER or getattr(yt_dlp.version, "__version__", "unknown")})


@app.get("/api/log")
def api_log(id: str = ""):
    with LOCK:
        j = next((j for j in STATE["jobs"] if j["id"] == id), None)
        log = list(j.get("log", [])) if j else []
    if j is None:
        return JSONResponse({"error": "任务不存在"}, status_code=404)
    return {"id": id, "log": log}


@app.post("/api/add")
async def api_add(req: Request):
    raw = (await req.json()).get("url", "")
    urls = [u.strip().strip("<>") for u in re.split(r"[\s,，、\n]+", raw)
            if u.strip().startswith(("http://", "https://"))]
    added = []
    for u in urls:
        j, ok = add_url(u)
        if ok:
            added.append(j["id"])
    return {"added": added, "ignored": len(urls) - len(added)}


@app.post("/api/cancel")
async def api_cancel(req: Request):
    jid = (await req.json()).get("id")
    with LOCK:
        for j in STATE["jobs"]:
            if j["id"] == jid:
                if j["status"] in ("queued", "starting"):
                    j["status"] = "cancelled"
                else:
                    j["cancel"] = True
                j["speed"] = j["eta"] = None
    save_jobs()
    return {"ok": True}


@app.post("/api/retry")
async def api_retry(req: Request):
    jid = (await req.json()).get("id")
    with LOCK:
        for j in STATE["jobs"]:
            if j["id"] == jid:
                j.update(status="queued", cancel=False, err=None, pct=None,
                         files=[], entries_done=0, attempt=0)
    save_jobs()
    return {"ok": True}


@app.post("/api/remove")
async def api_remove(req: Request):
    jid = (await req.json()).get("id")
    with LOCK:
        STATE["jobs"] = [j for j in STATE["jobs"] if j["id"] != jid]
    save_jobs()
    return {"ok": True}


@app.post("/api/clear")
async def api_clear():
    with LOCK:
        STATE["jobs"] = [j for j in STATE["jobs"]
                         if j["status"] in ("queued", "starting", "downloading", "merging")]
    save_jobs()
    return {"ok": True}


@app.post("/api/reveal")
async def api_reveal(req: Request):
    jid = (await req.json()).get("id")
    with LOCK:
        job = next((j for j in STATE["jobs"] if j["id"] == jid), None)
        files = list(job.get("files", [])) if job else []
        outdir = STATE["settings"]["outdir"]
    sys_name = platform.system()
    if sys_name == "Darwin":
        subprocess.run(["open", "-R", files[-1]] if files else ["open", outdir])
    elif sys_name == "Windows":
        if files:
            subprocess.run(["explorer", "/select,", files[-1]])
        else:
            subprocess.run(["explorer", outdir])
    else:
        target = str(Path(files[-1]).parent) if files else outdir
        subprocess.run(["xdg-open", target])
    return {"ok": True}


@app.post("/api/pickdir")
async def api_pickdir():
    p = ""
    if platform.system() == "Darwin":
        r = subprocess.run(["osascript", "-e",
                            'POSIX path of (choose folder with prompt "选一个下载目录")'],
                           capture_output=True, text=True, timeout=120)
        p = r.stdout.strip().rstrip("/")
    else:
        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            p = filedialog.askdirectory(title="选一个下载目录") or ""
            root.destroy()
        except Exception:
            p = ""
    if p:
        with LOCK:
            STATE["settings"]["outdir"] = p
        save_set()
    return {"path": p}


@app.post("/api/settings")
async def api_settings(req: Request):
    d = await req.json()
    with LOCK:
        for k in ("outdir", "quality", "proxy", "proxy_mode", "subs"):
            if k in d:
                STATE["settings"][k] = d[k]
        for k in ("parallel", "conns"):
            if k in d:
                try:
                    STATE["settings"][k] = max(1, min(16, int(d[k])))
                except Exception:
                    pass
    save_set()
    return {"ok": True}


def _venv_py():
    p = APP_DIR / "venv" / "bin" / "python"
    return str(p) if p.exists() else sys.executable


def _disk_ver(py=None):
    """venv 磁盘上的 yt-dlp 版本（子进程实时读取，不受本进程已加载旧版影响）"""
    try:
        r = subprocess.run([py or _venv_py(), "-c",
                            "import yt_dlp.version as v;print(v.__version__)"],
                           capture_output=True, text=True, timeout=60)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except Exception:
        pass
    return getattr(yt_dlp.version, "__version__", "unknown")


def _reload_ytdlp():
    """升级后在本进程重导入新版（仅在确认无任务运行时调用）"""
    global yt_dlp, DownloadCancelled
    for m in [k for k in list(sys.modules) if k == "yt_dlp" or k.startswith("yt_dlp.")]:
        del sys.modules[m]
    import importlib
    yt_dlp = importlib.import_module("yt_dlp")
    DownloadCancelled = yt_dlp.utils.DownloadCancelled


@app.post("/api/ytupdate")
def api_ytupdate():
    global YTDLP_VER
    with LOCK:
        busy = sum(1 for j in STATE["jobs"]
                   if j["status"] in ("queued", "starting", "downloading", "merging"))
    if busy:
        return JSONResponse({"ok": False,
                             "error": "有任务排队或下载中，请等它们完成（或先取消/移除）后再更新引擎。"},
                            status_code=409)
    py = _venv_py()
    before = _disk_ver(py)
    base = [py, "-m", "pip", "install", "-U", "yt-dlp", "--disable-pip-version-check"]
    try:  # venv 可能没装 pip（ensurepip 自举一次）
        if subprocess.run([py, "-m", "pip", "--version"],
                          capture_output=True, timeout=30).returncode != 0:
            r = subprocess.run([py, "-m", "ensurepip", "--upgrade"],
                               capture_output=True, text=True, timeout=120)
            if r.returncode != 0:
                return JSONResponse({"ok": False,
                                     "error": "venv 缺少 pip 且自动补装失败：" + (r.stderr or "")[-200:]},
                                    status_code=500)
    except Exception as e:
        return JSONResponse({"ok": False, "error": "pip 环境检查异常：" + str(e)[:200]},
                            status_code=500)
    proxy = STATE["settings"].get("proxy") or ""
    attempts = [(180, [])] + ([(600, ["--proxy", proxy])] if proxy else [])
    r = None
    for tmo, extra in attempts:  # 先直连，失败再借配置里的代理
        try:
            r = subprocess.run(base + extra, capture_output=True, text=True, timeout=tmo)
            if r.returncode == 0:
                break
        except Exception as e:
            r = subprocess.CompletedProcess(base, 1, "", str(e))
    if r.returncode != 0:
        return JSONResponse({"ok": False,
                             "error": "更新失败（直连与代理都试了）：" + (r.stderr or r.stdout or "")[-300:]},
                            status_code=500)
    after = _disk_ver(py)
    YTDLP_VER = after
    msg = "已是最新版 " + after if after == before else "已更新 " + before + " → " + after
    if after != before:
        try:
            _reload_ytdlp()
        except Exception:
            msg = "新版已装好，重启落袋后生效"
    return {"ok": True, "before": before, "after": after, "changed": after != before, "msg": msg}


@app.get("/", response_class=HTMLResponse)
def index():
    html = (Path(__file__).resolve().parent / "index.html").read_text()
    return HTMLResponse(html.replace("__LUODAI_TOKEN__", TOKEN))


def main():
    global YTDLP_VER
    load()
    YTDLP_VER = _disk_ver()
    Path(STATE["settings"]["outdir"]).mkdir(parents=True, exist_ok=True)
    threading.Thread(target=supervisor, daemon=True).start()
    import socket
    s = socket.socket()
    alive = s.connect_ex(("127.0.0.1", PORT)) == 0
    s.close()
    if not alive:
        import uvicorn
        threading.Thread(target=lambda: uvicorn.run(
            app, host="127.0.0.1", port=PORT, log_level="warning"), daemon=True).start()
        time.sleep(1.2)
    if os.environ.get("LUODAI_HEADLESS"):
        while True:
            time.sleep(3600)
    try:
        import webview
        webview.create_window("落袋", f"http://127.0.0.1:{PORT}/",
                              width=900, height=760, min_size=(560, 480),
                              frameless=False)
        webview.start()
    except Exception:
        webbrowser.open(f"http://127.0.0.1:{PORT}/")
        while True:
            time.sleep(3600)


if __name__ == "__main__":
    main()
