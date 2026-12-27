const CATEGORY_LABELS = {
  RESEARCH_EVAL: "科研评价与工具",
  OA: "OA与开放科学",
  AI: "AI与版权治理",
  INTEGRITY: "学术诚信与治理",
  MA_REORG: "并购与板块重组",
  FINANCIAL: "财报与业绩",
  OTHER: "其他动态",
  SHORT_DRAMA: "短剧与IP转化",
  WEB_FICTION: "网文与数字阅读",
  GAMING: "游戏与版号/IP",
};

const SHORT_DRAMA_GROUP_LABELS = {
  STATE_GROUP: "国有出版集团",
  TRAD_PRESS: "传统出版社",
  PRIVATE_BOOK: "民营头部书业",
  DIGITAL_BENCHMARK: "数字出版标杆",
  GAME_BENCHMARK: "游戏厂商标杆",
};

const VERTICAL_SUB_TO_TRACK = {
  china_drama: "SHORT_DRAMA",
  web_fiction: "WEB_FICTION",
  gaming: "GAMING",
};

const VERTICAL_CONFIG = {
  SHORT_DRAMA: {
    eyebrow: "视听转型专题 · 传统出版社 × 数字出版对照",
    heroTitle: "短剧业务格局",
    heroDesc: "平行追踪国有出版集团、传统出版社、民营头部书业与数字出版短剧标杆，直观对比切入路径、代表短剧与平台渠道、商业化变现、AI 漫剧降本应用及公开财报损益。",
    aiBtn: "生成短剧格局研判",
    aiPrompt: "对比分析中国传统国有出版集团与出版社（广东人民、广西出版、中南、中信、长江、凤凰等）、民营头部书业（磨铁、果麦）与数字出版标杆（中文在线、掌阅、阅文）在微短剧与AI漫剧上的路径差异、买量亏损教训与出版机构可行切入策略",
    matrixTitle: "短剧业务全景对比表",
    searchPlaceholder: "检索出版社、剧名、红果/AI漫剧...",
    streamTitle: "短剧业务动态流",
    scopeLabel: "仅看短剧与IP转化",
    colWorks: "代表短剧 / 项目与渠道",
    colAi: "AI 短剧 / 漫剧应用",
    cardWorksLabel: "代表项目",
    cardAiLabel: "AI 漫剧/短剧",
    kpi: [
      { label: "短剧矩阵追踪主体" },
      { label: "国有出版集团与大社", key: "trad_count", sub: "联合出品 / AI名著 / 文旅孵化" },
      { label: "民营头部书业", key: "private_book_count", sub: "全版权书剧联动 / 短视频破圈" },
      { label: "数字出版短剧标杆", key: "digital_benchmark_count" },
    ],
    groupTabs: [
      { value: "", label: "全部主体" },
      { value: "TRAD_ALL", label: "国有出版集团与大社" },
      { value: "PRIVATE_BOOK", label: "民营头部书业" },
      { value: "DIGITAL_BENCHMARK", label: "数字出版短剧标杆" },
    ],
  },
  WEB_FICTION: {
    eyebrow: "数字阅读与 IP 源头专题 · 出版机构 × 网文平台对照",
    heroTitle: "网文业务格局",
    heroDesc: "平行追踪阅文、番茄、晋江、七猫、中文在线、掌阅等头部网文平台，以及咪咕阅读、国有出版集团与磨铁/果麦在付费订阅、免费广告、纸电出版、AI 翻译出海与 IP 改编上的竞争格局。",
    aiBtn: "生成网文格局研判",
    aiPrompt: "对比分析2025-2026年中国网络文学格局：阅文付费精品与全产业链IP、番茄免费阅读与红果短剧闭环、晋江女频版权代理、七猫免费双轨、咪咕阅读以及传统出版集团（凤凰、中南、浙版、磨铁）在网文与实体出版联动上的差异与AI出海趋势",
    matrixTitle: "网文业务全景对比表",
    searchPlaceholder: "检索平台、出版社、付费/免费/出海...",
    streamTitle: "网文业务动态流",
    scopeLabel: "仅看网文与数字阅读",
    colWorks: "核心平台 / 代表 IP 与渠道",
    colAi: "AI 创作 / 翻译出海应用",
    cardWorksLabel: "平台与IP",
    cardAiLabel: "AI 创作/出海",
    kpi: [
      { label: "网文矩阵追踪主体" },
      { label: "国资与传统出版", key: "trad_count", sub: "运营商阅读 / 网文精品实体化" },
      { label: "民营头部书业", key: "private_book_count", sub: "自有网文源头 / 新媒体爆款" },
      { label: "头部网文平台", key: "digital_benchmark_count" },
    ],
    groupTabs: [
      { value: "", label: "全部主体" },
      { value: "TRAD_ALL", label: "国资与传统出版" },
      { value: "PRIVATE_BOOK", label: "民营头部书业" },
      { value: "DIGITAL_BENCHMARK", label: "头部网文平台" },
    ],
  },
  GAMING: {
    eyebrow: "跨媒介互动娱乐专题 · 出版集团 × 游戏标杆对照",
    heroTitle: "游戏业务格局",
    heroDesc: "横向对照中文传媒（智明星通）、皖新传媒（方块游戏）、凤凰出版、浙版传媒（《黑神话：悟空》出版方）、中信出版与中南传媒等传统出版集团，以及数字出版跨界与腾讯/网易/米哈游/游戏科学等标杆厂商。",
    aiBtn: "生成游戏格局研判",
    aiPrompt: "对比分析中国传统国有出版集团切入游戏产业的四条路径——中文传媒并购出海手游（智明星通）、皖新传媒运营PC单机平台（方块游戏）、浙版传媒担任《黑神话：悟空》版号出版方（不参与流水分成）、中信出版与天闻角川做游戏衍生设定集画集，并与阅文IP授权及腾讯/网易/米哈游/游戏科学对照",
    matrixTitle: "游戏业务全景对比表",
    searchPlaceholder: "检索集团、游戏名、智明星通/方块/黑神话...",
    streamTitle: "游戏业务动态流",
    scopeLabel: "仅看游戏与版号/IP",
    colWorks: "旗下平台 / 代表游戏与发行",
    colAi: "AI 技术与出版 / 研发角色",
    cardWorksLabel: "代表游戏/平台",
    cardAiLabel: "AI 与角色定位",
    kpi: [
      { label: "游戏矩阵追踪主体" },
      { label: "国有出版集团", key: "trad_count", sub: "出海手游 / 单机平台 / 版号 / 设定集" },
      { label: "数字出版跨界", key: "digital_benchmark_count", sub: "网文IP授权 / 海外互动叙事" },
      { label: "游戏厂商标杆", key: "game_benchmark_count" },
    ],
    groupTabs: [
      { value: "", label: "全部主体" },
      { value: "TRAD_ALL", label: "国有出版集团" },
      { value: "DIGITAL_BENCHMARK", label: "数字出版跨界" },
      { value: "GAME_BENCHMARK", label: "游戏厂商标杆" },
    ],
  },
};

const SHORT_DRAMA_STAGE_LABELS = {
  SCALED: "规模化量产",
  PILOT: "联合试点/破冰",
  EXPLORING: "IP孵化/探索",
  WATCHING: "审慎观望",
};

const SECTOR_LABELS = {
  STM: "STM 学术与专业",
  TRADE: "大众出版",
  EDUCATION: "教育出版",
};

const state = {
  publishers: [],
  overview: null,
  currentMainTab: "journals",
  frontierLoading: false,
  canAccessFrontier: false,
  currentPubSub: "radar",
  journalMode: "pub", // pub | comm | live
  savedTab: "papers", // review | papers | network | journals
  zoteroFolders: [],
  zoteroTags: [],
  zoteroFolderFilter: "", // "" = all, "0" = unfiled, or folder id
  zoteroTagFilter: "",
  zoteroQuery: "",
  zoteroNewColor: "#bf462b",
  reviewPreselectIds: null,
  currentDocId: null,
  currentDocMeta: null,
  pubSectorFilter: "",
  pubRegionFilter: "",
  radarMediaFilter: "",
  activeVertical: "SHORT_DRAMA",
  cdGroupFilter: "",
  cdStageFilter: "",
  cdIntelScope: "SHORT_DRAMA",
  cdMediaFilter: "",
  siteTranslateLabel: "本站内置免费翻译",
  charts: { financials: null, categories: null },
  journalCache: {},
  paperCache: {},
  savedJournalIds: new Set(),
  savedPaperIds: new Set(),
  paperSourceFilter: null, // { id, issn, name }
  authMode: "code",
  currentUser: null,
  isAdmin: false,
  lastReviewMarkdown: "",
};

const STAR_ICON_SVG = `<svg class="star-svg" viewBox="0 0 24 24" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M11.48 3.499a.562.562 0 0 1 1.04 0l2.125 5.111a.563.563 0 0 0 .475.345l5.518.442c.499.04.701.663.321.988l-4.204 3.602a.563.563 0 0 0-.182.557l1.285 5.385a.562.562 0 0 1-.84.61l-4.725-2.885a.562.562 0 0 0-.586 0L6.982 20.54a.562.562 0 0 1-.84-.61l1.285-5.386a.562.562 0 0 0-.182-.557l-4.204-3.602a.562.562 0 0 1 .321-.988l5.518-.442a.563.563 0 0 0 .475-.345L11.48 3.5Z"/></svg>`;

function playStarBurst(btn) {
  if (!btn) return;
  btn.classList.remove("star-pop-anim");
  void btn.offsetWidth;
  btn.classList.add("star-pop-anim");
  const colors = ["#eab308", "#bf462b", "#f59e0b", "#fde047", "#e06d4f", "#eab308"];
  const angles = [0, 58, 118, 182, 240, 302];
  angles.forEach((deg, idx) => {
    const dot = document.createElement("span");
    dot.className = "star-spark-dot";
    const rad = (deg * Math.PI) / 180;
    const dist = 16 + (idx % 2) * 5;
    dot.style.setProperty("--tx", `${Math.cos(rad) * dist}px`);
    dot.style.setProperty("--ty", `${Math.sin(rad) * dist}px`);
    dot.style.background = colors[idx % colors.length];
    btn.appendChild(dot);
    setTimeout(() => dot.remove(), 560);
  });
  setTimeout(() => btn.classList.remove("star-pop-anim"), 560);
}

function bumpSavedNavBadge() {
  const navTotal = document.getElementById("nav-saved-total");
  const mobSaved = document.querySelector('.mob-nav-btn[data-mob-tab="saved"]');
  [navTotal, mobSaved].forEach((el) => {
    if (!el) return;
    el.classList.remove("nav-badge-bump");
    void el.offsetWidth;
    el.classList.add("nav-badge-bump");
    setTimeout(() => el.classList.remove("nav-badge-bump"), 480);
  });
}

function showToast(msg, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = `fixed bottom-20 lg:bottom-6 left-4 right-4 lg:left-auto lg:right-6 z-50 px-4 py-3 text-white text-sm shadow-lg lg:max-w-md text-center lg:text-left ${
    isError ? "bg-[#991b1b]" : "bg-[#002147]"
  }`;
  setTimeout(() => el.classList.add("hidden"), 3500);
}

async function api(url, opts = {}) {
  const res = await fetch(url, opts);
  if (!res.ok) {
    let detail = `HTTP ${res.status}${res.statusText ? " " + res.statusText : ""}`;
    try {
      const text = await res.text();
      try {
        const data = JSON.parse(text);
        if (data && data.detail) detail = data.detail;
      } catch {
        if (text && !text.trim().startsWith("<")) detail = `${detail}: ${text.slice(0, 180)}`;
      }
    } catch {}
    throw new Error(detail);
  }
  return res.json();
}

