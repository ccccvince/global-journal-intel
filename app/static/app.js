const CATEGORY_LABELS = {
  RESEARCH_EVAL: "科研评价与工具",
  OA: "OA与开放科学",
  AI: "AI与版权治理",
  INTEGRITY: "学术诚信与治理",
  MA_REORG: "并购与板块重组",
  FINANCIAL: "财报与业绩",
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
  currentPubSub: "radar",
  journalMode: "pub", // pub | comm | live
  savedTab: "journals", // journals | papers
  currentDocId: null,
  currentDocMeta: null,
  pubSectorFilter: "",
  pubRegionFilter: "",
  siteTranslateLabel: "本站内置免费翻译",
  charts: { financials: null, categories: null },
  journalCache: {},
  paperCache: {},
  savedJournalIds: new Set(),
  savedPaperIds: new Set(),
  paperSourceFilter: null, // { id, issn, name }
  authMode: "code",
  currentUser: null,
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
  el.className = `fixed bottom-20 lg:bottom-6 left-4 right-4 lg:left-auto lg:right-6 z-50 px-4 py-3 rounded text-white text-sm shadow-lg lg:max-w-md text-center lg:text-left ${
    isError ? "bg-[#9c351e]" : "bg-[#1e1e1e]"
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
    .replace(/"/g, "&quot;");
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
window.switchMainTab = function switchMainTab(tabName) {
  state.currentMainTab = tabName;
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

  if (tabName === "journals") setJournalMode(state.journalMode);
  if (tabName === "papers") searchGlobalPapers();
  if (tabName === "publisher_hub") switchPubSub(state.currentPubSub);
  if (tabName === "saved") switchSavedTab(state.savedTab);
};

function switchPubSub(subName) {
  state.currentPubSub = subName;
  document.querySelectorAll(".pub-sub-panel").forEach((p) => p.classList.add("hidden"));
  const panel = document.getElementById(`pub-sub-${subName}`);
  if (panel) panel.classList.remove("hidden");

  document.querySelectorAll(".pub-sub-btn").forEach((b) => {
    b.classList.toggle("pub-sub-active", b.dataset.pubSub === subName);
  });

  if (subName === "radar") loadIntelligence();
  if (subName === "publishers") renderPublishers();
  if (subName === "ecosystem") loadEcosystemAndGovernance();
  if (subName === "matrix") loadMatrixAndFinancials();
  if (subName === "pdf") loadDocuments();
  if (subName === "rss") loadRssAndLogs();
}

function switchSavedTab(kind) {
  state.savedTab = kind;
  const active = "sub-tab-active px-3.5 py-1.5 rounded text-xs border";
  const idle = "px-3.5 py-1.5 rounded text-xs border border-stone-300 bg-white text-stone-700";
  const revActive = "px-3.5 py-1.5 rounded text-xs border border-[#bf462b] bg-[#bf462b] text-white font-semibold transition";
  const revIdle = "px-3.5 py-1.5 rounded text-xs border border-[#bf462b] bg-[#faf0ec] text-[#bf462b] hover:bg-[#bf462b] hover:text-white font-semibold transition";
  document.getElementById("btn-saved-tab-r").className = kind === "review" ? revActive : revIdle;
  document.getElementById("btn-saved-tab-j").className = kind === "journals" ? active : idle;
  document.getElementById("btn-saved-tab-p").className = kind === "papers" ? active : idle;

  document.getElementById("saved-journals-grid").classList.toggle("hidden", kind !== "journals");
  document.getElementById("saved-papers-list").classList.toggle("hidden", kind !== "papers");
  document.getElementById("saved-review-panel").classList.toggle("hidden", kind !== "review");

  if (kind === "journals") loadSavedJournals();
  else if (kind === "papers") loadSavedPapers();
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
  document.getElementById("filter-publisher").innerHTML = `<option value="">全部出版商</option>${optionsHtml}`;
  document.getElementById("in-publisher").innerHTML = optionsHtml;
  document.getElementById("pdf-publisher").innerHTML = optionsHtml;
  document.getElementById("seg-publisher").innerHTML = optionsHtml;
  document.getElementById("fin-publisher").innerHTML = optionsHtml;
  populateSegmentSelect(document.getElementById("in-publisher").value);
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
                    `<button onclick="openJournalColumnPapers('${esc(j.issn)}', '${esc(j.name)}', '${esc(col)}')" class="px-2 py-0.5 rounded bg-[#f8f7f4] hover:bg-[#faf0ec] border border-stone-200 hover:border-[#bf462b] text-stone-700 hover:text-[#bf462b] text-[11px] transition">${esc(col)}</button>`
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
              <button onclick="openJournalPapersByIssn('${esc(j.issn)}', '${esc(j.name)}')" class="px-3 py-1.5 rounded bg-[#1c1917] hover:bg-stone-800 text-white font-medium">
                查看最新论文
              </button>
              <button onclick="quickJournalSearch('${esc(j.name)}')" class="px-3 py-1.5 rounded border border-stone-300 bg-white hover:border-[#1c1917] text-stone-700 font-medium">
                查询 APC 与被引指标
              </button>
            </div>
            ${j.mjl_url ? `<a href="${esc(j.mjl_url)}" target="_blank" rel="noopener" class="text-[11px] text-stone-400 hover:text-[#bf462b] hover:underline" title="前往 Clarivate Master Journal List 核验收录状态">MJL 核验</a>` : ""}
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
            ${j.apc_note ? `<div class="text-[11px] ${j.apc_status === "conflict" ? "text-amber-700" : "text-stone-400"} mt-1.5">${esc(j.apc_note)}${j.apc_official_url ? ` · <a href="${esc(j.apc_official_url)}" target="_blank" rel="noopener" class="underline text-[#bf462b]">官网 APC 页</a>` : ""}</div>` : ""}

            ${topics ? `<div class="flex flex-wrap gap-1.5 mt-3">${topics}</div>` : ""}
            <div id="j-zh-${esc(j.id)}" class="hidden mt-3 p-3 rounded bg-[#f4f7fb] border border-slate-200 text-xs"></div>
          </div>

          <div class="mt-4 pt-3 border-t border-stone-100 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div class="flex flex-wrap items-center gap-2">
              <button onclick="openJournalPapers('${esc(j.id)}', '${esc(j.name)}')" class="px-3 py-1.5 rounded bg-[#1c1917] hover:bg-stone-800 text-white font-medium">
                查看该刊最新论文
              </button>
              <button onclick="translateJournalCard('${esc(j.id)}')" class="px-2.5 py-1.5 rounded border border-stone-300 bg-white hover:border-[#1b2a4a] hover:text-[#1b2a4a] text-stone-700">中文翻译</button>
              ${j.homepage_url ? `<a href="${esc(j.homepage_url)}" target="_blank" rel="noopener" class="px-2.5 py-1.5 rounded border border-stone-300 text-stone-600 hover:border-[#1c1917]">期刊官网</a>` : ""}
              ${j.mjl_url ? `<a href="${esc(j.mjl_url)}" target="_blank" rel="noopener" class="text-[11px] text-stone-400 hover:text-[#bf462b] hover:underline">MJL 核验</a>` : ""}
            </div>
            ${
              isSavedView
                ? `<button onclick="removeSavedJournal('${esc(j.id)}')" class="px-2.5 py-1.5 rounded border border-stone-300 text-[#9c351e] hover:bg-stone-50">移出收藏</button>`
                : `<button type="button" onclick="saveJournal('${esc(j.id)}', this)" class="btn-save-star ${state.savedJournalIds.has(j.id) ? "is-saved" : ""} px-2.5 py-1.5 rounded border border-stone-300 text-stone-700 hover:border-[#eab308] hover:text-[#92400e]">${STAR_ICON_SVG}<span class="save-label">${state.savedJournalIds.has(j.id) ? "已收藏" : "收藏期刊"}</span></button>`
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
      const primaryLink = p.oa_url || p.landing_page_url || p.doi_url || p.doi || "";
      const absPreview = p.abstract ? (p.abstract.length > 380 ? p.abstract.slice(0, 380) + "..." : p.abstract) : "";
      const linkBits = [];
      if (p.oa_url) linkBits.push(`<a href="${esc(p.oa_url)}" target="_blank" rel="noopener" class="text-emerald-700 font-medium hover:underline">OA 全文</a>`);
      if (p.pdf_url && p.pdf_url !== p.oa_url) linkBits.push(`<a href="${esc(p.pdf_url)}" target="_blank" rel="noopener" class="text-[#bf462b] font-medium hover:underline">PDF</a>`);
      if (p.doi_url || p.doi) linkBits.push(`<a href="${esc(p.doi_url || p.doi)}" target="_blank" rel="noopener" class="text-stone-400 hover:text-[#1c1917] font-mono break-all">DOI: ${esc(p.doi)}</a>`);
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
                  : `<button type="button" onclick="savePaper('${esc(p.id)}', this)" class="btn-save-star ${state.savedPaperIds.has(p.id) ? "is-saved" : ""} px-2.5 py-1 rounded border border-stone-300 text-stone-700 hover:border-[#eab308] hover:text-[#92400e]">${STAR_ICON_SVG}<span class="save-label">${state.savedPaperIds.has(p.id) ? "已收藏" : "收藏"}</span></button>`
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
        </article>
      `;
    })
    .join("");
}

