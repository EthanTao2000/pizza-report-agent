"""生成标准 PWA（Progressive Web App）经营报告站点。

支持可选的端到端 AES-256-GCM 数据加密（当检测到环境变量 PIZZA_PWA_PASSCODE
或项目根目录存在 .pwa_passcode 文件时自动启用）：
  - 加密模式：只输出密文 data.enc.json（删除明文 data.json），浏览器端通过
    Web Crypto API（PBKDF2-SHA256 + AES-256-GCM）输入口令本地解密。
  - 明文模式：输出 data.json（适合纯本机预览）。
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from .report_html import _TEMPLATE, build_payload

ASSETS_ICONS_DIR = Path(__file__).parent / "pwa_assets" / "icons"
ICON_FILES = (
    "icon.svg",
    "icon-192.png",
    "icon-512.png",
    "icon-maskable-512.png",
    "apple-touch-icon.png",
)
PBKDF2_ITERATIONS = 200_000


def resolve_passcode(root_dir: Path, passcode: str | None = None) -> str | None:
    """按优先级解析 PWA 访问口令：显式参数 > 环境变量 > .pwa_passcode 文件。"""
    if passcode and passcode.strip():
        return passcode.strip()
    env_code = os.environ.get("PIZZA_PWA_PASSCODE", "").strip()
    if env_code:
        return env_code
    code_file = root_dir / ".pwa_passcode"
    if code_file.exists():
        txt = code_file.read_text(encoding="utf-8").strip()
        if txt:
            return txt
    return None


def encrypt_payload(plaintext: str, passcode: str, meta: dict) -> dict:
    """使用 PBKDF2-HMAC-SHA256 + AES-256-GCM 加密 JSON 明文，与浏览器 Web Crypto API 完全互通。"""
    salt = os.urandom(16)
    iv = os.urandom(12)
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    key = kdf.derive(passcode.encode("utf-8"))
    ct = AESGCM(key).encrypt(iv, plaintext.encode("utf-8"), None)
    return {
        "encrypted": True,
        "v": 1,
        "alg": "AES-256-GCM",
        "kdf": "PBKDF2-SHA256",
        "iter": PBKDF2_ITERATIONS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "iv": base64.b64encode(iv).decode("ascii"),
        "ct": base64.b64encode(ct).decode("ascii"),
        "store_name": meta["store_name"],
        "latest_month": meta["latest_month"],
        "generated_at": meta["generated_at"],
    }


def build_pwa(
    engine,
    key: str,
    out_dir: Path,
    reconcile_rows=None,
    default_key: str | None = None,
    passcode: str | None = None,
) -> dict:
    """生成完整的静态 PWA 站点，可直接本地预览或部署到任意 HTTPS 托管平台。"""
    payload = build_payload(engine, key, reconcile_rows, default_key)
    data_str = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    version_hash = hashlib.sha256(data_str.encode("utf-8")).hexdigest()[:8]
    cache_version = f"pizza-pwa-{payload['latest_month']}-{version_hash}"

    active_passcode = None
    is_encrypted = False
    data_filename = "data.json"

    out_dir.mkdir(parents=True, exist_ok=True)
    icons_dir = out_dir / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)

    # 1. 复制图标资源
    for fname in ICON_FILES:
        src = ASSETS_ICONS_DIR / fname
        if src.exists():
            shutil.copy2(src, icons_dir / fname)

    # 2. 写入数据包（加密模式下删除明文 data.json，确保零明文残留）
    plain_file = out_dir / "data.json"
    enc_file = out_dir / "data.enc.json"
    if is_encrypted:
        enc_obj = encrypt_payload(
            data_str,
            active_passcode,
            {
                "store_name": payload["store_name"],
                "latest_month": payload["latest_month"],
                "generated_at": payload["generated_at"],
            },
        )
        enc_file.write_text(
            json.dumps(enc_obj, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        if plain_file.exists():
            plain_file.unlink()
    else:
        plain_file.write_text(data_str, encoding="utf-8")
        if enc_file.exists():
            enc_file.unlink()

    # 3. 写入 manifest.webmanifest
    store_name = payload["store_name"]
    manifest = {
        "name": f"{store_name} · 经营分析报告",
        "short_name": store_name,
        "description": f"{store_name}门店月度与年度经营财务分析仪表盘，支持离线查阅与桌面安装。",
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "orientation": "any",
        "background_color": "#F5F6F8",
        "theme_color": "#C0392B",
        "lang": "zh-CN",
        "categories": ["business", "finance"],
        "icons": [
            {
                "src": "./icons/icon-192.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": "./icons/icon-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": "./icons/icon-maskable-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    (out_dir / "manifest.webmanifest").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 4. 写入 Service Worker (sw.js)
    sw_code = (
        _SW_TEMPLATE.replace("__CACHE_VERSION__", cache_version)
        .replace("__DATA_FILE__", f"./{data_filename}")
    )
    (out_dir / "sw.js").write_text(sw_code, encoding="utf-8")

    # 5. 生成 PWA 增强版 index.html
    init_snap = payload["snapshots"][payload["default_key"]]
    page_title = f"{store_name} · 经营分析报告"
    index_html = _build_pwa_html(
        page_title=page_title,
        store_name=store_name,
        cache_version=cache_version,
        data_filename=data_filename,
        is_encrypted=is_encrypted,
    )
    (out_dir / "index.html").write_text(index_html, encoding="utf-8")

    # 6. 静态托管辅助配置（Cloudflare Pages / Netlify / GitHub Pages）
    (out_dir / "_headers").write_text(_HEADERS_CONTENT, encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    init_snap["_pwa_encrypted"] = is_encrypted
    return init_snap


def _build_pwa_html(
    page_title: str,
    store_name: str,
    cache_version: str,
    data_filename: str,
    is_encrypted: bool,
) -> str:
    html = _TEMPLATE.replace("__TITLE__", page_title)

    # 1) 增强 viewport 与 PWA / iOS 元标签
    old_vp = '<meta name="viewport" content="width=device-width, initial-scale=1.0" />'
    new_head_tags = (
        '<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />\n'
        '<meta name="theme-color" content="#C0392B" />\n'
        f'<meta name="description" content="{store_name}门店月度与年度经营财务分析仪表盘，支持离线查看与手机安装。" />\n'
        '<link rel="manifest" href="./manifest.webmanifest" />\n'
        '<link rel="icon" type="image/svg+xml" href="./icons/icon.svg" />\n'
        '<link rel="icon" type="image/png" sizes="192x192" href="./icons/icon-192.png" />\n'
        '<link rel="apple-touch-icon" sizes="180x180" href="./icons/apple-touch-icon.png" />\n'
        '<meta name="apple-mobile-web-app-capable" content="yes" />\n'
        '<meta name="apple-mobile-web-app-status-bar-style" content="default" />\n'
        f'<meta name="apple-mobile-web-app-title" content="{store_name}" />\n'
        '<meta name="mobile-web-app-capable" content="yes" />'
    )
    assert old_vp in html, "未找到 viewport 标签"
    html = html.replace(old_vp, new_head_tags, 1)

    # 2) 注入 PWA 移动端原生体验、锁屏解锁界面与状态横幅样式
    assert "</style>" in html, "未找到 </style>"
    html = html.replace("</style>", _PWA_CSS + "\n</style>", 1)

    # 3) 在顶部控制栏加入“锁定”与“安装应用”按钮
    print_btn_anchor = '<button class="btn-print" onclick="window.print()">'
    extra_btns = (
        '<button class="btn-lock" id="btn-pwa-lock" style="display:none" title="锁定报表并清除本机记住的口令">'
        '<svg viewBox="0 0 24 24"><rect x="3" y="11" width="18" height="11" rx="2"/>'
        '<path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>'
        '<span>锁定</span></button>\n            '
        '<button class="btn-install" id="btn-pwa-install" style="display:none" title="安装到手机桌面或电脑应用">'
        '<svg viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
        '<polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>'
        '<span>安装应用</span></button>\n            '
    )
    assert print_btn_anchor in html, "未找到打印按钮锚点"
    html = html.replace(print_btn_anchor, extra_btns + print_btn_anchor, 1)

    # 4) 在 <body> 末尾注入：加载遮罩、安全解锁界面、移动端底部 Tab 栏、iOS 安装提示条、更新 Toast
    script_anchor = "<script>\nconst DATA = __DATA_JSON__;\nlet currentKey = DATA.default_key;"
    assert script_anchor in html, "未找到脚本入口锚点"
    pwa_config = (
        f"let DATA = null;\n"
        f"let currentKey = \"\";\n"
        f"const PWA_VERSION = {json.dumps(cache_version)};\n"
        f"const DATA_FILE = {json.dumps('./' + data_filename)};\n"
        f"const DATA_ENCRYPTED = {'true' if is_encrypted else 'false'};"
    )
    html = html.replace(
        script_anchor,
        _PWA_DOM.replace("__STORE_NAME__", store_name) + "\n<script>\n" + pwa_config,
        1,
    )

    # 5) 将同步 init() 替换为异步加载/解密的 bootPWA()
    init_anchor = "\ninit();\n</script>"
    assert init_anchor in html, "未找到 init() 调用"
    html = html.replace(init_anchor, "\n" + _PWA_JS + "\nbootPWA();\n</script>", 1)

    return html


_HEADERS_CONTENT = """/sw.js
  Cache-Control: no-cache, no-store, must-revalidate