function decodeHtmlEntities(str) {
  return String(str || "")
    .replace(/&#8230;/g, "…")
    .replace(/&#8217;/g, "’")
    .replace(/&#8216;/g, "‘")
    .replace(/&#8220;/g, "“")
    .replace(/&#8221;/g, "”")
    .replace(/&#8211;/g, "–")
    .replace(/&#8212;/g, "—")
    .replace(/&amp;/g, "&")
    .replace(/&nbsp;/g, " ");
}

function esc(str) {
  return decodeHtmlEntities(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function safeHttpUrl(raw) {
  const s = String(raw || "").trim();
  if (!s) return "";
  try {
    const u = new URL(s);
    if (u.protocol !== "http:" && u.protocol !== "https:") return "";
    return u.href;
  } catch {
    return "";
  }
}

function renderSimpleMarkdown(md) {
  let html = esc(md || "");
  html = html.replace(/^#### (.+)$/gm, '<h4 class="text-sm font-bold text-[#1c1917] mt-3 mb-1">$1</h4>');
  html = html.replace(/^### (.+)$/gm, '<h3 class="font-editorial text-base font-bold text-[#1c1917] mt-2 mb-2">$1</h3>');
  html = html.replace(/^> (.+)$/gm, '<blockquote class="border-l-2 border-[#bf462b] bg-stone-100/80 px-3 py-2 text-xs text-stone-700 my-2">$1</blockquote>');
  html = html.replace(/\*\*(.+?)\*\*/g, '<strong class="font-semibold text-[#1c1917]">$1</strong>');
  html = html.replace(/`([^`]+)`/g, '<code class="px-1.5 py-0.5 rounded bg-stone-100 text-[#9c351e] text-xs font-mono">$1</code>');
  html = html.replace(/\n/g, "<br/>");
  return html;
}

// ---------- Main Top Tabs & Publisher Sub-Tabs ----------
window.cacheFrontierPaper = function cacheFrontierPaper(paper) {
  if (!paper || !paper.id) return;
  state.paperCache[paper.id] = paper;
};

window.isUserLoggedIn = function isUserLoggedIn() {
  return !!state.currentUser;
};

window.isFrontierVip = function isFrontierVip() {
  return true;
};

window.openFrontierView = function openFrontierView(view) {
  window.__pendingFrontierView = view;
  switchMainTab("frontier", { skipIntlMount: false });
  switchFrontierRegion("intl");
  if (window.FrontierWorkspace?.switchView) {
    window.__pendingFrontierView = "";
    window.FrontierWorkspace.switchView(view);
  }
};

window.openPublisherCapital = function openPublisherCapital() {
  state.currentPubSub = "publisher_capital";
  switchMainTab("publisher_hub");
};

async function loadPublisherCapital() {
  try {
    if (window.FrontierWorkspace?.mountPublisherEconomics) {
      await window.FrontierWorkspace.mountPublisherEconomics();
      return;
    }
    if (!state.frontierLoading) {
      state.frontierLoading = true;
      const script = document.createElement("script");
      script.src = "/static/frontier.js?v=20261226_pe5";
      script.onload = () => {
        state.frontierLoading = false;
        window.FrontierWorkspace?.mountPublisherEconomics();
      };
      script.onerror = () => {
        state.frontierLoading = false;
        script.remove();
        showToast("出版商资本流动加载失败，请刷新重试", true);
      };
      document.body.appendChild(script);
    }
  } catch {
    showToast("出版商资本流动加载失败，请刷新重试", true);
  }
}

window.openCnFrontierView = function openCnFrontierView(subView) {
  switchMainTab("frontier", { skipIntlMount: true });
  switchFrontierRegion("cn", subView);
};

window.switchFrontierRegion = function switchFrontierRegion(region, cnSubView) {
  const prevRegion = state.frontierRegion;
  const target = region === "cn" ? "cn" : "intl";
  state.frontierRegion = target;
  if (prevRegion && prevRegion !== target) {
    if (target === "cn") window.FrontierWorkspace?.disposeCharts?.();
    else window.CnFrontierWorkspace?.disposeCharts?.();
  }
  if (state.currentMainTab === "frontier" && window.history?.replaceState) {
    const wantHash = target === "cn" ? "#cn-frontier" : "#frontier";
    if (window.location.hash !== wantHash) {
      window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}${wantHash}`);
    }
  }
  document.getElementById("frontier-workspace-intl")?.classList.toggle("hidden", target !== "intl");
  document.getElementById("frontier-workspace-cn")?.classList.toggle("hidden", target !== "cn");
  document.getElementById("frontier-snapshot-label")?.classList.toggle("hidden", target !== "intl");
  document.getElementById("cn-frontier-snapshot-label")?.classList.toggle("hidden", target !== "cn");
  const heading = document.getElementById("frontier-main-heading");
  const desc = document.getElementById("frontier-main-desc");
  if (heading) {
    heading.textContent = target === "cn"
      ? "中国出版学研究工作区"
      : "国际出版学研究工作区";
  }
  if (desc) {
    desc.textContent = target === "cn"
      ? "50 种国内出版、图情与新传期刊，区分完整题录与目录补采，支持跨学科文献检索、学科定位与中外对照。"
      : "16 种国际英语核心与交叉期刊（OpenAlex）+ 10 种日本 J-STAGE 出版/版权/图情/传媒期刊（官方公开 API），支持前沿分析、实时检索与导出。";
  }
  document.querySelectorAll(".frontier-region-btn").forEach((btn) => {
    const on = btn.dataset.frontierRegion === target;
    btn.classList.toggle("bg-[#002147]", on);
    btn.classList.toggle("text-white", on);
    btn.classList.toggle("text-[#374151]", !on);
  });
  if (target === "cn") {
    if (window.CnFrontierWorkspace) {
      window.CnFrontierWorkspace.mount(cnSubView);
    } else if (!state.cnFrontierLoading) {
      state.cnFrontierLoading = true;
      const script = document.createElement("script");
      script.src = "/static/cn_frontier.js?v=20261222_23";
      script.onload = () => {
        state.cnFrontierLoading = false;
        window.CnFrontierWorkspace?.mount(cnSubView);
      };
      script.onerror = () => {
        state.cnFrontierLoading = false;
        script.remove();
        showToast("中国出版学研究工作区脚本加载失败，请刷新重试", true);
      };
      document.body.appendChild(script);
    }
  } else if (window.FrontierWorkspace) {
    window.FrontierWorkspace.mount();
  } else if (!state.frontierLoading) {
    state.frontierLoading = true;
    const script = document.createElement("script");
    script.src = "/static/frontier.js?v=20261226_pe5";
    script.onload = () => {
      state.frontierLoading = false;
      window.FrontierWorkspace?.mount();
    };
    script.onerror = () => {
      state.frontierLoading = false;
      script.remove();
      showToast("出版学前沿工作区加载失败，请刷新重试", true);
    };
    document.body.appendChild(script);
  }
};

let economicModule;
async function openEconomics() {
  try {
    if (!document.getElementById("eco-style")) {
      const sheet = document.createElement("link");
      sheet.id = "eco-style";
      sheet.rel = "stylesheet";
      sheet.href = "/static/economics.css?v=20261224_1";
      document.head.appendChild(sheet);
    }
    economicModule ??= import("/static/economics.js?v=20261224_1");
    (await economicModule).mount(document.getElementById("economics-root"));
  } catch {
    economicModule = null;
    document.getElementById("economics-root").innerHTML = '<button type="button" onclick="location.reload()">加载失败，点击刷新重试</button>';
  }
}

window.switchMainTab = function switchMainTab(tabName, opts = {}) {
  try { document.activeElement?.blur(); } catch {}
  const prevTab = state.currentMainTab;
  if (prevTab === "publisher_hub" && tabName !== prevTab && state.currentPubSub === "publisher_capital") {
    setCapitalUrl(false);
  }
  if (prevTab === "economics" && tabName !== prevTab) {
    const u = new URL(location.href);
    for (const key of ["tab","view","topic","event"]) u.searchParams.delete(key);
    if (u.hash === "#economics") u.hash = "";
    history.replaceState(null, "", u);
  }
  state.currentMainTab = tabName;
  if (prevTab === "saved" && tabName !== "saved") {
    stopNetworkLoop();
  }
  if (prevTab === "frontier" && tabName !== "frontier") {
    window.FrontierWorkspace?.disposeCharts?.();
    window.CnFrontierWorkspace?.disposeCharts?.();
  }
  document.querySelectorAll(".main-panel").forEach((p) => p.classList.add("hidden"));
  const target = document.getElementById(`panel-${tabName}`);
  if (target) target.classList.remove("hidden");

  document.querySelectorAll(".main-nav-btn").forEach((b) => {
    b.classList.toggle("top-nav-active", b.dataset.mainTab === tabName);
  });
  document.querySelectorAll(".mob-nav-btn").forEach((b) => {
    b.classList.toggle("mob-tab-active", b.dataset.mobTab === tabName);
  });
  window.scrollTo({ top: 0, behavior: "instant" });

  if (tabName === "economics") openEconomics();
  if (tabName === "journals") setJournalMode(state.journalMode);
  if (tabName === "papers") {
    if (opts.researchQuery) {
      state.paperSourceFilter = null;
      state.paperPage = 1;
      document.getElementById("p-q").value = opts.researchQuery;
      document.getElementById("p-sort").value = "relevance_score:desc";
    }
    searchGlobalPapers(state.paperPage || 1);
  }
  if (tabName === "publisher_hub") switchPubSub(state.currentPubSub);
  if (tabName === "saved") switchSavedTab(state.savedTab);
  if (tabName === "frontier" && !opts.skipIntlMount && state.frontierRegion !== "cn") {
    if (window.FrontierWorkspace) {
      window.FrontierWorkspace.mount();
    } else if (!state.frontierLoading) {
      state.frontierLoading = true;
      const script = document.createElement("script");
      script.src = "/static/frontier.js?v=20261226_pe5";
      script.onload = () => {
        state.frontierLoading = false;
        window.FrontierWorkspace?.mount();
      };
      script.onerror = () => {
        state.frontierLoading = false;
        showToast("出版学前沿工作区加载失败，请刷新重试", true);
      };
      document.body.appendChild(script);
    }
  } else if (tabName === "frontier" && !opts.skipIntlMount && state.frontierRegion === "cn" && window.CnFrontierWorkspace) {
    window.CnFrontierWorkspace.mount();
  }
};

function setCapitalUrl(active) {
  const url = new URL(location.href);
  if (active) {
    url.searchParams.set("tab", "publisher-capital");
    url.hash = "";
  } else if (url.searchParams.get("tab") === "publisher-capital") {
    url.searchParams.delete("tab");
  } else {
    return;
  }
  history.replaceState(null, "", url);
}

function switchPubSub(subName) {
  setCapitalUrl(subName === "publisher_capital");
  state.currentPubSub = subName;
  document.querySelectorAll(".pub-sub-panel").forEach((p) => p.classList.add("hidden"));
  const verticalTrack = VERTICAL_SUB_TO_TRACK[subName];
  const panel = document.getElementById(verticalTrack ? "pub-sub-china_drama" : `pub-sub-${subName}`);
  if (panel) panel.classList.remove("hidden");

  document.querySelectorAll(".pub-sub-btn").forEach((b) => {
    b.classList.toggle("pub-sub-active", b.dataset.pubSub === subName);
  });

  if (subName === "radar") loadIntelligence();
  if (subName === "publishers") renderPublishers();
  if (subName === "publisher_capital") loadPublisherCapital();
  if (verticalTrack) openVerticalTab(verticalTrack);
  if (subName === "ecosystem") loadEcosystemAndGovernance();
  if (subName === "matrix") loadMatrixAndFinancials();
  if (subName === "pdf") loadDocuments();
  if (subName === "rss") loadRssAndLogs();
}

function switchSavedTab(kind) {
  state.savedTab = kind;
  const active = "sub-tab-active px-3.5 py-1.5 rounded text-xs border";
  const idle = "px-3.5 py-1.5 rounded text-xs border border-stone-300 bg-white text-stone-700 hover:border-stone-500 transition";
  const revActive = "px-3.5 py-1.5 rounded text-xs border border-[#bf462b] bg-[#bf462b] text-white font-semibold transition";
  const revIdle = "px-3.5 py-1.5 rounded text-xs border border-[#bf462b] bg-[#faf0ec] text-[#bf462b] hover:bg-[#bf462b] hover:text-white font-semibold transition";
  document.getElementById("btn-saved-tab-r").className = kind === "review" ? revActive : revIdle;
  document.getElementById("btn-saved-tab-p").className = kind === "papers" ? active : idle;
  document.getElementById("btn-saved-tab-n").className = kind === "network" ? active : idle;
  document.getElementById("btn-saved-tab-j").className = kind === "journals" ? active : idle;

  document.getElementById("saved-journals-grid").classList.toggle("hidden", kind !== "journals");
  document.getElementById("saved-papers-workspace").classList.toggle("hidden", kind !== "papers");
  document.getElementById("saved-network-panel").classList.toggle("hidden", kind !== "network");
  document.getElementById("saved-review-panel").classList.toggle("hidden", kind !== "review");

  if (kind !== "network") stopNetworkLoop();
  if (kind === "journals") loadSavedJournals();
  else if (kind === "papers") loadZoteroLibrary();
  else if (kind === "network") loadCitationNetwork(false);
  else initReviewWorkbench();
}

// ---------- Overview & Publishers ----------
function applyOverviewData(data) {
  state.overview = data;
  const setTxt = (id, v) => {
    const el = document.getElementById(id);
    if (el) el.textContent = v;
  };
  setTxt("kpi-publishers", data.counts.publishers);
  setTxt("kpi-segments", data.counts.segments);
  setTxt("kpi-intel", data.counts.intelligence);
  if (data.counts.curated_journals) {
    setTxt("kpi-curated", data.counts.curated_journals);
    const allOpt = document.querySelector('#j-cat-select option[value="all"]');
    if (allOpt) allOpt.textContent = `目录：全部精选专刊（${data.counts.curated_journals} 种）`;
  }
  if (Array.isArray(data.saved_journal_ids)) {
    state.savedJournalIds = new Set(data.saved_journal_ids);
  }
  if (Array.isArray(data.saved_paper_ids)) {
    state.savedPaperIds = new Set(data.saved_paper_ids);
  }
  const sj = data.counts.saved_journals || 0;
  const sp = data.counts.saved_papers || 0;
  setTxt("saved-j-count", sj);
  setTxt("saved-p-count", sp);
  setTxt("nav-saved-total", sj + sp);
}

async function loadOverview() {
  applyOverviewData(await api("/api/overview"));
}

function applyPublishersData(pubs) {
  state.publishers = pubs;
  const total = state.publishers.length;
  const tabCnt = document.getElementById("pub-tab-count");
  const allCnt = document.getElementById("pub-all-count");
  if (tabCnt) tabCnt.textContent = total;
  if (allCnt) allCnt.textContent = total;
  const optionsHtml = state.publishers
    .map((p) => `<option value="${esc(p.id)}">${esc(p.name)}（${esc(p.name_zh)}）</option>`)
    .join("");
  const fp = document.getElementById("filter-publisher");
  if (fp) fp.innerHTML = `<option value="">全部出版商</option>${optionsHtml}`;
  const cdPubSel = document.getElementById("cd-intel-publisher");
  if (cdPubSel) {
    const prevVal = cdPubSel.value;
    const cnOptions = state.publishers
      .filter((p) => (p.hq_country || "").toLowerCase().includes("china"))
      .map((p) => `<option value="${esc(p.id)}">${esc(p.name_zh || p.name)}</option>`)
      .join("");
    cdPubSel.innerHTML = `<option value="">全部中国出版商</option>${cnOptions}`;
    if (prevVal) cdPubSel.value = prevVal;
  }
  ["in-publisher", "pdf-publisher", "seg-publisher", "fin-publisher"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.innerHTML = optionsHtml;
  });
  const inPub = document.getElementById("in-publisher");
  if (inPub) populateSegmentSelect(inPub.value);
}

async function loadPublishers() {
  applyPublishersData(await api("/api/publishers"));
}

function populateSegmentSelect(publisherId) {
  const pub = state.publishers.find((p) => p.id === publisherId);
  const segSel = document.getElementById("in-segment");
  const segs = pub ? pub.segments : [];
  segSel.innerHTML =
    `<option value="">（不指定具体板块）</option>` +
    segs.map((s) => `<option value="${esc(s.id)}">${esc(s.raw_name)} [${esc(s.standard_category)}]</option>`).join("");
}

// ---------- TAB 1: Journals Directory & OpenAlex Search ----------
const DISCIPLINE_MAP = {
  all: { code: "ALL", label: "全部精选专刊目录" },
  pub: { code: "PUBLISHING", label: "出版学 ESCI / 核心专刊目录" },
  comm: { code: "COMM", label: "新闻传播学 SSCI 核心期刊目录" },
  lis: { code: "LIS", label: "图书情报与档案管理核心期刊" },
  policy_ed: { code: "POLICY_ED", label: "科技政策与高等教育核心期刊" },
  hss: { code: "HSS", label: "人文社科综合与数字人文期刊" },
};
const DISCIPLINE_SHORT = {
  PUBLISHING: "出版学",
  COMM: "新传",
  LIS: "图情档案",
  POLICY_ED: "科技政策与高教",
  HSS: "人文社科",
};
const IF_RANGE_MAP = {
  "8+": { min: 8.0, max: null, label: "2年均引 ≥ 8.0" },
  "5-8": { min: 5.0, max: 8.0, label: "2年均引 5.0–8.0" },
  "2-5": { min: 2.0, max: 5.0, label: "2年均引 2.0–5.0" },
  "1-2": { min: 1.0, max: 2.0, label: "2年均引 1.0–2.0" },
  "0-1": { min: null, max: 1.0, label: "2年均引 < 1.0" },
};
const DIR_SORT_LABELS = {
  "if:desc": "按 2年均引高→低",
  "if:asc": "按 2年均引低→高",
  "h_index:desc": "按 h-index 高→低",
  "name:asc": "按刊名 A–Z",
};

function syncJournalFilterUI(mode) {
  const catSel = document.getElementById("j-cat-select");
  if (catSel && catSel.value !== mode) catSel.value = mode;
  const isLive = mode === "live";
  const idxEl = document.getElementById("j-index-filter");
  const ifEl = document.getElementById("j-if-range");
  const sortEl = document.getElementById("j-dir-sort");
  const resetBtn = document.getElementById("btn-j-filter-reset");
  if (idxEl) idxEl.classList.toggle("hidden", isLive);
  if (ifEl) {
    ifEl.classList.toggle("col-span-2", isLive);
    ifEl.classList.toggle("sm:col-span-1", isLive);
  }
  if (sortEl) {
    const nameOpt = sortEl.querySelector('option[value="name:asc"]');
    if (nameOpt) nameOpt.disabled = isLive;
    if (isLive && sortEl.value === "name:asc") sortEl.value = "default";
  }
  if (resetBtn) {
    const hasFilter =
      (!isLive && idxEl && idxEl.value) ||
      (ifEl && ifEl.value) ||
      (sortEl && sortEl.value !== "default");
    resetBtn.classList.toggle("hidden", !hasFilter);
  }
}

window.resetJournalFilters = () => {
  const idxEl = document.getElementById("j-index-filter");
  const ifEl = document.getElementById("j-if-range");
  const sortEl = document.getElementById("j-dir-sort");
  if (idxEl) idxEl.value = "";
  if (ifEl) ifEl.value = "";
  if (sortEl) sortEl.value = "default";
  setJournalMode(state.journalMode || "pub");
};

function setJournalMode(mode) {
  state.journalMode = mode;
  syncJournalFilterUI(mode);

  if (DISCIPLINE_MAP[mode]) {
    loadCuratedJournals(DISCIPLINE_MAP[mode].code, DISCIPLINE_MAP[mode].label);
  } else {
    searchGlobalJournals();
  }
}

async function loadCuratedJournals(discipline, label) {
  const indexType = document.getElementById("j-index-filter")?.value || "";
  const ifKey = document.getElementById("j-if-range")?.value || "";
  const dirSort = document.getElementById("j-dir-sort")?.value || "default";
  const params = new URLSearchParams();
  if (discipline && discipline !== "ALL") params.set("discipline", discipline);
  if (indexType) params.set("index_type", indexType);
  const range = IF_RANGE_MAP[ifKey];
  if (range) {
    if (range.min !== null) params.set("min_if", String(range.min));
    if (range.max !== null) params.set("max_if", String(range.max));
  }
  if (dirSort && dirSort !== "default") params.set("sort", dirSort);
  const qs = params.toString();
  const rows = await api(`/api/journals/curated${qs ? `?${qs}` : ""}`);
  renderCuratedJournalRows(rows, label);
}

function renderCuratedJournalRows(rows, label) {
  const indexType = document.getElementById("j-index-filter")?.value || "";
  const ifKey = document.getElementById("j-if-range")?.value || "";
  const dirSort = document.getElementById("j-dir-sort")?.value || "default";
  const hints = [];
  if (indexType) hints.push(`仅 ${indexType}`);
  if (IF_RANGE_MAP[ifKey]) hints.push(IF_RANGE_MAP[ifKey].label);
  if (DIR_SORT_LABELS[dirSort]) hints.push(DIR_SORT_LABELS[dirSort]);
  const hintSuffix = hints.length ? `（${hints.join(" · ")}）` : "";
  document.getElementById("journal-results-meta").textContent = `${label} · 共 ${rows.length} 种${hintSuffix}`;

  const grid = document.getElementById("journal-results-grid");
  if (!rows.length) {
    grid.innerHTML = `
      <div class="lg:col-span-2 bg-white border border-[#e5e2dc] rounded p-10 text-center space-y-3">
        <div class="text-stone-500 text-sm">当前学科与筛选条件下暂无匹配的精选期刊。</div>
        <button type="button" onclick="resetJournalFilters()" class="px-3.5 py-1.5 rounded text-xs font-medium border border-[#e6c8ba] bg-[#faf6f2] text-[#bf462b] hover:bg-[#f4e8e1] transition">
          重置筛选条件
        </button>
      </div>`;
    return;
  }

  const showDisciplineBadge = state.journalMode === "all";
  grid.innerHTML = rows
    .map((j) => {
      const idxClass =
        j.index_type === "ESCI"
          ? "tag-esci"
          : j.index_type === "AHCI" || j.index_type === "DOAJ"
            ? "tag-oa"
            : "tag-ssci";
      const discBadge =
        showDisciplineBadge && j.discipline && DISCIPLINE_SHORT[j.discipline]
          ? `<span class="px-1.5 py-0.5 rounded bg-stone-100 border border-stone-200 text-stone-600 text-[10px]">${esc(DISCIPLINE_SHORT[j.discipline])}</span>`
          : "";
      const cols = (j.columns_info || "")
        .split("|")
        .map((c) => c.trim())
        .filter(Boolean);
      const columnsHtml = cols.length
        ? `
          <div class="mt-3 pt-2.5 border-t border-dashed border-stone-200">
            <div class="text-[11px] font-semibold text-stone-500 mb-1.5">常设专栏与核心板块</div>
            <div class="flex flex-wrap gap-1.5">
              ${cols
                .map(
                  (col) =>
                    `<button type="button" data-app-act="journal-col" data-issn="${esc(j.issn)}" data-name="${esc(j.name)}" data-col="${esc(col)}" class="px-2 py-0.5 rounded bg-[#f8f7f4] hover:bg-[#faf0ec] border border-stone-200 hover:border-[#bf462b] text-stone-700 hover:text-[#bf462b] text-[11px] transition">${esc(col)}</button>`
                )
                .join("")}
            </div>
          </div>
        `
        : "";
      const jcrBadge = j.jcr_if
        ? `<span class="px-1.5 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 text-[10px] font-medium" title="已核验 Clarivate JCR (${esc(j.jcr_year || "")})">JCR IF ${esc(j.jcr_if)}${j.jcr_quartile ? ` · ${esc(j.jcr_quartile)}` : ""}</span>`
        : "";

      return `
        <article class="bg-white border border-[#e5e2dc] hover:border-stone-400 rounded p-5 transition flex flex-col justify-between">
          <div>
            <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-1 text-xs">
              <div class="flex flex-wrap items-center gap-1.5">
                <span class="px-2 py-0.5 rounded font-semibold text-[11px] ${idxClass}">${esc(j.index_type)}</span>
                ${discBadge}
                ${jcrBadge}
                <span class="font-mono text-stone-500">ISSN ${esc(j.issn || "-")}</span>
              </div>
              <span class="text-stone-500 truncate">${esc(j.publisher)}</span>
            </div>
            <div class="flex items-start justify-between gap-4 mt-2">
              <div class="min-w-0">
                <h3 class="font-editorial text-lg font-bold text-[#1c1917] leading-snug">${esc(j.name)}</h3>
                ${j.name_zh ? `<div class="text-xs text-[#bf462b] font-medium mt-0.5">${esc(j.name_zh)}</div>` : ""}
                ${j.note ? `<p class="text-xs text-stone-600 mt-2 leading-relaxed">${esc(j.note)}</p>` : ""}
              </div>
              ${
                j.impact_factor
                  ? `<div class="text-right shrink-0 pl-3 border-l border-stone-200 min-w-[88px]" title="OpenAlex 开放图谱 2 年篇均被引（非 Clarivate JCR 影响因子）">
                       <div class="text-[10px] text-stone-400 tracking-wide">OpenAlex 2年均引</div>
                       <div class="font-editorial text-2xl font-bold text-[#bf462b] leading-tight mt-0.5">${esc(j.impact_factor)}</div>
                       ${j.h_index ? `<div class="text-[10px] text-stone-400 mt-0.5">h-index ${j.h_index}</div>` : ""}
                     </div>`
                  : ""
              }
            </div>
            ${columnsHtml}
          </div>

          <div class="mt-4 pt-3 border-t border-stone-100 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div class="flex flex-wrap items-center gap-2">
              <button type="button" data-app-act="journal-issn" data-issn="${esc(j.issn)}" data-name="${esc(j.name)}" class="px-3 py-1.5 rounded bg-[#1c1917] hover:bg-stone-800 text-white font-medium">
                查看最新论文
              </button>
              <button type="button" data-app-act="journal-qsearch" data-name="${esc(j.name)}" class="px-3 py-1.5 rounded border border-stone-300 bg-white hover:border-[#1c1917] text-stone-700 font-medium">
                查询 APC 与被引指标
              </button>
            </div>
            ${safeHttpUrl(j.mjl_url) ? `<a href="${esc(safeHttpUrl(j.mjl_url))}" target="_blank" rel="noopener" class="text-[11px] text-stone-400 hover:text-[#bf462b] hover:underline" title="前往 Clarivate Master Journal List 核验收录状态">MJL 核验</a>` : ""}
          </div>
        </article>
      `;
    })
    .join("");
}

window.openJournalColumnPapers = (issn, journalName, columnName) => {
  state.paperSourceFilter = { id: "", issn: issn, name: `${journalName} · ${columnName}` };
  document.getElementById("p-q").value = "";
  const ps = document.getElementById("p-sort");
  if (ps && ps.value === "relevance_score:desc") ps.value = "publication_date:desc";
  switchMainTab("papers");
};

function renderOpenAlexJournalCards(journals, targetId, isSavedView = false) {
  const grid = document.getElementById(targetId);
  if (!journals.length) {
    grid.innerHTML = `<div class="lg:col-span-2 bg-white border border-[#e5e2dc] rounded p-10 text-center text-stone-400 text-sm">${
      isSavedView ? "尚未收藏任何期刊，可在全球检索结果中点击「收藏期刊」。" : "未检索到匹配期刊，请尝试输入英文刊名或 ISSN。"
    }</div>`;
    return;
  }

  grid.innerHTML = journals
    .map((j) => {
      state.journalCache[j.id] = j;
      const apcText =
        j.apc_display ||
        (j.apc_usd !== null && j.apc_usd !== undefined
          ? j.apc_usd === 0
            ? "免 APC（钻石 OA）"
            : `约 USD ${Number(j.apc_usd).toLocaleString()}`
          : "未公开 / 混合");
      const apcColorClass =
        j.apc_status === "conflict"
          ? "text-amber-700 font-bold"
          : j.apc_status === "diamond_oa" || j.apc_usd === 0
            ? "text-emerald-700 font-semibold"
            : "text-[#9c351e] font-semibold";
      const matchBadge =
        !isSavedView && j.match_label && j.match_type !== "browse"
          ? `<span class="px-2 py-0.5 rounded text-[10px] font-medium ${
              j.match_type === "exact_issn" || j.match_type === "exact_title"
                ? "bg-[#1c1917] text-white"
                : "bg-stone-100 text-stone-600"
            }">${esc(j.match_label)}</span>`
          : "";
      const topics = (j.topics || [])
        .map((t) => `<span class="px-2 py-0.5 rounded tag-muted text-[11px]">${esc(t)}</span>`)
        .join("");

      return `
        <article class="bg-white border border-[#e5e2dc] hover:border-stone-400 rounded p-5 transition flex flex-col justify-between">
          <div>
            <div class="flex items-start justify-between gap-3">
              <div class="min-w-0">
                <div class="flex flex-wrap items-center gap-1.5 text-[11px]">
                  ${matchBadge}
                  ${j.is_oa ? '<span class="px-2 py-0.5 rounded tag-oa font-semibold">开放获取 OA</span>' : '<span class="px-2 py-0.5 rounded tag-muted">订阅 / 混合</span>'}
                  ${j.is_in_doaj ? '<span class="px-2 py-0.5 rounded tag-ssci font-semibold">DOAJ 收录</span>' : ""}
                  ${j.issn_l ? `<span class="font-mono text-stone-500">ISSN ${esc(j.issn_l)}</span>` : ""}
                  ${j.country_code ? `<span class="text-stone-400">· ${esc(j.country_code)}</span>` : ""}
                </div>
                <h3 class="font-editorial text-lg font-bold text-[#1c1917] mt-1.5 leading-snug">${esc(j.name)}</h3>
                <div class="text-xs text-stone-500 mt-0.5">出版机构：<span class="text-stone-800 font-medium">${esc(j.publisher || "未标明")}</span></div>
              </div>
              <div class="text-right shrink-0 pl-3 border-l border-stone-200" title="OpenAlex 开放图谱 2 年篇均被引（非 Clarivate JCR 影响因子）">
                <div class="text-[10px] text-stone-400 tracking-wide">OpenAlex 2年均引</div>
                <div class="font-editorial text-2xl font-bold text-[#bf462b]">${Number(j.two_yr_mean_citedness || 0).toFixed(2)}</div>
              </div>
            </div>

            <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 mt-4 py-2.5 px-3 bg-[#f8f7f4] border border-stone-200/70 rounded text-center">
              <div>
                <div class="text-[10px] text-stone-500">h-index</div>
                <div class="text-sm font-bold text-[#1c1917]">${j.h_index || 0}</div>
              </div>
              <div>
                <div class="text-[10px] text-stone-500">累计发文量</div>
                <div class="text-sm font-bold text-[#1c1917]">${Number(j.works_count || 0).toLocaleString()}</div>
              </div>
              <div>
                <div class="text-[10px] text-stone-500">总被引频次</div>
                <div class="text-sm font-bold text-[#1c1917]">${Number(j.cited_by_count || 0).toLocaleString()}</div>
              </div>
              <div title="${esc(j.apc_note || "以期刊官网最新公布为准")}">
                <div class="text-[10px] text-stone-500">APC 费用</div>
                <div class="text-[11px] leading-snug ${apcColorClass} mt-0.5">${esc(apcText)}</div>
              </div>
            </div>
            ${j.apc_note ? `<div class="text-[11px] ${j.apc_status === "conflict" ? "text-amber-700" : "text-stone-400"} mt-1.5">${esc(j.apc_note)}${safeHttpUrl(j.apc_official_url) ? ` · <a href="${esc(safeHttpUrl(j.apc_official_url))}" target="_blank" rel="noopener" class="underline text-[#bf462b]">官网 APC 页</a>` : ""}</div>` : ""}

            ${topics ? `<div class="flex flex-wrap gap-1.5 mt-3">${topics}</div>` : ""}
            <div id="j-zh-${esc(j.id)}" class="hidden mt-3 p-3 rounded bg-[#f4f7fb] border border-slate-200 text-xs"></div>
          </div>

          <div class="mt-4 pt-3 border-t border-stone-100 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div class="flex flex-wrap items-center gap-2">
              <button type="button" data-app-act="journal-papers" data-id="${esc(j.id)}" data-name="${esc(j.name)}" class="px-3 py-1.5 rounded bg-[#1c1917] hover:bg-stone-800 text-white font-medium">
                查看该刊最新论文
              </button>
              <button type="button" data-app-act="journal-tr" data-id="${esc(j.id)}" class="px-2.5 py-1.5 rounded border border-stone-300 bg-white hover:border-[#1b2a4a] hover:text-[#1b2a4a] text-stone-700">中文翻译</button>
              ${safeHttpUrl(j.homepage_url) ? `<a href="${esc(safeHttpUrl(j.homepage_url))}" target="_blank" rel="noopener" class="px-2.5 py-1.5 rounded border border-stone-300 text-stone-600 hover:border-[#1c1917]">期刊官网</a>` : ""}
              ${safeHttpUrl(j.mjl_url) ? `<a href="${esc(safeHttpUrl(j.mjl_url))}" target="_blank" rel="noopener" class="text-[11px] text-stone-400 hover:text-[#bf462b] hover:underline">MJL 核验</a>` : ""}
            </div>
            ${
              isSavedView
                ? `<button onclick="removeSavedJournal('${esc(j.id)}')" class="px-2.5 py-1.5 rounded border border-stone-300 text-[#9c351e] hover:bg-stone-50">移出收藏</button>`
                : `<button type="button" data-journal-save-id="${esc(j.id)}" onclick="saveJournal('${esc(j.id)}', this)" class="btn-save-star ${state.savedJournalIds.has(j.id) ? "is-saved" : ""} px-2.5 py-1.5 rounded border border-stone-300 text-stone-700 hover:border-[#eab308] hover:text-[#92400e]">${STAR_ICON_SVG}<span class="save-label">${state.savedJournalIds.has(j.id) ? "已收藏" : "收藏期刊"}</span></button>`
            }
          </div>
        </article>
      `;
    })
    .join("");
}

async function searchGlobalJournals() {
  const q = document.getElementById("j-q").value.trim();
  const heroSort = document.getElementById("j-sort").value;
  const dirSort = document.getElementById("j-dir-sort")?.value || "default";
  const sortMap = {
    "if:desc": "summary_stats.2yr_mean_citedness:desc",
    "if:asc": "summary_stats.2yr_mean_citedness:asc",
    "h_index:desc": "summary_stats.h_index:desc",
  };
  const sort = sortMap[dirSort] || heroSort;
  const oa = document.getElementById("j-oa").checked;
  const doaj = document.getElementById("j-doaj").checked;
  const ifKey = document.getElementById("j-if-range")?.value || "";
  const range = IF_RANGE_MAP[ifKey];
  const meta = document.getElementById("journal-results-meta");
  const grid = document.getElementById("journal-results-grid");
  meta.textContent = "正在检索 OpenAlex 全球期刊索引...";
  grid.innerHTML = `<div class="lg:col-span-2 py-12 text-center text-stone-500 text-sm">正在连接 OpenAlex 开放学术图谱...</div>`;
  try {
    const params = new URLSearchParams({ q, sort, oa_only: String(oa), doaj_only: String(doaj), per_page: "16" });
    if (range) {
      if (range.min !== null) params.set("min_if", String(range.min));
      if (range.max !== null) params.set("max_if", String(range.max));
    }
    const data = await api(`/api/journals/search?${params.toString()}`);
    const hints = [];
    if (range) hints.push(range.label);
    if (DIR_SORT_LABELS[dirSort]) hints.push(DIR_SORT_LABELS[dirSort]);
    const hintSuffix = hints.length ? `（${hints.join(" · ")}）` : "";
    meta.textContent = `共匹配 ${Number(data.total || 0).toLocaleString()} 种期刊，当前显示前 ${data.results.length} 条${hintSuffix}`;
    renderOpenAlexJournalCards(data.results, "journal-results-grid", false);
  } catch (err) {
    meta.textContent = "";
    grid.innerHTML = `<div class="lg:col-span-2 p-5 rounded bg-red-50 border border-red-200 text-red-800 text-sm">${esc(err.message)}</div>`;
  }
}

window.quickJournalSearch = (term) => {
  document.getElementById("j-q").value = term;
  const ifEl = document.getElementById("j-if-range");
  const sortEl = document.getElementById("j-dir-sort");
  if (ifEl) ifEl.value = "";
  if (sortEl) sortEl.value = "default";
  setJournalMode("live");
};

window.saveJournal = async (id, btn) => {
  if (!requireLoginForLibrary("收藏期刊")) return;
  const j = state.journalCache[id];
  if (!j) return;
  const alreadySaved = state.savedJournalIds.has(id);
  const labelEl = btn && btn.querySelector(".save-label");
  if (alreadySaved) {
    state.savedJournalIds.delete(id);
    if (btn) btn.classList.remove("is-saved");
    if (labelEl) labelEl.textContent = "收藏期刊";
    try {
      await api(`/api/journals/saved/${encodeURIComponent(id)}`, { method: "DELETE" });
      showToast(`已取消收藏：${j.name}`);
      loadOverview();
    } catch (err) {
      state.savedJournalIds.add(id);
      if (btn) btn.classList.add("is-saved");
      if (labelEl) labelEl.textContent = "已收藏";
      showToast(err.message || "操作失败", true);
    }
    return;
  }
  state.savedJournalIds.add(id);
  if (btn) {
    btn.classList.add("is-saved");
    if (labelEl) labelEl.textContent = "已收藏";
    playStarBurst(btn);
  }
  bumpSavedNavBadge();
  try {
    await api("/api/journals/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(j),
    });
    showToast(`已收藏期刊：${j.name}`);
    loadOverview();
  } catch (err) {
    state.savedJournalIds.delete(id);
    if (btn) btn.classList.remove("is-saved");
    if (labelEl) labelEl.textContent = "收藏期刊";
    showToast(err.message || "收藏失败", true);
  }
};

window.removeSavedJournal = async (id) => {
  await api(`/api/journals/saved/${encodeURIComponent(id)}`, { method: "DELETE" });
  state.savedJournalIds.delete(id);
  showToast("已移出收藏");
  await Promise.all([loadSavedJournals(), loadOverview()]);
};

window.openJournalPapers = (sourceId, sourceName) => {
  state.paperSourceFilter = { id: sourceId, issn: "", name: sourceName };
  document.getElementById("p-q").value = "";
  const ps = document.getElementById("p-sort");
  if (ps && ps.value === "relevance_score:desc") ps.value = "publication_date:desc";
  switchMainTab("papers");
};

window.openJournalPapersByIssn = (issn, name) => {
  state.paperSourceFilter = { id: "", issn: issn, name: name };
  document.getElementById("p-q").value = "";
  const ps = document.getElementById("p-sort");
  if (ps && ps.value === "relevance_score:desc") ps.value = "publication_date:desc";
  switchMainTab("papers");
};

// ---------- TAB 2: Papers Search, Translate & Structure Breakdown ----------
function renderPaperList(papers, targetId, isSavedView = false) {
  const list = document.getElementById(targetId);
  if (!papers.length) {
    list.innerHTML = `<div class="bg-white border border-[#e5e2dc] rounded p-10 text-center text-stone-400 text-sm">${
      isSavedView ? "尚未收藏任何论文。" : "未检索到匹配论文，请放宽年份或调整检索词。"
    }</div>`;
    return;
  }

  list.innerHTML = papers
    .map((p) => {
      state.paperCache[p.id] = p;
      const oaBadge = p.is_oa
        ? `<span class="px-2 py-0.5 rounded tag-oa font-medium text-[11px]">OA · ${esc(p.oa_status || "open")}</span>`
        : `<span class="px-2 py-0.5 rounded tag-muted text-[11px]">订阅</span>`;
      const typeBadge = p.work_type_zh
        ? `<span class="px-2 py-0.5 rounded bg-stone-100 border border-stone-200 text-stone-600 text-[11px]">${esc(p.work_type_zh)}</span>`
        : "";
      const isNonJournalSrc = p.source_type && p.source_type !== "journal";
      const srcLabel = p.source_name || p.journal_name || "学术出版源";
      const srcHtml = isNonJournalSrc
        ? `<span class="text-stone-500 text-[11px]">[${esc(p.source_type_zh || p.source_type)}]</span> <span class="font-semibold text-stone-700">${esc(srcLabel)}</span>`
        : `<span class="font-semibold text-[#1b2a4a]">${esc(srcLabel)}</span>`;
      const primaryLink = safeHttpUrl(p.oa_url || p.landing_page_url || p.doi_url || p.doi || "");
      const absPreview = p.abstract ? (p.abstract.length > 380 ? p.abstract.slice(0, 380) + "..." : p.abstract) : "";
      const linkBits = [];
      const oaHref = safeHttpUrl(p.oa_url);
      const pdfHref = safeHttpUrl(p.pdf_url);
      const doiHref = safeHttpUrl(p.doi_url || p.doi);
      if (oaHref) linkBits.push(`<a href="${esc(oaHref)}" target="_blank" rel="noopener" class="text-emerald-700 font-medium hover:underline">OA 全文</a>`);
      if (pdfHref && pdfHref !== oaHref) linkBits.push(`<a href="${esc(pdfHref)}" target="_blank" rel="noopener" class="text-[#bf462b] font-medium hover:underline">PDF</a>`);
      if (doiHref) linkBits.push(`<a href="${esc(doiHref)}" target="_blank" rel="noopener" class="text-stone-400 hover:text-[#1c1917] font-mono break-all">DOI: ${esc(p.doi)}</a>`);
      return `
        <article class="bg-white border border-[#e5e2dc] hover:border-stone-400 rounded p-4 sm:p-5 transition">
          <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div class="flex flex-wrap items-center gap-1.5">
              ${oaBadge}
              ${typeBadge}
              ${srcHtml}
              ${p.publisher_name ? `<span class="text-stone-400">· ${esc(p.publisher_name)}</span>` : ""}
              <span class="text-stone-400 font-mono">${esc(p.publication_date || p.publication_year || "")}</span>
            </div>
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="px-2 py-0.5 rounded bg-stone-100 text-stone-700 font-medium">被引 ${p.cited_by_count || 0}</span>
              <button onclick="analyzePaperCard('${esc(p.id)}', 'translate')" class="px-2.5 py-1 rounded border border-stone-300 bg-white hover:border-[#1b2a4a] hover:text-[#1b2a4a] text-stone-700">中文翻译</button>
              <button onclick="analyzePaperCard('${esc(p.id)}', 'struct')" class="px-2.5 py-1 rounded border border-stone-300 bg-white hover:border-[#bf462b] hover:text-[#bf462b] text-stone-700">主题 / 内容 / 方法</button>
              ${
                isSavedView
                  ? `<button onclick="removeSavedPaper('${esc(p.id)}')" class="px-2.5 py-1 rounded border border-stone-300 text-[#9c351e]">移出收藏</button>`
                  : `<button type="button" data-paper-save-id="${esc(p.id)}" onclick="savePaper('${esc(p.id)}', this)" class="btn-save-star ${state.savedPaperIds.has(p.id) ? "is-saved" : ""} px-2.5 py-1 rounded border border-stone-300 text-stone-700 hover:border-[#eab308] hover:text-[#92400e]">${STAR_ICON_SVG}<span class="save-label">${state.savedPaperIds.has(p.id) ? "已收藏" : "收藏"}</span></button>`
              }
            </div>
          </div>

          <h3 class="font-editorial text-base sm:text-lg font-bold text-[#1c1917] mt-2 leading-snug">
            ${primaryLink ? `<a href="${esc(primaryLink)}" target="_blank" rel="noopener" class="hover:text-[#bf462b] hover:underline">${esc(p.title)}</a>` : esc(p.title)}
          </h3>
          ${p.authors ? `<div class="text-xs text-stone-500 mt-1">作者：${esc(p.authors)}</div>` : ""}
          ${absPreview ? `<p class="text-xs text-stone-600 mt-2.5 leading-relaxed bg-[#f8f7f4] p-3 rounded border-l-2 border-stone-300">${esc(absPreview)}</p>` : ""}
          <div id="paper-zh-${esc(p.id)}" class="hidden mt-2.5 p-3.5 rounded bg-[#f4f7fb] border border-slate-200 text-xs space-y-1.5"></div>
          <div id="paper-struct-${esc(p.id)}" class="hidden mt-2.5 p-3.5 rounded bg-[#faf6f2] border border-[#ebd7cc] text-xs space-y-2"></div>
          ${linkBits.length ? `<div class="flex flex-wrap items-center gap-3 text-[11px] mt-2">${linkBits.join('<span class="text-stone-300">|</span>')}</div>` : ""}
          ${isSavedView ? renderZoteroPaperBar(p) : ""}
        </article>
      `;
    })
    .join("");
}

async function searchGlobalPapers(page = 1, opts = {}) {
  const targetPage = Math.max(1, Number(page) || 1);
  state.paperPage = targetPage;
  const perPage = 16;
  const q = document.getElementById("p-q").value.trim();
  const workType = document.getElementById("p-type") ? document.getElementById("p-type").value : "";
  const year = document.getElementById("p-year").value;
  const sort = document.getElementById("p-sort").value;
  const oa = document.getElementById("p-oa").checked;
  const translateToEn = !!document.getElementById("p-zh-en")?.checked;
  const pill = document.getElementById("paper-source-filter-pill");
  const hintBox = document.getElementById("paper-query-hint");
  const meta = document.getElementById("paper-results-meta");
  const list = document.getElementById("paper-results-list");
  const pager = document.getElementById("paper-results-pager");

  if (state.paperSourceFilter) {
    pill.classList.remove("hidden");
    pill.innerHTML = `<span class="px-3 py-1 rounded bg-[#1b2a4a] text-white font-medium">当前限定期刊：${esc(state.paperSourceFilter.name)}</span>
      <button onclick="clearPaperSourceFilter()" class="text-stone-500 hover:text-[#bf462b] underline">清除限定</button>`;
  } else {
    pill.classList.add("hidden");
  }
  if (hintBox) {
    hintBox.classList.add("hidden");
    hintBox.innerHTML = "";
  }
  if (pager) pager.innerHTML = "";

  meta.textContent = translateToEn && /[\u4e00-\u9fff]/.test(q)
    ? "正在将中文检索词转为英文并检索 OpenAlex 全球文献库..."
    : "正在精准检索 OpenAlex 全球文献库（标题与摘要）...";
  list.innerHTML = `<div class="py-12 text-center text-stone-500 text-sm">正在加载第 ${targetPage} 页文献记录...</div>`;

  try {
    const params = new URLSearchParams({
      q,
      sort,
      oa_only: String(oa),
      translate_to_en: String(translateToEn),
      page: String(targetPage),
      per_page: String(perPage),
    });
    if (workType) params.set("work_type", workType);
    if (year) params.set("year_from", year);
    if (state.paperSourceFilter) {
      if (state.paperSourceFilter.id) params.set("source_id", state.paperSourceFilter.id);
      if (state.paperSourceFilter.issn) params.set("issn", state.paperSourceFilter.issn);
    }
    const data = await api(`/api/papers/search?${params.toString()}`);
    const qm = data.query_meta || {};

    if (hintBox && qm.query_mode === "zh_exact") {
      const enQ = qm.suggested_en_query || "";
      hintBox.classList.remove("hidden");
      hintBox.innerHTML = `
        <div class="bg-[#faf6f2] border border-[#e6c8ba] rounded px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div class="text-stone-700 leading-relaxed min-w-0">
            <span class="font-semibold text-[#bf462b]">中文标题/摘要精准检索</span>${qm.relaxed_fallback ? "（已自动放宽短语匹配）" : ""}
            · 国际开放库中文收录有限${enQ ? `，推荐用对应英文词 <code class="px-1.5 py-0.5 rounded bg-white border border-stone-200 font-mono text-[#1c1917]">${esc(enQ)}</code> 搜全球顶刊` : ""}
          </div>
          <div class="flex flex-wrap items-center gap-1.5 shrink-0">
            ${year ? `<button type="button" onclick="relaxPaperYearFilter()" class="px-2.5 py-1 rounded border border-stone-300 bg-white hover:border-[#1c1917] text-stone-700 transition">不限年份</button>` : ""}
            ${enQ ? `<button type="button" onclick="togglePaperCrossEn(true)" class="px-3 py-1 rounded bg-[#1c1917] hover:bg-[#bf462b] text-white font-medium transition">改搜全球英文文献 →</button>` : ""}
          </div>
        </div>`;
    } else if (hintBox && qm.query_mode === "cross_en") {
      hintBox.classList.remove("hidden");
      hintBox.innerHTML = `
        <div class="bg-[#f4f7fb] border border-[#cbd5e1] rounded px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div class="text-stone-700 leading-relaxed min-w-0">
            <span class="font-semibold text-[#1b2a4a]">已开启中译英跨语种检索</span>
            · 中文「${esc(qm.original_query || q)}」→ 英文检索词 <code class="px-1.5 py-0.5 rounded bg-white border border-stone-200 font-mono text-[#1c1917]">${esc(qm.effective_query || "")}</code>（每篇卡片支持一键中文翻译）
          </div>
          <button type="button" onclick="togglePaperCrossEn(false)" class="px-3 py-1 rounded border border-stone-300 bg-white hover:border-[#1c1917] text-stone-700 font-medium transition shrink-0">切回仅搜中文原文</button>
        </div>`;
    }

    const total = Number(data.total || 0);
    const curPage = Number(data.page || targetPage);
    const effPerPage = Number(data.per_page || perPage);
    const maxPages = Math.max(1, Number(data.max_pages || Math.min(Math.ceil(total / effPerPage), Math.floor(10000 / effPerPage))));
    const startIdx = total ? (curPage - 1) * effPerPage + 1 : 0;
    const endIdx = total ? Math.min((curPage - 1) * effPerPage + data.results.length, total) : 0;
    const capNote = total > 10000 ? "（OpenAlex 常规翻页上限前 10,000 条）" : "";
    meta.textContent = total
      ? `共匹配 ${total.toLocaleString()} 篇文献 · 当前第 ${curPage} / ${maxPages.toLocaleString()} 页（${startIdx.toLocaleString()}–${endIdx.toLocaleString()} 条）${capNote}`
      : "共匹配 0 篇文献";

    if (!data.results.length && qm.query_mode === "zh_exact") {
      const enQ = qm.suggested_en_query || "";
      list.innerHTML = `
        <div class="bg-white border border-[#e5e2dc] rounded p-8 text-center space-y-3">
          <div class="text-sm font-medium text-[#1c1917]">在当前年份范围内未找到含「${esc(q)}」的中文标题/摘要文献</div>
          <p class="text-xs text-stone-500 max-w-xl mx-auto">OpenAlex 国际开放库以英文顶刊为主，中文期刊收录量有限且部分早于 2024 年。你可以放宽年份，或一键切换为英文学术词检索全球论文。</p>
          <div class="flex flex-wrap items-center justify-center gap-2 pt-1">
            ${year ? `<button type="button" onclick="relaxPaperYearFilter()" class="px-3.5 py-1.5 rounded border border-stone-300 bg-white hover:border-[#1c1917] text-xs text-stone-700 transition">放宽至全部年份</button>` : ""}
            ${enQ ? `<button type="button" onclick="togglePaperCrossEn(true)" class="px-4 py-1.5 rounded bg-[#1c1917] hover:bg-[#bf462b] text-white text-xs font-medium transition">改用「${esc(enQ)}」检索全球英文文献 →</button>` : ""}
          </div>
        </div>`;
    } else {
      renderPaperList(data.results, "paper-results-list", false);
      if (pager && total > effPerPage) {
        pager.innerHTML = `
          <button type="button" id="p-page-prev" ${curPage <= 1 ? "disabled" : ""} class="px-3.5 py-1.5 border border-[#cbd5e1] bg-white disabled:opacity-40 hover:border-[#002147] transition">← 上一页</button>
          <span class="font-mono text-stone-600">第 ${curPage} / ${maxPages.toLocaleString()} 页</span>
          <button type="button" id="p-page-next" ${curPage >= maxPages ? "disabled" : ""} class="px-3.5 py-1.5 border border-[#cbd5e1] bg-white disabled:opacity-40 hover:border-[#002147] transition">下一页 →</button>
          ${curPage > 1 ? `<button type="button" id="p-page-first" class="px-2.5 py-1.5 text-stone-500 hover:text-[#002147] underline">回到首页</button>` : ""}
        `;
        document.getElementById("p-page-prev")?.addEventListener("click", () => searchGlobalPapers(Math.max(1, curPage - 1), { scrollTop: true }));
        document.getElementById("p-page-next")?.addEventListener("click", () => searchGlobalPapers(Math.min(maxPages, curPage + 1), { scrollTop: true }));
        document.getElementById("p-page-first")?.addEventListener("click", () => searchGlobalPapers(1, { scrollTop: true }));
      }
    }
    if (opts.scrollTop) {
      meta.scrollIntoView({ behavior: "smooth", block: "start" });
      meta.focus({ preventScroll: true });
    }
  } catch (err) {
    meta.textContent = "";
    list.innerHTML = `<div class="p-5 rounded bg-red-50 border border-red-200 text-red-800 text-sm">${esc(err.message)}</div>`;
  }
}

window.togglePaperCrossEn = (enable) => {
  const cb = document.getElementById("p-zh-en");
  if (cb) cb.checked = !!enable;
  searchGlobalPapers(1);
};

window.relaxPaperYearFilter = () => {
  const y = document.getElementById("p-year");
  if (y) y.value = "";
  searchGlobalPapers(1);
};

window.quickPaperSearch = (term) => {
  state.paperSourceFilter = null;
  document.getElementById("p-q").value = term;
  const ps = document.getElementById("p-sort");
  if (ps) ps.value = "relevance_score:desc";
  searchGlobalPapers(1);
};

window.clearPaperSourceFilter = () => {
  state.paperSourceFilter = null;
  searchGlobalPapers(1);
};

window.isPaperSaved = (id) => state.savedPaperIds.has(id);

window.saveExternalPaper = (paperObj, btn) => {
  if (!paperObj || !paperObj.id) return;
  state.paperCache[paperObj.id] = paperObj;
  return window.savePaper(paperObj.id, btn);
};

window.savePaper = async (id, btn) => {
  if (!requireLoginForLibrary("收藏论文")) return;
  const p = state.paperCache[id];
  if (!p) return;
  const alreadySaved = state.savedPaperIds.has(id);
  const labelEl = btn && btn.querySelector(".save-label");
  if (alreadySaved) {
    state.savedPaperIds.delete(id);
    if (btn) btn.classList.remove("is-saved");
    if (labelEl) labelEl.textContent = "收藏";
    try {
      await api(`/api/papers/saved/${encodeURIComponent(id)}`, { method: "DELETE" });
      showToast("已取消收藏");
      loadOverview();
    } catch (err) {
      state.savedPaperIds.add(id);
      if (btn) btn.classList.add("is-saved");
      if (labelEl) labelEl.textContent = "已收藏";
      showToast(err.message || "操作失败", true);
    }
    return;
  }
  state.savedPaperIds.add(id);
  if (btn) {
    btn.classList.add("is-saved");
    if (labelEl) labelEl.textContent = "已收藏";
    playStarBurst(btn);
  }
  bumpSavedNavBadge();
  try {
    await api("/api/papers/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(p),
    });
    showToast("已加入论文收藏夹");
    loadOverview();
  } catch (err) {
    state.savedPaperIds.delete(id);
    if (btn) btn.classList.remove("is-saved");
    if (labelEl) labelEl.textContent = "收藏";
    showToast(err.message || "收藏失败", true);
  }
};

window.removeSavedPaper = async (id) => {
  await api(`/api/papers/saved/${encodeURIComponent(id)}`, { method: "DELETE" });
  state.savedPaperIds.delete(id);
  showToast("已移出收藏");
  await Promise.all([loadZoteroLibrary(), loadOverview()]);
};

window.paperToIntel = (id) => {
  const p = state.paperCache[id];
  if (!p) return;
  document.getElementById("in-doc-id").value = "";
  document.getElementById("in-date").value = p.publication_date || new Date().toISOString().slice(0, 10);
  document.getElementById("in-title").value = p.title;
  document.getElementById("in-summary").value = (p.abstract || `${p.journal_name} 发表论文（被引 ${p.cited_by_count}）`).slice(0, 480);
  document.getElementById("in-source-title").value = `${p.journal_name || "OpenAlex"} (${p.publication_year || ""})`;
  document.getElementById("in-url").value = p.oa_url || p.doi || "";
  document.getElementById("in-tags").value = [p.journal_name, p.oa_status ? `OA:${p.oa_status}` : ""].filter(Boolean).join(",");
  document.getElementById("modal-intel").classList.remove("hidden");
};

// ---------- User Translation Settings (Site Default / Built-in / Custom BYOK) ----------
function getUserTranslateConfig() {
  return {
    mode: localStorage.getItem("gji_tr_mode") || "site", // site | builtin | custom_llm | custom_deepl
    base_url: localStorage.getItem("gji_tr_url") || "https://api.deepseek.com/v1",
    model: localStorage.getItem("gji_tr_model") || "deepseek-chat",
    api_key: localStorage.getItem("gji_tr_key") || "",
    deepl_endpoint: localStorage.getItem("gji_tr_deepl_ep") || "https://api-free.deepl.com/v2/translate",
    deepl_key: localStorage.getItem("gji_tr_deepl_key") || "",
  };
}

function getTranslatePayload() {
  const cfg = getUserTranslateConfig();
  return {
    translate_mode: cfg.mode,
    custom_base_url: cfg.mode === "custom_llm" ? cfg.base_url : "",
    custom_model: cfg.mode === "custom_llm" ? cfg.model : "",
    custom_api_key: cfg.mode === "custom_llm" ? cfg.api_key : "",
    custom_deepl_key: cfg.mode === "custom_deepl" ? cfg.deepl_key : "",
    custom_deepl_endpoint: cfg.mode === "custom_deepl" ? cfg.deepl_endpoint : "",
  };
}

function getCurrentTranslateShortLabel() {
  const cfg = getUserTranslateConfig();
  if (cfg.mode === "index_translate") return "Index-Translate 35B";
  if (cfg.mode === "builtin") return "内置免费翻译";
  if (cfg.mode === "custom_llm") return `自定义 (${cfg.model || "LLM"})`;
  if (cfg.mode === "custom_deepl") return "自定义 DeepL";
  return state.siteTranslateLabel || "本站翻译";
}

function updateTranslateLabels() {
  const label = getCurrentTranslateShortLabel();
  document.querySelectorAll(".tr-current-label").forEach((el) => {
    el.textContent = label;
  });
  const siteDesc = document.getElementById("tr-site-desc");
  if (siteDesc) {
    siteDesc.textContent = `跟随后台默认配置（当前：${state.siteTranslateLabel || "本站内置免费翻译"}）`;
  }
}

async function loadSiteTranslateStatus() {
  try {
    const st = await api("/api/translate/status");
    state.siteTranslateLabel = st.label || "本站内置免费翻译";
  } catch {}
  updateTranslateLabels();
}

function toggleUserTranslateFields() {
  const mode = document.querySelector('input[name="user-tr-mode"]:checked')?.value || "site";
  document.getElementById("utr-llm-fields").classList.toggle("hidden", mode !== "custom_llm");
  document.getElementById("utr-deepl-fields").classList.toggle("hidden", mode !== "custom_deepl");
}

window.openTranslateModal = () => {
  const cfg = getUserTranslateConfig();
  const radio = document.querySelector(`input[name="user-tr-mode"][value="${cfg.mode}"]`);
  if (radio) radio.checked = true;
  document.getElementById("utr-base-url").value = cfg.base_url;
  document.getElementById("utr-model").value = cfg.model;
  document.getElementById("utr-api-key").value = cfg.api_key;
  document.getElementById("utr-deepl-endpoint").value = cfg.deepl_endpoint;
  document.getElementById("utr-deepl-key").value = cfg.deepl_key;
  updateTranslateLabels();
  toggleUserTranslateFields();
  document.getElementById("modal-translate-cfg").classList.remove("hidden");
};

function closeTranslateModal() {
  document.getElementById("modal-translate-cfg").classList.add("hidden");
}

window.fillUserTrPreset = (type) => {
  if (type === "deepseek") {
    document.getElementById("utr-base-url").value = "https://api.deepseek.com/v1";
    document.getElementById("utr-model").value = "deepseek-chat";
  } else if (type === "gemini") {
    document.getElementById("utr-base-url").value = "https://generativelanguage.googleapis.com/v1beta/openai";
    document.getElementById("utr-model").value = "gemini-2.5-flash";
  } else {
    document.getElementById("utr-base-url").value = "https://api.openai.com/v1";
    document.getElementById("utr-model").value = "gpt-4o-mini";
  }
};

window.translateJournalCard = async (id) => {
  if (!requireLoginForAi("使用翻译功能")) return;
  const j = state.journalCache[id];
  const box = document.getElementById(`j-zh-${id}`);
  if (!j || !box) return;
  const curMode = getUserTranslateConfig().mode;
  if (!box.classList.contains("hidden") && box.dataset.loadedMode === curMode) {
    box.classList.add("hidden");
    return;
  }
  box.classList.remove("hidden");
  box.innerHTML = `<div class="text-stone-500">正在翻译期刊信息（${esc(getCurrentTranslateShortLabel())}）...</div>`;
  try {
    const topicsText = (j.topics || []).length ? `；核心主题：${j.topics.join(", ")}` : "";
    const text = `Journal: ${j.name}; Publisher: ${j.publisher || "N/A"}${topicsText}`;
    const res = await api("/api/translate/text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        context: "学术期刊刊名、出版机构与学科主题翻译",
        ...getTranslatePayload(),
      }),
    });
    box.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5 mb-1">
        <span class="text-[11px] font-semibold text-[#1b2a4a] shrink-0">期刊中文译文</span>
        <span class="text-[10px] text-stone-400 truncate max-w-full">引擎：${esc(res.engine_label)}</span>
      </div>
      <div class="text-stone-700 leading-relaxed">${esc(res.translated)}</div>
    `;
    box.dataset.loadedMode = curMode;
  } catch (err) {
    box.innerHTML = `<div class="text-[#9c351e]">翻译失败：${esc(err.message)}</div>`;
  }
};

window.analyzePaperCard = async (id, viewMode) => {
  if (!requireLoginForAi("使用中文翻译与结构拆解")) return;
  const p = state.paperCache[id];
  if (!p) return;
  const zhBox = document.getElementById(`paper-zh-${id}`);
  const stBox = document.getElementById(`paper-struct-${id}`);
  const targetBox = viewMode === "translate" ? zhBox : stBox;
  const curMode = getUserTranslateConfig().mode;

  if (!targetBox.classList.contains("hidden") && targetBox.dataset.loadedMode === curMode) {
    targetBox.classList.add("hidden");
    return;
  }

  targetBox.classList.remove("hidden");
  targetBox.innerHTML = `<div class="text-stone-500">正在处理中文译文与文献结构拆解（${esc(getCurrentTranslateShortLabel())}）...</div>`;

  try {
    const res = await api("/api/papers/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        item_key: `paper:${id}`,
        title: p.title,
        abstract: p.abstract || "",
        journal_name: p.journal_name || "",
        ...getTranslatePayload(),
      }),
    });

    zhBox.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5">
        <div class="text-[11px] font-semibold text-[#1b2a4a] shrink-0">中文译文</div>
        <span class="text-[10px] text-stone-400 truncate max-w-full">引擎：${esc(res.engine_label || "本站翻译")}</span>
      </div>
      <div class="font-bold text-[#1c1917] text-sm leading-snug">${esc(res.title_zh)}</div>
      <div class="text-stone-700 leading-relaxed">${esc(res.abstract_zh || "该文献暂无英文摘要，请点击标题查看原文。")}</div>
    `;
    zhBox.dataset.loadedMode = curMode;

    stBox.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5">
        <div class="text-[11px] font-semibold text-[#bf462b] shrink-0">文献要点拆解</div>
        <span class="text-[10px] text-stone-400 truncate max-w-full">引擎：${esc(res.engine_label || "本站翻译")}</span>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-3 gap-2.5">
        <div class="p-2.5 rounded bg-white border border-stone-200">
          <div class="font-bold text-[#1c1917] mb-1">研究主题</div>
          <div class="text-stone-700 leading-relaxed">${esc(res.research_topic)}</div>
        </div>
        <div class="p-2.5 rounded bg-white border border-stone-200">
          <div class="font-bold text-[#1c1917] mb-1">研究主要内容</div>
          <div class="text-stone-700 leading-relaxed">${esc(res.main_content)}</div>
        </div>
        <div class="p-2.5 rounded bg-white border border-stone-200">
          <div class="font-bold text-[#1c1917] mb-1">研究方法</div>
          <div class="text-stone-700 leading-relaxed">${esc(res.methodology)}</div>
        </div>
      </div>
    `;
    stBox.dataset.loadedMode = curMode;
  } catch (err) {
    targetBox.innerHTML = `<div class="text-[#9c351e]">解析失败：${esc(err.message)}</div>`;
  }
};

window.translateIntelCard = async (id, title, summary) => {
  if (!requireLoginForAi("使用情报翻译功能")) return;
  const box = document.getElementById(`intel-zh-${id}`);
  if (!box) return;
  const curMode = getUserTranslateConfig().mode;
  if (!box.classList.contains("hidden") && box.dataset.loadedMode === curMode) {
    box.classList.add("hidden");
    return;
  }
  box.classList.remove("hidden");
  box.innerHTML = `<div class="text-stone-500">正在翻译为中文（${esc(getCurrentTranslateShortLabel())}）...</div>`;
  try {
    const res = await api("/api/papers/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ item_key: `intel:${id}`, title, abstract: summary, ...getTranslatePayload() }),
    });
    box.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5 mb-1.5">
        <span class="text-[11px] font-semibold text-[#1b2a4a] shrink-0">中文译文</span>
        <span class="text-[10px] text-stone-400 truncate max-w-full">引擎：${esc(res.engine_label || "本站翻译")}</span>
      </div>
      <div class="font-bold text-[#1c1917] text-sm leading-snug">${esc(res.title_zh)}</div>
      <div class="text-stone-700 mt-1.5 leading-relaxed">${esc(res.abstract_zh || res.main_content)}</div>
    `;
    box.dataset.loadedMode = curMode;
  } catch (err) {
    box.innerHTML = `<div class="text-[#9c351e]">翻译失败：${esc(err.message)}</div>`;
  }
};

// ---------- TAB 4: Saved Library (Zotero Lightweight Workspace + Citation Network) ----------
async function loadSavedJournals() {
  const rows = await api("/api/journals/saved");
  renderOpenAlexJournalCards(rows, "saved-journals-grid", true);
}

function renderZoteroPaperBar(p) {
  const folderOpts = [
    `<option value="0" ${!p.folder_id ? "selected" : ""}>未分类</option>`,
    ...state.zoteroFolders.map(
      (f) => `<option value="${f.id}" ${Number(p.folder_id) === Number(f.id) ? "selected" : ""}>${esc(f.name)}</option>`
    ),
  ].join("");
  const tags = Array.isArray(p.tags_list)
    ? p.tags_list
    : (p.user_tags || "")
        .split(/[,，、;；]+/)
        .map((t) => t.trim())
        .filter(Boolean);
  const tagChips = tags
    .map(
      (t) => `
      <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#faf6f2] border border-[#e6c8ba] text-[#9c351e] text-[11px]">
        <button type="button" data-app-act="zotero-tag" data-tag="${esc(t)}" class="hover:underline">${esc(t)}</button>
        <button type="button" data-app-act="remove-tag" data-id="${esc(p.id)}" data-tag="${esc(t)}" class="text-stone-400 hover:text-[#9c351e] leading-none" title="移除标签">×</button>
      </span>`
    )
    .join("");
  const hasNote = !!(p.user_note && p.user_note.trim());
  const folderDot = p.folder_color
    ? `<span class="w-2 h-2 rounded-full shrink-0" style="background:${esc(p.folder_color)}"></span>`
    : `<span class="w-2 h-2 rounded-full shrink-0 bg-stone-300"></span>`;

  return `
    <div class="mt-3 pt-3 border-t border-dashed border-stone-200 space-y-2 text-xs">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap items-center gap-1.5 min-w-0">
          <div class="inline-flex items-center gap-1.5 px-2 py-1 rounded bg-[#f8f7f4] border border-stone-200">
            ${folderDot}
            <select aria-label="归类文件夹" onchange="updatePaperFolder('${esc(p.id)}', this.value)" class="bg-transparent text-[11px] text-stone-700 focus:outline-none cursor-pointer">
              ${folderOpts}
            </select>
          </div>
          ${tagChips}
          <input type="text" placeholder="+ 标签（回车）" onkeydown="handleAddTagKey(event, '${esc(p.id)}', this)" class="w-24 sm:w-28 px-2 py-0.5 text-[11px] border border-stone-200 rounded bg-white focus:outline-none focus:border-[#bf462b]" />
        </div>
        <div class="flex items-center gap-2 shrink-0 text-[11px]">
          ${p.ref_count ? `<span class="text-stone-400 font-mono">${p.ref_count} 引文</span>` : ""}
          <button type="button" onclick="togglePaperNoteEditor('${esc(p.id)}')" class="text-stone-500 hover:text-[#1c1917] underline">${hasNote ? "编辑笔记" : "+ 批注"}</button>
        </div>
      </div>
      ${
        hasNote
          ? `<div id="note-view-${esc(p.id)}" class="px-3 py-2 rounded bg-[#faf9f6] border-l-2 border-[#eab308] text-xs text-stone-700 leading-relaxed whitespace-pre-wrap"><span class="font-semibold text-[#92400e] mr-1">研读批注：</span>${esc(p.user_note)}</div>`
          : `<div id="note-view-${esc(p.id)}" class="hidden"></div>`
      }
      <div id="note-edit-${esc(p.id)}" class="hidden space-y-1.5">
        <textarea id="note-input-${esc(p.id)}" rows="2" placeholder="记录核心论点、方法启发或待引用章节..." class="w-full px-2.5 py-1.5 text-xs border border-stone-300 rounded focus:outline-none focus:border-[#1c1917]">${esc(p.user_note || "")}</textarea>
        <div class="flex justify-end gap-1.5">
          <button type="button" onclick="togglePaperNoteEditor('${esc(p.id)}')" class="px-2.5 py-1 rounded border border-stone-300 text-stone-600 text-[11px]">取消</button>
          <button type="button" onclick="savePaperNote('${esc(p.id)}')" class="px-2.5 py-1 rounded bg-[#1c1917] text-white text-[11px]">保存批注</button>
        </div>
      </div>
    </div>
  `;
}

function renderZoteroSidebar(meta) {
  state.zoteroFolders = meta.folders || [];
  state.zoteroTags = meta.tags || [];

  const folderList = document.getElementById("zotero-folder-list");
  if (folderList) {
    const isAll = state.zoteroFolderFilter === "";
    const isUnfiled = state.zoteroFolderFilter === "0";
    const pillCls = (active) =>
      active
        ? "bg-[#1c1917] text-white border-[#1c1917] font-medium"
        : "bg-[#f8f7f4] text-stone-700 border-stone-200 hover:border-stone-400";
    const customPills = state.zoteroFolders
      .map((f) => {
        const active = state.zoteroFolderFilter === String(f.id);
        return `
          <div class="inline-flex items-center gap-1 px-2.5 py-1 rounded border text-xs ${pillCls(active)} transition">
            <button type="button" onclick="selectZoteroFolder('${f.id}')" class="inline-flex items-center gap-1.5">
              <span class="w-2 h-2 rounded-full shrink-0" style="background:${esc(f.color)}"></span>
              <span class="max-w-[120px] truncate">${esc(f.name)}</span>
              <span class="text-[10px] font-mono ${active ? "text-stone-300" : "text-stone-400"}">${f.paper_count || 0}</span>
            </button>
            <button type="button" onclick="renameZoteroFolder(${f.id}, '${esc(f.name)}')" class="ml-0.5 opacity-60 hover:opacity-100 text-[10px]" title="重命名">改</button>
            <button type="button" onclick="deleteZoteroFolder(${f.id}, '${esc(f.name)}')" class="opacity-60 hover:opacity-100 text-[10px] ${active ? "text-red-300" : "text-[#9c351e]"}" title="删除文件夹（不删论文）">×</button>
          </div>`;
      })
      .join("");

    folderList.innerHTML = `
      <button type="button" onclick="selectZoteroFolder('')" class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded border text-xs ${pillCls(isAll)} transition">
        <span>全部</span>
        <span class="text-[10px] font-mono ${isAll ? "text-stone-300" : "text-stone-400"}">${meta.total_count || 0}</span>
      </button>
      <button type="button" onclick="selectZoteroFolder('0')" class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded border text-xs ${pillCls(isUnfiled)} transition">
        <span class="w-2 h-2 rounded-full bg-stone-300 inline-block"></span>
        <span>未分类</span>
        <span class="text-[10px] font-mono ${isUnfiled ? "text-stone-300" : "text-stone-400"}">${meta.unfiled_count || 0}</span>
      </button>
      ${customPills}
    `;
  }

  const tagCloud = document.getElementById("zotero-tag-cloud");
  const clearTagBtn = document.getElementById("btn-clear-tag-filter");
  if (clearTagBtn) clearTagBtn.classList.toggle("hidden", !state.zoteroTagFilter);
  if (tagCloud) {
    tagCloud.innerHTML = state.zoteroTags.length
      ? state.zoteroTags
          .map((t) => {
            const active = state.zoteroTagFilter.toLowerCase() === t.name.toLowerCase();
            return `<button type="button" data-app-act="zotero-tag" data-tag="${esc(t.name)}" class="px-2 py-0.5 rounded border transition ${
              active
                ? "bg-[#1c1917] text-white border-[#1c1917] font-medium"
                : "bg-[#f8f7f4] text-stone-700 border-stone-200 hover:border-[#bf462b] hover:text-[#bf462b]"
            }">${esc(t.name)} <span class="opacity-60 font-mono">${t.count}</span></button>`;
          })
          .join("")
      : `<span class="text-stone-400">在下方论文卡片底部「+ 标签」输入回车即可添加</span>`;
  }

  // Sync network dropdown options too
  const netFolder = document.getElementById("net-folder-select");
  if (netFolder) {
    const prev = netFolder.value;
    netFolder.innerHTML =
      `<option value="">全部文件夹</option><option value="0">仅未分类</option>` +
      state.zoteroFolders.map((f) => `<option value="${f.id}">${esc(f.name)} (${f.paper_count || 0})</option>`).join("");
    netFolder.value = prev;
  }
  const netTag = document.getElementById("net-tag-select");
  if (netTag) {
    const prev = netTag.value;
    netTag.innerHTML =
      `<option value="">全部标签</option>` +
      state.zoteroTags.map((t) => `<option value="${esc(t.name)}">${esc(t.name)} (${t.count})</option>`).join("");
    netTag.value = prev;
  }

  // Update BibTeX & RIS download links to match active filter
  const qsp = new URLSearchParams();
  if (state.zoteroFolderFilter) qsp.set("folder_id", state.zoteroFolderFilter);
  if (state.zoteroTagFilter) qsp.set("tag", state.zoteroTagFilter);
  const suffix = qsp.toString() ? `?${qsp.toString()}` : "";
  const bibBtn = document.getElementById("btn-export-bib");
  const risBtn = document.getElementById("btn-export-ris");
  if (bibBtn) bibBtn.href = `/api/papers/export/bibtex${suffix}`;
  if (risBtn) risBtn.href = `/api/papers/export/ris${suffix}`;
}

let lastZoteroPapers = [];
async function loadZoteroLibrary() {
  const params = new URLSearchParams();
  if (state.zoteroFolderFilter) params.set("folder_id", state.zoteroFolderFilter);
  if (state.zoteroTagFilter) params.set("tag", state.zoteroTagFilter);
  if (state.zoteroQuery) params.set("q", state.zoteroQuery);
  const qs = params.toString();

  const [meta, rows] = await Promise.all([
    api("/api/papers/folders"),
    api(`/api/papers/saved${qs ? `?${qs}` : ""}`),
  ]);
  lastZoteroPapers = rows;
  renderZoteroSidebar(meta);
  renderPaperList(rows, "saved-papers-list", true);

  const activeFolderObj = state.zoteroFolders.find((f) => String(f.id) === state.zoteroFolderFilter);
  const folderName =
    state.zoteroFolderFilter === "0"
      ? "未分类"
      : activeFolderObj
        ? activeFolderObj.name
        : "全部收藏论文";
  const parts = [`${folderName} · 共 ${rows.length} 篇`];
  if (state.zoteroTagFilter) parts.push(`标签：${state.zoteroTagFilter}`);
  if (state.zoteroQuery) parts.push(`检索：${state.zoteroQuery}`);
  const metaEl = document.getElementById("zotero-active-meta");
  if (metaEl) metaEl.textContent = parts.join(" ｜ ");
  const resetBtn = document.getElementById("btn-zotero-reset");
  if (resetBtn) {
    resetBtn.classList.toggle("hidden", !state.zoteroFolderFilter && !state.zoteroTagFilter && !state.zoteroQuery);
  }
}

async function loadSavedPapers() {
  await loadZoteroLibrary();
}

window.selectZoteroFolder = (fid) => {
  state.zoteroFolderFilter = String(fid || "");
  loadZoteroLibrary();
};

window.selectZoteroTag = (tag) => {
  state.zoteroTagFilter = state.zoteroTagFilter.toLowerCase() === tag.toLowerCase() ? "" : tag;
  loadZoteroLibrary();
};

window.renameZoteroFolder = async (fid, currentName) => {
  const next = prompt("请输入新的文件夹名称：", currentName);
  if (!next || next.trim() === currentName) return;
  try {
    await api(`/api/papers/folders/${fid}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: next.trim() }),
    });
    showToast("文件夹已重命名");
    loadZoteroLibrary();
  } catch (err) {
    showToast(err.message, true);
  }
};

window.deleteZoteroFolder = async (fid, name) => {
  if (!confirm(`确定删除文件夹「${name}」吗？其中的论文不会被删除，将自动移入「未分类」。`)) return;
  await api(`/api/papers/folders/${fid}`, { method: "DELETE" });
  if (state.zoteroFolderFilter === String(fid)) state.zoteroFolderFilter = "";
  showToast("文件夹已删除");
  loadZoteroLibrary();
};

window.updatePaperFolder = async (paperId, folderId) => {
  await api(`/api/papers/saved/${encodeURIComponent(paperId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ folder_id: Number(folderId) || 0 }),
  });
  showToast("已更新文献归属文件夹");
  loadZoteroLibrary();
};

window.handleAddTagKey = async (e, paperId, inputEl) => {
  if (e.key !== "Enter") return;
  e.preventDefault();
  const raw = (inputEl.value || "").trim();
  if (!raw) return;
  const p = state.paperCache[paperId];
  const existing = (p && p.user_tags) || "";
  const combined = existing ? `${existing}, ${raw}` : raw;
  inputEl.value = "";
  await api(`/api/papers/saved/${encodeURIComponent(paperId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_tags: combined }),
  });
  showToast(`已添加标签：${raw}`);
  loadZoteroLibrary();
};

window.removePaperTag = async (paperId, tagToRemove) => {
  const p = state.paperCache[paperId];
  const existing = (p && (p.tags_list || (p.user_tags || "").split(/[,，、;；]+/))) || [];
  const next = existing.map((t) => t.trim()).filter((t) => t && t.toLowerCase() !== tagToRemove.toLowerCase());
  await api(`/api/papers/saved/${encodeURIComponent(paperId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_tags: next.join(", ") }),
  });
  loadZoteroLibrary();
};