async function searchGlobalPapers() {
  const q = document.getElementById("p-q").value.trim();
  const workType = document.getElementById("p-type") ? document.getElementById("p-type").value : "";
  const year = document.getElementById("p-year").value;
  const sort = document.getElementById("p-sort").value;
  const oa = document.getElementById("p-oa").checked;
  const pill = document.getElementById("paper-source-filter-pill");
  const meta = document.getElementById("paper-results-meta");
  const list = document.getElementById("paper-results-list");

  if (state.paperSourceFilter) {
    pill.classList.remove("hidden");
    pill.innerHTML = `<span class="px-3 py-1 rounded bg-[#1b2a4a] text-white font-medium">当前限定期刊：${esc(state.paperSourceFilter.name)}</span>
      <button onclick="clearPaperSourceFilter()" class="text-stone-500 hover:text-[#bf462b] underline">清除限定</button>`;
  } else {
    pill.classList.add("hidden");
  }

  meta.textContent = "正在检索 OpenAlex 全球文献库...";
  list.innerHTML = `<div class="py-12 text-center text-stone-500 text-sm">正在加载文献记录...</div>`;

  try {
    const params = new URLSearchParams({ q, sort, oa_only: String(oa), per_page: "16" });
    if (workType) params.set("work_type", workType);
    if (year) params.set("year_from", year);
    if (state.paperSourceFilter) {
      if (state.paperSourceFilter.id) params.set("source_id", state.paperSourceFilter.id);
      if (state.paperSourceFilter.issn) params.set("issn", state.paperSourceFilter.issn);
    }
    const data = await api(`/api/papers/search?${params.toString()}`);
    meta.textContent = `共匹配 ${Number(data.total || 0).toLocaleString()} 篇文献，当前展示前 ${data.results.length} 篇`;
    renderPaperList(data.results, "paper-results-list", false);
  } catch (err) {
    meta.textContent = "";
    list.innerHTML = `<div class="p-5 rounded bg-red-50 border border-red-200 text-red-800 text-sm">${esc(err.message)}</div>`;
  }
}

