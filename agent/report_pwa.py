"""生成标准 PWA（Progressive Web App）经营报告站点。

输出目录结构（默认项目根目录下的 pwa/）：
  pwa/
  ├── index.html              # 移动端 & 桌面端自适应 PWA 主页面
  ├── data.json               # 独立经营数据包（网络优先 + 离线缓存）
  ├── manifest.webmanifest    # Web App Manifest（名称、图标、standalone）
  ├── sw.js                   # Service Worker（应用壳缓存 + 数据离线可用）
  ├── _headers                # Cloudflare Pages / Netlify 缓存策略
  ├── .nojekyll               # GitHub Pages 静态托管标记
  └── icons/
      ├── icon.svg
      ├── icon-192.png
      ├── icon-512.png
      ├── icon-maskable-512.png
      └── apple-touch-icon.png
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from .report_html import _TEMPLATE, build_payload

ASSETS_ICONS_DIR = Path(__file__).parent / "pwa_assets" / "icons"
ICON_FILES = (
    "icon.svg",
    "icon-192.png",
    "icon-512.png",
    "icon-maskable-512.png",
    "apple-touch-icon.png",
)


def build_pwa(
    engine,
    key: str,
    out_dir: Path,
    reconcile_rows=None,
    default_key: str | None = None,
) -> dict:
    """生成完整的静态 PWA 站点，可直接本地预览或部署到任意 HTTPS 托管平台。"""
    payload = build_payload(engine, key, reconcile_rows, default_key)
    data_str = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    version_hash = hashlib.sha256(data_str.encode("utf-8")).hexdigest()[:8]
    cache_version = f"pizza-pwa-{payload['latest_month']}-{version_hash}"

    out_dir.mkdir(parents=True, exist_ok=True)
    icons_dir = out_dir / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)

    # 1. 复制图标资源
    for fname in ICON_FILES:
        src = ASSETS_ICONS_DIR / fname
        if src.exists():
            shutil.copy2(src, icons_dir / fname)

    # 2. 写入独立数据包 data.json
    (out_dir / "data.json").write_text(data_str, encoding="utf-8")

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
    sw_code = _SW_TEMPLATE.replace("__CACHE_VERSION__", cache_version)
    (out_dir / "sw.js").write_text(sw_code, encoding="utf-8")

    # 5. 生成 PWA 增强版 index.html
    init_snap = payload["snapshots"][payload["default_key"]]
    page_title = f"{store_name} · 经营分析报告"
    index_html = _build_pwa_html(page_title, store_name, cache_version)
    (out_dir / "index.html").write_text(index_html, encoding="utf-8")

    # 6. 静态托管辅助配置（Cloudflare Pages / Netlify / GitHub Pages）
    (out_dir / "_headers").write_text(_HEADERS_CONTENT, encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    return init_snap


def _build_pwa_html(page_title: str, store_name: str, cache_version: str) -> str:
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

    # 2) 注入 PWA 移动端原生体验与状态横幅样式
    assert "</style>" in html, "未找到 </style>"
    html = html.replace("</style>", _PWA_CSS + "\n</style>", 1)

    # 3) 在顶部控制栏加入“安装应用”按钮
    print_btn_anchor = '<button class="btn-print" onclick="window.print()">'
    install_btn = (
        '<button class="btn-install" id="btn-pwa-install" style="display:none" title="安装到手机桌面或电脑应用">'
        '<svg viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
        '<polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>'
        '<span>安装应用</span></button>\n            '
    )
    assert print_btn_anchor in html, "未找到打印按钮锚点"
    html = html.replace(print_btn_anchor, install_btn + print_btn_anchor, 1)

    # 4) 在 <body> 末尾注入：加载遮罩、移动端底部 Tab 栏、iOS 安装提示条、更新/离线 Toast
    script_anchor = "<script>\nconst DATA = __DATA_JSON__;\nlet currentKey = DATA.default_key;"
    assert script_anchor in html, "未找到脚本入口锚点"
    html = html.replace(
        script_anchor,
        _PWA_DOM
        + "\n<script>\nlet DATA = null;\nlet currentKey = \"\";\nconst PWA_VERSION = "
        + json.dumps(cache_version)
        + ";",
        1,
    )

    # 5) 将同步 init() 替换为异步加载 data.json 的 bootPWA()
    init_anchor = "\ninit();\n</script>"
    assert init_anchor in html, "未找到 init() 调用"
    html = html.replace(init_anchor, "\n" + _PWA_JS + "\nbootPWA();\n</script>", 1)

    return html


_HEADERS_CONTENT = """/sw.js
  Cache-Control: no-cache, no-store, must-revalidate
/data.json
  Cache-Control: no-cache, must-revalidate
