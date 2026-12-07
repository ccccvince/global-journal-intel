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
  currentDocId: null,
  currentDocMeta: null,
  pubSectorFilter: "",
  charts: { financials: null, categories: null },
  journalMode: "pub", // pub, comm, live, saved
  paperMode: "live",
  journalCache: {},
  paperCache: {},
  paperSourceFilter: null, // { id, issn, name }
  authMode: "code", // code | password | register
  currentUser: null,
};

function showToast(msg, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = `fixed bottom-20 lg:bottom-5 left-4 right-4 lg:left-auto lg:right-5 z-50 px-4 py-3 rounded-lg text-white text-sm shadow-xl lg:max-w-md text-center lg:text-left ${
    isError ? "bg-rose-600" : "bg-slate-900"
  }`;
  setTimeout(() => el.classList.add("hidden"), 3500);
}

async function api(url, opts = {}) {
  const res = await fetch(url, opts);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {}
    throw new Error(detail);
  }
  return res.json();
}

function esc(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderSimpleMarkdown(md) {
  let html = esc(md || "");
  html = html.replace(/^#### (.+)$/gm, '<h4 class="text-sm font-bold text-slate-900 mt-3 mb-1">$1</h4>');
  html = html.replace(/^### (.+)$/gm, '<h3 class="text-base font-bold text-indigo-900 mt-2 mb-2">$1</h3>');
  html = html.replace(/^> (.+)$/gm, '<blockquote class="border-l-4 border-indigo-400 bg-indigo-50/60 px-3 py-2 rounded-r text-xs text-slate-700 my-2">$1</blockquote>');
  html = html.replace(/\*\*(.+?)\*\*/g, '<strong class="font-semibold text-slate-900">$1</strong>');
  html = html.replace(/`([^`]+)`/g, '<code class="px-1.5 py-0.5 rounded bg-slate-100 text-indigo-700 text-xs font-mono">$1</code>');
  html = html.replace(/\n/g, "<br/>");
  return html;
}

// ---------- Mobile Drawer & Tabs ----------
function openMobileMenu() {
  const sidebar = document.getElementById("app-sidebar");
  const backdrop = document.getElementById("mobile-sidebar-backdrop");
  if (sidebar) sidebar.classList.remove("-translate-x-full");
  if (backdrop) backdrop.classList.remove("hidden");
}

function closeMobileMenu() {
  const sidebar = document.getElementById("app-sidebar");
  const backdrop = document.getElementById("mobile-sidebar-backdrop");
  if (sidebar) sidebar.classList.add("-translate-x-full");
  if (backdrop) backdrop.classList.add("hidden");
}

function switchTab(tabName) {
  closeMobileMenu();
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
  document.getElementById(`tab-${tabName}`).classList.remove("hidden");
  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.classList.toggle("nav-active", b.dataset.tab === tabName);
  });
  document.querySelectorAll(".mob-nav-btn").forEach((b) => {
    b.classList.toggle("mob-tab-active", b.dataset.mobTab === tabName);
  });
  window.scrollTo({ top: 0, behavior: "instant" });

  if (tabName === "journals") {
    setJournalMode(state.journalMode);
  }
  if (tabName === "papers") {
    state.paperMode === "saved" ? loadSavedPapers() : searchGlobalPapers();
  }
  if (tabName === "radar") loadIntelligence();
  if (tabName === "ecosystem") loadEcosystemAndGovernance();
  if (tabName === "publishers") renderPublishers();
  if (tabName === "matrix") loadMatrixAndFinancials();
  if (tabName === "pdf") loadDocuments();
  if (tabName === "rss") loadRssAndLogs();
}

// ---------- Overview & Publishers ----------
async function loadOverview() {
  const data = await api("/api/overview");
  state.overview = data;
  document.getElementById("kpi-publishers").textContent = data.counts.publishers;
  document.getElementById("kpi-segments").textContent = data.counts.segments;
  document.getElementById("kpi-intel").textContent = data.counts.intelligence;
  document.getElementById("kpi-verified").textContent = data.counts.verified;
  document.getElementById("kpi-starred").textContent = data.counts.starred;
  document.getElementById("kpi-docs").textContent = data.counts.documents;
  document.getElementById("saved-j-count").textContent = data.counts.saved_journals || 0;
  document.getElementById("saved-p-count").textContent = data.counts.saved_papers || 0;
  document.getElementById("status-llm").textContent = data.llm_configured
    ? `大模型 (${data.llm_model || "已连接"})`
    : "本地综合模式";
}

async function loadPublishers() {
  state.publishers = await api("/api/publishers");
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

function populateSegmentSelect(publisherId) {
  const pub = state.publishers.find((p) => p.id === publisherId);
  const segSel = document.getElementById("in-segment");
  const segs = pub ? pub.segments : [];
  segSel.innerHTML =
    `<option value="">（不指定具体板块）</option>` +
    segs.map((s) => `<option value="${esc(s.id)}">${esc(s.raw_name)} [${esc(s.standard_category)}]</option>`).join("");
}

// ---------- TAB 0A & 0B: Global Journals & Papers (OpenAlex) ----------
function setJournalMode(mode) {
  state.journalMode = mode;
  const activeCls = "px-3 py-1.5 rounded-lg bg-indigo-500 text-white text-xs font-semibold";
  const idleCls = "px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-white text-xs font-medium";
  document.getElementById("btn-jmode-pub").className = mode === "pub" ? activeCls : idleCls;
  document.getElementById("btn-jmode-comm").className = mode === "comm" ? activeCls : idleCls;
  document.getElementById("btn-jmode-live").className = mode === "live" ? "px-3 py-1.5 rounded-lg bg-sky-500 text-white text-xs font-semibold" : idleCls;
  document.getElementById("btn-jmode-saved").className = mode === "saved" ? "px-3 py-1.5 rounded-lg bg-amber-500 text-white text-xs font-semibold" : idleCls;

  if (mode === "pub") loadCuratedJournals("PUBLISHING");
  else if (mode === "comm") loadCuratedJournals("COMM");
  else if (mode === "saved") loadSavedJournals();
  else searchGlobalJournals();
}

async function loadCuratedJournals(discipline) {
  const rows = await api(`/api/journals/curated?discipline=${encodeURIComponent(discipline)}`);
  const label = discipline === "PUBLISHING" ? "出版学 ESCI & 核心 SSCI 专题期刊目录" : "新闻传播学 SSCI 核心期刊专题目录";
  document.getElementById("journal-results-meta").textContent = `${label}：共 ${rows.length} 种期刊（点击任一期刊可直接查最新论文或实时体检指标）`;

  const grid = document.getElementById("journal-results-grid");
  grid.innerHTML = rows
    .map((j) => {
      const idxBadge =
        j.index_type === "ESCI"
          ? '<span class="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 font-bold text-[11px]">ESCI</span>'
          : '<span class="px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-800 font-bold text-[11px]">SSCI</span>';
      return `
        <div class="bg-white rounded-xl border border-slate-200 p-4 shadow-sm hover:border-indigo-300 transition flex flex-col justify-between">
          <div>
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-2">
                ${idxBadge}
                <span class="font-mono text-xs text-slate-400">ISSN ${esc(j.issn || "-")}</span>
              </div>
              <span class="text-xs text-slate-500">${esc(j.publisher)}</span>
            </div>
            <h3 class="text-base font-bold text-slate-900 mt-1.5">${esc(j.name)}</h3>
            ${j.name_zh ? `<div class="text-xs text-indigo-700 font-medium mt-0.5">${esc(j.name_zh)}</div>` : ""}
            ${j.note ? `<p class="text-xs text-slate-600 mt-2 leading-relaxed">${esc(j.note)}</p>` : ""}
          </div>
          <div class="mt-3.5 pt-3 border-t border-slate-100 flex flex-wrap items-center gap-2 text-xs">
            <button onclick="openJournalPapersByIssn('${esc(j.issn)}', '${esc(j.name)}')" class="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-medium">
              📄 直查该刊最新论文 →
            </button>
            <button onclick="quickJournalSearch('${esc(j.name)}')" class="px-3 py-1.5 rounded-lg bg-sky-50 hover:bg-sky-100 text-sky-700 font-medium">
              🔍 实时查 APC / 2年均引
            </button>
          </div>
        </div>
      `;
    })
    .join("");
}

window.openJournalPapersByIssn = (issn, name) => {
  state.paperSourceFilter = { id: "", issn: issn, name: name };
  document.getElementById("p-q").value = "";
  state.paperMode = "live";
  switchTab("papers");
};

function renderJournalCards(journals, isSavedView = false) {
  const grid = document.getElementById("journal-results-grid");
  if (!journals.length) {
    grid.innerHTML = `<div class="xl:col-span-2 bg-white rounded-xl border border-slate-200 p-10 text-center text-slate-400">${
      isSavedView ? "暂无收藏期刊，可在实时检索中点击「★ 收藏期刊」。" : "未检索到匹配期刊，请尝试更换英文期刊名或 ISSN。"
    }</div>`;
    return;
  }

  grid.innerHTML = journals
    .map((j) => {
      state.journalCache[j.id] = j;
      const apcText =
        j.apc_usd !== null && j.apc_usd !== undefined
          ? j.apc_usd === 0
            ? "免 APC (钻石 OA)"
            : `$${Number(j.apc_usd).toLocaleString()}`
          : "未公开 / 订阅混合";
      const topics = (j.topics || [])
        .map((t) => `<span class="px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-[11px]">${esc(t)}</span>`)
        .join("");

      return `
        <div class="bg-white rounded-xl border border-slate-200 p-5 shadow-sm hover:border-sky-300 transition flex flex-col justify-between">
          <div>
            <div class="flex items-start justify-between gap-2">
              <div>
                <div class="flex flex-wrap items-center gap-1.5 text-[11px]">
                  ${j.is_oa ? '<span class="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-semibold">Open Access</span>' : '<span class="px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 font-medium">订阅 / 混合</span>'}
                  ${j.is_in_doaj ? '<span class="px-2 py-0.5 rounded-full bg-teal-100 text-teal-700 font-semibold">DOAJ</span>' : ""}
                  ${j.issn_l ? `<span class="font-mono text-slate-400">ISSN ${esc(j.issn_l)}</span>` : ""}
                  ${j.country_code ? `<span class="text-slate-400">· ${esc(j.country_code)}</span>` : ""}
                </div>
                <h3 class="text-base font-bold text-slate-900 mt-1.5">${esc(j.name)}</h3>
                <div class="text-xs text-slate-500 mt-0.5">出版商：<span class="font-medium text-slate-700">${esc(j.publisher || "未标明")}</span></div>
              </div>
              <div class="text-right shrink-0">
                <div class="text-[11px] text-slate-400">2年均引 (Impact)</div>
                <div class="text-xl font-extrabold text-indigo-600">${Number(j.two_yr_mean_citedness || 0).toFixed(2)}</div>
              </div>
            </div>

            <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 mt-3.5 p-2.5 rounded-lg bg-slate-50 border border-slate-100 text-center">
              <div>
                <div class="text-[10px] text-slate-400">h-index</div>
                <div class="text-sm font-bold text-slate-800">${j.h_index || 0}</div>
              </div>
              <div>
                <div class="text-[10px] text-slate-400">总发文量</div>
                <div class="text-sm font-bold text-slate-800">${Number(j.works_count || 0).toLocaleString()}</div>
              </div>
              <div>
                <div class="text-[10px] text-slate-400">总被引数</div>
                <div class="text-sm font-bold text-slate-800">${Number(j.cited_by_count || 0).toLocaleString()}</div>
              </div>
              <div>
                <div class="text-[10px] text-slate-400">APC 费用</div>
                <div class="text-xs font-bold ${j.apc_usd === 0 ? "text-emerald-600" : "text-amber-700"} mt-0.5">${esc(apcText)}</div>
              </div>
            </div>

            ${topics ? `<div class="flex flex-wrap gap-1.5 mt-3">${topics}</div>` : ""}
          </div>

          <div class="mt-4 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div class="flex items-center gap-2">
              <button onclick="openJournalPapers('${esc(j.id)}', '${esc(j.name)}')" class="px-2.5 py-1.5 rounded-lg bg-sky-50 hover:bg-sky-100 text-sky-700 font-medium">
                查看该刊最新论文 →
              </button>
              ${j.homepage_url ? `<a href="${esc(j.homepage_url)}" target="_blank" rel="noopener" class="px-2.5 py-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50">期刊官网 ↗</a>` : ""}
            </div>
            ${
              isSavedView
                ? `<button onclick="removeSavedJournal('${esc(j.id)}')" class="px-2.5 py-1.5 rounded-lg border border-rose-200 text-rose-600 hover:bg-rose-50">移出收藏</button>`
                : `<button onclick="saveJournal('${esc(j.id)}')" class="px-2.5 py-1.5 rounded-lg border border-amber-300 bg-amber-50 hover:bg-amber-100 text-amber-700 font-medium">★ 收藏期刊</button>`
            }
          </div>
        </div>
      `;
    })
    .join("");
}

async function searchGlobalJournals() {
  const q = document.getElementById("j-q").value.trim();
  const sort = document.getElementById("j-sort").value;
  const oa = document.getElementById("j-oa").checked;
  const doaj = document.getElementById("j-doaj").checked;
  const meta = document.getElementById("journal-results-meta");
  const grid = document.getElementById("journal-results-grid");
  meta.textContent = "正在实时连接 OpenAlex 全球期刊库...";
  grid.innerHTML = `<div class="xl:col-span-2 py-12 text-center text-sky-600 text-sm animate-pulse">正在检索全球期刊情报...</div>`;
  try {
    const params = new URLSearchParams({ q, sort, oa_only: String(oa), doaj_only: String(doaj), per_page: "16" });
    const data = await api(`/api/journals/search?${params.toString()}`);
    meta.textContent = `OpenAlex 共匹配 ${Number(data.total || 0).toLocaleString()} 种期刊，当前展示前 ${data.results.length} 种`;
    renderJournalCards(data.results, false);
  } catch (err) {
    meta.textContent = "";
    grid.innerHTML = `<div class="xl:col-span-2 p-6 rounded-xl bg-rose-50 text-rose-700 text-sm">${esc(err.message)}</div>`;
  }
}

async function loadSavedJournals() {
  const rows = await api("/api/journals/saved");
  document.getElementById("journal-results-meta").textContent = `我的收藏期刊库：共 ${rows.length} 种期刊`;
  renderJournalCards(rows, true);
}

window.quickJournalSearch = (term) => {
  document.getElementById("j-q").value = term;
  setJournalMode("live");
};

window.saveJournal = async (id) => {
  const j = state.journalCache[id];
  if (!j) return;
  await api("/api/journals/save", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(j),
  });
  showToast(`已收藏期刊：${j.name}`);
  loadOverview();
};

window.removeSavedJournal = async (id) => {
  await api(`/api/journals/saved/${encodeURIComponent(id)}`, { method: "DELETE" });
  showToast("已移出收藏期刊");
  await Promise.all([loadSavedJournals(), loadOverview()]);
};

window.openJournalPapers = (sourceId, sourceName) => {
  state.paperSourceFilter = { id: sourceId, name: sourceName };
  document.getElementById("p-q").value = "";
  state.paperMode = "live";
  switchTab("papers");
};

function setPaperMode(mode) {
  state.paperMode = mode;
  document.getElementById("btn-pmode-live").className =
    mode === "live"
      ? "px-3 py-1.5 rounded-lg bg-emerald-500 text-white text-xs font-semibold"
      : "px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-white text-xs font-medium";
  document.getElementById("btn-pmode-saved").className =
    mode === "saved"
      ? "px-3 py-1.5 rounded-lg bg-emerald-500 text-white text-xs font-semibold"
      : "px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-white text-xs font-medium";
  mode === "saved" ? loadSavedPapers() : searchGlobalPapers();
}

function renderPaperList(papers, isSavedView = false) {
  const list = document.getElementById("paper-results-list");
  if (!papers.length) {
    list.innerHTML = `<div class="bg-white rounded-xl border border-slate-200 p-10 text-center text-slate-400">${
      isSavedView ? "暂无收藏论文。" : "未检索到匹配论文，请放宽年份或调整关键词。"
    }</div>`;
    return;
  }

  list.innerHTML = papers
    .map((p) => {
      state.paperCache[p.id] = p;
      const oaBadge = p.is_oa
        ? `<span class="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-semibold text-[11px]">OA · ${esc(p.oa_status || "open")}</span>`
        : `<span class="px-2 py-0.5 rounded-full bg-slate-100 text-slate-500 text-[11px]">Closed</span>`;
      const absPreview = p.abstract ? (p.abstract.length > 360 ? p.abstract.slice(0, 360) + "..." : p.abstract) : "";
      return `
        <article class="bg-white rounded-xl border border-slate-200 p-4 shadow-sm hover:border-emerald-300 transition">
          <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div class="flex flex-wrap items-center gap-2">
              ${oaBadge}
              <span class="font-semibold text-indigo-700">${esc(p.journal_name || "学术文献")}</span>
              ${p.publisher_name ? `<span class="text-slate-400">· ${esc(p.publisher_name)}</span>` : ""}
              <span class="text-slate-400">${esc(p.publication_date || p.publication_year || "")}</span>
            </div>
            <div class="flex flex-wrap items-center gap-1.5 sm:gap-2">
              <span class="px-2 py-0.5 rounded bg-sky-50 text-sky-700 font-semibold">被引 ${p.cited_by_count || 0}</span>
              <button onclick="analyzePaperCard('${esc(p.id)}', 'translate')" class="px-2 py-1 rounded border border-sky-300 bg-sky-50 hover:bg-sky-100 text-sky-700 font-medium">🌐 中文翻译</button>
              <button onclick="analyzePaperCard('${esc(p.id)}', 'struct')" class="px-2 py-1 rounded border border-indigo-300 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-medium">🔬 主题/内容/方法</button>
              ${
                isSavedView
                  ? `<button onclick="removeSavedPaper('${esc(p.id)}')" class="px-2 py-1 rounded border border-rose-200 text-rose-600 hover:bg-rose-50">移出收藏</button>`
                  : `<button onclick="savePaper('${esc(p.id)}')" class="px-2 py-1 rounded border border-amber-300 bg-amber-50 hover:bg-amber-100 text-amber-700">★ 收藏</button>`
              }
              <button onclick="paperToIntel('${esc(p.id)}')" class="px-2 py-1 rounded bg-slate-900 hover:bg-slate-800 text-white">转入情报库</button>
            </div>
          </div>

          <h3 class="text-base font-bold text-slate-900 mt-2">
            ${p.oa_url ? `<a href="${esc(p.oa_url)}" target="_blank" rel="noopener" class="hover:text-emerald-700">${esc(p.title)} ↗</a>` : esc(p.title)}
          </h3>
          ${p.authors ? `<div class="text-xs text-slate-500 mt-1">作者：${esc(p.authors)}</div>` : ""}
          ${absPreview ? `<p class="text-xs text-slate-600 mt-2 leading-relaxed bg-slate-50 p-2.5 rounded-lg">${esc(absPreview)}</p>` : ""}
          <div id="paper-zh-${esc(p.id)}" class="hidden mt-2.5 p-3 rounded-lg bg-sky-50/70 border border-sky-200 text-xs space-y-1.5"></div>
          <div id="paper-struct-${esc(p.id)}" class="hidden mt-2.5 p-3 rounded-lg bg-indigo-50/60 border border-indigo-200 text-xs space-y-2"></div>
          ${p.doi ? `<div class="text-[11px] text-slate-400 mt-2 font-mono">DOI: ${esc(p.doi)}</div>` : ""}
        </article>
      `;
    })
    .join("");
}

async function searchGlobalPapers() {
  const q = document.getElementById("p-q").value.trim();
  const year = document.getElementById("p-year").value;
  const sort = document.getElementById("p-sort").value;
  const oa = document.getElementById("p-oa").checked;
  const pill = document.getElementById("paper-source-filter-pill");
  const meta = document.getElementById("paper-results-meta");
  const list = document.getElementById("paper-results-list");

  if (state.paperSourceFilter) {
    pill.classList.remove("hidden");
    pill.innerHTML = `<span class="px-2.5 py-1 rounded-full bg-indigo-100 text-indigo-800 font-medium">当前限定期刊：${esc(state.paperSourceFilter.name)}</span>
      <button onclick="clearPaperSourceFilter()" class="text-slate-500 hover:text-rose-600">清除期刊限定 ×</button>`;
  } else {
    pill.classList.add("hidden");
  }

  meta.textContent = "正在实时连接 OpenAlex 全球论文库...";
  list.innerHTML = `<div class="py-12 text-center text-emerald-600 text-sm animate-pulse">正在检索全球前沿论文...</div>`;

  try {
    const params = new URLSearchParams({ q, sort, oa_only: String(oa), per_page: "16" });
    if (year) params.set("year_from", year);
    if (state.paperSourceFilter) {
      if (state.paperSourceFilter.id) params.set("source_id", state.paperSourceFilter.id);
      if (state.paperSourceFilter.issn) params.set("issn", state.paperSourceFilter.issn);
    }
    const data = await api(`/api/papers/search?${params.toString()}`);
    meta.textContent = `OpenAlex 共匹配 ${Number(data.total || 0).toLocaleString()} 篇论文，当前展示前 ${data.results.length} 篇`;
    renderPaperList(data.results, false);
  } catch (err) {
    meta.textContent = "";
    list.innerHTML = `<div class="p-6 rounded-xl bg-rose-50 text-rose-700 text-sm">${esc(err.message)}</div>`;
  }
}

async function loadSavedPapers() {
  const rows = await api("/api/papers/saved");
  document.getElementById("paper-results-meta").textContent = `我的收藏论文库：共 ${rows.length} 篇论文`;
  renderPaperList(rows, true);
}

window.quickPaperSearch = (term) => {
  state.paperSourceFilter = null;
  document.getElementById("p-q").value = term;
  setPaperMode("live");
};

window.clearPaperSourceFilter = () => {
  state.paperSourceFilter = null;
  searchGlobalPapers();
};

window.savePaper = async (id) => {
  const p = state.paperCache[id];
  if (!p) return;
  await api("/api/papers/save", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(p),
  });
  showToast("已收藏论文");
  loadOverview();
};

window.removeSavedPaper = async (id) => {
  await api(`/api/papers/saved/${encodeURIComponent(id)}`, { method: "DELETE" });
  showToast("已移出收藏论文");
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

window.analyzePaperCard = async (id, viewMode) => {
  const p = state.paperCache[id];
  if (!p) return;
  const zhBox = document.getElementById(`paper-zh-${id}`);
  const stBox = document.getElementById(`paper-struct-${id}`);
  const targetBox = viewMode === "translate" ? zhBox : stBox;

  if (!targetBox.classList.contains("hidden") && targetBox.dataset.loaded === "1") {
    targetBox.classList.add("hidden");
    return;
  }

  targetBox.classList.remove("hidden");
  targetBox.innerHTML = `<div class="text-indigo-600 animate-pulse">正在智能翻译与拆解研究主题/内容/方法...</div>`;

  try {
    const res = await api("/api/papers/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        item_key: `paper:${id}`,
        title: p.title,
        abstract: p.abstract || "",
        journal_name: p.journal_name || "",
      }),
    });

    zhBox.innerHTML = `
      <div class="flex items-center justify-between text-[11px] text-sky-700 font-semibold">
        <span>🌐 中文翻译（${esc(res.engine_mode)}）</span>
      </div>
      <div class="font-bold text-slate-900 text-sm">${esc(res.title_zh)}</div>
      <div class="text-slate-700 leading-relaxed">${esc(res.abstract_zh || "该论文暂无英文摘要可供翻译，可点击标题直达原文。")}</div>
    `;
    zhBox.dataset.loaded = "1";

    stBox.innerHTML = `
      <div class="flex items-center justify-between text-[11px] text-indigo-700 font-semibold">
        <span>🔬 学术结构拆解（${esc(res.engine_mode)}）</span>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-3 gap-2.5">
        <div class="p-2.5 rounded-lg bg-white border border-indigo-100">
          <div class="font-bold text-indigo-800 mb-1">📌 研究主题</div>
          <div class="text-slate-700 leading-relaxed">${esc(res.research_topic)}</div>
        </div>
        <div class="p-2.5 rounded-lg bg-white border border-indigo-100">
          <div class="font-bold text-emerald-800 mb-1">📖 研究主要内容</div>
          <div class="text-slate-700 leading-relaxed">${esc(res.main_content)}</div>
        </div>
        <div class="p-2.5 rounded-lg bg-white border border-indigo-100">
          <div class="font-bold text-amber-800 mb-1">🧪 研究方法</div>
          <div class="text-slate-700 leading-relaxed">${esc(res.methodology)}</div>
        </div>
      </div>
    `;
    stBox.dataset.loaded = "1";
  } catch (err) {
    targetBox.innerHTML = `<div class="text-rose-600">解析失败：${esc(err.message)}</div>`;
  }
};

window.translateIntelCard = async (id, title, summary) => {
  const box = document.getElementById(`intel-zh-${id}`);
  if (!box) return;
  if (!box.classList.contains("hidden") && box.dataset.loaded === "1") {
    box.classList.add("hidden");
    return;
  }
  box.classList.remove("hidden");
  box.innerHTML = `<div class="text-sky-600 animate-pulse">正在翻译为中文...</div>`;
  try {
    const res = await api("/api/papers/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        item_key: `intel:${id}`,
        title,
        abstract: summary,
      }),
    });
    box.innerHTML = `
      <div class="font-bold text-slate-900">${esc(res.title_zh)}</div>
      <div class="text-slate-700 mt-1 leading-relaxed">${esc(res.abstract_zh || res.main_content)}</div>
    `;
    box.dataset.loaded = "1";
  } catch (err) {
    box.innerHTML = `<div class="text-rose-600">翻译失败：${esc(err.message)}</div>`;
  }
};


// ---------- TAB 1: Radar ----------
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
    container.innerHTML = `<div class="bg-white rounded-xl border border-slate-200 p-10 text-center text-slate-400">当前筛选条件下暂无情报记录，可点击左侧「立即抓取最新情报」或右上角「+ 录入情报」。</div>`;
    return;
  }

  container.innerHTML = items
    .map((it) => {
      const tags = (it.tags || "")
        .split(",")
        .filter((t) => t.trim())
        .map((t) => `<span class="px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-xs">#${esc(t.trim())}</span>`)
        .join("");
      const cite = `${it.source_title || it.source_type}${it.page_number ? `, p.${it.page_number}` : ""}`;
      return `
        <article class="bg-white rounded-xl border border-slate-200/90 p-4 hover:border-sky-300 hover:shadow-sm transition">
          <div class="flex flex-wrap items-start justify-between gap-2">
            <div class="flex flex-wrap items-center gap-2 text-xs">
              <span class="px-2 py-0.5 rounded-full font-medium badge-${esc(it.publisher_sector)}">${esc(SECTOR_LABELS[it.publisher_sector] || it.publisher_sector)}</span>
              <span class="font-semibold text-slate-900">${esc(it.publisher_name)}</span>
              ${it.segment_name ? `<span class="text-slate-500">· ${esc(it.segment_name)}</span>` : ""}
              <span class="px-2 py-0.5 rounded-full font-medium cat-${esc(it.category)}">${esc(CATEGORY_LABELS[it.category] || it.category)}</span>
              <span class="text-slate-400">${esc(it.event_date)}</span>
            </div>
            <div class="flex items-center gap-1.5 text-xs">
              <button onclick="translateIntelCard(${it.id}, ${esc(JSON.stringify(it.title))}, ${esc(JSON.stringify(it.summary))})" class="px-2 py-1 rounded border border-sky-200 bg-sky-50 text-sky-700 hover:bg-sky-100">🌐 中文翻译</button>
              <button onclick="toggleStar(${it.id}, ${it.starred ? 0 : 1})" class="px-2 py-1 rounded border ${
                it.starred ? "border-amber-300 bg-amber-50 text-amber-600" : "border-slate-200 text-slate-500 hover:bg-slate-50"
              }">${it.starred ? "★ 已标星" : "☆ 标星"}</button>
              <button onclick="toggleVerify(${it.id}, ${it.verified ? 0 : 1})" class="px-2 py-1 rounded border ${
                it.verified ? "border-emerald-300 bg-emerald-50 text-emerald-700" : "border-slate-200 text-slate-500 hover:bg-slate-50"
              }">${it.verified ? "✓ 已核验" : "待核验"}</button>
              <button onclick="deleteIntel(${it.id})" class="px-2 py-1 rounded border border-slate-200 text-slate-400 hover:text-rose-600 hover:border-rose-200">删除</button>
            </div>
          </div>

          <h3 class="text-base font-bold text-slate-900 mt-2">
            ${it.source_url ? `<a href="${esc(it.source_url)}" target="_blank" rel="noopener" class="hover:text-sky-600">${esc(it.title)} ↗</a>` : esc(it.title)}
          </h3>
          <p class="text-sm text-slate-600 mt-1.5 leading-relaxed">${esc(it.summary)}</p>
          <div id="intel-zh-${it.id}" class="hidden mt-2.5 p-3 rounded-lg bg-sky-50/70 border border-sky-200 text-xs"></div>

          ${
            it.evidence_quote
              ? `<div class="mt-2.5 p-2.5 rounded-lg bg-slate-50 border-l-4 border-indigo-400 text-xs text-slate-600">
                   <span class="font-medium text-slate-700">证据/原文摘录：</span>${esc(it.evidence_quote)}
                 </div>`
              : ""
          }

          <div class="mt-3 flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap gap-1.5">${tags}</div>
            <div class="text-xs text-slate-400">出处：<span class="text-slate-600 font-medium">${esc(cite)}</span></div>
          </div>
        </article>
      `;
    })
    .join("");
}