window.togglePaperNoteEditor = (paperId) => {
  const box = document.getElementById(`note-edit-${paperId}`);
  if (!box) return;
  box.classList.toggle("hidden");
  if (!box.classList.contains("hidden")) {
    const ta = document.getElementById(`note-input-${paperId}`);
    if (ta) ta.focus();
  }
};

window.savePaperNote = async (paperId) => {
  const ta = document.getElementById(`note-input-${paperId}`);
  if (!ta) return;
  await api(`/api/papers/saved/${encodeURIComponent(paperId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_note: ta.value }),
  });
  showToast("研读批注已保存");
  loadZoteroLibrary();
};

// ---------- Interactive Citation & Reference Network Engine (Zero-Dep HiDPI Canvas) ----------
const netState = {
  nodes: [],
  edges: [],
  nodeMap: {},
  stats: null,
  selectedId: null,
  hoveredId: null,
  dragNode: null,
  isPanning: false,
  panStartX: 0,
  panStartY: 0,
  tx: 0,
  ty: 0,
  scale: 1,
  rafId: null,
  ticksLeft: 0,
  bound: false,
  width: 640,
  height: 480,
};

function stopNetworkLoop() {
  if (netState.rafId) {
    cancelAnimationFrame(netState.rafId);
    netState.rafId = null;
  }
}

function getVisibleNetworkEdges() {
  const showCoupling = document.getElementById("net-show-coupling")?.checked !== false;
  return netState.edges.filter((e) => showCoupling || e.kind !== "coupling");
}

function getNeighborSet(nodeId) {
  const set = new Set([nodeId]);
  getVisibleNetworkEdges().forEach((e) => {
    if (e.source === nodeId) set.add(e.target);
    if (e.target === nodeId) set.add(e.source);
  });
  return set;
}

function drawCitationNetwork() {
  const canvas = document.getElementById("citation-network-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = netState.width;
  const h = netState.height;
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
  }
  ctx.save();
  ctx.scale(dpr, dpr);

  // Subtle archival dot paper background
  ctx.fillStyle = "#faf9f6";
  ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = "#e5e2dc";
  const step = 28;
  for (let gx = ((netState.tx % step) + step) % step; gx < w; gx += step) {
    for (let gy = ((netState.ty % step) + step) % step; gy < h; gy += step) {
      ctx.fillRect(gx, gy, 1, 1);
    }
  }

  ctx.translate(w / 2 + netState.tx, h / 2 + netState.ty);
  ctx.scale(netState.scale, netState.scale);

  const focusId = netState.hoveredId || netState.selectedId;
  const activeSet = focusId ? getNeighborSet(focusId) : null;
  const visEdges = getVisibleNetworkEdges();

  // Draw edges
  visEdges.forEach((e) => {
    const a = netState.nodeMap[e.source];
    const b = netState.nodeMap[e.target];
    if (!a || !b) return;
    const isHit = !activeSet || e.source === focusId || e.target === focusId;
    ctx.save();
    ctx.globalAlpha = isHit ? (e.kind === "direct" ? 0.85 : e.kind === "cocited" ? 0.65 : 0.45) : 0.1;

    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const dist = Math.hypot(dx, dy) || 1;
    const ux = dx / dist;
    const uy = dy / dist;
    const sx = a.x + ux * (a.r + 2);
    const sy = a.y + uy * (a.r + 2);
    const ex = b.x - ux * (b.r + 5);
    const ey = b.y - uy * (b.r + 5);

    ctx.beginPath();
    if (e.kind === "direct") {
      ctx.strokeStyle = "#bf462b";
      ctx.lineWidth = isHit && focusId ? 2 : 1.5;
    } else if (e.kind === "cocited") {
      ctx.strokeStyle = "#ca8a04";
      ctx.setLineDash([4, 4]);
      ctx.lineWidth = 1.25;
    } else {
      ctx.strokeStyle = "#a8a29e";
      ctx.setLineDash([2, 4]);
      ctx.lineWidth = 1.1;
    }
    ctx.moveTo(sx, sy);
    ctx.lineTo(ex, ey);
    ctx.stroke();

    // Arrowhead for directed citations (direct + cocited)
    if (e.kind === "direct" || e.kind === "cocited") {
      ctx.setLineDash([]);
      const angle = Math.atan2(dy, dx);
      const headLen = e.kind === "direct" ? 7.5 : 5.5;
      ctx.fillStyle = e.kind === "direct" ? "#bf462b" : "#ca8a04";
      ctx.beginPath();
      ctx.moveTo(ex, ey);
      ctx.lineTo(ex - headLen * Math.cos(angle - Math.PI / 6), ey - headLen * Math.sin(angle - Math.PI / 6));
      ctx.lineTo(ex - headLen * Math.cos(angle + Math.PI / 6), ey - headLen * Math.sin(angle + Math.PI / 6));
      ctx.closePath();
      ctx.fill();
    }
    ctx.restore();
  });

  // Draw nodes
  netState.nodes.forEach((n) => {
    const isSelected = n.id === netState.selectedId;
    const isHovered = n.id === netState.hoveredId;
    const isHit = !activeSet || activeSet.has(n.id);
    ctx.save();
    ctx.globalAlpha = isHit ? 1 : 0.2;

    if (isSelected || isHovered) {
      ctx.beginPath();
      ctx.arc(n.x, n.y, n.r + 5, 0, Math.PI * 2);
      ctx.fillStyle = n.kind === "cocited" ? "rgba(234,179,8,0.22)" : "rgba(191,70,43,0.18)";
      ctx.fill();
    }

    ctx.beginPath();
    ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
    if (n.kind === "cocited") {
      ctx.fillStyle = "#fffbeb";
      ctx.fill();
      ctx.setLineDash([3, 2.5]);
      ctx.strokeStyle = "#ca8a04";
      ctx.lineWidth = isSelected ? 2.5 : 1.8;
      ctx.stroke();
      ctx.setLineDash([]);
    } else {
      ctx.fillStyle = n.folder_color || "#1b2a4a";
      ctx.fill();
      ctx.strokeStyle = isSelected ? "#bf462b" : "#ffffff";
      ctx.lineWidth = isSelected ? 2.8 : 2;
      ctx.stroke();
    }
    ctx.restore();
  });

  // Pass 2: Compact Author-Year labels centered below nodes with collision avoidance
  const getCiteLabel = (n) => {
    const first = (n.authors || "").split(",")[0].replace(/\s+et al\.?$/i, "").trim();
    if (first) {
      const surname = /[\u4e00-\u9fff]/.test(first) ? first.slice(0, 4) : (first.split(/\s+/).pop() || first).slice(0, 12);
      return n.year ? `${surname}, ${n.year}` : surname;
    }
    const shortT = n.title.length > 12 ? `${n.title.slice(0, 11)}…` : n.title;
    return n.year ? `${shortT} (${n.year})` : shortT;
  };

  const labelOrder = [...netState.nodes].sort((a, b) => {
    const aFocus = a.id === focusId ? 2 : activeSet && activeSet.has(a.id) ? 1 : 0;
    const bFocus = b.id === focusId ? 2 : activeSet && activeSet.has(b.id) ? 1 : 0;
    if (bFocus !== aFocus) return bFocus - aFocus;
    if ((b.kind === "cocited") !== (a.kind === "cocited")) return b.kind === "cocited" ? 1 : -1;
    return (b.in_deg + b.out_deg) - (a.in_deg + a.out_deg) || (b.cited_by_count || 0) - (a.cited_by_count || 0);
  });

  const placedBoxes = [];
  const overlaps = (box) =>
    placedBoxes.some(
      (b) => !(box.x2 < b.x1 - 4 || box.x1 > b.x2 + 4 || box.y2 < b.y1 - 3 || box.y1 > b.y2 + 3)
    );

  labelOrder.forEach((n) => {
    const isFocused = n.id === focusId;
    const isNeighbor = !activeSet || activeSet.has(n.id);
    if (!isFocused && activeSet && !isNeighbor) return;

    const label = getCiteLabel(n);
    ctx.save();
    ctx.globalAlpha = isNeighbor ? 1 : 0.25;
    ctx.font = `${isFocused || n.kind === "cocited" ? "600 " : ""}10.5px -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif`;
    const tw = ctx.measureText(label).width;
    const lx = n.x - tw / 2;
    const ly = n.y + n.r + 13;
    const box = { x1: lx - 3, y1: ly - 10, x2: lx + tw + 3, y2: ly + 3 };

    if (!isFocused && overlaps(box)) {
      ctx.restore();
      return;
    }
    placedBoxes.push(box);
    ctx.fillStyle = "rgba(250, 249, 246, 0.9)";
    ctx.fillRect(box.x1, box.y1, box.x2 - box.x1, box.y2 - box.y1);
    ctx.fillStyle = n.kind === "cocited" ? "#92400e" : "#292524";
    ctx.fillText(label, lx, ly);
    ctx.restore();
  });

  // Pass 3: Floating full-title pill right above hovered or selected node
  if (focusId && netState.nodeMap[focusId]) {
    const fn = netState.nodeMap[focusId];
    const titlePill = fn.title.length > 48 ? `${fn.title.slice(0, 47)}…` : fn.title;
    const fullText = fn.year ? `${titlePill} (${fn.year})` : titlePill;
    ctx.save();
    ctx.font = '600 11px -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif';
    const tw = ctx.measureText(fullText).width;
    const pw = tw + 16;
    const ph = 22;
    const px = fn.x - pw / 2;
    const py = fn.y - fn.r - ph - 8;
    ctx.fillStyle = fn.kind === "cocited" ? "#fffbeb" : "#1c1917";
    ctx.strokeStyle = fn.kind === "cocited" ? "#eab308" : "#1c1917";
    ctx.lineWidth = 1;
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(px, py, pw, ph, 4);
    else ctx.rect(px, py, pw, ph);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = fn.kind === "cocited" ? "#92400e" : "#ffffff";
    ctx.fillText(fullText, px + 8, py + 15);
    ctx.restore();
  }

  ctx.restore();
}

function stepNetworkSimulation() {
  const nodes = netState.nodes;
  const edges = getVisibleNetworkEdges();
  const N = nodes.length;
  if (!N) return;

  let energy = 0;
  // Repulsion (generous spacing so compact Author-Year labels never crowd)
  for (let i = 0; i < N; i++) {
    for (let j = i + 1; j < N; j++) {
      const a = nodes[i];
      const b = nodes[j];
      let dx = b.x - a.x;
      let dy = b.y - a.y;
      let d2 = dx * dx + dy * dy + 0.01;
      const minD = a.r + b.r + 56;
      const dist = Math.sqrt(d2);
      const rep = (3600 / d2) + (dist < minD ? (minD - dist) * 0.28 : 0);
      const fx = (dx / dist) * rep;
      const fy = (dy / dist) * rep;
      a.vx -= fx;
      a.vy -= fy;
      b.vx += fx;
      b.vy += fy;
    }
  }
  // Edge attraction
  edges.forEach((e) => {
    const a = netState.nodeMap[e.source];
    const b = netState.nodeMap[e.target];
    if (!a || !b) return;
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const dist = Math.hypot(dx, dy) || 1;
    const targetLen = e.kind === "direct" ? 130 : e.kind === "cocited" ? 148 : 168;
    const k = e.kind === "direct" ? 0.022 : 0.014;
    const force = (dist - targetLen) * k;
    const fx = (dx / dist) * force;
    const fy = (dy / dist) * force;
    a.vx += fx;
    a.vy += fy;
    b.vx -= fx;
    b.vy -= fy;
  });
  // Gentle center gravity + integrate
  nodes.forEach((n) => {
    if (n === netState.dragNode) {
      n.vx = 0;
      n.vy = 0;
      return;
    }
    n.vx -= n.x * 0.0055;
    n.vy -= n.y * 0.0055;
    n.vx *= 0.82;
    n.vy *= 0.82;
    n.x += Math.max(-14, Math.min(14, n.vx));
    n.y += Math.max(-14, Math.min(14, n.vy));
    energy += Math.abs(n.vx) + Math.abs(n.vy);
  });

  drawCitationNetwork();
  netState.ticksLeft -= 1;
  if (netState.ticksLeft > 0 && (energy > 0.25 || netState.dragNode)) {
    netState.rafId = requestAnimationFrame(stepNetworkSimulation);
  } else {
    netState.rafId = null;
  }
}

function wakeNetworkSim(ticks = 90) {
  netState.ticksLeft = Math.max(netState.ticksLeft, ticks);
  if (!netState.rafId) {
    netState.rafId = requestAnimationFrame(stepNetworkSimulation);
  }
}

function screenToWorld(canvas, clientX, clientY) {
  const rect = canvas.getBoundingClientRect();
  const sx = clientX - rect.left;
  const sy = clientY - rect.top;
  return {
    x: (sx - netState.width / 2 - netState.tx) / netState.scale,
    y: (sy - netState.height / 2 - netState.ty) / netState.scale,
  };
}

function findNodeAt(wx, wy) {
  for (let i = netState.nodes.length - 1; i >= 0; i--) {
    const n = netState.nodes[i];
    if (Math.hypot(wx - n.x, wy - n.y) <= n.r + 6) return n;
  }
  return null;
}

function bindNetworkCanvasEvents() {
  if (netState.bound) return;
  const canvas = document.getElementById("citation-network-canvas");
  if (!canvas) return;
  netState.bound = true;

  let moved = false;
  canvas.addEventListener("pointerdown", (ev) => {
    canvas.setPointerCapture(ev.pointerId);
    moved = false;
    const pt = screenToWorld(canvas, ev.clientX, ev.clientY);
    const hit = findNodeAt(pt.x, pt.y);
    if (hit) {
      netState.dragNode = hit;
      wakeNetworkSim(60);
    } else {
      netState.isPanning = true;
      netState.panStartX = ev.clientX - netState.tx;
      netState.panStartY = ev.clientY - netState.ty;
    }
  });

  canvas.addEventListener("pointermove", (ev) => {
    const pt = screenToWorld(canvas, ev.clientX, ev.clientY);
    if (netState.dragNode) {
      moved = true;
      netState.dragNode.x = pt.x;
      netState.dragNode.y = pt.y;
      wakeNetworkSim(40);
      drawCitationNetwork();
      return;
    }
    if (netState.isPanning) {
      moved = true;
      netState.tx = ev.clientX - netState.panStartX;
      netState.ty = ev.clientY - netState.panStartY;
      drawCitationNetwork();
      return;
    }
    const hit = findNodeAt(pt.x, pt.y);
    const nextHover = hit ? hit.id : null;
    if (nextHover !== netState.hoveredId) {
      netState.hoveredId = nextHover;
      canvas.style.cursor = hit ? "pointer" : "grab";
      drawCitationNetwork();
    }
  });

  const endPointer = (ev) => {
    const wasDrag = netState.dragNode;
    netState.dragNode = null;
    netState.isPanning = false;
    if (!moved) {
      const pt = screenToWorld(canvas, ev.clientX, ev.clientY);
      const hit = findNodeAt(pt.x, pt.y);
      netState.selectedId = hit ? hit.id : null;
      drawCitationNetwork();
      renderNetworkInspector();
    } else if (wasDrag) {
      netState.selectedId = wasDrag.id;
      renderNetworkInspector();
    }
  };
  canvas.addEventListener("pointerup", endPointer);
  canvas.addEventListener("pointercancel", endPointer);

  canvas.addEventListener(
    "wheel",
    (ev) => {
      ev.preventDefault();
      const factor = ev.deltaY < 0 ? 1.12 : 0.89;
      netState.scale = Math.max(0.45, Math.min(2.6, netState.scale * factor));
      drawCitationNetwork();
    },
    { passive: false }
  );

  window.addEventListener("resize", () => {
    if (state.savedTab !== "network") return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width > 0) {
      netState.width = rect.width;
      netState.height = rect.height;
      drawCitationNetwork();
    }
  });
}

window.clearNetworkSelection = () => {
  netState.selectedId = null;
  drawCitationNetwork();
  renderNetworkInspector();
};

window.focusNetworkNode = (id) => {
  const n = netState.nodeMap[id];
  if (!n) return;
  netState.selectedId = id;
  netState.tx = -n.x * netState.scale;
  netState.ty = -n.y * netState.scale;
  drawCitationNetwork();
  renderNetworkInspector();
};

window.saveCocitedNode = async (id, btn) => {
  if (!requireLoginForLibrary("收录奠基文献")) return;
  const n = netState.nodeMap[id];
  if (!n) return;
  if (btn) {
    btn.classList.add("is-saved");
    playStarBurst(btn);
  }
  bumpSavedNavBadge();
  await api("/api/papers/save", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      id: n.id,
      doi: n.doi || "",
      title: n.title,
      publication_year: n.year || null,
      journal_name: n.journal_name || "",
      publisher_name: n.publisher_name || "",
      authors: n.authors || "",
      cited_by_count: n.cited_by_count || 0,
      is_oa: !!n.is_oa,
      oa_status: n.oa_status || "",
      oa_url: n.oa_url || "",
      abstract: n.abstract || "",
      referenced_works: n.referenced_works || [],
    }),
  });
  state.savedPaperIds.add(n.id);
  showToast(`已收录奠基文献：${n.title.slice(0, 28)}…`);
  await Promise.all([loadOverview(), loadCitationNetwork(false)]);
};

function renderNetworkInspector() {
  const box = document.getElementById("net-inspector");
  if (!box) return;
  const n = netState.selectedId ? netState.nodeMap[netState.selectedId] : null;
  if (!n) {
    if (!netState.nodes.length) {
      box.innerHTML = `<div class="text-xs text-stone-400 text-center py-10">暂无可展示的文献节点</div>`;
      return;
    }
    const ranked = [...netState.nodes]
      .sort((a, b) => (b.in_deg + b.out_deg) - (a.in_deg + a.out_deg) || (b.cited_by_count || 0) - (a.cited_by_count || 0))
      .slice(0, 10);
    box.innerHTML = `
      <div class="pb-2 border-b border-stone-200">
        <div class="text-xs font-bold text-[#1c1917]">核心枢纽与高引节点</div>
        <div class="text-[11px] text-stone-500 mt-0.5">点击任意文献定位并高亮其引文脉络</div>
      </div>
      <div class="space-y-2">
        ${ranked
          .map(
            (it) => `
          <button type="button" onclick="focusNetworkNode('${esc(it.id)}')" class="w-full text-left p-2.5 rounded border border-stone-200 hover:border-[#bf462b] bg-[#faf9f6] transition space-y-1">
            <div class="flex items-center justify-between gap-2 text-[10px]">
              <span class="inline-flex items-center gap-1.5 font-medium ${it.kind === "cocited" ? "text-[#92400e]" : "text-stone-600"}">
                <span class="w-2 h-2 rounded-full shrink-0" style="background:${esc(it.folder_color || "#1b2a4a")}"></span>
                ${it.kind === "cocited" ? `共引奠基 · ${it.shared_by}篇共引` : esc(it.folder_name || "未分类")}
              </span>
              <span class="font-mono text-stone-400">${it.year || "-"} · 被引 ${it.cited_by_count || 0}</span>
            </div>
            <div class="text-xs font-semibold text-[#1c1917] leading-snug">${esc(it.title)}</div>
          </button>`
          )
          .join("")}
      </div>
    `;
    return;
  }

  const visEdges = getVisibleNetworkEdges();
  const citesList = visEdges
    .filter((e) => (e.kind === "direct" || e.kind === "cocited") && e.source === n.id)
    .map((e) => netState.nodeMap[e.target])
    .filter(Boolean);
  const citedByList = visEdges
    .filter((e) => (e.kind === "direct" || e.kind === "cocited") && e.target === n.id)
    .map((e) => netState.nodeMap[e.source])
    .filter(Boolean);
  const coupledList = visEdges
    .filter((e) => e.kind === "coupling" && (e.source === n.id || e.target === n.id))
    .map((e) => ({ node: netState.nodeMap[e.source === n.id ? e.target : e.source], weight: e.weight }))
    .filter((x) => x.node);

  const linkHref = n.oa_url || (n.doi ? (n.doi.startsWith("http") ? n.doi : `https://doi.org/${n.doi}`) : "");
  const renderMiniList = (items, emptyText) =>
    items.length
      ? items
          .map(
            (m) => `
          <button type="button" onclick="focusNetworkNode('${esc(m.id)}')" class="w-full text-left px-2.5 py-1.5 rounded bg-[#f8f7f4] hover:bg-[#faf0ec] border border-stone-200 text-[11px] leading-snug transition">
            <div class="font-medium text-[#1c1917]">${esc(m.title)}</div>
            <div class="text-[10px] text-stone-400 mt-0.5">${m.year || "-"} · ${esc(m.journal_name || "-")}</div>
          </button>`
          )
          .join("")
      : `<div class="text-[11px] text-stone-400">${emptyText}</div>`;

  box.innerHTML = `
    <div class="flex items-center justify-between gap-2 pb-2 border-b border-stone-200">
      <span class="inline-flex items-center gap-1.5 text-[11px] font-semibold ${n.kind === "cocited" ? "text-[#92400e]" : "text-[#1b2a4a]"}">
        <span class="w-2.5 h-2.5 rounded-full" style="background:${esc(n.folder_color || "#1b2a4a")}"></span>
        ${n.kind === "cocited" ? `高频共引文献（被 ${n.shared_by} 篇收藏共同引用）` : `已收藏 · ${esc(n.folder_name || "未分类")}`}
      </span>
      <button type="button" onclick="clearNetworkSelection()" class="text-[11px] text-stone-400 hover:text-[#1c1917]">返回总览</button>
    </div>

    <div class="space-y-1.5">
      <h4 class="font-editorial text-sm font-bold text-[#1c1917] leading-snug">
        ${safeHttpUrl(linkHref) ? `<a href="${esc(safeHttpUrl(linkHref))}" target="_blank" rel="noopener" class="hover:text-[#bf462b] hover:underline">${esc(n.title)}</a>` : esc(n.title)}
      </h4>
      <div class="text-[11px] text-stone-500">${n.year || "-"} · ${esc(n.journal_name || "学术文献")} · 被引 ${n.cited_by_count || 0}</div>
      ${n.authors ? `<div class="text-[11px] text-stone-500">作者：${esc(n.authors)}</div>` : ""}
      ${
        n.tags && n.tags.length
          ? `<div class="flex flex-wrap gap-1 pt-1">${n.tags.map((t) => `<span class="px-1.5 py-0.5 rounded bg-[#faf6f2] border border-[#e6c8ba] text-[#9c351e] text-[10px]">${esc(t)}</span>`).join("")}</div>`
          : ""
      }
      ${n.user_note ? `<div class="p-2 rounded bg-[#faf9f6] border-l-2 border-[#eab308] text-[11px] text-stone-700">${esc(n.user_note)}</div>` : ""}
      ${
        n.kind === "cocited"
          ? `<div class="pt-1.5">
               <button type="button" onclick="saveCocitedNode('${esc(n.id)}', this)" class="btn-save-star w-full justify-center px-3 py-1.5 rounded border border-[#eab308] bg-[#fffbeb] text-[#92400e] hover:bg-[#fef3c7] text-xs font-medium">
                 ${STAR_ICON_SVG}<span class="save-label">一键补收至我的文献库</span>
               </button>
             </div>`
          : ""
      }
    </div>

    <div class="space-y-2 pt-2 border-t border-stone-100">
      <div class="text-[11px] font-semibold text-[#bf462b]">指向引用（引用了 ${citesList.length} 篇）</div>
      <div class="space-y-1.5">${renderMiniList(citesList, "当前筛选集合内暂无出边引用")}</div>
    </div>

    <div class="space-y-2 pt-2 border-t border-stone-100">
      <div class="text-[11px] font-semibold text-[#1b2a4a]">被本库引用（被 ${citedByList.length} 篇引用）</div>
      <div class="space-y-1.5">${renderMiniList(citedByList, "当前筛选集合内暂无入边被引")}</div>
    </div>

    ${
      coupledList.length
        ? `<div class="space-y-2 pt-2 border-t border-stone-100">
             <div class="text-[11px] font-semibold text-stone-600">参考文献耦合（共享 ≥2 篇引文 · ${coupledList.length} 篇）</div>
             <div class="space-y-1.5">
               ${coupledList
                 .map(
                   (c) => `
                 <button type="button" onclick="focusNetworkNode('${esc(c.node.id)}')" class="w-full text-left px-2.5 py-1.5 rounded bg-[#f8f7f4] hover:bg-stone-100 border border-stone-200 text-[11px]">
                   <div class="font-medium text-[#1c1917]">${esc(c.node.title)}</div>
                   <div class="text-[10px] text-stone-500 mt-0.5">共享 ${c.weight} 篇参考文献 · ${c.node.year || "-"}</div>
                 </button>`
                 )
                 .join("")}
             </div>
           </div>`
        : ""
    }
  `;
}

async function loadCitationNetwork(forceSync = false) {
  stopNetworkLoop();
  bindNetworkCanvasEvents();
  const metaEl = document.getElementById("net-stats-meta");
  const emptyOverlay = document.getElementById("net-empty-overlay");
  if (metaEl) metaEl.textContent = forceSync ? "正在从 OpenAlex 同步参考文献脉络..." : "正在构建引文与共引网络...";

  // Ensure folder/tag selectors are populated even if user jumps straight to network tab
  if (!state.zoteroFolders.length && !state.zoteroTags.length) {
    try {
      const fMeta = await api("/api/papers/folders");
      renderZoteroSidebar(fMeta);
    } catch {}
  }

  const folderId = document.getElementById("net-folder-select")?.value || "";
  const tag = document.getElementById("net-tag-select")?.value || "";
  const showCocited = document.getElementById("net-show-cocited")?.checked !== false;
  const params = new URLSearchParams({
    include_cocited: String(showCocited),
    force_sync: String(forceSync),
  });
  if (folderId) params.set("folder_id", folderId);
  if (tag) params.set("tag", tag);

  try {
    const data = await api(`/api/papers/network?${params.toString()}`);
    const canvas = document.getElementById("citation-network-canvas");
    if (canvas) {
      const rect = canvas.getBoundingClientRect();
      netState.width = Math.max(300, rect.width || 640);
      netState.height = Math.max(360, rect.height || 480);
    }

    const s = data.stats || {};
    if (metaEl) {
      metaEl.textContent = `已收藏 ${s.saved_count || 0} 篇 · 直接互引 ${s.direct_edges || 0} 条 · 共引奠基 ${s.cocited_hubs || 0} 篇 · 文献耦合 ${s.coupling_edges || 0} 组`;
    }

    const rawNodes = data.nodes || [];
    const rawEdges = data.edges || [];
    const MAX_SAVED_NET_NODES = 80;
    const MAX_SAVED_NET_EDGES = 220;
    let cappedNodes = rawNodes;
    let cappedEdges = rawEdges;
    let netCapped = false;
    if (rawNodes.length > MAX_SAVED_NET_NODES) {
      netCapped = true;
      const degMap = {};
      rawEdges.forEach((e) => {
        degMap[e.source] = (degMap[e.source] || 0) + 1;
        degMap[e.target] = (degMap[e.target] || 0) + 1;
      });
      cappedNodes = [...rawNodes]
        .sort((a, b) =>
          (a.kind === "cocited" ? 1 : 0) - (b.kind === "cocited" ? 1 : 0) ||
          (b.shared_by || 0) - (a.shared_by || 0) ||
          (degMap[b.id] || 0) - (degMap[a.id] || 0) ||
          (b.cited_by_count || 0) - (a.cited_by_count || 0)
        )
        .slice(0, MAX_SAVED_NET_NODES);
      const keepIds = new Set(cappedNodes.map((n) => n.id));
      cappedEdges = rawEdges.filter((e) => keepIds.has(e.source) && keepIds.has(e.target));
    }
    if (cappedEdges.length > MAX_SAVED_NET_EDGES) {
      netCapped = true;
      cappedEdges = [...cappedEdges]
        .sort((a, b) =>
          (a.kind === "direct" ? 0 : 1) - (b.kind === "direct" ? 0 : 1) ||
          Number(b.weight || 1) - Number(a.weight || 1)
        )
        .slice(0, MAX_SAVED_NET_EDGES);
    }
    if (netCapped && metaEl) {
      metaEl.textContent += ` · 图谱已精选 ${cappedNodes.length}/${rawNodes.length} 节点、${cappedEdges.length}/${rawEdges.length} 连边`;
    }
    if (!cappedNodes.length) {
      netState.nodes = [];
      netState.edges = [];
      netState.nodeMap = {};
      netState.selectedId = null;
      if (emptyOverlay) emptyOverlay.classList.remove("hidden");
      drawCitationNetwork();
      renderNetworkInspector();
      return;
    }
    if (emptyOverlay) emptyOverlay.classList.add("hidden");

    // Golden-angle spiral initial layout so graph converges gracefully
    netState.nodes = cappedNodes.map((n, idx) => {
      const angle = idx * 2.39996;
      const rad = 36 + Math.sqrt(idx + 1) * 34;
      const r =
        n.kind === "cocited"
          ? Math.min(18, 9 + (n.shared_by || 2) * 1.6)
          : Math.min(20, 8 + Math.sqrt(n.cited_by_count || 0) * 0.55 + ((n.in_deg || 0) + (n.out_deg || 0)) * 1.5);
      return { ...n, x: Math.cos(angle) * rad, y: Math.sin(angle) * rad, vx: 0, vy: 0, r };
    });
    netState.nodeMap = {};
    netState.nodes.forEach((n) => {
      netState.nodeMap[n.id] = n;
    });
    netState.edges = cappedEdges;
    netState.stats = s;
    if (netState.selectedId && !netState.nodeMap[netState.selectedId]) netState.selectedId = null;
    netState.tx = 0;
    netState.ty = 0;
    netState.scale = netState.width < 480 ? 0.82 : 1;

    renderNetworkInspector();
    wakeNetworkSim(180);
  } catch (err) {
    if (metaEl) metaEl.textContent = `加载失败：${err.message}`;
  }
}

// ---------- AI Literature Review Workbench ----------
async function initReviewWorkbench() {
  // Restore user's custom BYOK settings from localStorage (never stored on server)
  document.getElementById("rv-custom-url").value = localStorage.getItem("gji_rv_url") || "https://api.deepseek.com/v1";
  document.getElementById("rv-custom-model").value = localStorage.getItem("gji_rv_model") || "deepseek-chat";
  document.getElementById("rv-custom-key").value = localStorage.getItem("gji_rv_key") || "";

  const [rows, health] = await Promise.all([
    api("/api/papers/saved"),
    api("/api/health").catch(() => ({ llm_configured: false })),
  ]);

  const statusEl = document.getElementById("rv-default-api-status");
  if (statusEl) {
    statusEl.textContent = health.llm_configured
      ? "本站 API 已就绪"
      : "本站暂未配置 Key（将用免费汇编或自定义 API）";
  }

  const box = document.getElementById("rv-saved-checklist");
  if (!rows.length) {
    box.innerHTML = state.currentUser
      ? `<div class="text-stone-400 py-2">暂无收藏论文。可将上方「文献来源」切为 <b>由本站自动检索文献</b>，或先去「前沿论文检索」收藏论文。</div>`
      : `<div class="text-stone-500 py-2">请先 <button type="button" onclick="openAuthModal()" class="text-[#bf462b] font-semibold underline">登录账号</button> 读取您的个人收藏论文，或将上方「文献来源」切为 <b>由本站自动检索文献</b> 直接生成综述。</div>`;
    return;
  }
  const preSet = Array.isArray(state.reviewPreselectIds) ? new Set(state.reviewPreselectIds) : null;
  state.reviewPreselectIds = null;
  box.innerHTML = rows
    .map(
      (p) => `
      <label class="flex items-start gap-2 p-1.5 rounded hover:bg-white cursor-pointer">
        <input type="checkbox" class="rv-paper-cb mt-0.5 accent-[#bf462b]" value="${esc(p.id)}" ${!preSet || preSet.has(p.id) ? "checked" : ""} />
        <span class="leading-snug"><b class="text-[#1c1917]">${esc(p.title)}</b> <span class="text-stone-400">(${esc(p.publication_year || "-")} · ${esc(p.journal_name || "-")})</span></span>
      </label>`
    )
    .join("");
}

window.fillReviewPreset = (type) => {
  if (type === "deepseek") {
    document.getElementById("rv-custom-url").value = "https://api.deepseek.com/v1";
    document.getElementById("rv-custom-model").value = "deepseek-chat";
  } else if (type === "gemini") {
    document.getElementById("rv-custom-url").value = "https://generativelanguage.googleapis.com/v1beta/openai";
    document.getElementById("rv-custom-model").value = "gemini-2.5-flash";
  } else {
    document.getElementById("rv-custom-url").value = "https://api.openai.com/v1";
    document.getElementById("rv-custom-model").value = "gpt-4o-mini";
  }
};

function renderInlineMd(raw) {
  let s = esc(raw);
  s = s.replace(/\*\*(.+?)\*\*/g, '<strong class="font-semibold text-[#1c1917]">$1</strong>');
  s = s.replace(/\*([^*]+)\*/g, '<em class="italic">$1</em>');
  s = s.replace(/`([^`]+)`/g, '<code class="px-1 py-0.5 rounded bg-stone-100 text-[#9c351e] text-xs font-mono">$1</code>');
  s = s.replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener" class="text-[#bf462b] hover:underline break-all">$1</a>');
  return s;
}

function renderReviewMarkdown(md) {
  const lines = (md || "").replace(/\r\n/g, "\n").split("\n");
  const out = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Markdown table
    if (trimmed.startsWith("|") && i + 1 < lines.length && /^\|?[\s:-]+\|/.test(lines[i + 1].trim())) {
      const parseRow = (row) =>
        row
          .trim()
          .replace(/^\|/, "")
          .replace(/\|$/, "")
          .split("|")
          .map((c) => c.trim());
      const headers = parseRow(line);
      i += 2; // skip header and separator
      const bodyRows = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        bodyRows.push(parseRow(lines[i]));
        i += 1;
      }
      out.push(`
        <div class="overflow-x-auto my-3 border border-stone-200 rounded">
          <table class="w-full text-xs border-collapse">
            <thead>
              <tr class="bg-[#f8f7f4] border-b border-stone-200 text-[#1c1917]">
                ${headers.map((h) => `<th class="text-left py-2 px-2.5 font-semibold whitespace-nowrap">${renderInlineMd(h)}</th>`).join("")}
              </tr>
            </thead>
            <tbody>
              ${bodyRows
                .map(
                  (r) =>
                    `<tr class="border-b border-stone-100 hover:bg-[#faf9f6]">${r
                      .map((c) => `<td class="py-2 px-2.5 align-top text-stone-700">${renderInlineMd(c)}</td>`)
                      .join("")}</tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `);
      continue;
    }

    // Headings
    if (trimmed.startsWith("#### ")) {
      out.push(`<h4 class="text-sm font-bold text-[#1c1917] mt-4 mb-1.5">${renderInlineMd(trimmed.slice(5))}</h4>`);
      i += 1;
      continue;
    }
    if (trimmed.startsWith("### ")) {
      out.push(`<h3 class="font-editorial text-base font-bold text-[#1c1917] mt-5 mb-2">${renderInlineMd(trimmed.slice(4))}</h3>`);
      i += 1;
      continue;
    }
    if (trimmed.startsWith("## ")) {
      out.push(`<h2 class="font-editorial text-lg font-bold text-[#bf462b] mt-6 mb-2.5 pb-1 border-b border-stone-200">${renderInlineMd(trimmed.slice(3))}</h2>`);
      i += 1;
      continue;
    }
    if (trimmed.startsWith("# ")) {
      out.push(`<h1 class="font-editorial text-xl font-bold text-[#1c1917] mb-3">${renderInlineMd(trimmed.slice(2))}</h1>`);
      i += 1;
      continue;
    }

    // Blockquote
    if (trimmed.startsWith("> ")) {
      const qLines = [];
      while (i < lines.length && lines[i].trim().startsWith("> ")) {
        qLines.push(renderInlineMd(lines[i].trim().slice(2)));
        i += 1;
      }
      out.push(`<blockquote class="border-l-2 border-[#bf462b] bg-[#faf6f2] px-3 py-2 text-xs text-stone-700 my-2.5 space-y-1">${qLines.join("<br/>")}</blockquote>`);
      continue;
    }

    // Bullet list
    if (/^[-*] /.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^[-*] /.test(lines[i].trim())) {
        items.push(`<li class="leading-relaxed">${renderInlineMd(lines[i].trim().slice(2))}</li>`);
        i += 1;
      }
      out.push(`<ul class="list-disc pl-5 my-2 space-y-1 text-stone-700">${items.join("")}</ul>`);
      continue;
    }

    // Normal paragraph
    out.push(`<p class="my-2 leading-relaxed text-stone-700">${renderInlineMd(trimmed)}</p>`);
    i += 1;
  }

  return out.join("");
}