/data.json
  Cache-Control: no-cache, must-revalidate
/data.enc.json
  Cache-Control: no-cache, must-revalidate
/manifest.webmanifest
  Content-Type: application/manifest+json; charset=utf-8
  Cache-Control: no-cache
"""


_SW_TEMPLATE = r"""/* 至尊比萨经营报告 PWA Service Worker */
const CACHE_NAME = "__CACHE_VERSION__";
const DATA_FILE = "__DATA_FILE__";
const APP_SHELL = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  DATA_FILE,
  "./icons/icon.svg",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./icons/icon-maskable-512.png",
  "./icons/apple-touch-icon.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // 1) 数据文件与页面导航：网络优先（有新月报时第一时间更新，断网秒回缓存）
  if (url.pathname.endsWith("/data.json") || url.pathname.endsWith("/data.enc.json") || req.mode === "navigate") {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res && res.ok) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          }
          return res;
        })
        .catch(() =>
          caches.match(req).then((cached) => cached || (req.mode === "navigate" ? caches.match("./index.html") : undefined))
        )
    );
    return;
  }

  // 2) 静态资源：缓存优先 + 后台静默更新
  event.respondWith(
    caches.match(req).then((cached) => {
      const networkFetch = fetch(req)
        .then((res) => {
          if (res && res.ok) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          }
          return res;
        })
        .catch(() => cached);
      return cached || networkFetch;
    })
  );
});
"""


_PWA_CSS = r"""
  /* ===== PWA 安装按钮、安全锁屏、离线状态、移动端底部导航栏 ===== */
  html, body {
    -webkit-tap-highlight-color: transparent;
    overscroll-behavior-y: none;
  }
  .btn-install {
    display: inline-flex; align-items: center; gap: 6px;
    border: 1px solid var(--brand); background: var(--brand); color: #fff;
    padding: 0 13px; height: 36px; border-radius: 9px;
    font-size: 13px; font-weight: 700; cursor: pointer; transition: .15s;
    white-space: nowrap;
  }
  .btn-install svg { width: 15px; height: 15px; stroke: currentColor; fill: none; stroke-width: 2.1; stroke-linecap: round; stroke-linejoin: round; }
  .btn-install:hover { background: var(--brand-dark); border-color: var(--brand-dark); }

  .btn-lock {
    display: inline-flex; align-items: center; gap: 5px;
    border: 1px solid var(--border); background: #fff; color: #4B5563;
    padding: 0 11px; height: 36px; border-radius: 9px;
    font-size: 13px; font-weight: 600; cursor: pointer; transition: .15s;
    white-space: nowrap;
  }
  .btn-lock svg { width: 14px; height: 14px; stroke: currentColor; fill: none; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
  .btn-lock:hover { border-color: var(--brand); color: var(--brand); background: #FFFDFD; }

  /* 安全口令锁屏 */
  .pwa-lock-screen {
    position: fixed; inset: 0; z-index: 95;
    background: linear-gradient(160deg, #F8F9FB 0%, #F1F3F7 100%);
    display: none; align-items: center; justify-content: center;
    padding: 20px;
  }
  .pwa-lock-screen.show { display: flex; }
  .pwa-lock-card {
    width: 100%; max-width: 390px;
    background: #FFFFFF; border: 1px solid var(--border);
    border-radius: 18px; padding: 28px 24px 24px;
    box-shadow: 0 14px 36px rgba(15, 23, 42, .10);
    text-align: center;
  }
  .pwa-lock-logo {
    width: 68px; height: 68px; margin: 0 auto 14px;
    border-radius: 16px; overflow: hidden;
    box-shadow: 0 6px 18px rgba(192, 57, 43, .22);
  }
  .pwa-lock-logo img { width: 100%; height: 100%; display: block; }
  .pwa-lock-title { font-size: 19px; font-weight: 800; color: var(--text); margin-bottom: 5px; }
  .pwa-lock-sub { font-size: 12.5px; color: var(--muted); line-height: 1.5; margin-bottom: 18px; }
  .pwa-lock-meta {
    display: inline-block; font-size: 11.5px; font-weight: 600;
    color: var(--brand); background: var(--brand-soft);
    padding: 3px 10px; border-radius: 99px; margin-bottom: 16px;
  }
  .pwa-pass-wrap { position: relative; margin-bottom: 12px; }
  .pwa-pass-input {
    width: 100%; height: 46px; border: 1.5px solid var(--border);
    border-radius: 11px; padding: 0 44px 0 14px;
    font-size: 16px; color: var(--text); outline: none;
    transition: border-color .15s, box-shadow .15s;
  }
  .pwa-pass-input:focus {
    border-color: var(--brand);
    box-shadow: 0 0 0 3px rgba(192, 57, 43, .12);
  }
  .pwa-pass-toggle {
    position: absolute; right: 10px; top: 50%; transform: translateY(-50%);
    border: none; background: transparent; color: #6B7280;
    width: 30px; height: 30px; cursor: pointer;
    display: flex; align-items: center; justify-content: center;
  }
  .pwa-pass-toggle svg { width: 18px; height: 18px; stroke: currentColor; fill: none; stroke-width: 1.9; stroke-linecap: round; stroke-linejoin: round; }
  .pwa-remember-row {
    display: flex; align-items: center; justify-content: flex-start; gap: 8px;
    font-size: 13px; color: #4B5563; margin-bottom: 16px; cursor: pointer; user-select: none;
  }
  .pwa-remember-row input { width: 16px; height: 16px; accent-color: var(--brand); }
  .pwa-unlock-btn {
    width: 100%; height: 46px; border: none; border-radius: 11px;
    background: var(--brand); color: #fff; font-size: 15px; font-weight: 700;
    cursor: pointer; transition: background .15s;
  }
  .pwa-unlock-btn:hover { background: var(--brand-dark); }
  .pwa-unlock-btn:disabled { opacity: .65; cursor: wait; }
  .pwa-lock-err {
    margin-top: 11px; min-height: 18px;
    font-size: 12.5px; font-weight: 600; color: var(--brand);
  }
  .pwa-lock-foot {
    margin-top: 14px; font-size: 11.5px; color: #9CA3AF; line-height: 1.5;
  }

  .pwa-offline-banner {
    display: none;
    background: #FEF3C7; color: #92400E; border-bottom: 1px solid #FDE68A;
    padding: 7px 16px; font-size: 12.5px; font-weight: 600;
    align-items: center; justify-content: center; gap: 8px;
  }
  .pwa-offline-banner.show { display: flex; }

  .pwa-ios-tip {
    display: none;
    position: fixed; left: 12px; right: 12px;
    bottom: calc(70px + env(safe-area-inset-bottom, 0px));
    z-index: 65;
    background: rgba(17, 24, 39, .95); color: #fff;
    border-radius: 14px; padding: 13px 15px;
    box-shadow: 0 12px 30px rgba(0,0,0,.28);
    align-items: center; justify-content: space-between; gap: 12px;
    font-size: 12.5px; line-height: 1.45;
  }
  .pwa-ios-tip.show { display: flex; }
  .pwa-ios-tip strong { color: #FDE68A; }
  .pwa-ios-close {
    border: none; background: rgba(255,255,255,.15); color: #fff;
    width: 26px; height: 26px; border-radius: 50%; flex-shrink: 0;
    cursor: pointer; font-size: 15px; line-height: 1;
  }

  .pwa-toast {
    display: none;
    position: fixed; left: 50%; transform: translateX(-50%);
    bottom: calc(22px + env(safe-area-inset-bottom, 0px));
    z-index: 70;
    background: #1F2937; color: #fff;
    border-radius: 99px; padding: 9px 14px 9px 18px;
    box-shadow: 0 10px 26px rgba(0,0,0,.26);
    align-items: center; gap: 12px; font-size: 13px; font-weight: 600;
    white-space: nowrap;
  }
  .pwa-toast.show { display: inline-flex; }
  .pwa-toast button {
    border: none; background: var(--brand); color: #fff;
    padding: 5px 12px; border-radius: 99px; font-size: 12px; font-weight: 700; cursor: pointer;
  }

  .pwa-loading {
    position: fixed; inset: 0; z-index: 90;
    background: var(--bg);
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    gap: 14px; padding: 24px; text-align: center;
    transition: opacity .22s ease;
  }
  .pwa-loading.hide { opacity: 0; pointer-events: none; }
  .pwa-spinner {
    width: 34px; height: 34px; border-radius: 50%;
    border: 3px solid #E5E7EB; border-top-color: var(--brand);
    animation: pwaSpin .75s linear infinite;
  }
  @keyframes pwaSpin { to { transform: rotate(360deg); } }
  .pwa-err-card {
    max-width: 420px; background: #fff; border: 1px solid var(--border);
    border-radius: 14px; padding: 20px; box-shadow: var(--shadow);
    color: var(--text); font-size: 13.5px; line-height: 1.6;
  }
  .pwa-err-card h3 { color: var(--brand); margin-bottom: 8px; font-size: 16px; }

  /* 移动端底部固定 Tab 导航（原生 App 手感） */
  .mobile-bottom-nav {
    display: none;
  }

  @media (max-width: 900px) {
    .sidebar {
      padding-top: env(safe-area-inset-top, 0px);
    }
    .sidebar-brand {
      padding: 12px 16px;
    }
    .brand-logo { width: 34px; height: 34px; }
    .brand-logo svg { width: 34px; height: 34px; }
    .brand-name { font-size: 16px; }
    .side-nav { display: none !important; }
    .container {
      padding-bottom: calc(82px + env(safe-area-inset-bottom, 0px));
    }
    .pwa-toast {
      bottom: calc(74px + env(safe-area-inset-bottom, 0px));
    }
    .mobile-bottom-nav {
      display: flex;
      position: fixed; left: 0; right: 0; bottom: 0; z-index: 60;
      background: rgba(255, 255, 255, .94);
      backdrop-filter: blur(16px);
      -webkit-backdrop-filter: blur(16px);
      border-top: 1px solid var(--border);
      padding: 6px 8px calc(6px + env(safe-area-inset-bottom, 0px));
      justify-content: space-around; align-items: center;
      box-shadow: 0 -2px 12px rgba(15, 23, 42, .06);
    }
    .mob-tab {
      flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center;
      gap: 3px; border: none; background: transparent; color: #6B7280;
      padding: 5px 4px; border-radius: 10px;
      font-size: 11px; font-weight: 600; cursor: pointer;
      transition: color .15s ease;
    }
    .mob-tab svg {
      width: 21px; height: 21px; stroke: currentColor; fill: none;
      stroke-width: 1.9; stroke-linecap: round; stroke-linejoin: round;
    }
    .mob-tab.active {
      color: var(--brand);
    }
  }

  @media (max-width: 640px) {
    .btn-print { display: none; }
    .topbar-inner { padding: 10px 14px; gap: 10px; }
    .kpi-sticky-inner { padding: 8px 14px 10px; }
    .container { padding: 12px 14px calc(84px + env(safe-area-inset-bottom, 0px)); }
    .controls { width: 100%; justify-content: space-between; gap: 8px; }
    .date-switcher { flex: 1; justify-content: space-between; }
    select.month-select { flex: 1; text-align: center; height: 38px; font-size: 14px; }
    .step-btn { width: 38px; height: 38px; }
    .btn-year, .btn-install, .btn-lock { height: 38px; padding: 0 11px; font-size: 12.5px; }
    .kpi-card { padding: 9px 11px; }
    .kpi-value { font-size: 18px; }
    .card { padding: 14px 14px; }
    .search-input { width: 100%; margin-left: 0; }
  }

  @media print {
    .mobile-bottom-nav, .pwa-toast, .pwa-ios-tip, .pwa-offline-banner, .btn-install, .btn-lock, .pwa-loading, .pwa-lock-screen {
      display: none !important;
    }
  }
"""


_PWA_DOM = r"""
<!-- PWA 首次加载状态 -->
<div class="pwa-loading" id="pwa-loading">
  <div class="pwa-spinner"></div>
  <div style="font-size:13.5px;color:#4B5563;font-weight:600;">正在加载__STORE_NAME__经营数据...</div>
</div>

<!-- 端到端加密口令解锁屏 -->
<div class="pwa-lock-screen" id="pwa-lock-screen">
  <div class="pwa-lock-card">
    <div class="pwa-lock-logo">
      <img src="./icons/icon-192.png" alt="__STORE_NAME__" />
    </div>
    <div class="pwa-lock-title">__STORE_NAME__ · 经营报告</div>
    <div class="pwa-lock-meta" id="pwa-lock-meta">AES-256 端到端加密保护</div>
    <div class="pwa-lock-sub">请输入访问口令，数据仅在您的设备本地解密，不会上传任何密码。</div>
    <form id="pwa-unlock-form">
      <div class="pwa-pass-wrap">
        <input type="password" class="pwa-pass-input" id="pwa-pass-input" placeholder="请输入访问口令" autocomplete="current-password" required />
        <button type="button" class="pwa-pass-toggle" id="pwa-pass-toggle" aria-label="显示或隐藏口令">
          <svg viewBox="0 0 24 24"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
        </button>
      </div>
      <label class="pwa-remember-row">
        <input type="checkbox" id="pwa-remember-chk" checked />
        <span>在此设备记住口令（下次打开免输）</span>
      </label>
      <button type="submit" class="pwa-unlock-btn" id="pwa-unlock-btn">解锁查看报表</button>
      <div class="pwa-lock-err" id="pwa-lock-err"></div>
    </form>
    <div class="pwa-lock-foot">如需修改口令，请在电脑端运行「设置PWA密码.command」并重新发布。</div>
  </div>
</div>

<!-- 离线提示横幅 -->
<div class="pwa-offline-banner" id="pwa-offline-banner">
  <span>当前处于离线模式，正在展示本地缓存的最新经营报告</span>
</div>

<!-- 移动端底部固定导航栏 -->
<nav class="mobile-bottom-nav" id="mobile-bottom-nav" aria-label="移动端主导航">
  <button class="mob-tab active" data-tab="overview">
    <svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>
    <span>总览</span>
  </button>
  <button class="mob-tab" data-tab="pl">
    <svg viewBox="0 0 24 24"><path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 6-7"/><circle cx="20" cy="7" r="1.5"/></svg>
    <span>利润成本</span>
  </button>
  <button class="mob-tab" data-tab="expenses">
    <svg viewBox="0 0 24 24"><path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2"/><rect x="9" y="3" width="6" height="4" rx="1"/><line x1="9" y1="12" x2="15" y2="12"/><line x1="9" y1="16" x2="13" y2="16"/></svg>
    <span>支出明细</span>
  </button>
  <button class="mob-tab" data-tab="platforms">
    <svg viewBox="0 0 24 24"><polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/><polyline points="16 7 22 7 22 13"/></svg>
    <span>平台趋势</span>
  </button>
  <button class="mob-tab" data-tab="reconcile" id="mob-tab-reconcile" style="display:none">
    <svg viewBox="0 0 24 24"><path d="M12 3l7 4v5c0 4.5-3 8-7 9-4-1-7-4.5-7-9V7l7-4z"/><path d="M9 12l2 2 4-4"/></svg>
    <span>核对</span>
  </button>
</nav>

<!-- iOS Safari 添加到主屏幕提示 -->
<div class="pwa-ios-tip" id="pwa-ios-tip">
  <div>点击底部 Safari <strong>分享按钮</strong>，选择 <strong>「添加到主屏幕」</strong>，即可像原生 App 一样随时离线看月报。</div>
  <button class="pwa-ios-close" id="pwa-ios-close" aria-label="关闭提示">×</button>
</div>

<!-- 新版本更新提示 Toast -->
<div class="pwa-toast" id="pwa-update-toast">
  <span>发现新版本经营报告</span>
  <button id="pwa-reload-btn">立即刷新</button>
</div>
"""


_PWA_JS = r"""
const STORAGE_DATA_KEY = "pizza_pwa_cached_raw_v2";
const STORAGE_PASS_KEY = "pizza_pwa_saved_pass_v1";
const STORAGE_STATE_KEY = "pizza_pwa_state_v1";
const STORAGE_IOS_TIP_KEY = "pizza_pwa_ios_tip_dismissed_v1";
let deferredInstallPrompt = null;
let pwaBooted = false;

function b64ToBytes(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

async function decryptEnvelope(env, passcode) {
  if (!window.crypto || !window.crypto.subtle) {
    throw new Error("INSECURE_CONTEXT");
  }
  const enc = new TextEncoder();
  const baseKey = await crypto.subtle.importKey(
    "raw",
    enc.encode(passcode),
    { name: "PBKDF2" },
    false,
    ["deriveKey"]
  );
  const aesKey = await crypto.subtle.deriveKey(
    {
      name: "PBKDF2",
      salt: b64ToBytes(env.salt),
      iterations: env.iter || 200000,
      hash: "SHA-256"
    },
    baseKey,
    { name: "AES-GCM", length: 256 },
    false,
    ["decrypt"]
  );
  const plainBuf = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: b64ToBytes(env.iv) },
    aesKey,
    b64ToBytes(env.ct)
  );
  return JSON.parse(new TextDecoder().decode(plainBuf));
}

function switchTab(tab) {
  currentTab = tab;
  document.querySelectorAll("#nav-tabs .nav-item").forEach(b => {
    b.classList.toggle("active", b.dataset.tab === tab);
  });
  document.querySelectorAll("#mobile-bottom-nav .mob-tab").forEach(b => {
    b.classList.toggle("active", b.dataset.tab === tab);
  });
  document.querySelectorAll(".panel").forEach(p => {
    p.classList.toggle("active", p.id === "panel-" + tab);
  });
  if (DATA && DATA.snapshots[currentKey]) {
    updateHeader(DATA.snapshots[currentKey]);
  }
  savePwaState();
  if (window.innerWidth <= 900) {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
}

function savePwaState() {
  try {
    localStorage.setItem(STORAGE_STATE_KEY, JSON.stringify({
      key: currentKey,
      tab: currentTab,
      latest_month: DATA ? DATA.latest_month : ""
    }));
  } catch (e) {}
}

function loadPwaState(latestMonth) {
  try {
    const raw = localStorage.getItem(STORAGE_STATE_KEY);
    if (!raw) return null;
    const st = JSON.parse(raw);
    if (st.latest_month && st.latest_month !== latestMonth) return null;
    return st;
  } catch (e) {
    return null;
  }
}

function setupPwaUX() {
  document.querySelectorAll("#mobile-bottom-nav .mob-tab").forEach(btn => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  document.querySelectorAll("#nav-tabs .nav-item").forEach(btn => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  if (DATA.reconcile && DATA.reconcile.length) {
    const mRec = document.getElementById("mob-tab-reconcile");
    if (mRec) mRec.style.display = "flex";
  }

  const origSetPeriod = setPeriod;
  setPeriod = function(key) {
    origSetPeriod(key);
    savePwaState();
  };

  // 加密模式下显示「锁定」按钮
  if (DATA_ENCRYPTED) {
    const lockBtn = document.getElementById("btn-pwa-lock");
    if (lockBtn) {
      lockBtn.style.display = "inline-flex";
      lockBtn.addEventListener("click", () => {
        try { localStorage.removeItem(STORAGE_PASS_KEY); } catch (e) {}
        window.location.reload();
      });
    }
  }

  const offlineBanner = document.getElementById("pwa-offline-banner");
  const sfDot = document.querySelector(".sidebar-footer .sf-dot");
  const updateOnlineStatus = () => {
    const online = navigator.onLine;
    if (offlineBanner) offlineBanner.classList.toggle("show", !online);
    if (sfDot) sfDot.style.background = online ? "#27AE60" : "#D97706";
  };
  window.addEventListener("online", updateOnlineStatus);
  window.addEventListener("offline", updateOnlineStatus);
  updateOnlineStatus();

  document.getElementById("footer-txt").textContent =
    `${DATA.store_name} · 报表 Agent 生成于 ${DATA.generated_at} · ${DATA_ENCRYPTED ? "AES-256 加密" : ""} PWA 离线应用版`;

  const installBtn = document.getElementById("btn-pwa-install");
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredInstallPrompt = e;
    if (installBtn) installBtn.style.display = "inline-flex";
  });
  if (installBtn) {
    installBtn.addEventListener("click", async () => {
      if (!deferredInstallPrompt) return;
      deferredInstallPrompt.prompt();
      await deferredInstallPrompt.userChoice;
      deferredInstallPrompt = null;
      installBtn.style.display = "none";
    });
  }
  window.addEventListener("appinstalled", () => {
    if (installBtn) installBtn.style.display = "none";
  });

  const isIOS = /iphone|ipad|ipod/i.test(navigator.userAgent);
  const isStandalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  if (isIOS && !isStandalone) {
    let dismissed = false;
    try { dismissed = localStorage.getItem(STORAGE_IOS_TIP_KEY) === "1"; } catch (e) {}
    const tip = document.getElementById("pwa-ios-tip");
    if (tip && !dismissed) {
      setTimeout(() => tip.classList.add("show"), 1800);
      document.getElementById("pwa-ios-close").addEventListener("click", () => {
        tip.classList.remove("show");
        try { localStorage.setItem(STORAGE_IOS_TIP_KEY, "1"); } catch (e) {}
      });
    }
  }
}

function registerServiceWorker() {
  if (!("serviceWorker" in navigator)) return;
  if (location.protocol !== "https:" && location.hostname !== "localhost" && location.hostname !== "127.0.0.1") {
    return;
  }
  navigator.serviceWorker.register("./sw.js").then((reg) => {
    const showUpdateToast = () => {
      const toast = document.getElementById("pwa-update-toast");
      if (!toast) return;
      toast.classList.add("show");
      document.getElementById("pwa-reload-btn").onclick = () => {
        if (reg.waiting) reg.waiting.postMessage({ type: "SKIP_WAITING" });
        window.location.reload();
      };
    };
    if (reg.waiting && navigator.serviceWorker.controller) {
      showUpdateToast();
    }
    reg.addEventListener("updatefound", () => {
      const sw = reg.installing;
      if (!sw) return;
      sw.addEventListener("statechange", () => {
        if (sw.state === "installed" && navigator.serviceWorker.controller) {
          showUpdateToast();
        }
      });
    });
  }).catch(() => {});
}

function mountDashboard(loaded) {
  if (pwaBooted) return;
  pwaBooted = true;
  DATA = loaded;
  currentKey = DATA.default_key;
  const saved = loadPwaState(DATA.latest_month);
  if (saved && saved.key && DATA.snapshots[saved.key]) {
    currentKey = saved.key;
  }
  init();
  setupPwaUX();
  if (saved && saved.tab && TAB_NAMES[saved.tab]) {
    switchTab(saved.tab);
  }
  const lockEl = document.getElementById("pwa-lock-screen");
  if (lockEl) lockEl.classList.remove("show");
  const loader = document.getElementById("pwa-loading");
  if (loader) {
    loader.classList.add("hide");
    setTimeout(() => loader.remove(), 260);
  }
}

function showLockScreen(env, initialErr) {
  const loader = document.getElementById("pwa-loading");
  if (loader) loader.classList.add("hide");

  const lockEl = document.getElementById("pwa-lock-screen");
  const metaEl = document.getElementById("pwa-lock-meta");
  const errEl = document.getElementById("pwa-lock-err");
  const inputEl = document.getElementById("pwa-pass-input");
  const toggleBtn = document.getElementById("pwa-pass-toggle");
  const rememberChk = document.getElementById("pwa-remember-chk");
  const submitBtn = document.getElementById("pwa-unlock-btn");

  if (env.latest_month) {
    metaEl.textContent = `最新数据：${env.latest_month} · AES-256 加密保护`;
  }
  errEl.textContent = initialErr || "";
  lockEl.classList.add("show");
  setTimeout(() => inputEl.focus(), 100);

  toggleBtn.onclick = () => {
    inputEl.type = inputEl.type === "password" ? "text" : "password";
  };

  document.getElementById("pwa-unlock-form").onsubmit = async (e) => {
    e.preventDefault();
    const code = inputEl.value.trim();
    if (!code) return;
    submitBtn.disabled = true;
    submitBtn.textContent = "正在解密...";
    errEl.textContent = "";
    try {
      const plain = await decryptEnvelope(env, code);
      if (rememberChk.checked) {
        try { localStorage.setItem(STORAGE_PASS_KEY, code); } catch (err) {}
      } else {
        try { localStorage.removeItem(STORAGE_PASS_KEY); } catch (err) {}
      }
      mountDashboard(plain);
    } catch (err) {
      if (err && err.message === "INSECURE_CONTEXT") {
        errEl.textContent = "当前非 HTTPS 环境，浏览器禁止解密，请通过 HTTPS 网址或 localhost 打开。";
      } else {
        errEl.textContent = "口令不正确，请重新输入。";
        inputEl.select();
      }
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "解锁查看报表";
    }
  };
}

async function bootPWA() {
  const loader = document.getElementById("pwa-loading");
  registerServiceWorker();

  if (location.protocol === "file:") {
    loader.innerHTML = `<div class="pwa-err-card">
      <h3>请通过本地服务或 HTTPS 网址打开 PWA</h3>
      <p>浏览器出于安全限制，不允许直接双击本地 HTML 文件加载数据与离线服务。</p>
      <p style="margin-top:8px;">请双击项目目录中的 <strong>「启动PWA预览.command」</strong> 在本机打开，或通过 GitHub Pages 网址访问。</p>
    </div>`;
    return;
  }

  let rawObj = null;
  try {
    const res = await fetch(DATA_FILE, { cache: "no-cache" });
    if (!res.ok) throw new Error("HTTP " + res.status);
    rawObj = await res.json();
    try { localStorage.setItem(STORAGE_DATA_KEY, JSON.stringify(rawObj)); } catch (e) {}
  } catch (err) {
    try {
      const cached = localStorage.getItem(STORAGE_DATA_KEY);
      if (cached) rawObj = JSON.parse(cached);
    } catch (e) {}
  }

  if (!rawObj) {
    loader.innerHTML = `<div class="pwa-err-card">
      <h3>经营数据加载失败</h3>
      <p>未能读取到 <code>${DATA_FILE}</code>，请检查网络连接或重新运行 <code>run.py</code> 生成 PWA 数据。</p>
    </div>`;
    return;
  }

  // 加密模式：尝试使用本机记住的口令自动解锁，否则弹出锁屏
  if (rawObj.encrypted) {
    let savedPass = "";
    try { savedPass = localStorage.getItem(STORAGE_PASS_KEY) || ""; } catch (e) {}
    if (savedPass) {
      try {
        const plain = await decryptEnvelope(rawObj, savedPass);
        mountDashboard(plain);
        return;
      } catch (err) {
        try { localStorage.removeItem(STORAGE_PASS_KEY); } catch (e) {}
        showLockScreen(rawObj, "报表口令已变更，请重新输入新口令。");
        return;
      }
    }
    showLockScreen(rawObj, "");
    return;
  }

  // 明文模式：直接挂载
  if (!rawObj.snapshots) {
    loader.innerHTML = `<div class="pwa-err-card"><h3>数据格式异常</h3></div>`;
    return;
  }
  mountDashboard(rawObj);
}
"""