window.toggleStar = async (id, val) => {
  await api(`/api/intelligence/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ starred: val }),
  });
  await Promise.all([loadIntelligence(), loadOverview()]);
};

window.toggleVerify = async (id, val) => {
  await api(`/api/intelligence/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ verified: val }),
  });
  await Promise.all([loadIntelligence(), loadOverview()]);
};

window.deleteIntel = async (id) => {
  if (!confirm("确定删除这条情报记录？")) return;
  await api(`/api/intelligence/${id}`, { method: "DELETE" });
  showToast("已删除情报记录");
  await Promise.all([loadIntelligence(), loadOverview()]);
};

// ---------- TAB 2: SPARC Ecosystem & IOI/ESAC Governance ----------
async function loadEcosystemAndGovernance() {
  const govSector = document.getElementById("gov-sector").value;
  const [lifecycle, governance] = await Promise.all([
    api("/api/lifecycle"),
    api(`/api/governance?sector=${encodeURIComponent(govSector)}`),
  ]);

  const stages = [
    ["discovery", "1. 发现与检索"],
    ["writing_preprint", "2. 写作与预印本"],
    ["submission_review", "3. 投稿与同行评审"],
    ["publishing_platform", "4. 出版与宿主平台"],
    ["research_evaluation", "5. 科研评价与计量"],
    ["cris_ai_workflow", "6. 机构 CRIS 与 AI"],
  ];

  const thead = `
    <thead>
      <tr class="bg-slate-900 text-slate-100">
        <th class="text-left py-2.5 px-3 font-semibold rounded-tl-lg">出版商 / 基础设施</th>
        ${stages.map(([, label]) => `<th class="text-left py-2.5 px-2.5 font-semibold">${esc(label)}</th>`).join("")}
      </tr>
    </thead>
  `;

  const tbody = lifecycle
    .map(
      (r) => `
      <tr class="border-b border-slate-100 hover:bg-indigo-50/30">
        <td class="py-3 px-3 font-semibold text-slate-900 align-top whitespace-nowrap">
          <div>${esc(r.publisher_name)}</div>
          <div class="text-[11px] font-normal text-slate-400">${esc(r.publisher_name_zh)}</div>
        </td>
        ${stages
          .map(
            ([key], idx) => `
          <td class="py-2.5 px-2.5 align-top">
            <div class="p-2 rounded-lg border ${
              idx >= 4
                ? "bg-indigo-50/60 border-indigo-200/80 text-indigo-950 font-medium"
                : "bg-slate-50 border-slate-200/70 text-slate-700"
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
      <div class="rounded-xl border border-slate-200 p-4 hover:border-slate-300 transition bg-slate-50/30">
        <div class="flex items-center justify-between gap-2 mb-3">
          <div>
            <span class="px-2 py-0.5 rounded-full text-[11px] font-medium badge-${esc(g.sector)}">${esc(SECTOR_LABELS[g.sector] || g.sector)}</span>
            <h3 class="text-sm font-bold text-slate-900 mt-1">${esc(g.publisher_name)} <span class="font-normal text-slate-500 text-xs">${esc(g.publisher_name_zh)}</span></h3>
          </div>
          <span class="px-2.5 py-1 rounded-lg bg-amber-50 border border-amber-200 text-amber-800 text-xs font-medium">${esc(g.ai_licensing_stance)}</span>
        </div>
        <div class="space-y-2 text-xs">
          <div class="p-2 rounded-lg bg-white border border-slate-100">
            <span class="font-semibold text-amber-700">AI 与作者版权政策：</span><span class="text-slate-600">${esc(g.ai_author_policy)}</span>
          </div>
          <div class="p-2 rounded-lg bg-white border border-slate-100">
            <span class="font-semibold text-emerald-700">OA 与转换协议（TA）：</span><span class="text-slate-600">${esc(g.oa_ta_strategy)}</span>
          </div>
          <div class="p-2 rounded-lg bg-white border border-slate-100">
            <span class="font-semibold text-indigo-700">科研评价改革立场：</span><span class="text-slate-600">${esc(g.eval_reform_stance)}</span>
          </div>
          <div class="p-2 rounded-lg bg-white border border-slate-100">
            <span class="font-semibold text-rose-700">学术诚信与治理举措：</span><span class="text-slate-600">${esc(g.integrity_measures)}</span>
          </div>
        </div>
      </div>`
    )
    .join("");
}

// ---------- TAB 3: Publishers Panorama ----------
function renderPublishers() {
  const list = state.pubSectorFilter
    ? state.publishers.filter((p) => p.sector === state.pubSectorFilter)
    : state.publishers;

  document.getElementById("publisher-grid").innerHTML = list
    .map(
      (p) => `
      <div class="bg-white rounded-xl border border-slate-200 p-5 flex flex-col shadow-sm hover:border-slate-300 transition">
        <div class="flex items-start justify-between gap-3">
          <div>
            <div class="flex items-center gap-2">
              <span class="px-2 py-0.5 rounded-full text-xs font-medium badge-${esc(p.sector)}">${esc(SECTOR_LABELS[p.sector] || p.sector)}</span>
              <span class="text-xs text-slate-400">${esc(p.hq_country)} · ${esc(p.currency)} · 财年止 ${esc(p.fiscal_year_end)}</span>
            </div>
            <h3 class="text-base font-bold text-slate-900 mt-1.5">${esc(p.name)} <span class="text-sm font-normal text-slate-500">${esc(p.name_zh)}</span></h3>
          </div>
          <div class="text-right shrink-0">
            <button onclick="jumpToPublisher('${esc(p.id)}')" class="text-xs px-2.5 py-1 rounded-lg bg-sky-50 text-sky-700 hover:bg-sky-100 font-medium">
              ${p.intel_count} 条情报 →
            </button>
          </div>
        </div>
        <p class="text-xs text-slate-600 mt-2 leading-relaxed">${esc(p.description)}</p>

        <div class="mt-3 pt-3 border-t border-slate-100 space-y-2 flex-1">
          <div class="text-xs font-semibold text-slate-500">业务板块双口径映射（原始财报板块 → 标准行业分类）</div>
          ${p.segments
            .map(
              (s) => `
            <div class="p-2.5 rounded-lg bg-slate-50 border border-slate-100 text-xs">
              <div class="flex flex-wrap items-center justify-between gap-1">
                <span class="font-semibold text-slate-800">${esc(s.raw_name)}</span>
                <span class="px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-600">${esc(s.standard_category)}</span>
              </div>
              ${s.core_products ? `<div class="text-slate-500 mt-1">核心产品：${esc(s.core_products)}</div>` : ""}
              ${s.strategic_focus ? `<div class="text-slate-600 mt-0.5">战略焦点：${esc(s.strategic_focus)}</div>` : ""}
            </div>`
            )
            .join("")}
        </div>

        <div class="mt-3 pt-2 border-t border-slate-100 flex items-center justify-between text-xs text-slate-400">
          <span>母公司：${esc(p.parent_group)}</span>
          ${p.ir_url ? `<a href="${esc(p.ir_url)}" target="_blank" rel="noopener" class="text-sky-600 hover:underline">投资者关系 / 年报官网 ↗</a>` : ""}
        </div>
      </div>`
    )
    .join("");
}

window.jumpToPublisher = (pubId) => {
  document.getElementById("filter-sector").value = "";
  document.getElementById("filter-category").value = "";
  document.getElementById("filter-publisher").value = pubId;
  switchTab("radar");
};

// ---------- TAB 4: Financials, Charts, Matrix & Timeline ----------
async function loadMatrixAndFinancials() {
  const sector = document.getElementById("matrix-sector").value;
  const [matrixData, items, financials] = await Promise.all([
    api(`/api/matrix?sector=${encodeURIComponent(sector)}`),
    api(`/api/intelligence?sector=${encodeURIComponent(sector)}&limit=30`),
    api("/api/financials"),
  ]);

  // 1. Financials Chart (Stacked horizontal bar by Publisher)
  const pubGroups = {};
  financials.forEach((f) => {
    if (!pubGroups[f.publisher_name]) pubGroups[f.publisher_name] = [];
    pubGroups[f.publisher_name].push(f);
  });
  const pubLabels = Object.keys(pubGroups);
  const maxSegs = Math.max(1, ...pubLabels.map((p) => pubGroups[p].length));
  const palette = ["#0284c7", "#4f46e5", "#10b981", "#f59e0b", "#ec4899"];
  const datasets = [];
  for (let i = 0; i < maxSegs; i++) {
    datasets.push({
      label: `板块 ${i + 1}`,
      backgroundColor: palette[i % palette.length],
      borderRadius: 4,
      data: pubLabels.map((p) => (pubGroups[p][i] ? pubGroups[p][i].revenue_usd_m : 0)),
      segmentMeta: pubLabels.map((p) => (pubGroups[p][i] ? pubGroups[p][i] : null)),
    });
  }

  if (state.charts.financials) state.charts.financials.destroy();
  const finCtx = document.getElementById("chart-financials").getContext("2d");
  state.charts.financials = new Chart(finCtx, {
    type: "bar",
    data: { labels: pubLabels, datasets },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { stacked: true, title: { display: true, text: "营收规模（百万美元，参考口径）" } },
        y: { stacked: true },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (ctx) => {
              const meta = ctx.dataset.segmentMeta[ctx.dataIndex];
              if (!meta) return "";
              const margin = meta.margin_pct ? ` | 利润率约 ${meta.margin_pct}%` : "";
              return `${meta.segment_name}: $${meta.revenue_usd_m}M${margin}`;
            },
          },
        },
      },
    },
  });

  // 2. Category Doughnut Chart
  const catData = (state.overview && state.overview.by_category) || [];
  if (state.charts.categories) state.charts.categories.destroy();
  const catCtx = document.getElementById("chart-categories").getContext("2d");
  state.charts.categories = new Chart(catCtx, {
    type: "doughnut",
    data: {
      labels: catData.map((c) => CATEGORY_LABELS[c.category] || c.category),
      datasets: [
        {
          data: catData.map((c) => c.count),
          backgroundColor: ["#7c3aed", "#10b981", "#f59e0b", "#ef4444", "#0284c7", "#64748b"],
          borderWidth: 2,
          borderColor: "#ffffff",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { position: "bottom", labels: { boxWidth: 12, font: { size: 11 } } } },
    },
  });

  // 3. Matrix table
  const catCodes = Object.keys(matrixData.categories);
  const thead = `
    <thead>
      <tr class="bg-slate-50 border-b border-slate-200 text-xs text-slate-600">
        <th class="text-left py-2.5 px-3 font-semibold">出版商</th>
        ${catCodes.map((c) => `<th class="text-center py-2.5 px-2 font-semibold">${esc(matrixData.categories[c])}</th>`).join("")}
        <th class="text-center py-2.5 px-3 font-semibold">合计</th>
      </tr>
    </thead>
  `;
  const tbody = matrixData.rows
    .map((r) => {
      const cells = catCodes
        .map((c) => {
          const v = r.counts[c] || 0;
          const cls =
            v === 0
              ? "text-slate-300"
              : v >= 3
              ? "bg-sky-600 text-white font-bold cursor-pointer hover:bg-sky-700"
              : "bg-sky-100 text-sky-800 font-semibold cursor-pointer hover:bg-sky-200";
          const click = v > 0 ? `onclick="drillMatrix('${esc(r.id)}','${esc(c)}')"` : "";
          return `<td class="text-center py-2 px-2 border-b border-slate-100"><span ${click} class="inline-block min-w-[28px] py-0.5 px-2 rounded ${cls}">${v}</span></td>`;
        })
        .join("");
      return `
        <tr class="hover:bg-slate-50/70">
          <td class="py-2 px-3 border-b border-slate-100">
            <span class="font-medium text-slate-800">${esc(r.name)}</span>
            <span class="text-xs text-slate-400 ml-1">${esc(r.name_zh)}</span>
          </td>
          ${cells}
          <td class="text-center py-2 px-3 border-b border-slate-100 font-bold text-slate-700">${r.total}</td>
        </tr>
      `;
    })
    .join("");
  document.getElementById("matrix-table").innerHTML = `${thead}<tbody>${tbody}</tbody>`;

  // 4. Timeline
  document.getElementById("timeline-container").innerHTML = items
    .map(
      (it) => `
      <div class="relative">
        <span class="absolute -left-[31px] top-1 w-3 h-3 rounded-full bg-sky-500 ring-4 ring-white"></span>
        <div class="text-xs text-slate-400 font-medium">${esc(it.event_date)} · ${esc(it.publisher_name)} · <span class="px-1.5 py-0.5 rounded cat-${esc(it.category)}">${esc(CATEGORY_LABELS[it.category] || it.category)}</span></div>
        <div class="text-sm font-bold text-slate-900 mt-0.5">${esc(it.title)}</div>
        <p class="text-xs text-slate-600 mt-1 leading-relaxed">${esc(it.summary)}</p>
      </div>`
    )
    .join("");
}

window.drillMatrix = (pubId, cat) => {
  document.getElementById("filter-sector").value = "";
  document.getElementById("filter-publisher").value = pubId;
  document.getElementById("filter-category").value = cat;
  switchTab("radar");
};

// ---------- TAB 5: PDF Workbench ----------
async function loadDocuments() {
  const docs = await api("/api/documents");
  const list = document.getElementById("doc-list");
  if (!docs.length) {
    list.innerHTML = `<div class="text-xs text-slate-400 py-6 text-center">暂无已上传年报，请在上方上传任意出版商年报 PDF。</div>`;
    return;
  }
  list.innerHTML = docs
    .map(
      (d) => `
      <div class="p-3 rounded-lg border ${
        state.currentDocId === d.id ? "border-indigo-400 bg-indigo-50/50" : "border-slate-200 hover:bg-slate-50"
      } cursor-pointer" onclick="openDocument(${d.id})">
        <div class="flex items-start justify-between gap-2">
          <div class="font-semibold text-slate-800 text-xs">${esc(d.title)}</div>
          <button onclick="event.stopPropagation(); deleteDoc(${d.id})" class="text-xs text-slate-400 hover:text-rose-600">删除</button>
        </div>
        <div class="text-xs text-slate-500 mt-1">${esc(d.publisher_name)} · FY ${esc(d.fiscal_year || "-")} · ${d.page_count} 页</div>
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
  const data = await api(
    `/api/documents/${state.currentDocId}/pages?topic=${encodeURIComponent(topic)}&q=${encodeURIComponent(q)}`
  );
  state.currentDocMeta = data.document;

  document.getElementById("doc-viewer-title").textContent = `${data.document.title} (${data.document.publisher_name})`;
  document.getElementById("doc-viewer-meta").textContent = `共 ${data.document.page_count} 页 · 当前显示 ${data.pages.length} 页`;
  const dl = document.getElementById("btn-download-cleaned");
  dl.href = `/api/documents/${state.currentDocId}/download-cleaned`;
  dl.classList.remove("hidden");

  const container = document.getElementById("doc-pages-container");
  if (!data.pages.length) {
    container.innerHTML = `<div class="text-slate-400 text-center py-8">未匹配到符合条件的页面。</div>`;
    return;
  }

  container.innerHTML = data.pages
    .map((p) => {
      const badges = (p.detected_topics || "")
        .split(",")
        .filter(Boolean)
        .map((t) => `<span class="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 text-[11px]">${esc(CATEGORY_LABELS[t] || t)}</span>`)
        .join("");
      const preview = p.cleaned_text.length > 900 ? p.cleaned_text.slice(0, 900) + "..." : p.cleaned_text;
      return `
        <div class="p-3.5 rounded-lg border border-slate-200 bg-slate-50/50">
          <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="px-2 py-0.5 rounded bg-slate-800 text-white text-xs font-mono">Page ${p.page_number}</span>
              ${badges}
            </div>
            <button onclick="extractPageToCard(${p.page_number})" class="px-2.5 py-1 text-xs rounded bg-indigo-600 hover:bg-indigo-500 text-white font-medium">
              提取为情报证据卡片
            </button>
          </div>
          <p class="text-xs text-slate-700 whitespace-pre-line leading-relaxed" id="page-text-${p.page_number}">${esc(preview)}</p>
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
  if (!confirm("确定删除该年报 PDF 及其精洗页数据？")) return;
  await api(`/api/documents/${docId}`, { method: "DELETE" });
  if (state.currentDocId === docId) state.currentDocId = null;
  showToast("已删除年报文档");
  await Promise.all([loadDocuments(), loadOverview()]);
};

// ---------- TAB 6: RSS & Logs ----------
async function loadRssAndLogs() {
  const [sources, logs] = await Promise.all([api("/api/rss"), api("/api/fetch-logs")]);
  document.getElementById("rss-list").innerHTML = sources
    .map(
      (s) => `
      <div class="py-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <div class="font-medium text-slate-800">${esc(s.name)} <span class="text-xs text-slate-400 ml-1">[${esc(s.default_sector)}]</span></div>
          <div class="text-xs text-slate-500">${esc(s.url)}</div>
          <div class="text-[11px] text-slate-400 mt-0.5">上次抓取：${esc(s.last_fetched_at || "尚未执行")}</div>
        </div>
        <button onclick="deleteRss(${s.id})" class="px-2.5 py-1 text-xs rounded border border-slate-200 text-slate-500 hover:text-rose-600">删除</button>
      </div>`
    )
    .join("");

  document.getElementById("fetch-logs").innerHTML = logs.length
    ? logs
        .map(
          (l) => `
          <div class="p-2.5 rounded-lg bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
            <div>
              <span class="font-mono text-slate-500">${esc(l.run_at)}</span>
              <span class="ml-2 px-1.5 py-0.5 rounded ${l.status === "OK" ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-700"}">${esc(l.status)}</span>
              <span class="ml-2 text-slate-700">${esc(l.message)}</span>
            </div>
            <span class="text-slate-400">${esc(l.trigger_type)}</span>
          </div>`
        )
        .join("")
    : `<div class="text-slate-400">暂无抓取日志，点击上方「立即执行全量抓取」测试自动更新。</div>`;
}

window.deleteRss = async (id) => {
  await api(`/api/rss/${id}`, { method: "DELETE" });
  showToast("已删除信源");
  loadRssAndLogs();
};

async function triggerFetch() {
  showToast("正在抓取全球出版商最新 RSS 动态，请稍候...");
  try {
    const res = await api("/api/rss/fetch", { method: "POST" });
    showToast(res.message);
    await Promise.all([loadOverview(), loadIntelligence(), loadRssAndLogs()]);
  } catch (err) {
    showToast(`抓取失败：${err.message}`, true);
  }
}

// ---------- AI Analyst Drawer ----------
window.openAiDrawer = function openAiDrawer() {
  closeMobileMenu();
  document.getElementById("ai-drawer-backdrop").classList.remove("hidden");
  document.getElementById("ai-drawer").classList.remove("translate-x-full");
};

function closeAiDrawer() {
  document.getElementById("ai-drawer-backdrop").classList.add("hidden");
  document.getElementById("ai-drawer").classList.add("translate-x-full");
}

async function runAiAnalysis(question) {
  openAiDrawer();
  document.getElementById("ai-question-input").value = question;
  const area = document.getElementById("ai-response-area");
  const btn = document.getElementById("btn-ai-submit");
  btn.disabled = true;
  btn.textContent = "研判中...";
  area.innerHTML = `<div class="py-12 text-center text-indigo-600 text-sm animate-pulse">✨ 正在检索本地情报库、治理档案与生态图谱并生成研判...</div>`;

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
        <div class="p-2 rounded-lg bg-slate-50 border border-slate-200 text-xs">
          <span class="font-bold text-indigo-700">[${i + 1}]</span>
          <span class="font-semibold text-slate-800">${esc(c.publisher)}</span> · ${esc(c.title)}
          <div class="text-[11px] text-slate-400 mt-0.5">${esc(c.date)} · 出处：${esc(c.source)}</div>
        </div>`
      )
      .join("");

    area.innerHTML = `
      <div class="p-4 rounded-xl bg-white border border-slate-200 leading-relaxed text-slate-700">
        ${renderSimpleMarkdown(res.answer)}
      </div>
      <div>
        <div class="text-xs font-bold text-slate-500 mb-2">关联溯源证据（${(res.citations || []).length} 条）</div>
        <div class="space-y-1.5">${citationsHtml || '<div class="text-xs text-slate-400">无</div>'}</div>
      </div>
    `;
  } catch (err) {
    area.innerHTML = `<div class="p-4 rounded-lg bg-rose-50 text-rose-700 text-sm">研判失败：${esc(err.message)}</div>`;
  } finally {
    btn.disabled = false;
    btn.textContent = "研判";
  }
}