// ---------- TAB 3: Publisher Hub Sub-Views ----------
function getFilterParams() {
  const params = new URLSearchParams();
  const sector = document.getElementById("filter-sector").value;
  const pub = document.getElementById("filter-publisher").value;
  const cat = document.getElementById("filter-category").value;
  const q = document.getElementById("filter-q").value.trim();
  const starred = document.getElementById("filter-starred").checked;
  if (sector) params.set("sector", sector);
  if (pub) params.set("publisher_id", pub);
  if (cat) params.set("category", cat);
  if (q) params.set("q", q);
  if (state.radarMediaFilter) params.set("source_q", state.radarMediaFilter);
  if (starred) params.set("starred", "1");
  return params;
}

async function loadMediaSourcesMeta() {
  try {
    const res = await api("/api/media-sources");
    const el = document.getElementById("radar-media-meta");
    if (el && res) {
      el.textContent = `已接入 ${res.cn_count || 0} 个国内媒体 + ${res.global_count || 0} 个国际信源 · 每日自动抓取`;
    }
  } catch {}
}

function cleanIntelSummary(title, summary) {
  let s = String(summary || "").trim();
  if (!s) return "";
  s = s.replace(/^【[^】]{1,80}】\s*/, "");
  s = s.replace(/(?:支持站内「阅读全文」或点击标题直达原网页[。.]?|点击(?:阅读|查看)全文[。.]?|阅读全文[。.]?)\s*$/g, "").trim();
  const norm = (str) => String(str || "").replace(/[\s\u3000"'“”‘’「」『』《》〈〉（）()【】\[\]、，。！？；：,:;.!?·\-—_]/g, "").toLowerCase();
  const nt = norm(title);
  const ns = norm(s);
  if (!ns || (nt && ns === nt)) return "";
  return s;
}

function formatIntelSourceHtml(sourceTitle, fallbackType) {
  const raw = String(sourceTitle || fallbackType || "").trim();
  if (!raw) return "";
  const parts = raw.split(/\s*·\s*/).map((p) => p.trim()).filter((p) => p && p !== "各大媒体");
  if (parts.length <= 1) {
    return `出处：<span class="text-stone-600 font-medium">${esc(parts[0] || raw)}</span>`;
  }
  const platform = parts[0];
  const rest = parts.slice(1).join(" · ");
  return `平台：<span class="text-stone-700 font-medium">${esc(platform)}</span><span class="text-stone-300 mx-1">|</span><span>栏目/聚合：${esc(rest)}</span>`;
}

async function loadIntelligence() {
  const params = getFilterParams();
  loadMediaSourcesMeta();
  const items = await api(`/api/intelligence?${params.toString()}`);
  const container = document.getElementById("intel-list");

  if (!items.length) {
    container.innerHTML = `<div class="bg-white border border-[#e5e2dc] rounded p-10 text-center text-stone-400 text-sm">当前筛选条件下暂无情报条目。</div>`;
    return;
  }

  container.innerHTML = items
    .map((it) => {
      const tags = (it.tags || "")
        .split(",")
        .filter((t) => t.trim())
        .map((t) => `<span class="px-2 py-0.5 rounded tag-muted text-[11px]">${esc(t.trim())}</span>`)
        .join("");
      const citeHtml = formatIntelSourceHtml(it.source_title, it.source_type) + (it.page_number ? `, p.${esc(it.page_number)}` : "");
      const cleanSum = cleanIntelSummary(it.title, it.summary);
      const isEnglish = !/[\u4e00-\u9fff]/.test(it.title || "");
      const pubLabel = !isEnglish && it.publisher_name_zh ? it.publisher_name_zh : it.publisher_name;
      return `
        <article class="bg-white border border-[#e5e2dc] hover:border-stone-400 rounded p-4 sm:p-5 transition">
          <div class="flex flex-wrap items-start justify-between gap-2 text-xs">
            <div class="flex flex-wrap items-center gap-2">
              <span class="px-2 py-0.5 rounded tag-ssci font-medium">${esc(SECTOR_LABELS[it.publisher_sector] || it.publisher_sector)}</span>
              <span class="font-semibold text-[#1c1917]">${esc(pubLabel)}</span>
              ${it.segment_name ? `<span class="text-stone-500">· ${esc(it.segment_name)}</span>` : ""}
              <span class="px-2 py-0.5 rounded ${getCategoryPillClass(it.category)}">${esc(CATEGORY_LABELS[it.category] || it.category)}</span>
              <span class="text-stone-400 font-mono">${esc(it.event_date)}</span>
            </div>
            <div class="flex flex-wrap items-center gap-1.5">
              <button type="button" onclick="openArticleReader(${it.id})" class="px-2.5 py-1 rounded border border-[#bf462b] bg-[#faf6f2] text-[#bf462b] hover:bg-[#bf462b] hover:text-white font-medium transition">阅读全文</button>
              ${safeHttpUrl(it.source_url) && !it.source_url.includes("news.google.com") ? `<a href="${esc(safeHttpUrl(it.source_url))}" target="_blank" rel="noopener" class="px-2 py-1 rounded border border-stone-300 text-stone-700 hover:border-[#1c1917]">原网页 ↗</a>` : ""}
              ${isEnglish ? `<button type="button" data-app-act="intel-tr" data-id="${Number(it.id)}" data-title="${esc(it.title)}" data-summary="${esc(it.summary)}" class="px-2 py-1 rounded border border-stone-300 text-stone-700 hover:border-[#1b2a4a]">中文翻译</button>` : ""}
              <button type="button" data-starred="${it.starred ? 1 : 0}" onclick="toggleStar(${it.id}, this)" class="btn-save-star ${it.starred ? "is-saved" : ""} px-2 py-1 rounded border border-stone-300 text-stone-600 hover:border-[#eab308] hover:text-[#92400e]">${STAR_ICON_SVG}<span class="save-label">${it.starred ? "已标星" : "标星"}</span></button>
              <span class="px-2 py-1 rounded border ${it.verified ? "border-emerald-300 bg-emerald-50 text-emerald-800" : "border-stone-200 bg-stone-50 text-stone-500"}">${it.verified ? "已核验" : "待核验"}</span>
            </div>
          </div>

          <h3 class="font-editorial text-base font-bold text-[#1c1917] mt-2 leading-snug">
            <button type="button" onclick="openArticleReader(${it.id})" class="text-left hover:text-[#bf462b] hover:underline transition">${esc(it.title)}</button>
          </h3>
          ${cleanSum ? `<p class="text-sm text-stone-600 mt-1.5 leading-relaxed">${esc(cleanSum)}</p>` : ""}
          <div id="intel-zh-${it.id}" class="hidden mt-2.5 p-3 rounded bg-[#f4f7fb] border border-slate-200 text-xs"></div>

          ${
            it.evidence_quote
              ? `<div class="mt-2.5 p-2.5 rounded bg-[#f8f7f4] border-l-2 border-[#bf462b] text-xs text-stone-600">
                   <span class="font-medium text-stone-800">摘录：</span>${esc(it.evidence_quote)}
                 </div>`
              : ""
          }

          <div class="mt-3 flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap gap-1.5">${tags}</div>
            <div class="text-xs text-stone-400">${citeHtml}</div>
          </div>
        </article>
      `;
    })
    .join("");
}

window.toggleStar = async (id, btnOrVal) => {
  if (!requireLoginForLibrary("标星收藏情报")) return;
  const isBtn = btnOrVal && typeof btnOrVal === "object";
  const prevVal = isBtn ? (btnOrVal.dataset.starred === "1" ? 1 : 0) : (btnOrVal ? 0 : 1);
  const nextVal = isBtn ? (prevVal === 1 ? 0 : 1) : btnOrVal;
  if (isBtn) {
    btnOrVal.dataset.starred = String(nextVal);
    btnOrVal.classList.toggle("is-saved", nextVal === 1);
    const lbl = btnOrVal.querySelector(".save-label");
    if (lbl) lbl.textContent = nextVal === 1 ? "已标星" : "标星";
    if (nextVal === 1) playStarBurst(btnOrVal);
  }
  try {
    await api(`/api/intelligence/${id}/star`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ starred: nextVal }),
    });
    if (document.getElementById("filter-starred")?.checked && nextVal === 0) {
      await Promise.all([loadIntelligence(), loadOverview()]);
    } else {
      loadOverview();
    }
  } catch (err) {
    if (isBtn) {
      btnOrVal.dataset.starred = String(prevVal);
      btnOrVal.classList.toggle("is-saved", prevVal === 1);
      const lbl = btnOrVal.querySelector(".save-label");
      if (lbl) lbl.textContent = prevVal === 1 ? "已标星" : "标星";
    }
    showToast(err.message || "标星失败", true);
  }
};