/manifest.webmanifest
  Content-Type: application/manifest+json; charset=utf-8
  Cache-Control: no-cache
"""


_SW_TEMPLATE = r"""/* 至尊比萨经营报告 PWA Service Worker */
const CACHE_NAME = "__CACHE_VERSION__";
const APP_SHELL = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./data.json",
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

  // 1) data.json 与页面导航：网络优先（确保有新月报时第一时间更新，断网秒回缓存）
  if (url.pathname.endsWith("/data.json") || req.mode === "navigate") {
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
  /* ===== PWA 安装按钮、离线状态、移动端底部导航栏 ===== */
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
    .btn-year, .btn-install { height: 38px; padding: 0 11px; font-size: 12.5px; }
    .kpi-card { padding: 9px 11px; }
    .kpi-value { font-size: 18px; }
    .card { padding: 14px 14px; }
    .search-input { width: 100%; margin-left: 0; }
  }

  @media print {
    .mobile-bottom-nav, .pwa-toast, .pwa-ios-tip, .pwa-offline-banner, .btn-install, .pwa-loading {
      display: none !important;
    }
  }
"""


_PWA_DOM = r"""
<!-- PWA 首次加载状态 -->
<div class="pwa-loading" id="pwa-loading">
  <div class="pwa-spinner"></div>
  <div style="font-size:13.5px;color:#4B5563;font-weight:600;">正在加载至尊比萨经营数据...</div>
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
const STORAGE_DATA_KEY = "pizza_pwa_cached_data_v1";
const STORAGE_STATE_KEY = "pizza_pwa_state_v1";
const STORAGE_IOS_TIP_KEY = "pizza_pwa_ios_tip_dismissed_v1";
let deferredInstallPrompt = null;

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
    // 如果发布了新月份报告，则自动切换到最新月份
    if (st.latest_month && st.latest_month !== latestMonth) return null;
    return st;
  } catch (e) {
    return null;
  }
}

function setupPwaUX() {
  // 1. 移动端底部导航栏联动
  document.querySelectorAll("#mobile-bottom-nav .mob-tab").forEach(btn => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  // 让桌面侧边栏也走统一 switchTab（保持状态同步）
  document.querySelectorAll("#nav-tabs .nav-item").forEach(btn => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  if (DATA.reconcile && DATA.reconcile.length) {
    const mRec = document.getElementById("mob-tab-reconcile");
    if (mRec) mRec.style.display = "flex";
  }

  // 2. 监听周期切换并持久化
  const origSetPeriod = setPeriod;
  setPeriod = function(key) {
    origSetPeriod(key);
    savePwaState();
  };

  // 3. 在线/离线状态提示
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

  // 4. 更新页脚文案
  document.getElementById("footer-txt").textContent =
    `${DATA.store_name} · 报表 Agent 生成于 ${DATA.generated_at} · PWA 离线应用版`;

  // 5. Chrome / Edge / Android 安装引导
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

  // 6. iOS Safari 轻量安装提示（仅在未安装且未关闭过时显示）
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

async function bootPWA() {
  const loader = document.getElementById("pwa-loading");

  if (location.protocol === "file:") {
    loader.innerHTML = `<div class="pwa-err-card">
      <h3>请通过本地服务或网址打开 PWA</h3>
      <p>浏览器出于安全限制，不允许直接双击本地 HTML 文件加载 <code>data.json</code> 与离线服务。</p>
      <p style="margin-top:8px;">请双击项目目录中的 <strong>「启动PWA预览.command」</strong> 在本机打开，或将 <code>pwa/</code> 文件夹部署到 Cloudflare Pages / Vercel / GitHub Pages 等 HTTPS 空间后用手机访问安装。</p>
    </div>`;
    return;
  }

  let loaded = null;
  try {
    const res = await fetch("./data.json", { cache: "no-cache" });
    if (!res.ok) throw new Error("HTTP " + res.status);
    loaded = await res.json();
    try { localStorage.setItem(STORAGE_DATA_KEY, JSON.stringify(loaded)); } catch (e) {}
  } catch (err) {
    try {
      const cached = localStorage.getItem(STORAGE_DATA_KEY);
      if (cached) loaded = JSON.parse(cached);
    } catch (e) {}
  }

  if (!loaded || !loaded.snapshots) {
    loader.innerHTML = `<div class="pwa-err-card">
      <h3>经营数据加载失败</h3>
      <p>未能读取到 <code>data.json</code>，请检查网络连接或重新运行 <code>run.py</code> 生成 PWA 数据。</p>
    </div>`;
    return;
  }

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
  registerServiceWorker();

  loader.classList.add("hide");
  setTimeout(() => loader.remove(), 260);
}
"""