window.quickAiPrompt = (q) => runAiAnalysis(q);

window.fillLlmPreset = (provider) => {
  if (provider === "deepseek") {
    document.getElementById("llm-base-url").value = "https://api.deepseek.com/v1";
    document.getElementById("llm-model").value = "deepseek-chat";
  } else if (provider === "gemini") {
    document.getElementById("llm-base-url").value = "https://generativelanguage.googleapis.com/v1beta/openai";
    document.getElementById("llm-model").value = "gemini-2.5-flash";
  } else if (provider === "openai") {
    document.getElementById("llm-base-url").value = "https://api.openai.com/v1";
    document.getElementById("llm-model").value = "gpt-4o-mini";
  }
};

// ---------- Frontend User Auth (Email Verification / Password) ----------
async function loadAuthState() {
  try {
    const res = await api("/api/auth/me");
    state.currentUser = res.user;
    const slot = document.getElementById("user-auth-slot");
    const mobSlot = document.getElementById("mobile-auth-slot");
    if (res.user) {
      const display = esc(res.user.nickname || res.user.email);
      slot.innerHTML = `
        <span class="px-3 py-1.5 rounded-full bg-indigo-50 border border-indigo-200 text-indigo-800 text-xs font-semibold">${display}</span>
        <button onclick="logoutUser()" class="px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 text-slate-500 hover:text-rose-600">退出</button>
      `;
      if (mobSlot) {
        mobSlot.innerHTML = `
          <span class="px-2 py-1 rounded bg-white/15 text-[11px] text-white max-w-[84px] truncate">${display}</span>
          <button onclick="logoutUser()" class="ml-1 px-2 py-1 rounded bg-rose-500/80 text-[11px] text-white">退</button>
        `;
      }
    } else {
      slot.innerHTML = `<button onclick="openAuthModal()" class="px-3.5 py-2 text-sm rounded-lg border border-indigo-300 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-semibold transition">登录 / 注册</button>`;
      if (mobSlot) {
        mobSlot.innerHTML = `<button onclick="openAuthModal()" class="px-2.5 py-1.5 rounded-lg bg-white/15 hover:bg-white/25 text-xs font-medium text-white">登录</button>`;
      }
    }
    const tip = document.getElementById("auth-email-tip");
    if (tip) {
      tip.textContent = res.email_configured
        ? "未注册邮箱通过验证码登录后将自动创建账号"
        : "提示：管理员尚未在 /admin 后台配置邮箱发信 API";
    }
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
    b.className =
      b.dataset.authMode === mode
        ? "auth-mode-btn py-2 rounded-lg bg-white text-indigo-700 shadow-sm"
        : "auth-mode-btn py-2 rounded-lg text-slate-600";
  });
  document.getElementById("auth-code-row").classList.toggle("hidden", mode === "password");
  document.getElementById("auth-password-row").classList.toggle("hidden", mode === "code");
  document.getElementById("auth-nickname-row").classList.toggle("hidden", mode !== "register");
  document.getElementById("btn-auth-submit").textContent =
    mode === "code" ? "验证码一键登录 / 注册" : mode === "password" ? "密码登录" : "完成注册并登录";
}