window.toggleVerify = async (id, val) => {
  await api(`/api/intelligence/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ verified: val }) });
  await Promise.all([loadIntelligence(), loadOverview()]);
};

function detectPubRegion(hq) {
  const s = (hq || "").toLowerCase();
  if (s.includes("east asia") || s.includes("china") || s.includes("japan") || s.includes("korea")) return "EAST_ASIA";
  if (s.includes("latin america") || s.includes("brazil") || s.includes("mexico") || s.includes("spain")) return "LATAM";
  return "WEST";
}

const REGION_LABELS = { WEST: "欧美", EAST_ASIA: "东亚", LATAM: "拉美" };

function renderPublishers() {
  let list = state.pubSectorFilter ? state.publishers.filter((p) => p.sector === state.pubSectorFilter) : state.publishers;
  if (state.pubRegionFilter) {
    if (state.pubRegionFilter === "CHINA") {
      list = list.filter((p) => (p.hq_country || "").toLowerCase().includes("china"));
    } else {
      list = list.filter((p) => detectPubRegion(p.hq_country) === state.pubRegionFilter);
    }
  }
  if (!list.length) {
    document.getElementById("publisher-grid").innerHTML = `<div class="lg:col-span-2 bg-white border border-[#e5e2dc] rounded p-10 text-center text-stone-400 text-sm">当前筛选条件下暂无出版商记录。</div>`;
    return;
  }
  document.getElementById("publisher-grid").innerHTML = list
    .map(
      (p) => {
        const reg = detectPubRegion(p.hq_country);
        return `
      <div class="bg-white border border-[#e5e2dc] rounded p-5 flex flex-col">
        <div class="flex items-start justify-between gap-3">
          <div>
            <div class="flex flex-wrap items-center gap-1.5 text-xs">
              <span class="px-2 py-0.5 rounded tag-ssci font-medium">${esc(SECTOR_LABELS[p.sector] || p.sector)}</span>
              <span class="px-2 py-0.5 rounded tag-muted text-[11px]">${REGION_LABELS[reg]}</span>
              <span class="text-stone-400">${esc(p.hq_country)} · ${esc(p.currency)} · 财年止 ${esc(p.fiscal_year_end)}</span>
            </div>
            <h3 class="font-editorial text-base font-bold text-[#1c1917] mt-1.5">${esc(p.name)} <span class="text-sm font-normal text-stone-500">${esc(p.name_zh)}</span></h3>
          </div>
          <button onclick="jumpToPublisher('${esc(p.id)}')" class="text-xs px-2.5 py-1 rounded border border-stone-300 text-stone-700 hover:border-[#bf462b] hover:text-[#bf462b] shrink-0">
            ${p.intel_count} 条情报
          </button>
        </div>
        <p class="text-xs text-stone-600 mt-2 leading-relaxed">${esc(p.description)}</p>
        <div class="mt-3 pt-3 border-t border-stone-100 space-y-2 flex-1">
          <div class="text-xs font-semibold text-stone-500">业务板块双口径映射</div>
          ${p.segments
            .map(
              (s) => `
            <div class="p-2.5 rounded bg-[#f8f7f4] border border-stone-200/70 text-xs">
              <div class="flex flex-wrap items-center justify-between gap-1">
                <span class="font-semibold text-[#1c1917]">${esc(s.raw_name)}</span>
                <span class="px-2 py-0.5 rounded bg-white border border-stone-200 text-stone-600">${esc(s.standard_category)}</span>
              </div>
              ${s.core_products ? `<div class="text-stone-500 mt-1">核心产品：${esc(s.core_products)}</div>` : ""}
              ${s.strategic_focus ? `<div class="text-stone-600 mt-0.5">战略焦点：${esc(s.strategic_focus)}</div>` : ""}
            </div>`
            )
            .join("")}
        </div>
        <div class="mt-3 pt-2 border-t border-stone-100 flex items-center justify-between text-xs text-stone-400">
          <span>母公司：${esc(p.parent_group)}</span>
          ${safeHttpUrl(p.ir_url) ? `<a href="${esc(safeHttpUrl(p.ir_url))}" target="_blank" rel="noopener" class="text-[#bf462b] hover:underline">年报官网</a>` : ""}
        </div>
      </div>`;
      }
    )
    .join("");
}

window.jumpToPublisher = (pubId) => {
  document.getElementById("filter-sector").value = "";
  document.getElementById("filter-category").value = "";
  document.getElementById("filter-publisher").value = pubId;
  switchPubSub("radar");
};

// ---------- SUB 2.5: China Domestic Publishers & Short-Drama Module ----------
function getCdGroupBadgeClass(gt) {
  if (gt === "GAME_BENCHMARK") return "bg-[#eef2ff] text-[#312e81] border border-[#c7d2fe]";
  if (gt === "DIGITAL_BENCHMARK") return "bg-[#faf0ec] text-[#9c351e] border border-[#e6c8ba]";
  if (gt === "PRIVATE_BOOK") return "tag-esci";
  if (gt === "TRAD_PRESS") return "tag-oa";
  return "tag-ssci";
}

function getCategoryPillClass(cat) {
  if (cat === "SHORT_DRAMA") return "bg-[#faf0ec] text-[#9c351e] border border-[#e6c8ba] font-medium";
  if (cat === "WEB_FICTION") return "bg-[#e7f4ee] text-[#166534] border border-[#bbf7d0] font-medium";
  if (cat === "GAMING") return "bg-[#eef2ff] text-[#312e81] border border-[#c7d2fe] font-medium";
  return "tag-esci";
}

function renderVerticalGroupTabs(cfg) {
  const host = document.getElementById("cd-group-tabs");
  if (!host) return;
  host.innerHTML = cfg.groupTabs
    .map((t) => {
      const active = (state.cdGroupFilter || "") === t.value;
      const cls = active
        ? "cd-group-btn sub-tab-active px-3 py-1.5 rounded text-xs border"
        : "cd-group-btn px-3 py-1.5 rounded text-xs border border-stone-300 bg-white text-stone-700 hover:border-stone-500";
      return `<button type="button" data-cd-group="${esc(t.value)}" class="${cls}">${esc(t.label)}</button>`;
    })
    .join("");
  host.querySelectorAll(".cd-group-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.cdGroupFilter = btn.dataset.cdGroup || "";
      renderVerticalGroupTabs(VERTICAL_CONFIG[state.activeVertical] || VERTICAL_CONFIG.SHORT_DRAMA);
      loadChinaShortDramaProfiles();
    });
  });
}

function openVerticalTab(track) {
  const tk = VERTICAL_CONFIG[track] ? track : "SHORT_DRAMA";
  const cfg = VERTICAL_CONFIG[tk];
  state.activeVertical = tk;
  state.cdGroupFilter = "";
  state.cdStageFilter = "";
  state.cdIntelScope = tk;
  state.cdMediaFilter = "";

  const setTxt = (id, v) => {
    const el = document.getElementById(id);
    if (el) el.textContent = v;
  };
  setTxt("cd-eyebrow", cfg.eyebrow);
  setTxt("cd-hero-title", cfg.heroTitle);
  setTxt("cd-hero-desc", cfg.heroDesc);
  setTxt("cd-matrix-title", cfg.matrixTitle);
  setTxt("cd-stream-title", cfg.streamTitle);
  setTxt("btn-cd-ai-prompt", cfg.aiBtn);
  setTxt("cd-kpi-lbl-1", cfg.kpi[0].label);
  setTxt("cd-kpi-lbl-2", cfg.kpi[1].label);
  setTxt("cd-kpi-sub-2", cfg.kpi[1].sub);
  setTxt("cd-kpi-lbl-3", cfg.kpi[2].label);
  setTxt("cd-kpi-sub-3", cfg.kpi[2].sub);
  setTxt("cd-kpi-lbl-4", cfg.kpi[3].label);

  const profQ = document.getElementById("cd-profile-q");
  if (profQ) {
    profQ.value = "";
    profQ.placeholder = cfg.searchPlaceholder;
  }
  const stageSel = document.getElementById("cd-stage-filter");
  if (stageSel) stageSel.value = "";
  const pubSel = document.getElementById("cd-intel-publisher");
  if (pubSel) pubSel.value = "";
  const intelQ = document.getElementById("cd-intel-q");
  if (intelQ) intelQ.value = "";

  const scopeTrackBtn = document.getElementById("btn-cd-scope-track");
  if (scopeTrackBtn) {
    scopeTrackBtn.dataset.cdScope = tk;
    scopeTrackBtn.textContent = cfg.scopeLabel;
  }
  document.querySelectorAll(".cd-scope-btn").forEach((b) => {
    const active = (b.dataset.cdScope || "") === tk;
    b.className = active
      ? "cd-scope-btn sub-tab-active px-2.5 py-1.5 rounded text-xs border"
      : "cd-scope-btn px-2.5 py-1.5 rounded text-xs border border-stone-300 bg-white text-stone-700";
  });
  document.querySelectorAll(".cd-media-btn").forEach((b) => {
    const active = (b.dataset.cdMedia || "") === "";
    b.className = active
      ? "cd-media-btn sub-tab-active px-2 py-0.5 rounded border"
      : "cd-media-btn px-2 py-0.5 rounded border border-stone-300 bg-white text-stone-700 hover:border-[#bf462b] hover:text-[#bf462b]";
  });

  renderVerticalGroupTabs(cfg);
  loadChinaShortDrama();
}

function getCdStageBadgeClass(st) {
  if (st === "SCALED") return "bg-[#1c1917] text-white";
  if (st === "PILOT") return "bg-[#bf462b] text-white";
  if (st === "EXPLORING") return "bg-[#f5f4f0] text-[#1b2a4a] border border-stone-300";
  return "bg-stone-100 text-stone-500 border border-stone-200";
}

function getCdIntelParams() {
  const params = new URLSearchParams();
  params.set("region", "CN");
  if (state.cdIntelScope) params.set("category", state.cdIntelScope);
  if (state.cdMediaFilter) params.set("source_q", state.cdMediaFilter);
  const pub = document.getElementById("cd-intel-publisher")?.value || "";
  const q = document.getElementById("cd-intel-q")?.value.trim() || "";
  if (pub) params.set("publisher_id", pub);
  if (q) params.set("q", q);
  return params;
}

async function loadChinaShortDramaProfiles() {
  const tk = state.activeVertical || "SHORT_DRAMA";
  const cfg = VERTICAL_CONFIG[tk] || VERTICAL_CONFIG.SHORT_DRAMA;
  const params = new URLSearchParams();
  if (state.cdGroupFilter) params.set("group_type", state.cdGroupFilter);
  if (state.cdStageFilter) params.set("stage", state.cdStageFilter);
  const q = document.getElementById("cd-profile-q")?.value.trim() || "";
  if (q) params.set("q", q);

  const data = await api(`/api/verticals/${encodeURIComponent(tk)}/profiles?${params.toString()}`);
  const s = data.summary || {};
  const setTxt = (id, v) => {
    const el = document.getElementById(id);
    if (el) el.textContent = v;
  };
  setTxt("cd-kpi-total", s.total ?? 0);
  setTxt("cd-kpi-cn-total", s.china_publishers_total ?? 0);
  setTxt("cd-kpi-trad", s[cfg.kpi[1].key] ?? 0);
  setTxt("cd-kpi-private", s[cfg.kpi[2].key] ?? 0);
  setTxt("cd-kpi-digital", s[cfg.kpi[3].key] ?? 0);
  setTxt("cd-kpi-active", (s.scaled_count || 0) + (s.pilot_count || 0));

  const rows = data.profiles || [];
  setTxt("cd-matrix-meta", `当前显示 ${rows.length} / ${s.total ?? rows.length} 家主体`);

  const tableEl = document.getElementById("cd-matrix-table");
  const cardsEl = document.getElementById("cd-matrix-cards");
  if (!rows.length) {
    if (tableEl) {
      tableEl.innerHTML = `<tbody><tr><td class="py-10 text-center text-stone-400">当前筛选条件下暂无该业务档案。</td></tr></tbody>`;
    }
    if (cardsEl) {
      cardsEl.innerHTML = `<div class="p-8 text-center text-stone-400 text-xs border border-stone-200 rounded">当前筛选条件下暂无该业务档案。</div>`;
    }
    return;
  }

  if (tableEl) {
    const thead = `
      <thead>
        <tr class="bg-[#1e1e1e] text-stone-100">
          <th class="text-left py-2.5 px-3 font-semibold min-w-[165px]">主体与推进阶段</th>
          <th class="text-left py-2.5 px-2.5 font-semibold min-w-[140px]">切入路径与模式</th>
          <th class="text-left py-2.5 px-2.5 font-semibold min-w-[180px]">${esc(cfg.colWorks)}</th>
          <th class="text-left py-2.5 px-2.5 font-semibold min-w-[155px]">商业化与变现</th>
          <th class="text-left py-2.5 px-2.5 font-semibold min-w-[155px]">${esc(cfg.colAi)}</th>
          <th class="text-left py-2.5 px-2.5 font-semibold min-w-[180px]">财务表现与策略要点</th>
        </tr>
      </thead>
    `;
    const tbody = rows
      .map((r) => {
        const gLabel = SHORT_DRAMA_GROUP_LABELS[r.group_type] || r.group_type;
        const stLabel = SHORT_DRAMA_STAGE_LABELS[r.stage] || r.stage;
        const platChips = (r.platforms || "")
          .split(/[、,，]+/)
          .map((x) => x.trim())
          .filter(Boolean)
          .slice(0, 4)
          .map((x) => `<span class="px-1.5 py-0.5 rounded bg-stone-100 border border-stone-200 text-stone-600 text-[10px]">${esc(x)}</span>`)
          .join("");
        return `
          <tr class="border-b border-stone-200 hover:bg-[#faf9f6] align-top">
            <td class="py-3 px-3">
              <div class="font-editorial font-bold text-sm text-[#1c1917] leading-snug">${esc(r.publisher_name_zh || r.publisher_name)}</div>
              <div class="text-[11px] text-stone-500 mt-0.5">${esc(r.parent_group || r.publisher_name)}</div>
              <div class="flex flex-wrap items-center gap-1 mt-1.5">
                <span class="px-1.5 py-0.5 rounded text-[10px] font-medium ${getCdGroupBadgeClass(r.group_type)}">${esc(gLabel)}</span>
                <span class="px-1.5 py-0.5 rounded text-[10px] font-medium ${getCdStageBadgeClass(r.stage)}">${esc(stLabel)}</span>
              </div>
              <div class="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
                <button type="button" onclick="filterChinaDramaIntelByPub('${esc(r.publisher_id)}')" class="text-[#bf462b] hover:underline font-medium">查看动态 (${r.intel_count || 0})</button>
                ${safeHttpUrl(r.ir_url) ? `<a href="${esc(safeHttpUrl(r.ir_url))}" target="_blank" rel="noopener" class="text-stone-400 hover:text-stone-700 hover:underline">官网</a>` : ""}
              </div>
            </td>
            <td class="py-3 px-2.5 text-stone-700 leading-relaxed font-medium">${esc(r.entry_mode || "-")}</td>
            <td class="py-3 px-2.5 leading-relaxed">
              <div class="text-[#1c1917]">${esc(r.representative_works || "-")}</div>
              ${platChips ? `<div class="flex flex-wrap gap-1 mt-1.5">${platChips}</div>` : ""}
            </td>
            <td class="py-3 px-2.5 text-stone-700 leading-relaxed">${esc(r.monetization || "-")}</td>
            <td class="py-3 px-2.5 text-stone-700 leading-relaxed">${esc(r.ai_usage || "-")}</td>
            <td class="py-3 px-2.5 leading-relaxed">
              <div class="p-2 rounded bg-[#faf6f2] border border-[#e6c8ba]/70 text-stone-800">${esc(r.financial_note || "-")}</div>
              ${r.source_note ? `<div class="text-[10px] text-stone-400 mt-1">来源：${esc(r.source_note)}</div>` : ""}
            </td>
          </tr>
        `;
      })
      .join("");
    tableEl.innerHTML = `${thead}<tbody>${tbody}</tbody>`;
  }

  if (cardsEl) {
    cardsEl.innerHTML = rows
      .map((r) => {
        const gLabel = SHORT_DRAMA_GROUP_LABELS[r.group_type] || r.group_type;
        const stLabel = SHORT_DRAMA_STAGE_LABELS[r.stage] || r.stage;
        return `
          <div class="rounded border border-[#e5e2dc] bg-[#faf9f6] p-3.5 space-y-2.5 text-xs">
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <div class="font-editorial font-bold text-sm text-[#1c1917]">${esc(r.publisher_name_zh || r.publisher_name)}</div>
                <div class="text-[11px] text-stone-500 mt-0.5 truncate">${esc(r.parent_group || r.publisher_name)}</div>
              </div>
              <button type="button" onclick="filterChinaDramaIntelByPub('${esc(r.publisher_id)}')" class="px-2 py-1 rounded border border-stone-300 bg-white text-[#bf462b] text-[11px] font-medium shrink-0">动态 (${r.intel_count || 0})</button>
            </div>
            <div class="flex flex-wrap gap-1.5">
              <span class="px-2 py-0.5 rounded text-[10px] font-medium ${getCdGroupBadgeClass(r.group_type)}">${esc(gLabel)}</span>
              <span class="px-2 py-0.5 rounded text-[10px] font-medium ${getCdStageBadgeClass(r.stage)}">${esc(stLabel)}</span>
            </div>
            <div class="space-y-1.5 leading-relaxed">
              <div class="p-2 rounded bg-white border border-stone-200/70"><span class="font-semibold text-[#1c1917]">切入路径：</span><span class="text-stone-700">${esc(r.entry_mode || "-")}</span></div>
              <div class="p-2 rounded bg-white border border-stone-200/70"><span class="font-semibold text-[#1c1917]">${esc(cfg.cardWorksLabel)}：</span><span class="text-stone-700">${esc(r.representative_works || "-")}</span>${r.platforms ? `<div class="text-[11px] text-stone-500 mt-0.5">渠道：${esc(r.platforms)}</div>` : ""}</div>
              <div class="p-2 rounded bg-white border border-stone-200/70"><span class="font-semibold text-[#1c1917]">商业化：</span><span class="text-stone-700">${esc(r.monetization || "-")}</span></div>
              <div class="p-2 rounded bg-white border border-stone-200/70"><span class="font-semibold text-[#1c1917]">${esc(cfg.cardAiLabel)}：</span><span class="text-stone-700">${esc(r.ai_usage || "-")}</span></div>
              <div class="p-2 rounded bg-[#faf6f2] border border-[#e6c8ba]/80"><span class="font-semibold text-[#9c351e]">财报与策略：</span><span class="text-stone-800">${esc(r.financial_note || "-")}</span></div>
            </div>
            ${r.source_note ? `<div class="text-[10px] text-stone-400">来源：${esc(r.source_note)}</div>` : ""}
          </div>
        `;
      })
      .join("");
  }
}

async function loadChinaShortDramaIntel() {
  const params = getCdIntelParams();
  const items = await api(`/api/intelligence?${params.toString()}`);
  const container = document.getElementById("cd-intel-list");
  if (!container) return;

  if (!items.length) {
    container.innerHTML = `<div class="bg-white border border-[#e5e2dc] rounded p-10 text-center text-stone-400 text-sm">当前筛选条件下暂无国内出版与短剧动态。</div>`;
    return;
  }

  container.innerHTML = items
    .map((it) => {
      const tags = (it.tags || "")
        .split(",")
        .filter((t) => t.trim())
        .map((t) => `<span class="px-2 py-0.5 rounded tag-muted text-[11px]">${esc(t.trim())}</span>`)
        .join("");
      const citeHtml = formatIntelSourceHtml(it.source_title, it.source_type) + (it.page_number ? `, p.${esc(it.page_number)}` : "");
      const cleanSum = cleanIntelSummary(it.title, it.summary);
      const isEnglish = !/[\u4e00-\u9fff]/.test(it.title || "");
      return `
        <article class="bg-white border border-[#e5e2dc] hover:border-stone-400 rounded p-4 sm:p-5 transition">
          <div class="flex flex-wrap items-start justify-between gap-2 text-xs">
            <div class="flex flex-wrap items-center gap-2">
              <span class="font-semibold text-[#1c1917]">${esc(it.publisher_name_zh || it.publisher_name)}</span>
              ${it.segment_name ? `<span class="text-stone-500">· ${esc(it.segment_name)}</span>` : ""}
              <span class="px-2 py-0.5 rounded ${getCategoryPillClass(it.category)}">${esc(CATEGORY_LABELS[it.category] || it.category)}</span>
              <span class="text-stone-400 font-mono">${esc(it.event_date)}</span>
            </div>
            <div class="flex flex-wrap items-center gap-1.5">
              <button type="button" onclick="openArticleReader(${it.id})" class="px-2.5 py-1 rounded border border-[#bf462b] bg-[#faf6f2] text-[#bf462b] hover:bg-[#bf462b] hover:text-white font-medium transition">阅读全文</button>
              ${safeHttpUrl(it.source_url) && !it.source_url.includes("news.google.com") ? `<a href="${esc(safeHttpUrl(it.source_url))}" target="_blank" rel="noopener" class="px-2 py-1 rounded border border-stone-300 text-stone-700 hover:border-[#1c1917]">原网页 ↗</a>` : ""}
              ${isEnglish ? `<button type="button" data-app-act="intel-tr" data-id="${Number(it.id)}" data-title="${esc(it.title)}" data-summary="${esc(it.summary)}" class="px-2 py-1 rounded border border-stone-300 text-stone-700 hover:border-[#1b2a4a]">中文翻译</button>` : ""}
              <button type="button" data-starred="${it.starred ? 1 : 0}" onclick="toggleStar(${it.id}, this)" class="btn-save-star ${it.starred ? "is-saved" : ""} px-2 py-1 rounded border border-stone-300 text-stone-600 hover:border-[#eab308] hover:text-[#92400e]">${STAR_ICON_SVG}<span class="save-label">${it.starred ? "已标星" : "标星"}</span></button>
              <span class="px-2 py-1 rounded border ${it.verified ? "border-emerald-300 bg-emerald-50 text-emerald-800" : "border-stone-200 bg-stone-50 text-stone-500"}">${it.verified ? "已核验" : "待核验"}</span>
            </div>
          </div>

          <h3 class="font-editorial text-base font-bold text-[#1c1917] mt-2 leading-snug">
            <button type="button" onclick="openArticleReader(${it.id})" class="text-left hover:text-[#bf462b] hover:underline transition">${esc(it.title)}</button>
          </h3>
          ${cleanSum ? `<p class="text-sm text-stone-600 mt-1.5 leading-relaxed">${esc(cleanSum)}</p>` : ""}
          <div id="intel-zh-${it.id}" class="hidden mt-2.5 p-3 rounded bg-[#f4f7fb] border border-slate-200 text-xs"></div>

          ${
            it.evidence_quote
              ? `<div class="mt-2.5 p-2.5 rounded bg-[#f8f7f4] border-l-2 border-[#bf462b] text-xs text-stone-600">
                   <span class="font-medium text-stone-800">研判要点 / 摘录：</span>${esc(it.evidence_quote)}
                 </div>`
              : ""
          }

          <div class="mt-3 flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap gap-1.5">${tags}</div>
            <div class="text-xs text-stone-400">${citeHtml}</div>
          </div>
        </article>
      `;
    })
    .join("");
}

window.filterChinaDramaIntelByPub = (pubId) => {
  const sel = document.getElementById("cd-intel-publisher");
  if (sel) sel.value = pubId;
  // Switch to all domestic intel so publishers with non-SHORT_DRAMA items (e.g. CITIC AI corpus) also show up
  state.cdIntelScope = "";
  document.querySelectorAll(".cd-scope-btn").forEach((b) => {
    const active = (b.dataset.cdScope || "") === "";
    b.className = active
      ? "cd-scope-btn sub-tab-active px-2.5 py-1.5 rounded text-xs border"
      : "cd-scope-btn px-2.5 py-1.5 rounded text-xs border border-stone-300 bg-white text-stone-700";
  });
  loadChinaShortDramaIntel();
  document.getElementById("cd-intel-section")?.scrollIntoView({ behavior: "smooth", block: "start" });
};

async function loadChinaShortDrama() {
  await Promise.all([loadChinaShortDramaProfiles(), loadChinaShortDramaIntel()]);
}

async function loadEcosystemAndGovernance() {
  const govSector = document.getElementById("gov-sector").value;
  const [lifecycle, governance] = await Promise.all([
    api("/api/lifecycle"),
    api(`/api/governance?sector=${encodeURIComponent(govSector)}`),
  ]);

  const stages = [
    ["discovery", "1. 发现与检索"],
    ["writing_preprint", "2. 写作与预印本"],
    ["submission_review", "3. 投稿与评审"],
    ["publishing_platform", "4. 出版与宿主"],
    ["research_evaluation", "5. 科研评价与计量"],
    ["cris_ai_workflow", "6. 机构 CRIS 与 AI"],
  ];

  const thead = `
    <thead>
      <tr class="bg-[#1e1e1e] text-stone-100">
        <th class="text-left py-2.5 px-3 font-semibold">出版商 / 基础设施</th>
        ${stages.map(([, label]) => `<th class="text-left py-2.5 px-2.5 font-semibold">${esc(label)}</th>`).join("")}
      </tr>
    </thead>
  `;
  const tbody = lifecycle
    .map(
      (r) => `
      <tr class="border-b border-stone-200 hover:bg-[#f8f7f4]">
        <td class="py-3 px-3 font-semibold text-[#1c1917] align-top whitespace-nowrap">
          <div>${esc(r.publisher_name)}</div>
          <div class="text-[11px] font-normal text-stone-500">${esc(r.publisher_name_zh)}</div>
        </td>
        ${stages
          .map(
            ([key], idx) => `
          <td class="py-2.5 px-2.5 align-top">
            <div class="p-2 rounded border ${
              idx >= 4 ? "bg-[#faf6f2] border-[#e6c8ba] text-[#1c1917] font-medium" : "bg-[#f8f7f4] border-stone-200 text-stone-700"
            } leading-snug">${esc(r[key] || "-")}</div>
          </td>`
          )
          .join("")}
      </tr>`
    )
    .join("");
  document.getElementById("lifecycle-table").innerHTML = `${thead}<tbody>${tbody}</tbody>`;

  document.getElementById("governance-grid").innerHTML = governance
    .map(
      (g) => `
      <div class="rounded border border-[#e5e2dc] p-4 bg-[#faf9f6]">
        <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <span class="px-2 py-0.5 rounded text-[11px] tag-ssci">${esc(SECTOR_LABELS[g.sector] || g.sector)}</span>
            <h4 class="font-editorial text-sm font-bold text-[#1c1917] mt-1">${esc(g.publisher_name)} <span class="font-normal text-stone-500 text-xs">${esc(g.publisher_name_zh)}</span></h4>
          </div>
          <span class="px-2 py-0.5 rounded tag-esci text-xs font-medium">${esc(g.ai_licensing_stance)}</span>
        </div>
        <div class="space-y-2 text-xs">
          <div class="p-2 rounded bg-white border border-stone-200/70"><span class="font-semibold text-[#1c1917]">AI 版权政策：</span><span class="text-stone-600">${esc(g.ai_author_policy)}</span></div>
          <div class="p-2 rounded bg-white border border-stone-200/70"><span class="font-semibold text-[#1c1917]">OA 与转换协议：</span><span class="text-stone-600">${esc(g.oa_ta_strategy)}</span></div>
          <div class="p-2 rounded bg-white border border-stone-200/70"><span class="font-semibold text-[#1c1917]">科研评价立场：</span><span class="text-stone-600">${esc(g.eval_reform_stance)}</span></div>
          <div class="p-2 rounded bg-white border border-stone-200/70"><span class="font-semibold text-[#1c1917]">学术诚信治理：</span><span class="text-stone-600">${esc(g.integrity_measures)}</span></div>
        </div>
      </div>`
    )
    .join("");
}

let chartJsPromise = null;
function ensureChartJs() {
  if (window.Chart) return Promise.resolve();
  if (!chartJsPromise) {
    chartJsPromise = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = "/static/chart.umd.min.js?v=4.4.3";
      s.onload = () => resolve();
      s.onerror = () => {
        chartJsPromise = null;
        s.remove();
        reject(new Error("Chart.js 加载失败"));
      };
      document.head.appendChild(s);
    });
  }
  return chartJsPromise;
}

async function loadMatrixAndFinancials() {
  const sector = document.getElementById("matrix-sector").value;
  const [matrixData, items, financials] = await Promise.all([
    api(`/api/matrix?sector=${encodeURIComponent(sector)}`),
    api(`/api/intelligence?sector=${encodeURIComponent(sector)}&limit=30`),
    api("/api/financials"),
    ensureChartJs().catch(() => {}),
  ]);

  const pubGroups = {};
  const pubMeta = {};
  financials.forEach((f) => {
    if (!pubGroups[f.publisher_name]) {
      pubGroups[f.publisher_name] = [];
      pubMeta[f.publisher_name] = { name: f.publisher_name, nameZh: f.publisher_name_zh || "" };
    }
    pubGroups[f.publisher_name].push(f);
  });
  const pubLabels = Object.keys(pubGroups);
  const isMobileViewport = window.innerWidth < 640;
  const chartLabels = pubLabels.map((p) => {
    if (!isMobileViewport) return p;
    const zh = (pubMeta[p] && pubMeta[p].nameZh ? pubMeta[p].nameZh : "").replace(/（.*?）|\(.*?\)/g, "").trim();
    if (zh) return zh.length > 9 ? `${zh.slice(0, 8)}…` : zh;
    return p.length > 16 ? `${p.slice(0, 15)}…` : p;
  });
  const maxSegs = Math.max(1, ...pubLabels.map((p) => pubGroups[p].length));
  const palette = ["#1b2a4a", "#bf462b", "#eab308", "#57534e", "#2f6f4e"];
  const datasets = [];
  for (let i = 0; i < maxSegs; i++) {
    datasets.push({
      label: `板块 ${i + 1}`,
      backgroundColor: palette[i % palette.length],
      borderRadius: 2,
      data: pubLabels.map((p) => (pubGroups[p][i] ? pubGroups[p][i].revenue_usd_m : 0)),
      segmentMeta: pubLabels.map((p) => (pubGroups[p][i] ? pubGroups[p][i] : null)),
    });
  }

  if (state.charts.financials) state.charts.financials.destroy();
  state.charts.financials = new Chart(document.getElementById("chart-financials").getContext("2d"), {
    type: "bar",
    data: { labels: chartLabels, datasets },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: {
          stacked: true,
          ticks: { font: { size: isMobileViewport ? 10 : 12 } },
          title: { display: true, text: "营收规模（百万美元）", font: { size: isMobileViewport ? 11 : 12 } },
        },
        y: {
          stacked: true,
          ticks: { autoSkip: false, font: { size: isMobileViewport ? 11 : 12 } },
        },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            title: (items) => {
              if (!items || !items.length) return "";
              const rawName = pubLabels[items[0].dataIndex] || items[0].label;
              const zh = pubMeta[rawName] && pubMeta[rawName].nameZh ? ` ${pubMeta[rawName].nameZh}` : "";
              return `${rawName}${zh}`;
            },
            label: (ctx) => {
              const meta = ctx.dataset.segmentMeta[ctx.dataIndex];
              return meta ? `${meta.segment_name}: $${meta.revenue_usd_m}M${meta.margin_pct ? ` (利润率 ${meta.margin_pct}%)` : ""}` : "";
            },
          },
        },
      },
    },
  });

  const catData = (state.overview && state.overview.by_category) || [];
  if (state.charts.categories) state.charts.categories.destroy();
  state.charts.categories = new Chart(document.getElementById("chart-categories").getContext("2d"), {
    type: "doughnut",
    data: {
      labels: catData.map((c) => CATEGORY_LABELS[c.category] || c.category),
      datasets: [{ data: catData.map((c) => c.count), backgroundColor: ["#1b2a4a", "#bf462b", "#eab308", "#2f6f4e", "#78716c", "#a8a29e", "#9c351e", "#0f766e", "#4338ca"], borderWidth: 2, borderColor: "#ffffff" }],
    },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom", labels: { boxWidth: 12, font: { size: 11 } } } } },
  });

  const catCodes = Object.keys(matrixData.categories);
  const thead = `<thead><tr class="bg-[#f8f7f4] border-b border-stone-300 text-xs text-stone-600"><th class="text-left py-2.5 px-3">出版商</th>${catCodes.map((c) => `<th class="text-center py-2.5 px-2">${esc(matrixData.categories[c])}</th>`).join("")}<th class="text-center py-2.5 px-3">合计</th></tr></thead>`;
  const tbody = matrixData.rows
    .map((r) => {
      const cells = catCodes
        .map((c) => {
          const v = r.counts[c] || 0;
          const cls = v === 0 ? "text-stone-300" : v >= 3 ? "bg-[#bf462b] text-white font-bold cursor-pointer" : "bg-stone-200 text-[#1c1917] font-semibold cursor-pointer";
          const click = v > 0 ? `onclick="drillMatrix('${esc(r.id)}','${esc(c)}')"` : "";
          return `<td class="text-center py-2 px-2 border-b border-stone-100"><span ${click} class="inline-block min-w-[26px] py-0.5 px-2 rounded ${cls}">${v}</span></td>`;
        })
        .join("");
      return `<tr class="hover:bg-[#f8f7f4]"><td class="py-2 px-3 border-b border-stone-100"><span class="font-medium text-[#1c1917]">${esc(r.name)}</span></td>${cells}<td class="text-center py-2 px-3 border-b border-stone-100 font-bold text-stone-700">${r.total}</td></tr>`;
    })
    .join("");
  document.getElementById("matrix-table").innerHTML = `${thead}<tbody>${tbody}</tbody>`;

  document.getElementById("timeline-container").innerHTML = items
    .map(
      (it) => `
      <div class="relative">
        <span class="absolute -left-[29px] top-1.5 w-2.5 h-2.5 rounded-full bg-[#bf462b] ring-4 ring-white"></span>
        <div class="text-xs text-stone-500 font-mono">${esc(it.event_date)} · ${esc(it.publisher_name)} · ${esc(CATEGORY_LABELS[it.category] || it.category)}</div>
        <div class="font-editorial text-sm font-bold text-[#1c1917] mt-0.5">${esc(it.title)}</div>
        <p class="text-xs text-stone-600 mt-1 leading-relaxed">${esc(it.summary)}</p>
      </div>`
    )
    .join("");
}

window.drillMatrix = (pubId, cat) => {
  document.getElementById("filter-sector").value = "";
  document.getElementById("filter-publisher").value = pubId;
  document.getElementById("filter-category").value = cat;
  switchPubSub("radar");
};

// ---------- PDF Workbench ----------
async function loadDocuments() {
  const docs = await api("/api/documents");
  const list = document.getElementById("doc-list");
  if (!docs.length) {
    list.innerHTML = `<div class="text-xs text-stone-400 py-6 text-center">暂无已上传年报文档。</div>`;
    return;
  }
  list.innerHTML = docs
    .map(
      (d) => `
      <div class="p-3 rounded border ${state.currentDocId === d.id ? "border-[#bf462b] bg-[#faf6f2]" : "border-stone-200 hover:bg-stone-50"} cursor-pointer" onclick="openDocument(${d.id})">
        <div class="flex items-start justify-between gap-2">
          <div class="font-semibold text-[#1c1917] text-xs">${esc(d.title)}</div>
          <button onclick="event.stopPropagation(); deleteDoc(${d.id})" class="text-xs text-stone-400 hover:text-[#9c351e]">删除</button>
        </div>
        <div class="text-xs text-stone-500 mt-1">${esc(d.publisher_name)} · FY ${esc(d.fiscal_year || "-")} · ${d.page_count} 页</div>
      </div>`
    )
    .join("");
}

window.openDocument = async (docId) => {
  state.currentDocId = docId;
  await loadDocuments();
  await loadDocumentPages();
};

async function loadDocumentPages() {
  if (!state.currentDocId) return;
  const topic = document.getElementById("pdf-page-topic").value;
  const q = document.getElementById("pdf-page-q").value.trim();
  const data = await api(`/api/documents/${state.currentDocId}/pages?topic=${encodeURIComponent(topic)}&q=${encodeURIComponent(q)}`);
  state.currentDocMeta = data.document;
  document.getElementById("doc-viewer-title").textContent = `${data.document.title} (${data.document.publisher_name})`;
  document.getElementById("doc-viewer-meta").textContent = `共 ${data.document.page_count} 页 · 当前显示 ${data.pages.length} 页`;
  const dl = document.getElementById("btn-download-cleaned");
  dl.href = `/api/documents/${state.currentDocId}/download-cleaned`;
  dl.classList.remove("hidden");

  const container = document.getElementById("doc-pages-container");
  if (!data.pages.length) {
    container.innerHTML = `<div class="text-stone-400 text-center py-8 text-xs">未匹配到符合条件的页面。</div>`;
    return;
  }
  container.innerHTML = data.pages
    .map((p) => {
      const badges = (p.detected_topics || "").split(",").filter(Boolean).map((t) => `<span class="px-1.5 py-0.5 rounded tag-muted text-[11px]">${esc(CATEGORY_LABELS[t] || t)}</span>`).join("");
      const preview = p.cleaned_text.length > 900 ? p.cleaned_text.slice(0, 900) + "..." : p.cleaned_text;
      return `
        <div class="p-3.5 rounded border border-stone-200 bg-[#faf9f6]">
          <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="px-2 py-0.5 rounded bg-[#1c1917] text-white text-xs font-mono">Page ${p.page_number}</span>
              ${badges}
            </div>
            <button onclick="extractPageToCard(${p.page_number})" class="px-2.5 py-1 text-xs rounded border border-stone-300 bg-white hover:border-[#bf462b] hover:text-[#bf462b] font-medium">转为证据条目</button>
          </div>
          <p class="text-xs text-stone-700 whitespace-pre-line leading-relaxed" id="page-text-${p.page_number}">${esc(preview)}</p>
        </div>
      `;
    })
    .join("");
}

window.extractPageToCard = (pageNum) => {
  const doc = state.currentDocMeta;
  const quoteEl = document.getElementById(`page-text-${pageNum}`);
  document.getElementById("in-doc-id").value = doc.id;
  document.getElementById("in-publisher").value = doc.publisher_id;
  populateSegmentSelect(doc.publisher_id);
  document.getElementById("in-source-title").value = `${doc.title}`;
  document.getElementById("in-page").value = pageNum;
  document.getElementById("in-quote").value = (quoteEl ? quoteEl.textContent : "").slice(0, 450);
  document.getElementById("in-title").value = `${doc.publisher_name} 年报要点 (p.${pageNum})`;
  document.getElementById("modal-intel").classList.remove("hidden");
};

window.deleteDoc = async (docId) => {
  if (!confirm("确定删除该年报 PDF？")) return;
  await api(`/api/documents/${docId}`, { method: "DELETE" });
  if (state.currentDocId === docId) state.currentDocId = null;
  showToast("已删除年报文档");
  await Promise.all([loadDocuments(), loadOverview()]);
};

// ---------- RSS & Logs ----------
async function loadRssAndLogs() {
  const [sources, logs] = await Promise.all([api("/api/rss"), api("/api/fetch-logs")]);
  document.getElementById("rss-list").innerHTML = sources
    .map(
      (s) => `
      <div class="py-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <div class="font-medium text-[#1c1917]">${esc(s.name)} <span class="text-xs text-stone-400 ml-1">[${esc(s.default_sector)}]</span></div>
          <div class="text-xs text-stone-500 break-all">${esc(s.url)}</div>
          <div class="text-[11px] text-stone-400 mt-0.5">上次同步：${esc(s.last_fetched_at || "尚未执行")}</div>
        </div>
        <button onclick="deleteRss(${s.id})" class="px-2.5 py-1 text-xs rounded border border-stone-300 text-stone-600 hover:text-[#9c351e]">删除</button>
      </div>`
    )
    .join("");

  document.getElementById("fetch-logs").innerHTML = logs.length
    ? logs.map((l) => `<div class="p-2.5 rounded bg-[#f8f7f4] border border-stone-200 flex flex-wrap justify-between gap-2"><span><span class="font-mono text-stone-500">${esc(l.run_at)}</span> · <b>${esc(l.status)}</b> · ${esc(l.message)}</span><span class="text-stone-400">${esc(l.trigger_type)}</span></div>`).join("")
    : `<div class="text-stone-400">暂无同步记录。</div>`;
}

window.deleteRss = async (id) => {
  try {
    await api(`/api/rss/${id}`, { method: "DELETE" });
    showToast("已删除信源");
    loadRssAndLogs();
  } catch (err) {
    showToast(err.message, true);
  }
};

async function triggerFetch() {
  showToast("正在同步全球出版与科研评价动态...");
  try {
    const res = await api("/api/rss/fetch", { method: "POST" });
    showToast(res.message);
    await Promise.all([loadOverview(), loadIntelligence(), loadRssAndLogs()]);
  } catch (err) {
    showToast(`同步失败：${err.message}`, true);
  }
}

// ---------- In-App Full-Text Article Reader Modal (with Progressive English -> Chinese Translation) ----------
let currentReaderIntelId = null;
let currentReaderArticle = null;
let currentReaderMode = "orig"; // orig | bilingual | zh
let readerTranslateRunning = false;
let readerTranslateRunId = 0;

function closeArticleReader() {
  readerTranslateRunId += 1;
  readerTranslateRunning = false;
  document.getElementById("modal-article-reader")?.classList.add("hidden");
  document.body.style.overflow = "";
}

function getReaderPlainTextForCopy() {
  const art = currentReaderArticle;
  if (!art) return "";
  const url = (art.resolved_url || "").trim();
  const paras = Array.isArray(art.paragraphs) ? art.paragraphs : [];
  const zhMap = art.paragraphs_zh || {};
  const titleLine =
    currentReaderMode === "zh" && art.title_zh
      ? art.title_zh
      : currentReaderMode === "bilingual" && art.title_zh
        ? `${art.title}\n${art.title_zh}`
        : art.title;
  const header = `${titleLine}\n来源：${art.source_title} (${art.event_date})${url ? `\n链接：${url}` : ""}\n\n`;
  if (!paras.length) {
    const sum = currentReaderMode !== "orig" && art.summary_zh ? `${art.summary_zh}` : `${art.summary || ""}`;
    return header + sum + (art.evidence_quote ? `\n\n${art.evidence_quote}` : "");
  }
  const lines = paras.map((p, i) => {
    const zh = zhMap[String(i)] || "";
    if (currentReaderMode === "zh") return zh || p;
    if (currentReaderMode === "bilingual") return zh ? `${p}\n${zh}` : p;
    return p;
  });
  return header + lines.join("\n\n");
}

function syncReaderModeButtons() {
  document.querySelectorAll(".reader-mode-btn").forEach((b) => {
    const active = b.dataset.readerMode === currentReaderMode;
    b.className = active
      ? "reader-mode-btn sub-tab-active px-2.5 py-1 rounded border text-[11px]"
      : "reader-mode-btn px-2.5 py-1 rounded border border-stone-300 bg-white text-stone-700 hover:border-[#1b2a4a] text-[11px]";
  });
}

function syncReaderTranslateStatus() {
  const art = currentReaderArticle;
  const bar = document.getElementById("reader-tr-bar");
  const statusEl = document.getElementById("reader-tr-status");
  const btn = document.getElementById("btn-reader-translate");
  if (!art || !bar || !statusEl || !btn) return;

  if (!art.is_english) {
    bar.classList.add("hidden");
    return;
  }
  bar.classList.remove("hidden");
  syncReaderModeButtons();

  const total = (art.paragraphs || []).length;
  const zhMap = art.paragraphs_zh || {};
  const doneCnt = total ? art.paragraphs.filter((_, i) => !!zhMap[String(i)]).length : (art.summary_zh ? 1 : 0);
  const eng = art.translate_engine ? `${art.translate_engine} · ` : "";

  if (readerTranslateRunning) {
    btn.textContent = "停止翻译";
    btn.className = "px-3 py-1 rounded bg-[#9c351e] hover:bg-[#7c2815] text-white font-medium text-[11px] transition";
    statusEl.textContent = total ? `正在逐段翻译 ${doneCnt}/${total} 段...` : "正在翻译摘要...";
  } else if ((total > 0 && doneCnt >= total) || (total === 0 && art.summary_zh)) {
    btn.textContent = "重新翻译";
    btn.className = "px-3 py-1 rounded border border-slate-300 bg-white hover:border-[#1b2a4a] text-slate-700 font-medium text-[11px] transition";
    statusEl.textContent = total ? `${eng}已译完 ${doneCnt}/${total} 段（已缓存）` : `${eng}摘要已翻译`;
  } else if (doneCnt > 0) {
    btn.textContent = "继续翻译";
    btn.className = "px-3 py-1 rounded bg-[#1b2a4a] hover:bg-[#bf462b] text-white font-medium text-[11px] transition";
    statusEl.textContent = `${eng}已译 ${doneCnt}/${total} 段`;
  } else {
    btn.textContent = "翻译全文";
    btn.className = "px-3 py-1 rounded bg-[#1b2a4a] hover:bg-[#bf462b] text-white font-medium text-[11px] transition";
    statusEl.textContent = total ? `英文原文共 ${total} 段 · ${getCurrentTranslateShortLabel()}` : `英文摘要 · ${getCurrentTranslateShortLabel()}`;
  }
}

function renderReaderContent() {
  const art = currentReaderArticle;
  const bodyEl = document.getElementById("reader-body");
  const titleEl = document.getElementById("reader-title");
  const titleZhEl = document.getElementById("reader-title-zh");
  const noteEl = document.getElementById("reader-meta-note");
  if (!art || !bodyEl) return;

  if (currentReaderMode === "zh" && art.title_zh) {
    if (titleEl) titleEl.textContent = art.title_zh;
    if (titleZhEl) {
      titleZhEl.textContent = art.title || "";
      titleZhEl.className = "text-xs text-stone-500 mt-0.5 leading-snug";
    }
  } else {
    if (titleEl) titleEl.textContent = art.title || "";
    if (titleZhEl) {
      if (currentReaderMode === "bilingual" && art.title_zh) {
        titleZhEl.textContent = art.title_zh;
        titleZhEl.className = "text-sm font-semibold text-[#1b2a4a] mt-1 leading-snug";
      } else {
        titleZhEl.className = "hidden";
      }
    }
  }

  const paras = Array.isArray(art.paragraphs) ? art.paragraphs : [];
  const zhMap = art.paragraphs_zh || {};
  const blocks = [];

  if (paras.length >= 2 || (art.word_count || 0) >= 120) {
    if (noteEl) {
      noteEl.textContent = `已提取正文约 ${art.word_count || 0} 字${art.cached ? "（缓存秒开）" : ""}`;
    }
    paras.forEach((p, idx) => {
      const zh = zhMap[String(idx)] || "";
      const isShortHeading = p.length <= 58 && !/[。！？.!?]$/.test(p);
      if (currentReaderMode === "orig") {
        blocks.push(
          isShortHeading
            ? `<h4 class="font-editorial font-bold text-[#1c1917] text-base pt-2">${esc(p)}</h4>`
            : `<p class="text-stone-800">${esc(p)}</p>`
        );
      } else if (currentReaderMode === "zh") {
        if (zh) {
          blocks.push(
            isShortHeading
              ? `<h4 class="font-editorial font-bold text-[#1c1917] text-base pt-2">${esc(zh)}</h4>`
              : `<p class="text-stone-800">${esc(zh)}</p>`
          );
        } else {
          blocks.push(
            `<p class="text-stone-400 text-xs sm:text-sm italic border-l-2 border-stone-200 pl-3">${esc(p)}${readerTranslateRunning ? ' <span class="not-italic text-[10px] text-[#1b2a4a] ml-1">[待译]</span>' : ""}</p>`
          );
        }
      } else {
        // bilingual
        const enHtml = isShortHeading
          ? `<h4 class="font-editorial font-bold text-[#1c1917] text-base pt-2">${esc(p)}</h4>`
          : `<p class="text-stone-700">${esc(p)}</p>`;
        const zhHtml = zh
          ? `<p class="${isShortHeading ? "font-semibold text-[#1b2a4a] text-sm" : "text-[#1b2a4a] text-sm sm:text-[15px]"} mt-1.5 pl-3 border-l-2 border-[#1b2a4a]/40 bg-[#f4f7fb]/80 py-1.5 pr-2.5 rounded-r">${esc(zh)}</p>`
          : (readerTranslateRunning ? `<div class="mt-1 text-[11px] text-slate-400 pl-3">等待翻译该段...</div>` : "");
        blocks.push(`<div class="space-y-0.5">${enHtml}${zhHtml}</div>`);
      }
    });
  } else {
    if (noteEl) {
      noteEl.textContent = "原站点有防爬/付费墙或动态渲染限制，已展示核心摘要与直达原网页入口";
    }
    blocks.push(`
      <div class="p-3.5 rounded bg-[#faf6f2] border border-[#e6c8ba] text-xs text-stone-700 leading-relaxed">
        <div class="font-semibold text-[#9c351e] mb-1">站内正文提取提示</div>
        该媒体原页面存在动态渲染、登录或防抓取限制，暂无法直接抽取出完整正文段落。您可以先阅读下方情报摘要，或点击右下角按钮直接跳转至媒体原网页阅读。
      </div>
    `);
    if (art.summary) {
      if (currentReaderMode === "zh" && art.summary_zh) {
        blocks.push(`<p class="text-stone-800">${esc(art.summary_zh)}</p>`);
      } else if (currentReaderMode === "bilingual" && art.summary_zh) {
        blocks.push(`<p class="text-stone-700">${esc(art.summary)}</p><p class="text-[#1b2a4a] pl-3 border-l-2 border-[#1b2a4a]/40 bg-[#f4f7fb]/80 py-2 pr-3 rounded-r">${esc(art.summary_zh)}</p>`);
      } else {
        blocks.push(`<p class="text-stone-800">${esc(art.summary)}</p>`);
      }
    }
    if (art.evidence_quote && art.evidence_quote !== art.summary) {
      blocks.push(
        `<blockquote class="p-3.5 rounded bg-[#f8f7f4] border-l-2 border-[#bf462b] text-xs sm:text-sm text-stone-700">${esc(art.evidence_quote)}</blockquote>`
      );
    }
    if (paras.length === 1) {
      const z0 = zhMap["0"] || "";
      if (currentReaderMode === "zh" && z0) blocks.push(`<p class="text-stone-800">${esc(z0)}</p>`);
      else if (currentReaderMode === "bilingual" && z0) blocks.push(`<p class="text-stone-700">${esc(paras[0])}</p><p class="text-[#1b2a4a] pl-3 border-l-2 border-[#1b2a4a]/40 bg-[#f4f7fb]/80 py-1.5 pr-2.5 rounded-r">${esc(z0)}</p>`);
      else blocks.push(`<p class="text-stone-700">${esc(paras[0])}</p>`);
    }
  }

  bodyEl.innerHTML = blocks.join("");
  syncReaderTranslateStatus();
}