window.quickPaperSearch = (term) => {
  state.paperSourceFilter = null;
  document.getElementById("p-q").value = term;
  searchGlobalPapers();
};

window.clearPaperSourceFilter = () => {
  state.paperSourceFilter = null;
  searchGlobalPapers();
};

window.savePaper = async (id, btn) => {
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
  await Promise.all([loadSavedPapers(), loadOverview()]);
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

// ---------- TAB 4: Saved Library ----------
async function loadSavedJournals() {
  const rows = await api("/api/journals/saved");
  renderOpenAlexJournalCards(rows, "saved-journals-grid", true);
}

async function loadSavedPapers() {
  const rows = await api("/api/papers/saved");
  renderPaperList(rows, "saved-papers-list", true);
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
    box.innerHTML = `<div class="text-stone-400 py-2">暂无收藏论文。可将上方「文献来源」切为 <b>由本站自动检索文献</b>，或先去「前沿论文检索」收藏论文。</div>`;
    return;
  }
  box.innerHTML = rows
    .map(
      (p) => `
      <label class="flex items-start gap-2 p-1.5 rounded hover:bg-white cursor-pointer">
        <input type="checkbox" class="rv-paper-cb mt-0.5 accent-[#bf462b]" value="${esc(p.id)}" checked />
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
  if (starred) params.set("starred", "1");
  return params;
}

async function loadIntelligence() {
  const params = getFilterParams();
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
      const cite = `${it.source_title || it.source_type}${it.page_number ? `, p.${it.page_number}` : ""}`;
      return `
        <article class="bg-white border border-[#e5e2dc] hover:border-stone-400 rounded p-4 sm:p-5 transition">
          <div class="flex flex-wrap items-start justify-between gap-2 text-xs">
            <div class="flex flex-wrap items-center gap-2">
              <span class="px-2 py-0.5 rounded tag-ssci font-medium">${esc(SECTOR_LABELS[it.publisher_sector] || it.publisher_sector)}</span>
              <span class="font-semibold text-[#1c1917]">${esc(it.publisher_name)}</span>
              ${it.segment_name ? `<span class="text-stone-500">· ${esc(it.segment_name)}</span>` : ""}
              <span class="px-2 py-0.5 rounded tag-esci">${esc(CATEGORY_LABELS[it.category] || it.category)}</span>
              <span class="text-stone-400 font-mono">${esc(it.event_date)}</span>
            </div>
            <div class="flex flex-wrap items-center gap-1.5">
              <button onclick="translateIntelCard(${it.id}, ${esc(JSON.stringify(it.title))}, ${esc(JSON.stringify(it.summary))})" class="px-2 py-1 rounded border border-stone-300 text-stone-700 hover:border-[#1b2a4a]">中文翻译</button>
              <button type="button" data-starred="${it.starred ? 1 : 0}" onclick="toggleStar(${it.id}, this)" class="btn-save-star ${it.starred ? "is-saved" : ""} px-2 py-1 rounded border border-stone-300 text-stone-600 hover:border-[#eab308] hover:text-[#92400e]">${STAR_ICON_SVG}<span class="save-label">${it.starred ? "已标星" : "标星"}</span></button>
              <button onclick="toggleVerify(${it.id}, ${it.verified ? 0 : 1})" class="px-2 py-1 rounded border ${it.verified ? "border-emerald-300 bg-emerald-50 text-emerald-800" : "border-stone-300 text-stone-600"}">${it.verified ? "已核验" : "待核验"}</button>
            </div>
          </div>

          <h3 class="font-editorial text-base font-bold text-[#1c1917] mt-2 leading-snug">
            ${it.source_url ? `<a href="${esc(it.source_url)}" target="_blank" rel="noopener" class="hover:text-[#bf462b] hover:underline">${esc(it.title)}</a>` : esc(it.title)}
          </h3>
          <p class="text-sm text-stone-600 mt-1.5 leading-relaxed">${esc(it.summary)}</p>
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
            <div class="text-xs text-stone-400">出处：<span class="text-stone-600 font-medium">${esc(cite)}</span></div>
          </div>
        </article>
      `;
    })
    .join("");
}

window.toggleStar = async (id, btnOrVal) => {
  const isBtn = btnOrVal && typeof btnOrVal === "object";
  const nextVal = isBtn ? (btnOrVal.dataset.starred === "1" ? 0 : 1) : btnOrVal;
  if (isBtn) {
    btnOrVal.dataset.starred = String(nextVal);
    btnOrVal.classList.toggle("is-saved", nextVal === 1);
    const lbl = btnOrVal.querySelector(".save-label");
    if (lbl) lbl.textContent = nextVal === 1 ? "已标星" : "标星";
    if (nextVal === 1) playStarBurst(btnOrVal);
  }
  await api(`/api/intelligence/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ starred: nextVal }) });
  if (document.getElementById("filter-starred")?.checked && nextVal === 0) {
    await Promise.all([loadIntelligence(), loadOverview()]);
  } else {
    loadOverview();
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
    list = list.filter((p) => detectPubRegion(p.hq_country) === state.pubRegionFilter);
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
          ${p.ir_url ? `<a href="${esc(p.ir_url)}" target="_blank" rel="noopener" class="text-[#bf462b] hover:underline">年报官网</a>` : ""}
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
      s.onerror = () => reject(new Error("Chart.js 加载失败"));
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
      datasets: [{ data: catData.map((c) => c.count), backgroundColor: ["#1b2a4a", "#bf462b", "#eab308", "#2f6f4e", "#78716c", "#a8a29e"], borderWidth: 2, borderColor: "#ffffff" }],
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
function applyAuthData(res) {
  state.currentUser = res.user;
  const slot = document.getElementById("user-auth-slot");
  if (res.user) {
    const display = esc(res.user.nickname || res.user.email);
    slot.innerHTML = `
      <span class="px-2.5 py-1 rounded bg-stone-800 border border-stone-600 text-stone-100 text-xs max-w-[110px] truncate">${display}</span>
      <button onclick="logoutUser()" class="text-stone-400 hover:text-white text-xs">退出</button>
    `;
  } else {
    slot.innerHTML = `<button onclick="openAuthModal()" class="px-3 py-1.5 rounded bg-stone-800 hover:bg-stone-700 border border-stone-600 text-stone-100 font-medium transition whitespace-nowrap">登录 / 注册</button>`;
  }
  const tip = document.getElementById("auth-email-tip");
  if (tip) {
    tip.textContent = res.email_configured
      ? "未注册邮箱通过验证码登录后将自动创建账号"
      : "管理员尚未在管理后台配置发信邮箱 API";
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
  loadAuthState();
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
  document.getElementById("form-journal-search").addEventListener("submit", (e) => {
    e.preventDefault();
    const target = document.querySelector('input[name="hero-search-target"]:checked')?.value || "journals";
    const q = document.getElementById("j-q").value.trim();
    if (target === "papers") {
      state.paperSourceFilter = null;
      if (q) document.getElementById("p-q").value = q;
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
    searchGlobalPapers();
  });
  ["p-type", "p-year", "p-sort", "p-oa"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("change", searchGlobalPapers);
  });

  document.getElementById("btn-saved-tab-r").addEventListener("click", () => switchSavedTab("review"));
  document.getElementById("btn-saved-tab-j").addEventListener("click", () => switchSavedTab("journals"));
  document.getElementById("btn-saved-tab-p").addEventListener("click", () => switchSavedTab("papers"));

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
    loadIntelligence();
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

  document.getElementById("btn-quick-fetch").addEventListener("click", triggerFetch);
  const rssFetchNow = document.getElementById("btn-rss-fetch-now");
  if (rssFetchNow) rssFetchNow.addEventListener("click", triggerFetch);

  document.getElementById("btn-open-ai-drawer").addEventListener("click", window.openAiDrawer);
  document.getElementById("btn-close-ai-drawer").addEventListener("click", closeAiDrawer);
  document.getElementById("ai-drawer-backdrop").addEventListener("click", closeAiDrawer);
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
      loadAuthState();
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

  // Modals
  const closeIntelModal = () => {
    document.getElementById("modal-intel").classList.add("hidden");
    document.getElementById("form-intel").reset();
    document.getElementById("in-doc-id").value = "";
  };
  const addIntelBtn = document.getElementById("btn-open-add-modal");
  if (addIntelBtn) addIntelBtn.addEventListener("click", window.openIntelModal);
  document.getElementById("btn-close-intel-modal").addEventListener("click", closeIntelModal);
  document.getElementById("btn-cancel-intel").addEventListener("click", closeIntelModal);
  document.getElementById("in-publisher").addEventListener("change", (e) => populateSegmentSelect(e.target.value));
  document.getElementById("form-intel").addEventListener("submit", async (e) => {
    e.preventDefault();
    const docIdVal = document.getElementById("in-doc-id").value;
    const pageVal = document.getElementById("in-page").value;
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

  const closeSegModal = () => {
    document.getElementById("modal-seg").classList.add("hidden");
    document.getElementById("form-seg").reset();
  };
  document.getElementById("btn-open-seg-modal").addEventListener("click", () => document.getElementById("modal-seg").classList.remove("hidden"));
  document.getElementById("btn-close-seg-modal").addEventListener("click", closeSegModal);
  document.getElementById("btn-cancel-seg").addEventListener("click", closeSegModal);
  document.getElementById("form-seg").addEventListener("submit", async (e) => {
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

  const closeFinModal = () => {
    document.getElementById("modal-fin").classList.add("hidden");
    document.getElementById("form-fin").reset();
  };
  document.getElementById("btn-open-fin-modal").addEventListener("click", () => document.getElementById("modal-fin").classList.remove("hidden"));
  document.getElementById("btn-close-fin-modal").addEventListener("click", closeFinModal);
  document.getElementById("btn-cancel-fin").addEventListener("click", closeFinModal);
  document.getElementById("form-fin").addEventListener("submit", async (e) => {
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

  document.getElementById("pdf-upload-form").addEventListener("submit", async (e) => {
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

  document.getElementById("pdf-page-topic").addEventListener("change", loadDocumentPages);
  let pdfTimer;
  document.getElementById("pdf-page-q").addEventListener("input", () => {
    clearTimeout(pdfTimer);
    pdfTimer = setTimeout(loadDocumentPages, 250);
  });

  document.getElementById("rss-add-form").addEventListener("submit", async (e) => {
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
  }
})();