window.logoutUser = async () => {
  await api("/api/auth/logout", { method: "POST" });
  showToast("已退出登录");
  loadAuthState();
};

// ---------- Events ----------
function bindEvents() {
  const openMobBtn = document.getElementById("btn-open-mobile-menu");
  const closeMobBtn = document.getElementById("btn-close-mobile-menu");
  const mobBackdrop = document.getElementById("mobile-sidebar-backdrop");
  const mobMoreBtn = document.getElementById("btn-mob-more");
  if (openMobBtn) openMobBtn.addEventListener("click", openMobileMenu);
  if (closeMobBtn) closeMobBtn.addEventListener("click", closeMobileMenu);
  if (mobBackdrop) mobBackdrop.addEventListener("click", closeMobileMenu);
  if (mobMoreBtn) mobMoreBtn.addEventListener("click", openMobileMenu);

  document.querySelectorAll(".mob-nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.mobTab));
  });

  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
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

  document.querySelectorAll(".pub-sec-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.pubSectorFilter = btn.dataset.sector;
      document.querySelectorAll(".pub-sec-btn").forEach((b) => {
        b.className =
          b === btn
            ? "pub-sec-btn px-3.5 py-1.5 rounded-full text-sm font-medium bg-slate-900 text-white"
            : "pub-sec-btn px-3.5 py-1.5 rounded-full text-sm font-medium bg-white border border-slate-300 text-slate-700";
      });
      renderPublishers();
    });
  });

  document.getElementById("matrix-sector").addEventListener("change", loadMatrixAndFinancials);
  document.getElementById("btn-quick-fetch").addEventListener("click", triggerFetch);
  document.getElementById("btn-rss-fetch-now").addEventListener("click", triggerFetch);

  // Journals & Papers events
  document.getElementById("form-journal-search").addEventListener("submit", (e) => {
    e.preventDefault();
    setJournalMode("live");
  });
  document.getElementById("btn-jmode-pub").addEventListener("click", () => setJournalMode("pub"));
  document.getElementById("btn-jmode-comm").addEventListener("click", () => setJournalMode("comm"));
  document.getElementById("btn-jmode-live").addEventListener("click", () => setJournalMode("live"));
  document.getElementById("btn-jmode-saved").addEventListener("click", () => setJournalMode("saved"));

  document.getElementById("form-paper-search").addEventListener("submit", (e) => {
    e.preventDefault();
    setPaperMode("live");
  });
  document.getElementById("btn-pmode-live").addEventListener("click", () => setPaperMode("live"));
  document.getElementById("btn-pmode-saved").addEventListener("click", () => setPaperMode("saved"));

  // AI Drawer
  document.getElementById("btn-open-ai-drawer").addEventListener("click", openAiDrawer);
  document.getElementById("btn-close-ai-drawer").addEventListener("click", closeAiDrawer);
  document.getElementById("ai-drawer-backdrop").addEventListener("click", closeAiDrawer);
  document.getElementById("form-ai-ask").addEventListener("submit", (e) => {
    e.preventDefault();
    const q = document.getElementById("ai-question-input").value.trim();
    if (q) runAiAnalysis(q);
  });

  // User Auth Modal events
  const openAuthBtn = document.getElementById("btn-open-auth-modal");
  if (openAuthBtn) openAuthBtn.addEventListener("click", window.openAuthModal);
  document.getElementById("btn-close-auth-modal").addEventListener("click", closeAuthModal);
  document.querySelectorAll(".auth-mode-btn").forEach((b) => {
    b.addEventListener("click", () => setAuthMode(b.dataset.authMode));
  });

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
          btn.textContent = `${sec}s 后重试`;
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
        await api("/api/auth/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, code, password, nickname }),
        });
        showToast("注册成功，已自动登录");
      } else if (state.authMode === "code") {
        await api("/api/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, code }),
        });
        showToast("登录成功");
      } else {
        await api("/api/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, password }),
        });
        showToast("登录成功");
      }
      closeAuthModal();
      loadAuthState();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // LLM Settings Modal (moved to /admin; guard if button absent)
  const closeLlmModal = () => document.getElementById("modal-llm").classList.add("hidden");
  const openLlmBtn = document.getElementById("btn-open-llm-modal");
  if (openLlmBtn) {
    openLlmBtn.addEventListener("click", async () => {
      const cfg = await api("/api/settings/llm");
      document.getElementById("llm-base-url").value = cfg.base_url || "https://api.deepseek.com/v1";
      document.getElementById("llm-model").value = cfg.model || "deepseek-chat";
      document.getElementById("llm-api-key").value = "";
      document.getElementById("llm-current-mask").textContent = cfg.configured
        ? `当前已配置密钥：${cfg.api_key_masked}（如需保留密钥仅改模型，直接取消或重新填入）`
        : "当前未配置密钥（使用免费本地综合模式）";
      document.getElementById("modal-llm").classList.remove("hidden");
    });
  }
  document.getElementById("btn-close-llm-modal").addEventListener("click", closeLlmModal);
  document.getElementById("btn-cancel-llm").addEventListener("click", closeLlmModal);
  document.getElementById("form-llm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/settings/llm", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        base_url: document.getElementById("llm-base-url").value,
        model: document.getElementById("llm-model").value,
        api_key: document.getElementById("llm-api-key").value,
      }),
    });
    closeLlmModal();
    showToast("AI 模型配置已保存");
    loadOverview();
  });

  // Exports
  document.getElementById("btn-export-excel").addEventListener("click", () => {
    window.location.href = `/api/export/excel?${getFilterParams().toString()}`;
  });
  document.getElementById("btn-export-md").addEventListener("click", () => {
    window.location.href = `/api/export/markdown?${getFilterParams().toString()}`;
  });

  // Intel modal
  const closeIntelModal = () => {
    document.getElementById("modal-intel").classList.add("hidden");
    document.getElementById("form-intel").reset();
    document.getElementById("in-doc-id").value = "";
  };
  document.getElementById("btn-open-add-modal").addEventListener("click", () => {
    document.getElementById("in-date").value = new Date().toISOString().slice(0, 10);
    document.getElementById("modal-intel").classList.remove("hidden");
  });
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
    showToast("情报已保存入库");
    await Promise.all([loadOverview(), loadIntelligence()]);
  });

  // Segment modal
  const closeSegModal = () => {
    document.getElementById("modal-seg").classList.add("hidden");
    document.getElementById("form-seg").reset();
  };
  document.getElementById("btn-open-seg-modal").addEventListener("click", () => {
    document.getElementById("modal-seg").classList.remove("hidden");
  });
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
    await loadPublishers();
    await loadOverview();
    renderPublishers();
  });

  // Financial modal
  const closeFinModal = () => {
    document.getElementById("modal-fin").classList.add("hidden");
    document.getElementById("form-fin").reset();
  };
  document.getElementById("btn-open-fin-modal").addEventListener("click", () => {
    document.getElementById("modal-fin").classList.remove("hidden");
  });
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
    showToast("板块营收数据已入库");
    loadMatrixAndFinancials();
  });

  // PDF upload & filters
  document.getElementById("pdf-upload-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("btn-pdf-upload");
    btn.disabled = true;
    btn.textContent = "解析精洗中...";
    try {
      const fd = new FormData();
      fd.append("publisher_id", document.getElementById("pdf-publisher").value);
      fd.append("title", document.getElementById("pdf-title").value);
      fd.append("fiscal_year", document.getElementById("pdf-year").value);
      fd.append("file", document.getElementById("pdf-file").files[0]);
      const res = await api("/api/documents/upload", { method: "POST", body: fd });
      showToast(`解析完成：共 ${res.page_count} 页，标出 ${res.high_value_pages} 个高价值页`);
      document.getElementById("pdf-upload-form").reset();
      await loadOverview();
      await openDocument(res.id);
    } catch (err) {
      showToast(`上传失败：${err.message}`, true);
    } finally {
      btn.disabled = false;
      btn.textContent = "上传并自动精洗解析";
    }
  });

  document.getElementById("pdf-page-topic").addEventListener("change", loadDocumentPages);
  let pdfTimer;
  document.getElementById("pdf-page-q").addEventListener("input", () => {
    clearTimeout(pdfTimer);
    pdfTimer = setTimeout(loadDocumentPages, 250);
  });

  // RSS add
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

// ---------- Init ----------
(async function init() {
  bindEvents();
  await Promise.all([loadAuthState(), loadOverview(), loadPublishers()]);
  setJournalMode("pub");
})();