async function startReaderTranslation(force = false) {
  const art = currentReaderArticle;
  if (!art || !currentReaderIntelId) return;
  if (readerTranslateRunning) {
    readerTranslateRunId += 1;
    readerTranslateRunning = false;
    syncReaderTranslateStatus();
    renderReaderContent();
    return;
  }
  if (!requireLoginForAi("使用英文全文翻译")) return;

  if (currentReaderMode === "orig") currentReaderMode = "bilingual";
  if (force) {
    art.title_zh = "";
    art.summary_zh = "";
    art.paragraphs_zh = {};
  }

  const runId = ++readerTranslateRunId;
  readerTranslateRunning = true;
  renderReaderContent();

  const total = (art.paragraphs || []).length;
  const batchSize = 6;
  const payloadBase = getTranslatePayload();

  try {
    let startIdx = 0;
    while (runId === readerTranslateRunId) {
      // Skip already-translated slices when resuming
      if (!force && total > 0) {
        while (startIdx < total && art.paragraphs_zh && art.paragraphs_zh[String(startIdx)]) {
          startIdx += 1;
        }
        if (startIdx >= total && art.title_zh) break;
      }

      const res = await api(`/api/intelligence/${art.intel_id}/article/translate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          start_idx: startIdx,
          batch_size: batchSize,
          force,
          ...payloadBase,
        }),
      });
      if (runId !== readerTranslateRunId) return;

      if (res.title_zh) art.title_zh = res.title_zh;
      if (res.summary_zh) art.summary_zh = res.summary_zh;
      if (res.engine_label) art.translate_engine = res.engine_label;
      art.paragraphs_zh = { ...(art.paragraphs_zh || {}), ...(res.batch_translations || {}) };
      renderReaderContent();

      if (res.done || res.next_idx === null || res.next_idx === undefined || total === 0) {
        break;
      }
      startIdx = res.next_idx;
    }
    if (runId === readerTranslateRunId) {
      showToast("英文全文翻译完成");
    }
  } catch (err) {
    if (runId === readerTranslateRunId) {
      showToast(`翻译中断：${err.message}`, true);
    }
  } finally {
    if (runId === readerTranslateRunId) {
      readerTranslateRunning = false;
      renderReaderContent();
    }
  }
}

window.openArticleReader = async (intelId, force = false) => {
  readerTranslateRunId += 1;
  readerTranslateRunning = false;
  currentReaderIntelId = intelId;
  currentReaderArticle = null;
  currentReaderMode = "orig";

  const modal = document.getElementById("modal-article-reader");
  const bodyEl = document.getElementById("reader-body");
  const origBtn = document.getElementById("btn-reader-open-orig");
  const noteEl = document.getElementById("reader-meta-note");
  const trBar = document.getElementById("reader-tr-bar");
  const titleZhEl = document.getElementById("reader-title-zh");
  if (!modal || !bodyEl) return;

  modal.classList.remove("hidden");
  document.body.style.overflow = "hidden";
  document.getElementById("reader-pub").textContent = "情报原文";
  document.getElementById("reader-source").textContent = "加载中...";
  document.getElementById("reader-date").textContent = "";
  document.getElementById("reader-title").textContent = "正在解析直链并提取站内全文...";
  if (titleZhEl) titleZhEl.className = "hidden";
  if (trBar) trBar.classList.add("hidden");
  bodyEl.innerHTML = `<div class="py-12 text-center text-stone-400 text-sm">正在由服务器抓取洁净正文（已抓取条目将自动缓存秒开）...</div>`;
  if (origBtn) origBtn.classList.add("hidden");
  if (noteEl) noteEl.textContent = "";

  try {
    const res = await api(`/api/intelligence/${intelId}/article${force ? "?force=true" : ""}`);
    currentReaderArticle = res;
    document.getElementById("reader-pub").textContent = res.publisher_name || "";
    document.getElementById("reader-source").textContent = res.source_title || "";
    document.getElementById("reader-date").textContent = res.event_date || "";

    const url = (res.resolved_url || "").trim();
    if (url && !url.includes("news.google.com")) {
      let hostLabel = "";
      try {
        hostLabel = new URL(url).hostname.replace(/^www\./, "");
      } catch {}
      if (origBtn) {
        origBtn.href = url;
        origBtn.textContent = hostLabel ? `打开 ${hostLabel} 原网页 ↗` : "在新标签页打开原网页 ↗";
        origBtn.classList.remove("hidden");
      }
    }

    // If cached translations already exist for an English article, default straight to bilingual reading!
    if (res.is_english && (res.translated_count || 0) > 0) {
      currentReaderMode = "bilingual";
    }
    renderReaderContent();
  } catch (err) {
    bodyEl.innerHTML = `<div class="p-4 rounded bg-red-50 border border-red-200 text-red-800 text-sm">原文加载失败：${esc(err.message)}</div>`;
  }
};

// ---------- AI Research Drawer ----------
window.openAiDrawer = function openAiDrawer() {
  document.getElementById("ai-drawer-backdrop").classList.remove("hidden");
  document.getElementById("ai-drawer").classList.remove("translate-x-full");
};

function closeAiDrawer() {
  document.getElementById("ai-drawer-backdrop").classList.add("hidden");
  document.getElementById("ai-drawer").classList.add("translate-x-full");
}

async function runAiAnalysis(question) {
  if (!requireLoginForAi("使用 AI 综合研判")) return;
  window.openAiDrawer();
  document.getElementById("ai-question-input").value = question;
  const area = document.getElementById("ai-response-area");
  const btn = document.getElementById("btn-ai-submit");
  btn.disabled = true;
  btn.textContent = "检索中...";
  area.innerHTML = `<div class="py-12 text-center text-stone-500 text-sm">正在综合检索本地情报库与治理档案...</div>`;
  try {
    const res = await api("/api/ai/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    document.getElementById("ai-drawer-badge").textContent = res.model;
    const citationsHtml = (res.citations || [])
      .map(
        (c, i) => `
        <div class="p-2.5 rounded bg-white border border-stone-200 text-xs">
          <span class="font-bold text-[#bf462b]">[${i + 1}]</span>
          <span class="font-semibold text-[#1c1917]">${esc(c.publisher)}</span> · ${esc(c.title)}
          <div class="text-[11px] text-stone-400 mt-0.5">${esc(c.date)} · ${esc(c.source)}</div>
        </div>`
      )
      .join("");
    area.innerHTML = `
      <div class="p-4 rounded bg-white border border-stone-200 leading-relaxed text-stone-700">${renderSimpleMarkdown(res.answer)}</div>
      <div>
        <div class="text-xs font-bold text-stone-500 mb-2">引用出处（${(res.citations || []).length} 条）</div>
        <div class="space-y-1.5">${citationsHtml || '<div class="text-xs text-stone-400">无</div>'}</div>
      </div>
    `;
  } catch (err) {
    area.innerHTML = `<div class="p-4 rounded bg-red-50 text-red-800 text-sm">研判失败：${esc(err.message)}</div>`;
  } finally {
    btn.disabled = false;
    btn.textContent = "检索研判";
  }
}

window.quickAiPrompt = (q) => runAiAnalysis(q);

// ---------- Frontend User Auth ----------
function requireLoginForLibrary(actionLabel = "管理个人收藏夹") {
  if (state.currentUser) return true;
  showToast(`请先登录账号后再${actionLabel}`, true);
  if (typeof window.openAuthModal === "function") window.openAuthModal();
  return false;
}

function requireLoginForAi(actionLabel = "使用 AI 翻译与研判") {
  if (state.currentUser || state.isAdmin) return true;
  showToast(`请先登录账号后再${actionLabel}`, true);
  if (typeof window.openAuthModal === "function") window.openAuthModal();
  return false;
}

function syncSavedLoginUI() {
  const banner = document.getElementById("saved-login-banner");
  if (banner) banner.classList.toggle("hidden", !!state.currentUser);
}

function syncFrontierNavUI() {
  const allowed = !!state.canAccessFrontier;
  const topBtn = document.querySelector('.main-nav-btn[data-main-tab="frontier"]');
  const mobBtn = document.querySelector('.mob-nav-btn[data-mob-tab="frontier"]');
  const mobNav = document.getElementById("mobile-bottom-nav");
  if (topBtn) topBtn.classList.remove("hidden");
  if (mobBtn) mobBtn.classList.remove("hidden");
  if (mobNav) {
    mobNav.classList.add("grid-cols-5");
    mobNav.classList.remove("grid-cols-4");
  }
  if (!allowed) {
    const drawer = document.getElementById("frontier-drawer");
    const backdrop = document.getElementById("frontier-drawer-backdrop");
    if (drawer) drawer.classList.add("hidden");
    if (backdrop) backdrop.classList.add("hidden");
  }
  if (window.FrontierWorkspace?.refreshAuth && state.currentMainTab === "frontier") {
    window.FrontierWorkspace.refreshAuth();
  }
}

function applyAuthData(res) {
  state.currentUser = res.user;
  state.isAdmin = !!res.is_admin;
  state.canAccessFrontier = true;
  const adminLink = document.getElementById("nav-admin-link");
  if (adminLink) {
    adminLink.classList.toggle("hidden", !state.isAdmin);
    adminLink.classList.add("sm:inline");
  }
  const slot = document.getElementById("user-auth-slot");
  if (res.user) {
    const display = esc(res.user.nickname || res.user.email);
    slot.innerHTML = `
      <span class="inline-flex items-center gap-1 px-2 sm:px-2.5 py-1 bg-[#3f3f3f] border border-gray-600 text-white text-xs max-w-[108px] sm:max-w-[150px]">
        <span class="truncate">${display}</span>
      </span>
      <button onclick="logoutUser()" class="text-gray-300 hover:text-white text-xs whitespace-nowrap">退出</button>
    `;
  } else {
    slot.innerHTML = `<button onclick="openAuthModal()" class="px-3 py-1 bg-white hover:bg-gray-100 text-[#111827] font-semibold transition whitespace-nowrap">登录 / 注册</button>`;
  }
  const tip = document.getElementById("auth-email-tip");
  if (tip) {
    tip.textContent = res.email_configured
      ? "未注册邮箱通过验证码登录后将自动创建账号"
      : "管理员尚未在管理后台配置发信邮箱 API";
  }
  syncSavedLoginUI();
  syncFrontierNavUI();
}

async function refreshUserScopedViews() {
  await loadAuthState();
  state.zoteroFolderFilter = "";
  state.zoteroTagFilter = "";
  state.zoteroQuery = "";
  const zq = document.getElementById("zotero-paper-q");
  if (zq) zq.value = "";
  await loadOverview();
  document.querySelectorAll("[data-journal-save-id]").forEach((btn) => {
    const saved = state.savedJournalIds.has(btn.dataset.journalSaveId);
    btn.classList.toggle("is-saved", saved);
    const lbl = btn.querySelector(".save-label");
    if (lbl) lbl.textContent = saved ? "已收藏" : "收藏期刊";
  });
  document.querySelectorAll("[data-paper-save-id]").forEach((btn) => {
    const saved = state.savedPaperIds.has(btn.dataset.paperSaveId);
    btn.classList.toggle("is-saved", saved);
    const lbl = btn.querySelector(".save-label");
    if (lbl) lbl.textContent = saved ? "已收藏" : "收藏";
  });
  if (state.currentMainTab === "saved") {
    switchSavedTab(state.savedTab);
  } else if (state.currentMainTab === "publisher_hub" && state.currentPubSub === "radar") {
    loadIntelligence();
  } else if (state.currentMainTab === "publisher_hub" && VERTICAL_SUB_TO_TRACK[state.currentPubSub]) {
    loadChinaShortDramaIntel();
  }
}

async function loadAuthState() {
  try {
    applyAuthData(await api("/api/auth/me"));
  } catch {}
}

window.openAuthModal = () => {
  document.getElementById("modal-auth").classList.remove("hidden");
  setAuthMode("code");
};

function closeAuthModal() {
  document.getElementById("modal-auth").classList.add("hidden");
  document.getElementById("form-user-auth").reset();
}

function setAuthMode(mode) {
  state.authMode = mode;
  document.querySelectorAll(".auth-mode-btn").forEach((b) => {
    b.className = b.dataset.authMode === mode ? "auth-mode-btn py-2 rounded bg-white text-[#1c1917] shadow-xs" : "auth-mode-btn py-2 rounded text-stone-600";
  });
  document.getElementById("auth-code-row").classList.toggle("hidden", mode === "password");
  document.getElementById("auth-password-row").classList.toggle("hidden", mode === "code");
  document.getElementById("auth-nickname-row").classList.toggle("hidden", mode !== "register");
  document.getElementById("btn-auth-submit").textContent = mode === "code" ? "验证并登录" : mode === "password" ? "密码登录" : "完成注册";
}

window.logoutUser = async () => {
  await api("/api/auth/logout", { method: "POST" });
  showToast("已退出登录");
  await refreshUserScopedViews();
};

window.openIntelModal = () => {
  document.getElementById("in-date").value = new Date().toISOString().slice(0, 10);
  document.getElementById("modal-intel").classList.remove("hidden");
};

// ---------- Events ----------
function bindEvents() {
  document.querySelectorAll(".main-nav-btn").forEach((b) => b.addEventListener("click", () => switchMainTab(b.dataset.mainTab)));
  document.querySelectorAll(".mob-nav-btn").forEach((b) => b.addEventListener("click", () => switchMainTab(b.dataset.mobTab)));
  document.querySelectorAll(".pub-sub-btn").forEach((b) => b.addEventListener("click", () => switchPubSub(b.dataset.pubSub)));

  // Hero unified search (supports both Journals and Papers radio toggle!)
  const syncHeroSearchMode = () => {
    const target = document.querySelector('input[name="hero-search-target"]:checked')?.value || "journals";
    const isPapers = target === "papers";
    const qInput = document.getElementById("j-q");
    if (qInput) {
      qInput.placeholder = isPapers
        ? "输入论文关键词、主题或 DOI（如 peer review / 10.1002/...）..."
        : "输入期刊名称、ISSN（如 Research Evaluation / 1053-8801）或关键词...";
    }
    document.getElementById("j-sort")?.classList.toggle("hidden", isPapers);
    document.getElementById("hero-p-sort")?.classList.toggle("hidden", !isPapers);
    document.getElementById("j-oa-wrap")?.classList.toggle("hidden", isPapers);
    document.getElementById("j-doaj-wrap")?.classList.toggle("hidden", isPapers);
    document.getElementById("hero-p-oa-wrap")?.classList.toggle("hidden", !isPapers);
    const hint = document.getElementById("hero-search-source-hint");
    if (hint) {
      hint.textContent = isPapers
        ? "数据源：OpenAlex 2.5 亿文献库（支持分页、译文与结构拆解）"
        : "数据源：OpenAlex 全球开放学术图谱";
    }
    document.querySelectorAll('input[name="hero-search-target"]').forEach((r) => {
      const lbl = r.closest("label");
      if (lbl) lbl.classList.toggle("font-semibold", r.checked);
    });
  };
  document.querySelectorAll('input[name="hero-search-target"]').forEach((r) => {
    r.addEventListener("change", syncHeroSearchMode);
  });
  syncHeroSearchMode();

  document.getElementById("form-journal-search").addEventListener("submit", (e) => {
    e.preventDefault();
    const target = document.querySelector('input[name="hero-search-target"]:checked')?.value || "journals";
    const q = document.getElementById("j-q").value.trim();
    if (target === "papers") {
      state.paperSourceFilter = null;
      state.paperPage = 1;
      document.getElementById("p-q").value = q;
      const heroPSort = document.getElementById("hero-p-sort");
      const ps = document.getElementById("p-sort");
      if (ps) ps.value = heroPSort?.value || "relevance_score:desc";
      const heroPOa = document.getElementById("hero-p-oa");
      const poa = document.getElementById("p-oa");
      if (poa) poa.checked = !!heroPOa?.checked;
      switchMainTab("papers");
    } else {
      setJournalMode("live");
    }
  });

  document.getElementById("j-cat-select")?.addEventListener("change", (e) => {
    setJournalMode(e.target.value);
  });
  ["j-index-filter", "j-if-range"].forEach((id) => {
    document.getElementById(id)?.addEventListener("change", () => setJournalMode(state.journalMode || "pub"));
  });
  document.getElementById("j-dir-sort")?.addEventListener("change", (e) => {
    const v = e.target.value;
    const heroSort = document.getElementById("j-sort");
    if (heroSort) {
      if (v === "if:desc") heroSort.value = "summary_stats.2yr_mean_citedness:desc";
      else if (v === "h_index:desc") heroSort.value = "summary_stats.h_index:desc";
    }
    setJournalMode(state.journalMode || "pub");
  });
  document.getElementById("j-sort")?.addEventListener("change", (e) => {
    const v = e.target.value;
    const dirSort = document.getElementById("j-dir-sort");
    if (dirSort) {
      if (v === "summary_stats.2yr_mean_citedness:desc") dirSort.value = "if:desc";
      else if (v === "summary_stats.h_index:desc") dirSort.value = "h_index:desc";
      else dirSort.value = "default";
    }
    if (state.journalMode === "live") setJournalMode("live");
  });
  ["j-oa", "j-doaj"].forEach((id) => {
    document.getElementById(id)?.addEventListener("change", () => {
      if (state.journalMode === "live") searchGlobalJournals();
    });
  });
  document.getElementById("btn-j-filter-reset")?.addEventListener("click", () => window.resetJournalFilters());

  document.getElementById("form-paper-search").addEventListener("submit", (e) => {
    e.preventDefault();
    searchGlobalPapers(1);
  });
  ["p-type", "p-year", "p-sort", "p-oa", "p-zh-en"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("change", () => searchGlobalPapers(1));
  });

  document.getElementById("btn-saved-tab-r").addEventListener("click", () => switchSavedTab("review"));
  document.getElementById("btn-saved-tab-p").addEventListener("click", () => switchSavedTab("papers"));
  document.getElementById("btn-saved-tab-n").addEventListener("click", () => switchSavedTab("network"));
  document.getElementById("btn-saved-tab-j").addEventListener("click", () => switchSavedTab("journals"));

  // Zotero folders, search, and network bindings
  ["btn-export-journals-excel", "btn-export-bib", "btn-export-ris"].forEach((id) => {
    document.getElementById(id)?.addEventListener("click", (e) => {
      if (!requireLoginForLibrary("导出个人收藏")) e.preventDefault();
    });
  });
  document.getElementById("btn-toggle-new-folder")?.addEventListener("click", () => {
    if (!requireLoginForLibrary("创建个人文件夹")) return;
    const f = document.getElementById("form-new-folder");
    if (!f) return;
    f.classList.toggle("hidden");
    if (!f.classList.contains("hidden")) document.getElementById("new-folder-name")?.focus();
  });
  document.querySelectorAll(".folder-color-opt").forEach((b) => {
    b.addEventListener("click", () => {
      state.zoteroNewColor = b.dataset.color || "#bf462b";
      document.querySelectorAll(".folder-color-opt").forEach((x) => {
        x.classList.toggle("ring-2", x === b);
        x.classList.toggle("ring-offset-1", x === b);
        x.classList.toggle("ring-[#1c1917]", x === b);
      });
    });
  });
  document.getElementById("form-new-folder")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!requireLoginForLibrary("创建个人文件夹")) return;
    const input = document.getElementById("new-folder-name");
    const name = (input?.value || "").trim();
    if (!name) return;
    try {
      await api("/api/papers/folders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, color: state.zoteroNewColor }),
      });
      input.value = "";
      document.getElementById("form-new-folder").classList.add("hidden");
      showToast(`已创建文件夹：${name}`);
      loadZoteroLibrary();
    } catch (err) {
      showToast(err.message, true);
    }
  });
  document.getElementById("btn-clear-tag-filter")?.addEventListener("click", () => {
    state.zoteroTagFilter = "";
    loadZoteroLibrary();
  });
  document.getElementById("btn-zotero-reset")?.addEventListener("click", () => {
    state.zoteroFolderFilter = "";
    state.zoteroTagFilter = "";
    state.zoteroQuery = "";
    const inp = document.getElementById("zotero-paper-q");
    if (inp) inp.value = "";
    loadZoteroLibrary();
  });
  let zotTimer;
  document.getElementById("zotero-paper-q")?.addEventListener("input", (e) => {
    clearTimeout(zotTimer);
    zotTimer = setTimeout(() => {
      state.zoteroQuery = e.target.value.trim();
      loadZoteroLibrary();
    }, 220);
  });
  document.getElementById("btn-open-current-network")?.addEventListener("click", () => {
    const nf = document.getElementById("net-folder-select");
    const nt = document.getElementById("net-tag-select");
    if (nf) nf.value = state.zoteroFolderFilter || "";
    if (nt) nt.value = state.zoteroTagFilter || "";
    switchSavedTab("network");
  });
  document.getElementById("btn-review-from-folder")?.addEventListener("click", () => {
    state.reviewPreselectIds = lastZoteroPapers.map((p) => p.id);
    switchSavedTab("review");
  });

  ["net-folder-select", "net-tag-select", "net-show-cocited"].forEach((id) => {
    document.getElementById(id)?.addEventListener("change", () => loadCitationNetwork(false));
  });
  document.getElementById("net-show-coupling")?.addEventListener("change", () => {
    drawCitationNetwork();
    renderNetworkInspector();
  });
  document.getElementById("btn-net-sync")?.addEventListener("click", () => loadCitationNetwork(true));
  document.getElementById("btn-net-reset-view")?.addEventListener("click", () => {
    netState.tx = 0;
    netState.ty = 0;
    netState.scale = netState.width < 480 ? 0.82 : 1;
    drawCitationNetwork();
  });
  document.getElementById("btn-net-zoom-in")?.addEventListener("click", () => {
    netState.scale = Math.min(2.6, netState.scale * 1.2);
    drawCitationNetwork();
  });
  document.getElementById("btn-net-zoom-out")?.addEventListener("click", () => {
    netState.scale = Math.max(0.45, netState.scale * 0.82);
    drawCitationNetwork();
  });

  // Review workbench events
  document.getElementById("rv-source").addEventListener("change", (e) => {
    const isOpenAlex = e.target.value === "openalex";
    document.getElementById("rv-saved-selector").classList.toggle("hidden", isOpenAlex);
    document.getElementById("rv-query-box").classList.toggle("hidden", !isOpenAlex);
  });

  document.querySelectorAll('input[name="rv-api-mode"]').forEach((r) => {
    r.addEventListener("change", () => {
      const mode = document.querySelector('input[name="rv-api-mode"]:checked')?.value || "default";
      document.getElementById("rv-custom-api-fields").classList.toggle("hidden", mode !== "custom");
    });
  });

  document.getElementById("btn-rv-toggle-all").addEventListener("click", () => {
    const cbs = Array.from(document.querySelectorAll(".rv-paper-cb"));
    const allChecked = cbs.every((c) => c.checked);
    cbs.forEach((c) => (c.checked = !allChecked));
  });

  document.getElementById("form-review-gen").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!requireLoginForAi("使用 AI 文献综述生成")) return;
    const topic = document.getElementById("rv-topic").value.trim();
    const style = document.getElementById("rv-style").value;
    const source = document.getElementById("rv-source").value;
    const apiMode = document.querySelector('input[name="rv-api-mode"]:checked')?.value || "default";
    const customUrl = document.getElementById("rv-custom-url").value.trim();
    const customModel = document.getElementById("rv-custom-model").value.trim();
    const customKey = document.getElementById("rv-custom-key").value.trim();

    if (apiMode === "custom") {
      if (!customKey) return showToast("请填入自定义 API Key，或切回「使用本站 API」", true);
      localStorage.setItem("gji_rv_url", customUrl);
      localStorage.setItem("gji_rv_model", customModel);
      localStorage.setItem("gji_rv_key", customKey);
    }

    const paperIds =
      source === "saved"
        ? Array.from(document.querySelectorAll(".rv-paper-cb:checked")).map((c) => c.value)
        : [];
    if (source === "saved" && !paperIds.length) {
      return showToast("当前未勾选收藏论文，请先收藏论文或将「文献来源」切为「由本站自动检索文献」", true);
    }
    const autoQuery = source === "openalex" ? document.getElementById("rv-auto-query").value.trim() || topic : "";

    const btn = document.getElementById("btn-rv-generate");
    const outBody = document.getElementById("rv-output-body");
    const outMeta = document.getElementById("rv-output-meta");
    btn.disabled = true;
    btn.textContent = "正在研读文献并撰写综述...";
    outMeta.textContent = "正在汇总文献并生成结构化综述，请稍候（约 10–30 秒）...";
    outBody.innerHTML = `<div class="py-16 text-center text-stone-500 text-sm">正在严格依据所选真实文献生成综述，请勿关闭页面...</div>`;

    try {
      const res = await api("/api/review/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic,
          style,
          paper_ids: paperIds,
          auto_fetch_query: autoQuery,
          api_mode: apiMode,
          custom_base_url: customUrl,
          custom_model: customModel,
          custom_api_key: customKey,
        }),
      });
      state.lastReviewMarkdown = res.review_markdown || "";
      outMeta.textContent = `引擎：${res.model} · 依据 ${res.paper_count} 篇真实文献生成`;
      outBody.innerHTML = `<div class="prose max-w-none">${renderReviewMarkdown(state.lastReviewMarkdown)}</div>`;
      document.getElementById("btn-rv-copy").classList.remove("hidden");
      document.getElementById("btn-rv-download").classList.remove("hidden");
      showToast("文献综述生成完成");
    } catch (err) {
      outMeta.textContent = "生成失败";
      outBody.innerHTML = `<div class="p-4 rounded bg-red-50 border border-red-200 text-red-800 text-sm">${esc(err.message)}</div>`;
    } finally {
      btn.disabled = false;
      btn.textContent = "开始生成文献综述";
    }
  });

  document.getElementById("btn-rv-copy").addEventListener("click", async () => {
    if (!state.lastReviewMarkdown) return;
    await navigator.clipboard.writeText(state.lastReviewMarkdown);
    showToast("已复制综述 Markdown 到剪贴板");
  });

  document.getElementById("btn-rv-download").addEventListener("click", () => {
    if (!state.lastReviewMarkdown) return;
    const blob = new Blob([state.lastReviewMarkdown], { type: "text/markdown;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `literature_review_${new Date().toISOString().slice(0, 10)}.md`;
    a.click();
    URL.revokeObjectURL(a.href);
  });

  ["filter-sector", "filter-publisher", "filter-category", "filter-starred"].forEach((id) => {
    document.getElementById(id).addEventListener("change", loadIntelligence);
  });
  let searchTimer;
  document.getElementById("filter-q").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadIntelligence, 250);
  });
  document.getElementById("btn-reset-filters").addEventListener("click", () => {
    document.getElementById("filter-sector").value = "";
    document.getElementById("filter-publisher").value = "";
    document.getElementById("filter-category").value = "";
    document.getElementById("filter-q").value = "";
    document.getElementById("filter-starred").checked = false;
    state.radarMediaFilter = "";
    document.querySelectorAll(".radar-media-btn").forEach((b) => {
      const active = (b.dataset.radarMedia || "") === "";
      b.className = active
        ? "radar-media-btn sub-tab-active px-2.5 py-1 rounded border text-[11px]"
        : "radar-media-btn px-2.5 py-1 rounded border border-stone-300 bg-white text-stone-700 hover:border-[#bf462b] hover:text-[#bf462b] text-[11px]";
    });
    loadIntelligence();
  });

  document.querySelectorAll(".radar-media-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.radarMediaFilter = btn.dataset.radarMedia || "";
      document.querySelectorAll(".radar-media-btn").forEach((b) => {
        b.className =
          b === btn
            ? "radar-media-btn sub-tab-active px-2.5 py-1 rounded border text-[11px]"
            : "radar-media-btn px-2.5 py-1 rounded border border-stone-300 bg-white text-stone-700 hover:border-[#bf462b] hover:text-[#bf462b] text-[11px]";
      });
      loadIntelligence();
    });
  });

  document.getElementById("gov-sector").addEventListener("change", loadEcosystemAndGovernance);
  document.getElementById("matrix-sector").addEventListener("change", loadMatrixAndFinancials);

  document.querySelectorAll(".pub-sec-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.pubSectorFilter = btn.dataset.sector;
      document.querySelectorAll(".pub-sec-btn").forEach((b) => {
        b.className = b === btn ? "pub-sec-btn sub-tab-active px-3 py-1.5 rounded text-xs border" : "pub-sec-btn px-3 py-1.5 rounded text-xs border border-stone-300 bg-white text-stone-700";
      });
      renderPublishers();
    });
  });

  const pubRegionSel = document.getElementById("pub-region-filter");
  if (pubRegionSel) {
    pubRegionSel.addEventListener("change", (e) => {
      state.pubRegionFilter = e.target.value;
      renderPublishers();
    });
  }

  // Cross-Media Vertical Sub-Tabs (短剧 / 网文 / 游戏) Filters
  document.getElementById("btn-cd-ai-prompt")?.addEventListener("click", () => {
    const cfg = VERTICAL_CONFIG[state.activeVertical] || VERTICAL_CONFIG.SHORT_DRAMA;
    window.quickAiPrompt(cfg.aiPrompt);
  });

  document.getElementById("cd-stage-filter")?.addEventListener("change", (e) => {
    state.cdStageFilter = e.target.value;
    loadChinaShortDramaProfiles();
  });

  let cdProfTimer;
  document.getElementById("cd-profile-q")?.addEventListener("input", () => {
    clearTimeout(cdProfTimer);
    cdProfTimer = setTimeout(loadChinaShortDramaProfiles, 220);
  });

  document.querySelectorAll(".cd-scope-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.cdIntelScope = btn.dataset.cdScope || "";
      document.querySelectorAll(".cd-scope-btn").forEach((b) => {
        b.className =
          b === btn
            ? "cd-scope-btn sub-tab-active px-2.5 py-1.5 rounded text-xs border"
            : "cd-scope-btn px-2.5 py-1.5 rounded text-xs border border-stone-300 bg-white text-stone-700";
      });
      loadChinaShortDramaIntel();
    });
  });

  document.querySelectorAll(".cd-media-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.cdMediaFilter = btn.dataset.cdMedia || "";
      document.querySelectorAll(".cd-media-btn").forEach((b) => {
        b.className =
          b === btn
            ? "cd-media-btn sub-tab-active px-2 py-0.5 rounded border"
            : "cd-media-btn px-2 py-0.5 rounded border border-stone-300 bg-white text-stone-700 hover:border-[#bf462b] hover:text-[#bf462b]";
      });
      // When choosing a specific domestic media outlet, widen scope to all domestic news so users see full coverage
      if (state.cdMediaFilter && state.cdIntelScope) {
        state.cdIntelScope = "";
        document.querySelectorAll(".cd-scope-btn").forEach((b) => {
          const active = (b.dataset.cdScope || "") === "";
          b.className = active
            ? "cd-scope-btn sub-tab-active px-2.5 py-1.5 rounded text-xs border"
            : "cd-scope-btn px-2.5 py-1.5 rounded text-xs border border-stone-300 bg-white text-stone-700";
        });
      }
      loadChinaShortDramaIntel();
    });
  });

  document.getElementById("cd-intel-publisher")?.addEventListener("change", loadChinaShortDramaIntel);
  let cdIntelTimer;
  document.getElementById("cd-intel-q")?.addEventListener("input", () => {
    clearTimeout(cdIntelTimer);
    cdIntelTimer = setTimeout(loadChinaShortDramaIntel, 250);
  });

  document.getElementById("btn-cd-export-excel")?.addEventListener("click", () => {
    window.location.href = `/api/export/excel?${getCdIntelParams().toString()}`;
  });
  document.getElementById("btn-cd-export-md")?.addEventListener("click", () => {
    window.location.href = `/api/export/markdown?${getCdIntelParams().toString()}`;
  });

  // User translation settings modal
  const openTrBtn = document.getElementById("btn-open-translate-modal");
  if (openTrBtn) openTrBtn.addEventListener("click", window.openTranslateModal);
  const closeTrBtn = document.getElementById("btn-close-tr-modal");
  if (closeTrBtn) closeTrBtn.addEventListener("click", closeTranslateModal);
  const cancelTrBtn = document.getElementById("btn-cancel-tr");
  if (cancelTrBtn) cancelTrBtn.addEventListener("click", closeTranslateModal);
  document.querySelectorAll('input[name="user-tr-mode"]').forEach((r) => {
    r.addEventListener("change", toggleUserTranslateFields);
  });
  const formUserTr = document.getElementById("form-user-translate");
  if (formUserTr) {
    formUserTr.addEventListener("submit", (e) => {
      e.preventDefault();
      const mode = document.querySelector('input[name="user-tr-mode"]:checked')?.value || "site";
      const baseUrl = document.getElementById("utr-base-url").value.trim();
      const model = document.getElementById("utr-model").value.trim();
      const apiKey = document.getElementById("utr-api-key").value.trim();
      const dlEp = document.getElementById("utr-deepl-endpoint").value;
      const dlKey = document.getElementById("utr-deepl-key").value.trim();
      if (mode === "custom_llm" && !apiKey) return showToast("请填写自定义大模型 API Key", true);
      if (mode === "custom_deepl" && !dlKey) return showToast("请填写 DeepL Auth Key", true);
      localStorage.setItem("gji_tr_mode", mode);
      localStorage.setItem("gji_tr_url", baseUrl || "https://api.deepseek.com/v1");
      localStorage.setItem("gji_tr_model", model || "deepseek-chat");
      localStorage.setItem("gji_tr_key", apiKey);
      localStorage.setItem("gji_tr_deepl_ep", dlEp);
      localStorage.setItem("gji_tr_deepl_key", dlKey);
      updateTranslateLabels();
      closeTranslateModal();
      showToast(`翻译引擎已切换为：${getCurrentTranslateShortLabel()}`);
    });
  }

  document.getElementById("btn-quick-fetch")?.addEventListener("click", triggerFetch);
  const rssFetchNow = document.getElementById("btn-rss-fetch-now");
  if (rssFetchNow) rssFetchNow.addEventListener("click", triggerFetch);

  document.getElementById("btn-open-ai-drawer").addEventListener("click", window.openAiDrawer);
  document.getElementById("btn-close-ai-drawer").addEventListener("click", closeAiDrawer);
  document.getElementById("ai-drawer-backdrop").addEventListener("click", closeAiDrawer);

  // Full-Text Article Reader Modal events
  document.getElementById("btn-close-reader")?.addEventListener("click", closeArticleReader);
  document.getElementById("modal-article-reader")?.addEventListener("click", (e) => {
    if (e.target && e.target.id === "modal-article-reader") closeArticleReader();
  });
  document.getElementById("btn-reader-refresh")?.addEventListener("click", () => {
    if (currentReaderIntelId) window.openArticleReader(currentReaderIntelId, true);
  });
  document.getElementById("btn-reader-copy")?.addEventListener("click", async () => {
    const txt = getReaderPlainTextForCopy();
    if (!txt) return showToast("暂无可复制的正文", true);
    try {
      await navigator.clipboard.writeText(txt);
      showToast("已复制正文到剪贴板");
    } catch {
      showToast("复制失败，请手动选中文本复制", true);
    }
  });
  document.getElementById("btn-reader-translate")?.addEventListener("click", () => {
    const art = currentReaderArticle;
    if (!art) return;
    const total = (art.paragraphs || []).length;
    const zhMap = art.paragraphs_zh || {};
    const doneCnt = total ? art.paragraphs.filter((_, i) => !!zhMap[String(i)]).length : (art.summary_zh ? 1 : 0);
    const isCompleted = (total > 0 && doneCnt >= total) || (total === 0 && !!art.summary_zh);
    startReaderTranslation(!readerTranslateRunning && isCompleted);
  });
  document.querySelectorAll(".reader-mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetMode = btn.dataset.readerMode || "orig";
      currentReaderMode = targetMode;
      renderReaderContent();
      const art = currentReaderArticle;
      if (art && art.is_english && targetMode !== "orig" && !readerTranslateRunning) {
        const total = (art.paragraphs || []).length;
        const zhMap = art.paragraphs_zh || {};
        const doneCnt = total ? art.paragraphs.filter((_, i) => !!zhMap[String(i)]).length : (art.summary_zh ? 1 : 0);
        if (doneCnt === 0) {
          startReaderTranslation(false);
        }
      }
    });
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (!document.getElementById("modal-translate-cfg")?.classList.contains("hidden")) {
      closeTranslateModal();
      return;
    }
    if (!document.getElementById("modal-auth")?.classList.contains("hidden")) {
      closeAuthModal();
      return;
    }
    if (!document.getElementById("modal-article-reader")?.classList.contains("hidden")) {
      closeArticleReader();
      return;
    }
    if (window.CnFrontierWorkspace?.closeDrawers?.()) {
      return;
    }
    if (window.FrontierWorkspace?.closeDrawers?.()) {
      return;
    }
    const aiDrawer = document.getElementById("ai-drawer");
    if (aiDrawer && !aiDrawer.classList.contains("translate-x-full")) {
      closeAiDrawer();
    }
  });

  document.getElementById("frontier-desc-btn")?.addEventListener("click", () => {
    const drawer = document.getElementById("frontier-desc-drawer");
    const btn = document.getElementById("frontier-desc-btn");
    if (!drawer || !btn) return;
    const isHidden = drawer.classList.toggle("hidden");
    btn.setAttribute("aria-expanded", String(!isHidden));
    btn.textContent = isHidden ? "说明 ▾" : "收起说明 ▴";
  });

  // Hover prefetch for Frontier bundle to shorten first entry latency
  let frontierPrefetched = false;
  const prefetchFrontierAssets = () => {
    if (frontierPrefetched || window.FrontierWorkspace) return;
    frontierPrefetched = true;
    ["/static/frontier.js?v=20261226_pe5", "/static/cn_frontier.js?v=20261222_23", "/static/echarts.min.js?v=20261209_06"].forEach((href) => {
      const link = document.createElement("link");
      link.rel = "prefetch";
      link.as = "script";
      link.href = href;
      document.head.appendChild(link);
    });
  };
  document.querySelectorAll('[data-main-tab="frontier"], [data-mob-tab="frontier"], #frontier-nav-wrap').forEach((el) => {
    el.addEventListener("pointerenter", prefetchFrontierAssets, { once: true, passive: true });
  });

  // Floating back-to-top button
  const backTopBtn = document.getElementById("btn-back-to-top");
  if (backTopBtn) {
    let scrollTicking = false;
    window.addEventListener("scroll", () => {
      if (scrollTicking) return;
      scrollTicking = true;
      requestAnimationFrame(() => {
        backTopBtn.classList.toggle("hidden", window.scrollY < 420);
        scrollTicking = false;
      });
    }, { passive: true });
    backTopBtn.addEventListener("click", () => {
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }
  document.getElementById("form-ai-ask").addEventListener("submit", (e) => {
    e.preventDefault();
    const q = document.getElementById("ai-question-input").value.trim();
    if (q) runAiAnalysis(q);
  });

  // Auth modal
  const openAuthBtn = document.getElementById("btn-open-auth-modal");
  if (openAuthBtn) openAuthBtn.addEventListener("click", window.openAuthModal);
  document.getElementById("btn-close-auth-modal").addEventListener("click", closeAuthModal);
  document.querySelectorAll(".auth-mode-btn").forEach((b) => b.addEventListener("click", () => setAuthMode(b.dataset.authMode)));

  document.getElementById("btn-send-code").addEventListener("click", async () => {
    const email = document.getElementById("auth-email").value.trim();
    if (!email) return showToast("请先输入邮箱地址", true);
    const btn = document.getElementById("btn-send-code");
    btn.disabled = true;
    btn.textContent = "发送中...";
    try {
      const res = await api("/api/auth/send-code", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, purpose: state.authMode }),
      });
      showToast(res.message);
      let sec = 60;
      const timer = setInterval(() => {
        sec -= 1;
        if (sec <= 0) {
          clearInterval(timer);
          btn.disabled = false;
          btn.textContent = "获取验证码";
        } else {
          btn.textContent = `${sec}s`;
        }
      }, 1000);
    } catch (err) {
      showToast(err.message, true);
      btn.disabled = false;
      btn.textContent = "获取验证码";
    }
  });

  document.getElementById("form-user-auth").addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = document.getElementById("auth-email").value.trim();
    const code = document.getElementById("auth-code").value.trim();
    const password = document.getElementById("auth-password").value;
    const nickname = document.getElementById("auth-nickname").value.trim();
    try {
      if (state.authMode === "register") {
        await api("/api/auth/register", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, code, password, nickname }) });
        showToast("注册成功，已自动登录");
      } else if (state.authMode === "code") {
        await api("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, code }) });
        showToast("登录成功");
      } else {
        await api("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }) });
        showToast("登录成功");
      }
      closeAuthModal();
      await refreshUserScopedViews();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Exports
  document.getElementById("btn-export-excel").addEventListener("click", () => {
    window.location.href = `/api/export/excel?${getFilterParams().toString()}`;
  });
  document.getElementById("btn-export-md").addEventListener("click", () => {
    window.location.href = `/api/export/markdown?${getFilterParams().toString()}`;
  });

  // Editorial modals / PDF / RSS forms have been moved to /admin; guard cleanly if absent on foreground
  const formIntel = document.getElementById("form-intel");
  if (formIntel) {
    const closeIntelModal = () => {
      document.getElementById("modal-intel")?.classList.add("hidden");
      formIntel.reset();
      const docIdEl = document.getElementById("in-doc-id");
      if (docIdEl) docIdEl.value = "";
    };
    document.getElementById("btn-open-add-modal")?.addEventListener("click", window.openIntelModal);
    document.getElementById("btn-close-intel-modal")?.addEventListener("click", closeIntelModal);
    document.getElementById("btn-cancel-intel")?.addEventListener("click", closeIntelModal);
    document.getElementById("in-publisher")?.addEventListener("change", (e) => populateSegmentSelect(e.target.value));
    formIntel.addEventListener("submit", async (e) => {
      e.preventDefault();
      const docIdVal = document.getElementById("in-doc-id")?.value;
      const pageVal = document.getElementById("in-page")?.value;
      await api("/api/intelligence", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          publisher_id: document.getElementById("in-publisher").value,
          segment_id: document.getElementById("in-segment").value,
          category: document.getElementById("in-category").value,
          event_date: document.getElementById("in-date").value,
          title: document.getElementById("in-title").value,
          summary: document.getElementById("in-summary").value,
          evidence_quote: document.getElementById("in-quote").value,
          source_title: document.getElementById("in-source-title").value,
          source_url: document.getElementById("in-url").value,
          tags: document.getElementById("in-tags").value,
          source_type: docIdVal ? "ANNUAL_REPORT" : "MANUAL",
          document_id: docIdVal ? Number(docIdVal) : null,
          page_number: pageVal ? Number(pageVal) : null,
          verified: 1,
        }),
      });
      closeIntelModal();
      showToast("条目已保存入库");
      await Promise.all([loadOverview(), loadIntelligence()]);
    });
  }

  const formSeg = document.getElementById("form-seg");
  if (formSeg) {
    const closeSegModal = () => {
      document.getElementById("modal-seg")?.classList.add("hidden");
      formSeg.reset();
    };
    document.getElementById("btn-open-seg-modal")?.addEventListener("click", () => document.getElementById("modal-seg")?.classList.remove("hidden"));
    document.getElementById("btn-close-seg-modal")?.addEventListener("click", closeSegModal);
    document.getElementById("btn-cancel-seg")?.addEventListener("click", closeSegModal);
    formSeg.addEventListener("submit", async (e) => {
      e.preventDefault();
      await api("/api/segments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          publisher_id: document.getElementById("seg-publisher").value,
          raw_name: document.getElementById("seg-raw").value,
          standard_category: document.getElementById("seg-std").value,
          core_products: document.getElementById("seg-products").value,
          strategic_focus: document.getElementById("seg-focus").value,
        }),
      });
      closeSegModal();
      showToast("新业务板块已添加");
      await Promise.all([loadPublishers(), loadOverview()]);
      renderPublishers();
    });
  }

  const formFin = document.getElementById("form-fin");
  if (formFin) {
    const closeFinModal = () => {
      document.getElementById("modal-fin")?.classList.add("hidden");
      formFin.reset();
    };
    document.getElementById("btn-open-fin-modal")?.addEventListener("click", () => document.getElementById("modal-fin")?.classList.remove("hidden"));
    document.getElementById("btn-close-fin-modal")?.addEventListener("click", closeFinModal);
    document.getElementById("btn-cancel-fin")?.addEventListener("click", closeFinModal);
    formFin.addEventListener("submit", async (e) => {
      e.preventDefault();
      const marginVal = document.getElementById("fin-margin").value;
      await api("/api/financials", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          publisher_id: document.getElementById("fin-publisher").value,
          fiscal_year: document.getElementById("fin-year").value,
          segment_name: document.getElementById("fin-segment").value,
          revenue_usd_m: Number(document.getElementById("fin-rev").value),
          margin_pct: marginVal ? Number(marginVal) : null,
          is_estimate: 0,
          note: document.getElementById("fin-note").value,
        }),
      });
      closeFinModal();
      showToast("板块营收数据已保存");
      loadMatrixAndFinancials();
    });
  }

  document.getElementById("pdf-upload-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("btn-pdf-upload");
    btn.disabled = true;
    btn.textContent = "精洗解析中...";
    try {
      const fd = new FormData();
      fd.append("publisher_id", document.getElementById("pdf-publisher").value);
      fd.append("title", document.getElementById("pdf-title").value);
      fd.append("fiscal_year", document.getElementById("pdf-year").value);
      fd.append("file", document.getElementById("pdf-file").files[0]);
      const res = await api("/api/documents/upload", { method: "POST", body: fd });
      showToast(`解析完成：共 ${res.page_count} 页，识别 ${res.high_value_pages} 个高价值页`);
      document.getElementById("pdf-upload-form").reset();
      await loadOverview();
      await openDocument(res.id);
    } catch (err) {
      showToast(`上传失败：${err.message}`, true);
    } finally {
      btn.disabled = false;
      btn.textContent = "上传并精洗解析";
    }
  });

  document.getElementById("pdf-page-topic")?.addEventListener("change", loadDocumentPages);
  let pdfTimer;
  document.getElementById("pdf-page-q")?.addEventListener("input", () => {
    clearTimeout(pdfTimer);
    pdfTimer = setTimeout(loadDocumentPages, 250);
  });

  document.getElementById("rss-add-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/rss", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: document.getElementById("rss-name").value,
          url: document.getElementById("rss-url").value,
        }),
      });
      document.getElementById("rss-add-form").reset();
      showToast("已添加新信源");
      loadRssAndLogs();
    } catch (err) {
      showToast(err.message, true);
    }
  });
}

// ---------- Init (Single-Roundtrip Bootstrap!) ----------
document.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-app-act]");
  if (!btn) return;
  const act = btn.dataset.appAct;
  if (act === "journal-col") window.openJournalColumnPapers?.(btn.dataset.issn || "", btn.dataset.name || "", btn.dataset.col || "");
  else if (act === "journal-issn") window.openJournalPapersByIssn?.(btn.dataset.issn || "", btn.dataset.name || "");
  else if (act === "journal-qsearch") window.quickJournalSearch?.(btn.dataset.name || "");
  else if (act === "journal-papers") window.openJournalPapers?.(btn.dataset.id || "", btn.dataset.name || "");
  else if (act === "journal-tr") window.translateJournalCard?.(btn.dataset.id || "");
  else if (act === "zotero-tag") window.selectZoteroTag?.(btn.dataset.tag || "");
  else if (act === "remove-tag") window.removePaperTag?.(btn.dataset.id || "", btn.dataset.tag || "");
  else if (act === "intel-tr") window.translateIntelCard?.(Number(btn.dataset.id || 0), btn.dataset.title || "", btn.dataset.summary || "");
});

(async function init() {
  bindEvents();
  try {
    const boot = await api("/api/bootstrap");
    if (boot.auth) applyAuthData(boot.auth);
    if (boot.translate) {
      state.siteTranslateLabel = boot.translate.label || "本站内置免费翻译";
      updateTranslateLabels();
    }
    if (boot.overview) applyOverviewData(boot.overview);
    if (boot.publishers) applyPublishersData(boot.publishers);
    if (boot.curated_publishing) {
      state.journalMode = "pub";
      syncJournalFilterUI("pub");
      renderCuratedJournalRows(boot.curated_publishing, DISCIPLINE_MAP.pub.label);
    } else {
      setJournalMode("pub");
    }
  } catch {
    await Promise.all([loadAuthState(), loadSiteTranslateStatus(), loadOverview(), loadPublishers()]);
    setJournalMode("pub");
  } finally {
    if (window.dismissEditorialSplash) window.dismissEditorialSplash(false);
    if (new URLSearchParams(location.search).get("tab") === "economics" || location.hash === "#economics") {
      switchMainTab("economics");
    }
    if (new URLSearchParams(location.search).get("tab") === "publisher-capital") {
      openPublisherCapital();
    }
    const wantsCnFrontier =
      window.location.hash === "#cn-frontier" ||
      new URLSearchParams(window.location.search).get("tab") === "cn-frontier";
    const wantsFrontier =
      wantsCnFrontier ||
      window.location.hash === "#frontier" ||
      new URLSearchParams(window.location.search).get("tab") === "frontier";
    if (wantsCnFrontier) {
      switchMainTab("frontier", { skipIntlMount: true });
      switchFrontierRegion("cn");
    } else if (wantsFrontier) {
      switchMainTab("frontier");
      switchFrontierRegion("intl");
    }
    window.addEventListener("hashchange", () => {
      if (window.location.hash === "#economics") {
        switchMainTab("economics");
      } else if (window.location.hash === "#cn-frontier") {
        switchMainTab("frontier", { skipIntlMount: true });
        switchFrontierRegion("cn");
      } else if (window.location.hash === "#frontier" && (state.currentMainTab !== "frontier" || state.frontierRegion !== "intl")) {
        switchMainTab("frontier");
        switchFrontierRegion("intl");
      }
    });
  }
})();
