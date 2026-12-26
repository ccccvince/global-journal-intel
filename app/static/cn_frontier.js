/* Chinese Domestic Publishing Studies Disciplinary Positioning & Cross-Disciplinary Platform (v2.0) — lazy-loaded. */
(function () {
  "use strict";

  const state = {
    mounted: false,
    view: "overview",
    topicPane: "topics",
    fundChartMode: "identifiable",
    tierCompareMode: "exclusive",
    citCrossLayerOnly: false,
    citationsData: null,
    kgType: "concept",
    kgValue: "AIGC",
    kgLayout: "radial",
    kgShowCross: true,
    kgDensity: 4,
    kgHiddenDims: {},
    kgData: null,
    kgSelectedNodeId: null,
    kgTrail: [],
    kgSuggestTimer: null,
    kgMode: "ego",
    kgWorkTab: "recent",
    kgHotWin: 2,
    kgHotCap: 24,
    kgHotList: "latest",
    kgHotData: null,
    kgInstMode: "topic",
    kgInstType: "university",
    kgInstCap: "50",
    kgInstOffset: 0,
    kgInstRankFilter: "",
    kgInstData: null,
    kgPubMode: "flow",
    kgPubCap: 20,
    kgPubData: null,
    kgMethMode: "theory_topic",
    kgMethData: null,
    meta: null,
    charts: {},
    chartObservers: {},
    echartsLoading: null,
    viewReqSeq: {},
    viewControllers: {},
    searchPage: 1,
    searchQuery: null,
    drawerSeq: 0,
    searchExactYear: null,
    qualityCache: null,
    kgViewMode: window.innerWidth < 640 ? "list" : "graph",
    kgViewModeUserSet: false,
    drawerState: null,
    workCache: {},
  };

  const CN_STATE_STORAGE_KEY = "gji_cn_frontier_state_v1";

  function saveCnState() {
    try {
      const payload = {
        view: state.view,
        topicPane: state.topicPane,
        kgMode: state.kgMode,
        kgType: state.kgType,
        kgValue: state.kgValue,
        scope: $("cn-frontier-scope")?.value || "filtered",
        index_tier: $("cn-frontier-index-tier")?.value || "",
        data_mode: $("cn-frontier-data-mode")?.value || "all",
        from_year: $("cn-frontier-from")?.value || "2016",
        to_year: $("cn-frontier-to")?.value || "2026",
        domain: $("cn-frontier-domain")?.value || "",
        article_type: $("cn-frontier-article-type")?.value || "",
        fund: $("cn-frontier-fund")?.value || "",
        exclude_general: !!$("cn-frontier-exclude-general")?.checked,
        exclude_lis: !!$("cn-frontier-exclude-lis")?.checked,
        exclude_comm: !!$("cn-frontier-exclude-comm")?.checked,
        searchPage: state.searchPage || 1,
        searchExactYear: state.searchExactYear || null,
        s_q: $("cn-s-q")?.value || "",
        s_rel: $("cn-s-rel")?.value || "all_research",
        s_jgroup: $("cn-s-jgroup")?.value || "",
        s_journal: $("cn-s-journal")?.value || "",
        s_qmode: $("cn-s-qmode")?.value || "or",
        s_atype: $("cn-s-atype")?.value || "",
        s_object: $("cn-s-object")?.value || "",
        s_disc: $("cn-s-disc")?.value || "",
        s_sort: $("cn-s-sort")?.value || "year_desc",
      };
      sessionStorage.setItem(CN_STATE_STORAGE_KEY, JSON.stringify(payload));
    } catch (_) {}
  }

  function restoreCnState() {
    try {
      const raw = sessionStorage.getItem(CN_STATE_STORAGE_KEY);
      if (!raw) return null;
      const p = JSON.parse(raw);
      if (!p || typeof p !== "object") return null;
      const setVal = (id, v) => { if ($(id) && v !== undefined && v !== null) $(id).value = String(v); };
      setVal("cn-frontier-scope", p.scope);
      setVal("cn-frontier-index-tier", p.index_tier);
      setVal("cn-frontier-data-mode", p.data_mode);
      setVal("cn-frontier-from", p.from_year);
      setVal("cn-frontier-to", p.to_year);
      setVal("cn-frontier-domain", p.domain);
      setVal("cn-frontier-article-type", p.article_type);
      setVal("cn-frontier-fund", p.fund);
      if ($("cn-frontier-exclude-general")) $("cn-frontier-exclude-general").checked = !!p.exclude_general;
      if ($("cn-frontier-exclude-lis")) $("cn-frontier-exclude-lis").checked = !!p.exclude_lis;
      if ($("cn-frontier-exclude-comm")) $("cn-frontier-exclude-comm").checked = !!p.exclude_comm;
      setVal("cn-s-q", p.s_q);
      setVal("cn-s-rel", p.s_rel);
      setVal("cn-s-jgroup", p.s_jgroup);
      setVal("cn-s-qmode", p.s_qmode);
      setVal("cn-s-atype", p.s_atype);
      setVal("cn-s-object", p.s_object);
      setVal("cn-s-disc", p.s_disc);
      setVal("cn-s-sort", p.s_sort);
      state.searchPage = Math.max(1, Number(p.searchPage || 1));
      state.searchExactYear = p.searchExactYear ? Number(p.searchExactYear) : null;
      if (p.topicPane) state.topicPane = p.topicPane === "methods" ? "methods" : "topics";
      if (p.kgMode) state.kgMode = p.kgMode;
      if (p.kgType) state.kgType = p.kgType;
      if (p.kgValue) state.kgValue = p.kgValue;
      // Sync year preset button highlight
      const curSpan = `${$("cn-frontier-from")?.value || "2016"}-${$("cn-frontier-to")?.value || "2026"}`;
      document.querySelectorAll(".cn-year-preset").forEach((b) => {
        const on = b.dataset.cnYearPreset === curSpan;
        b.classList.toggle("bg-[#002147]", on);
        b.classList.toggle("text-white", on);
        b.classList.toggle("border-[#002147]", on);
        b.classList.toggle("bg-white", !on);
        b.classList.toggle("text-[#374151]", !on);
      });
      return p;
    } catch (_) {
      return null;
    }
  }

  function cnWorkUrl(w) {
    const rawCnki = w.cnki_url ? safeHttpUrl(w.cnki_url) : "";
    if (rawCnki) return rawCnki;
    const d = String(w.doi || "").trim();
    if (!d) return "";
    const full = d.startsWith("http") ? d : `https://doi.org/${d}`;
    return safeHttpUrl(full) || "";
  }

  function cnAbstractCredit(w) {
    if (!w.abstract_source) return "";
    const url = safeHttpUrl(w.abstract_url || "");
    const license = safeHttpUrl(w.abstract_license || "");
    const source = url ? `<a class="underline" href="${esc(url)}" target="_blank" rel="noopener">查看原文</a>` : "";
    const label = license.includes("/zero/") ? "CC0" : license.includes("/by/3.") ? "CC BY 3.0" : "CC BY 4.0";
    const terms = license && w.abstract_public ? `<a class="underline" href="${esc(license)}" target="_blank" rel="noopener">${label}</a>` : "";
    return `<div class="text-[11px] text-stone-500">${w.abstract_public ? "作者摘要" : "摘要仅供检索"} · ${esc(w.abstract_source)} ${source} ${terms}</div>`;
  }

  function cnFormatGb7714(w) {
    const auths = (w.authors || []).filter(Boolean);
    const authStr = auths.length > 3 ? `${auths.slice(0, 3).join(", ")}, 等` : (auths.join(", ") || "佚名");
    const yr = w.pub_year || "";
    const issue = w.issue ? `(${w.issue})` : "";
    const pages = w.pages ? `:${w.pages}` : "";
    const doi = w.doi ? ` DOI:${w.doi}.` : "";
    return `${authStr}. ${w.title}[J]. ${w.journal_name}, ${yr}${issue}${pages}.${doi}`;
  }

  function cnFormatBibtex(w) {
    const authors = (w.authors || []).length ? w.authors.join(" and ") : "Unknown";
    const lines = [
      `@article{cn_pub_${w.id},`,
      `  title = {${w.title || ""}},`,
      `  author = {${authors}},`,
      `  journal = {${w.journal_name || ""}},`,
      `  year = {${w.pub_year || ""}},`,
    ];
    if (w.issue) lines.push(`  number = {${w.issue}},`);
    if (w.pages) lines.push(`  pages = {${w.pages}},`);
    if ((w.keywords || []).length) lines.push(`  keywords = {${w.keywords.join(", ")}},`);
    if (w.doi) lines.push(`  doi = {${w.doi}},`);
    lines.push("}");
    return lines.join("\n");
  }

  function cnBuildSavedPaper(w) {
    const url = cnWorkUrl(w);
    return {
      id: `cn_${w.id}`,
      doi: w.doi || "",
      title: w.title || "",
      publication_year: w.pub_year ? Number(w.pub_year) : null,
      publication_date: w.pub_year ? `${w.pub_year}` : "",
      journal_name: w.journal_name || "",
      publisher_name: "中国出版学工作区",
      authors: (w.authors || []).join(", "),
      cited_by_count: Number(w.citations || 0),
      is_oa: !!url,
      oa_status: w.data_tier === "toc_catalog" ? "cn_toc" : "cn_full",
      oa_url: url,
      abstract: w.abstract || "",
      user_tags: "中文文献",
    };
  }

  function cnRenderWorkActions(w) {
    state.workCache[String(w.id)] = w;
    const url = cnWorkUrl(w);
    const saved = typeof window.isPaperSaved === "function" && window.isPaperSaved(`cn_${w.id}`);
    return `<div class="flex flex-wrap items-center gap-1.5 pt-1 text-[10px]">
      ${url ? `<a href="${esc(url)}" target="_blank" rel="noopener" class="px-2 py-0.5 border border-[#cbd5e1] bg-white hover:border-[#002147] text-[#002147] transition">原文 ↗</a>` : ""}
      <button type="button" data-cn-act="save" data-cn-wid="${esc(w.id)}" class="btn-save-star ${saved ? "is-saved" : ""} px-2 py-0.5 border border-[#cbd5e1] bg-white hover:border-[#eab308] text-[#374151] transition"><span class="save-label">${saved ? "已收藏" : "收藏"}</span></button>
      <button type="button" data-cn-act="copy-cite" data-cn-wid="${esc(w.id)}" class="px-2 py-0.5 border border-[#cbd5e1] bg-white hover:border-[#002147] text-[#374151] transition">复制引用</button>
      <button type="button" data-cn-act="dl-bib" data-cn-wid="${esc(w.id)}" class="px-2 py-0.5 border border-[#cbd5e1] bg-white hover:border-[#002147] text-[#374151] transition">导出 BibTeX</button>
    </div>`;
  }

  const $ = (id) => document.getElementById(id);
  const fmt = (n) => Number(n || 0).toLocaleString("zh-CN");
  const pct = (n) => `${(Number(n || 0) * 100).toFixed(1)}%`;
  const signedPct = (n) => {
    const v = Number(n || 0) * 100;
    return `${v > 0 ? "+" : ""}${v.toFixed(1)}%`;
  };

  const LAYER_STYLES = {
    cn_l1_core: { code: "CN-L1", label: "L1 出版核心", bg: "bg-[#002147]", text: "text-white", color: "#002147" },
    cn_l2_general: { code: "CN-L2", label: "L2 专业/综合刊", bg: "bg-[#1b2a4a]", text: "text-white", color: "#1f5a8a" },
    cn_l3_lis: { code: "CN-L3", label: "L3 图情交叉", bg: "bg-[#2d6a6a]", text: "text-white", color: "#2a6f68" },
    cn_l4_comm: { code: "CN-L4", label: "L4 新传参照/交叉", bg: "bg-[#b87a24]", text: "text-white", color: "#9a5b13" },
  };

  const DOMAIN_COLORS = {
    CD01: "#002147",
    CD02: "#1f5a8a",
    CD03: "#2a6f68",
    CD04: "#9a5b13",
    CD05: "#5b3e7a",
    CD06: "#7c3f1d",
    CD07: "#2d6a6a",
    CD08: "#475569",
    UNCLASSIFIED: "#94a3b8",
  };

  function params(extra = {}) {
    const p = new URLSearchParams({
      scope_mode: $("cn-frontier-scope")?.value || "filtered",
      data_mode: $("cn-frontier-data-mode")?.value || "all",
      from_year: $("cn-frontier-from")?.value || "2016",
      to_year: $("cn-frontier-to")?.value || "2026",
    });
    const itier = $("cn-frontier-index-tier")?.value || "";
    if (itier) p.set("index_tier", itier);
    const dom = $("cn-frontier-domain")?.value || "";
    if (dom) p.set("domain_code", dom);
    const atype = $("cn-frontier-article-type")?.value || "";
    if (atype) p.set("article_type", atype);
    const fund = $("cn-frontier-fund")?.value || "";
    if (fund) p.set("fund_level", fund);
    if ($("cn-frontier-exclude-general")?.checked) p.set("exclude_general", "true");
    if ($("cn-frontier-exclude-lis")?.checked) p.set("exclude_lis", "true");
    if ($("cn-frontier-exclude-comm")?.checked) p.set("exclude_comm", "true");
    if (state.view === "quality" || state.view === "positioning") {
      // Coverage and positioning use fixed denominators across channels.
      for (const key of ["index_tier", "domain_code", "fund_level", "article_type", "exclude_lis", "exclude_comm"]) p.delete(key);
      p.set("scope_mode", state.view === "quality" ? "all_raw" : "filtered");
      if (state.view === "quality") p.delete("exclude_general");
    }
    Object.entries(extra).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
    });
    return p;
  }

  async function ensureEcharts() {
    if (window.echarts) return;
    if (!state.echartsLoading) {
      state.echartsLoading = new Promise((resolve, reject) => {
        const s = document.createElement("script");
        s.src = "/static/echarts.min.js?v=20261209_06";
        s.onload = resolve;
        s.onerror = (err) => {
          state.echartsLoading = null;
          s.remove();
          reject(err || new Error("ECharts 加载失败"));
        };
        document.body.appendChild(s);
      });
    }
    await state.echartsLoading;
  }

  function disposeChart(domId) {
    if (state.chartObservers[domId]) {
      try { state.chartObservers[domId].disconnect(); } catch (_) {}
      delete state.chartObservers[domId];
    }
    if (state.charts[domId]) {
      try { state.charts[domId].dispose(); } catch (_) {}
      delete state.charts[domId];
    }
  }

  function disposeAllCharts() {
    Object.keys(state.chartObservers).forEach((domId) => {
      try { state.chartObservers[domId].disconnect(); } catch (_) {}
      delete state.chartObservers[domId];
    });
    Object.keys(state.charts).forEach((domId) => {
      try { state.charts[domId].dispose(); } catch (_) {}
      delete state.charts[domId];
    });
  }

  function mountChart(domId, option, onClick) {
    const el = $(domId);
    if (!el || !window.echarts) return null;
    disposeChart(domId);
    const opt = option && typeof option === "object" ? { ...option } : option;
    if (opt && opt.tooltip && typeof opt.tooltip === "object") {
      opt.tooltip = { confine: true, ...opt.tooltip };
    }
    const inst = window.echarts.init(el);
    inst.setOption(opt);
    if (typeof onClick === "function") inst.on("click", onClick);
    state.charts[domId] = inst;
    if (el.clientHeight < 20 || el.clientWidth < 20) {
      requestAnimationFrame(() => {
        if (state.charts[domId] === inst) {
          try { inst.resize(); } catch (_) {}
        }
      });
    }
    if (window.ResizeObserver) {
      let raf = 0;
      const ro = new ResizeObserver(() => {
        if (raf) cancelAnimationFrame(raf);
        raf = requestAnimationFrame(() => {
          if (state.charts[domId] === inst && el.offsetWidth > 0) {
            try { inst.resize(); } catch (_) {}
          }
        });
      });
      ro.observe(el);
      state.chartObservers[domId] = ro;
    }
    return inst;
  }

  function emptyChart(domId, text = "当前筛选条件下暂无中文样本数据。") {
    disposeChart(domId);
    const el = $(domId);
    if (el) {
      el.innerHTML = `<div class="h-full flex items-center justify-center text-xs text-stone-400 text-center px-6">${esc(text)}</div>`;
    }
  }

  function layerBadge(layer) {
    const st = LAYER_STYLES[layer] || { code: layer, bg: "bg-stone-700", text: "text-white" };
    return `<span class="px-1.5 py-0.5 ${st.bg} ${st.text} text-[10px] font-semibold whitespace-nowrap">${esc(st.code)}</span>`;
  }

  function relBadge(rel) {
    if (rel === "direct") return `<span class="px-1.5 py-0.5 bg-emerald-50 border border-emerald-200 text-emerald-800 text-[10px] font-semibold">出版核心</span>`;
    if (rel === "cross") return `<span class="px-1.5 py-0.5 bg-[#eef3f8] border border-[#cbd5e1] text-[#002147] text-[10px] font-semibold">出版交叉</span>`;
    if (rel === "noise") return `<span class="px-1.5 py-0.5 bg-stone-100 text-stone-500 text-[10px]">非研究</span>`;
    return `<span class="px-1.5 py-0.5 bg-amber-50 border border-amber-200 text-amber-800 text-[10px]">新传/图情参照</span>`;
  }

  function tableShell(headers, rowsHtml) {
    const emptyRow = `<tr><td colspan="${headers.length}" class="px-3 py-8 text-center text-stone-400">当前筛选条件下暂无数据</td></tr>`;
    const body = Array.isArray(rowsHtml) ? (rowsHtml.length ? rowsHtml.join("") : emptyRow) : (rowsHtml || emptyRow);
    return `<thead class="bg-[#f8fafc] border-b border-[#cbd5e1] text-[11px] text-stone-600"><tr>${headers.map((h) => `<th class="px-3 py-2 text-left font-semibold whitespace-nowrap">${esc(h)}</th>`).join("")}</tr></thead><tbody>${body}</tbody>`;
  }

  async function runViewLoad(viewName, loader) {
    if (state.viewControllers[viewName]) {
      try { state.viewControllers[viewName].abort(); } catch (_) {}
    }
    const ctrl = new AbortController();
    state.viewControllers[viewName] = ctrl;
    const seq = (state.viewReqSeq[viewName] || 0) + 1;
    state.viewReqSeq[viewName] = seq;
    const viewEl = $(`cn-frontier-view-${viewName}`);
    const badge = $("cn-frontier-loading-indicator");
    viewEl?.classList.add("frontier-view-loading");
    badge?.classList.remove("hidden");
    try {
      await loader({ signal: ctrl.signal, isStale: () => state.viewReqSeq[viewName] !== seq });
    } catch (err) {
      if (err?.name === "AbortError") return;
      if (typeof showToast === "function") showToast(err?.message || "国内工作区加载失败", true);
    } finally {
      if (state.viewReqSeq[viewName] === seq) {
        viewEl?.classList.remove("frontier-view-loading");
        if (state.viewControllers[viewName] === ctrl) delete state.viewControllers[viewName];
        if (!Object.keys(state.viewControllers).length) badge?.classList.add("hidden");
      }
    }
  }

  function renderMetaBanner() {
    const c = state.meta?.counts || {};
    const syncSt = state.meta?.sync_status || {};
    const total = Number(c.total_works || 0);
    const core = Number(c.core_works || 0);
    const lbl = $("cn-frontier-snapshot-label");
    if (lbl) {
      if (syncSt.running) {
        lbl.textContent = `国内库自动同步中（${syncSt.journals_done || 0}/${syncSt.journals_total || 0} 刊 · 已入库 ${fmt(total)} 篇）`;
      } else if (syncSt.phase === "partial" || syncSt.status === "PARTIAL") {
        lbl.textContent = `全库 ${fmt(total)} 篇 · 最近同步部分失败（${syncSt.error_count || 0} 条提示），数据为最近成功入库结果`;
        lbl.classList.add("text-amber-800");
      } else if (total > 0) {
        lbl.classList.remove("text-amber-800");
        const citNote = Number(c.parsed_citation_works || 0) > 0 ? ` · 已解析引文 ${fmt(c.parsed_citation_works)} 篇` : "";
        lbl.textContent = `全库 ${fmt(total)} 篇（出版 ${fmt(core)} · 详情 ${fmt(c.full_meta_works || 0)} · ${fmt(c.enabled_journals)} 刊${citNote}）`;
      } else {
        lbl.classList.remove("text-amber-800");
        lbl.textContent = `已预置 ${fmt(c.enabled_journals || 50)} 种现刊 · 准备同步`;
      }
    }
    const guide = $("cn-empty-guide");
    if (guide) {
      guide.classList.toggle("hidden", total > 0);
      if (total === 0 && syncSt.running) {
        const gt = $("cn-empty-guide-title");
        const gd = $("cn-empty-guide-desc");
        if (gt) gt.textContent = `正在后台自动抓取国内四层期刊文献（进度 ${syncSt.journals_done || 0}/${syncSt.journals_total || 0} 刊）…`;
        if (gd) gd.textContent = "系统正在从官方开放获取期刊网与 OpenAlex 公开索引同步数据，请稍后刷新查看。";
      }
    }
    if ($("cn-catalog-total-badge")) {
      $("cn-catalog-total-badge").textContent = `${fmt(c.enabled_journals || 50)} 种现刊 · 展开 ▾`;
    }
    populateJournalDropdown();
    renderFourLayerCatalog();
  }

  function populateJournalDropdown() {
    const sel = $("cn-s-journal");
    if (!sel) return;
    const journals = state.meta?.journals || [];
    const cur = sel.value;
    sel.innerHTML =
      `<option value="">全部期刊（${journals.length} 刊）</option>` +
      journals
        .map((j) => `<option value="${esc(j.id)}">[${esc(LAYER_STYLES[j.layer]?.code || j.layer)}] 《${esc(j.name)}》（${fmt(j.works_count || 0)}）</option>`)
        .join("");
    if (cur) sel.value = cur;
  }

  function renderFourLayerCatalog() {
    const journals = state.meta?.journals || [];
    const groups = {
      cn_l1_core: journals.filter((j) => j.layer === "cn_l1_core"),
      cn_l2_general: journals.filter((j) => j.layer === "cn_l2_general"),
      cn_l3_lis: journals.filter((j) => j.layer === "cn_l3_lis"),
      cn_l4_comm: journals.filter((j) => j.layer === "cn_l4_comm"),
    };
    const renderCards = (arr) =>
      arr
        .map((j) => {
          const orgParts = [];
          if (j.sponsor) orgParts.push(`主办：${j.sponsor}`);
          if (j.publisher && j.publisher !== j.sponsor) orgParts.push(`出版：${j.publisher}`);
          if (!orgParts.length && j.publisher) orgParts.push(j.publisher);
          if (j.has_oa_portal) orgParts.push("开放官网直连");
          const tooltip = [
            j.issn ? `ISSN ${j.issn}` : "",
            j.cn_number ? `CN ${j.cn_number}` : "",
            j.supervisor ? `主管：${j.supervisor}` : "",
            j.host_organization ? `平台：${j.host_organization}` : "",
          ].filter(Boolean).join(" · ");
          return `<button type="button" title="${esc(tooltip)}" class="w-full text-left bg-white border border-stone-200 hover:border-[#002147] px-3 py-2 transition group" data-cn-jump-journal="${esc(j.id)}">
            <div class="flex items-baseline justify-between gap-2">
              <span class="font-semibold text-[#111827] group-hover:text-[#002147]">《${esc(j.name)}》${j.hybrid_filter ? `<span class="ml-1 px-1 py-0.5 bg-amber-50 border border-amber-200 text-amber-800 text-[9px] font-normal">逐篇过滤</span>` : ""}</span>
              <span class="text-[10px] font-mono text-stone-500 shrink-0">${fmt(j.works_count || 0)}篇 · ${esc(j.core_tier || "非核心")}</span>
            </div>
            <div class="text-[11px] text-stone-500 mt-0.5 leading-snug">${esc(orgParts.join(" · "))}</div>
          </button>`;
        })
        .join("") || `<div class="text-xs text-stone-400">暂无启用期刊</div>`;

    [
      ["cn_l1_core", "cn-l1-count", "cn-l1-journal-list"],
      ["cn_l2_general", "cn-l2-count", "cn-l2-journal-list"],
      ["cn_l3_lis", "cn-l3-count", "cn-l3-journal-list"],
      ["cn_l4_comm", "cn-l4-count", "cn-l4-journal-list"],
    ].forEach(([key, cntId, listId]) => {
      if ($(cntId)) $(cntId).textContent = `${groups[key].length} 种`;
      if ($(listId)) $(listId).innerHTML = renderCards(groups[key]);
    });
  }

  // ==================== View 1: 研究概览与诊断 ====================
  async function loadOverview() {
    return runViewLoad("overview", async ({ signal, isStale }) => {
      const data = await api(`/api/cn-frontier/overview?${params()}`, { signal });
      if (isStale()) return;

      const t = data.totals || {};
      const cov = data.metadata_coverage || {};

      const cards = [
        ["当前切片文献", `${fmt(t.works)} 篇`, `基金 ${fmt(t.funded_works)} / ${fmt(cov.fund_identifiable)} 篇可识别 · 摘要 ${pct(cov.abstract_rate)}`],
        ["活跃期刊", `${fmt(t.active_journals)} 刊`, `2024–2026 活跃 ${fmt(cov.recent_2024_2026_journals)} 刊`],
        ["作者署名", `${fmt(t.authors)} 个姓名`, `详情题录 ${fmt(cov.full_meta_count)} / 目录补采 ${fmt(cov.toc_catalog_count)}`],
        ["规范机构", `${fmt(t.institutions)} 机构`, `${fmt(t.provinces)} 省市 · 详情机构 ${pct(cov.full_meta_inst_rate)}`],
      ];
      $("cn-frontier-kpis").innerHTML = cards
        .map(
          ([label, val, note], idx) => `<button type="button" onclick="const d=document.getElementById('cn-summary-details');if(d){d.open=!d.open;d.scrollIntoView({behavior:'smooth',block:'nearest'});}" title="${esc(note)}" class="text-left bg-white border border-[#cbd5e1] hover:border-[#002147] px-3.5 py-2.5 transition">
            <div class="text-xs text-stone-500">${esc(label)}</div>
            <div class="font-editorial text-xl sm:text-2xl font-bold ${idx === 0 ? "text-[#002147]" : "text-[#111827]"} mt-0.5 leading-tight">${esc(val)}</div>
          </button>`
        )
        .join("");

      if ($("cn-summary-inline")) {
        const warnCnt = (data.diagnostics || []).filter((d) => d.level === "warn").length;
        $("cn-summary-inline").textContent = `详情 ${fmt(cov.full_meta_count)} · 摘要 ${pct(cov.abstract_rate)} · ${warnCnt ? `含 ${warnCnt} 项提示` : "状态良好"} · 展开 ▾`;
      }
      if ($("cn-kpi-details")) {
        $("cn-kpi-details").innerHTML = cards
          .map(
            ([label, val, note]) => `<div class="bg-[#f8fafc] border border-stone-200 px-3 py-2">
              <div class="font-semibold text-[#111827]">${esc(label)}：${esc(val)}</div>
              <div class="text-stone-500 mt-0.5">${esc(note)}</div>
            </div>`
          )
          .join("");
      }

      const diagTargets = { "对象结构": "positioning", "文本实证度": "positioning", "数据分层": "quality", "近期覆盖": "quality" };
      $("cn-diagnostic-board").innerHTML = (data.diagnostics || [])
        .map(
          (d) => `<button type="button" data-cn-jump-view="${diagTargets[d.dim] || "positioning"}" class="text-left border ${d.level === "warn" ? "border-amber-200 bg-amber-50" : "border-emerald-200 bg-emerald-50"} hover:border-[#002147] px-3 py-2 transition">
            <div class="flex items-center justify-between gap-2">
              <span class="font-semibold text-[#111827]">${esc(d.dim)}</span>
              <span class="font-mono text-xs font-semibold text-[#002147]">${esc(d.metric)}</span>
            </div>
            <div class="text-xs text-stone-600 mt-0.5">${esc(d.signal)}</div>
          </button>`
        )
        .join("");

      const prisma = data.prisma || [];
      const maxP = Math.max(1, ...prisma.map((x) => x.input_count || 0));
      $("cn-frontier-prisma").innerHTML = `<div class="text-[11px] text-stone-500">按年份和数据层级展示全库筛选过程。点击下方分层卡片查看纳入论文。</div>` + prisma
        .map((r) => {
          const outW = Math.max(4, ((r.output_count || 0) / maxP) * 100);
          const rate = r.input_count ? pct(r.output_count / r.input_count) : "0.0%";
          return `<div>
            <div class="flex items-center justify-between text-xs mb-1">
              <span class="font-medium text-stone-700">${esc(r.stage_name)}</span>
              <span class="text-stone-500 font-mono">${fmt(r.output_count)} / ${fmt(r.input_count)} (${rate})</span>
            </div>
            <div class="h-2.5 bg-stone-100 overflow-hidden"><div class="h-full bg-[#002147]" style="width:${outW}%"></div></div>
          </div>`;
        })
        .join("");

      $("cn-frontier-layer-purity").innerHTML = (data.layer_purity || [])
        .map(
          (p) => `<button type="button" class="text-left bg-[#f8fafc] border border-[#cbd5e1] hover:border-[#002147] p-2.5 transition" data-cn-drill-layer="${esc(p.layer)}" data-cn-drill-title="渠道层：${esc(p.code)} ${esc(p.label)}">
            <div class="flex items-center justify-between gap-1">${layerBadge(p.layer)}<span class="text-[10px] text-stone-500">${esc(p.label)}</span></div>
            <div class="text-sm font-bold text-[#111827] mt-1 font-mono">${p.raw_count ? pct(p.rate) : "—"} <span class="text-[11px] font-normal text-stone-400">(${fmt(p.included)}/${fmt(p.raw_count)})</span></div>
          </button>`
        )
        .join("");

      const annual = data.annual || [];
      if (!annual.length) {
        emptyChart("cn-annual-chart");
      } else {
        await ensureEcharts();
        if (isStale()) return;
        mountChart("cn-annual-chart", {
          tooltip: { trigger: "axis" },
          legend: { top: 0, type: "scroll", textStyle: { fontSize: 11 } },
          grid: { left: 48, right: 20, top: 50, bottom: 26 },
          xAxis: { type: "category", data: annual.map((r) => r.year) },
          yAxis: { type: "value", name: "论文数", nameGap: 10 },
          series: [
            { name: "CN-L1 出版核心", type: "bar", stack: "layers", itemStyle: { color: "#002147" }, data: annual.map((r) => r.cn_l1_core) },
            { name: "CN-L2 出版/传媒普刊", type: "bar", stack: "layers", itemStyle: { color: "#1f5a8a" }, data: annual.map((r) => r.cn_l2_general) },
            { name: "CN-L3 图情交叉", type: "bar", stack: "layers", itemStyle: { color: "#2a6f68" }, data: annual.map((r) => r.cn_l3_lis) },
            { name: "CN-L4 新传参照/交叉", type: "bar", stack: "layers", itemStyle: { color: "#9a5b13" }, data: annual.map((r) => r.cn_l4_comm) },
          ],
        });
      }

      const domains = data.domains || [];
      const maxD = Math.max(1, ...domains.map((d) => d.works || 0));
      $("cn-frontier-domains").innerHTML = domains
        .map(
          (d) => `<button type="button" class="text-left border border-[#cbd5e1] hover:border-[#002147] bg-[#f8fafc] px-3 py-2 transition" title="${esc(d.desc || "")}" data-cn-drill-domain="${esc(d.code)}" data-cn-drill-title="国内领域：${esc(d.name)}">
            <div class="flex items-center justify-between gap-2 text-xs">
              <span class="font-semibold text-[#111827] truncate">${esc(d.code)} ${esc(d.name)}</span>
              <span class="font-mono text-[#002147] font-semibold shrink-0">${fmt(d.works)}</span>
            </div>
            <div class="h-1.5 bg-stone-200 overflow-hidden mt-1.5"><div class="h-full bg-[#002147]" style="width:${Math.max(3, ((d.works || 0) / maxD) * 100)}%"></div></div>
          </button>`
        )
        .join("");

      const methods = data.methods || [];
      const maxM = Math.max(1, ...methods.map((x) => x.works || 0));
      if ($("cn-frontier-methods")) {
        $("cn-frontier-methods").innerHTML = methods.length
          ? methods
              .map(
                (m) => `<button type="button" class="w-full text-left group" data-cn-drill-method="${esc(m.code)}" data-cn-drill-title="研究方法：${esc(m.code)} ${esc(m.name)}">
                  <div class="flex justify-between text-xs mb-0.5"><span class="text-stone-700 group-hover:text-[#002147] font-medium">${esc(m.code)} ${esc(m.name)}</span><span class="font-mono text-stone-500">${fmt(m.works)} 篇 (${pct(m.share)})</span></div>
                  <div class="h-2 bg-stone-100 overflow-hidden"><div class="h-full bg-[#1f5a8a]" style="width:${Math.max(3, ((m.works || 0) / maxM) * 100)}%"></div></div>
                </button>`
              )
              .join("")
          : `<div class="py-6 text-center text-xs text-stone-400">当前切片暂无已识别研究方法样本。</div>`;
      }

      const objs = data.research_objects || [];
      const maxO = Math.max(1, ...objs.map((x) => x.works || 0));
      $("cn-frontier-objects").innerHTML = objs
        .map(
          (o) => `<button type="button" class="w-full text-left group" data-cn-drill-object="${esc(o.code)}" data-cn-drill-title="研究对象：${esc(o.name)}">
            <div class="flex justify-between text-xs mb-0.5"><span class="text-stone-700 group-hover:text-[#002147] font-medium">${esc(o.name)}</span><span class="font-mono text-stone-500">${fmt(o.works)} 篇 (${pct(o.share)})</span></div>
            <div class="h-2 bg-stone-100 overflow-hidden"><div class="h-full ${o.code === "journal" ? "bg-[#bf462b]" : "bg-[#002147]"}" style="width:${Math.max(3, ((o.works || 0) / maxO) * 100)}%"></div></div>
          </button>`
        )
        .join("");

      const atypes = data.article_types || [];
      const maxA = Math.max(1, ...atypes.map((x) => x.works || 0));
      $("cn-frontier-article-types").innerHTML = atypes
        .map(
          (a) => `<button type="button" class="w-full text-left group" data-cn-drill-atype="${esc(a.code)}" data-cn-drill-title="文章类型：${esc(a.name)}">
            <div class="flex justify-between text-xs mb-0.5"><span class="text-stone-700 group-hover:text-[#002147]">${esc(a.name)}</span><span class="font-mono text-stone-500">${fmt(a.works)} 篇 (${pct(a.share)})</span></div>
            <div class="h-1.5 bg-stone-100 overflow-hidden"><div class="h-full bg-[#2d6a6a]" style="width:${Math.max(3, ((a.works || 0) / maxA) * 100)}%"></div></div>
          </button>`
        )
        .join("");
    });
  }

  // ==================== View 2: 跨学科文献检索（新传 + 出版 + 图情全库开放） ====================
  function buildSearchParams(page = 1, perPage = 25) {
    const relMode = $("cn-s-rel")?.value || "inherit";
    const p = params({
      q_mode: $("cn-s-qmode")?.value || "or",
      sort_by: $("cn-s-sort")?.value || "year_desc",
      page, per_page: perPage,
    });
    if (["direct", "cross", "reference", "excluded"].includes(relMode)) p.set("pub_relevance", relMode);
    const q = ($("cn-s-q")?.value || "").trim();
    if (q) p.set("q", q);
    const jg = $("cn-s-jgroup")?.value || "";
    if (jg) p.set("journal_group", jg);
    const jid = $("cn-s-journal")?.value || "";
    if (jid) p.set("journal_id", jid);
    const at = $("cn-s-atype")?.value || "";
    if (at) p.set("article_type", at);
    const obj = $("cn-s-object")?.value || "";
    if (obj) p.set("research_object", obj);
    const disc = $("cn-s-disc")?.value || "";
    if (disc) p.set("discipline_code", disc);
    if (state.searchExactYear) p.set("exact_year", String(state.searchExactYear));
    return p;
  }

  function searchScopeChanged() {
    const rel = $("cn-s-rel").value;
    if (rel !== "inherit") {
      $("cn-frontier-scope").value = rel === "publishing_all" ? "filtered"
        : (["all_raw", "excluded"].includes(rel) ? "all_raw" : "reference");
    }
  }

  function exportWorks(format) {
    let query = params();
    if (state.view === "search") {
      // Export the last completed result, including sort order and exact year.
      if (!state.searchQuery || state.viewControllers.search) return showToast("请等待检索完成", true);
      query = new URLSearchParams(state.searchQuery);
      query.delete("page");
      query.delete("per_page");
    } else if (state.view === "quality") {
      const mode = $("cn-quality-heat-mode")?.value;
      if (mode === "in") query.set("scope_mode", "filtered");
      if (mode === "out") query.set("pub_relevance", "excluded");
    }
    window.location.href = `/api/cn-frontier/export/${format}?${query}`;
  }

  async function loadSearch(page = 1, opts = {}) {
    state.searchQuery = null;
    state.searchPage = Math.max(1, Number(page) || 1);
    saveCnState();
    return runViewLoad("search", async ({ signal, isStale }) => {
      const sp = buildSearchParams(state.searchPage, 25);
      const data = await api(`/api/cn-frontier/works?${sp}`, { signal });
      if (isStale()) return;

      state.searchQuery = sp.toString();
      const pill = $("cn-s-year-pill");
      if (pill) {
        pill.classList.toggle("hidden", !state.searchExactYear);
        if (state.searchExactYear && $("cn-s-year-pill-text")) {
          $("cn-s-year-pill-text").textContent = `限定年份：${state.searchExactYear} 年`;
        }
      }

      const total = Number(data.total || 0);
      const items = data.items || [];
      const pages = Math.max(1, Math.ceil(total / 25));
      if (state.searchPage > pages) return loadSearch(1);
      const scopeLabel = $("cn-frontier-scope").selectedOptions[0]?.textContent || "";
      const summaryEl = $("cn-s-summary");
      if (summaryEl) {
        summaryEl.innerHTML = `${esc(scopeLabel)} · 共命中 <b class="text-[#002147]">${fmt(total)}</b> 篇文献（第 ${state.searchPage} / ${pages} 页 · 可右上角导出全部匹配题录）`;
      }

      $("cn-s-results").innerHTML = items.length
        ? items
            .map(
              (w) => {
                const url = cnWorkUrl(w);
                return `<article class="py-3 space-y-1.5 text-xs">
                <div class="flex flex-wrap items-center gap-1.5">
                  ${layerBadge(w.layer)}
                  ${relBadge(w.pub_relevance)}
                  <span class="font-semibold text-[#002147]">《${esc(w.journal_name)}》</span>
                  <span class="font-mono text-stone-500">${esc(w.pub_year || "—")}${w.issue ? `(${esc(w.issue)})` : ""}${w.pages ? `:${esc(w.pages)}` : ""}</span>
                  ${w.index_tier_label ? `<span class="px-1.5 py-0.5 text-[10px] font-semibold ${w.index_tier === "cssci" ? "bg-[#eef3f8] text-[#002147] border border-[#cbd5e1]" : (w.index_tier === "pkucore_only" ? "bg-teal-50 text-teal-800 border border-teal-200" : "bg-amber-50 text-amber-800 border border-amber-200")}">${esc(w.index_tier_label)}</span>` : ""}
                  ${(w.citations || w.downloads) ? `<span class="text-stone-400">· 引 ${fmt(w.citations)} / 载 ${fmt(w.downloads)}</span>` : ""}
                </div>
                <div class="font-semibold text-sm text-[#111827] leading-snug">
                  ${url ? `<a href="${esc(url)}" target="_blank" rel="noopener" class="hover:text-[#002147] hover:underline">${esc(w.title)}</a>` : esc(w.title)}
                </div>
                <div class="text-xs text-stone-600">
                  ${esc((w.authors || []).slice(0, 6).join("、") || "作者未详")}${w.first_institution ? ` · ${esc(w.first_institution)}` : ""}${w.province ? `（${esc(w.province)}）` : ""}
                </div>
                ${w.abstract ? `<p class="text-xs text-stone-600 leading-relaxed line-clamp-2">${esc(w.abstract)}</p>` : ""}
                ${cnAbstractCredit(w)}
                ${(w.abstract || w.keywords?.length || w.discipline_labels?.length || w.fund_raw || w.scope_reason || w.column_name) ? `<details class="text-xs text-stone-500">
                  <summary class="cursor-pointer text-[#002147] hover:underline select-none">展开详情与关键词 ▾</summary>
                  <div class="mt-1.5 space-y-1.5 pl-2.5 border-l border-[#cbd5e1]">
                    ${w.abstract ? `<p class="text-stone-600 leading-relaxed">${esc(w.abstract)}</p>` : ""}
                    <div class="flex flex-wrap gap-1.5">
                      ${w.data_tier === "toc_catalog" ? `<span class="px-1.5 py-0.5 bg-stone-100 text-stone-500">目录补采</span>` : ""}
                      ${w.column_name ? `<span class="px-1.5 py-0.5 bg-[#f8fafc] border border-stone-200 text-stone-600">${esc(w.column_name)}</span>` : ""}
                      ${w.article_type_label && w.article_type !== "toc_pending" ? `<span class="px-1.5 py-0.5 bg-stone-100 text-stone-600">${esc(w.article_type_label)}</span>` : ""}
                      ${w.object_label && w.research_object !== "general_pub" ? `<span class="px-1.5 py-0.5 bg-[#f8fafc] border border-stone-200 text-stone-600">${esc(w.object_label)}</span>` : ""}
                      ${w.fund_raw ? `<span class="px-1.5 py-0.5 bg-emerald-50 border border-emerald-200 text-emerald-800">${esc(w.fund_label || "基金")}</span>` : (w.fund_level === "unknown" ? `<span class="px-1.5 py-0.5 bg-stone-50 border border-stone-200 text-stone-400">缺详情/未采基金</span>` : "")}
                    </div>
                    ${w.discipline_labels?.length ? `<div>学科归属：${esc(w.discipline_labels.slice(0, 6).join(" / "))}</div>` : ""}
                    ${w.keywords?.length ? `<div class="flex flex-wrap gap-1">${w.keywords.slice(0, 12).map((k) => `<span class="px-1.5 py-0.5 bg-[#f8fafc] border border-stone-200 text-stone-600">${esc(k)}</span>`).join("")}</div>` : ""}
                    ${w.scope_reason ? `<div class="text-stone-400">分类说明：${esc(w.scope_reason)}</div>` : ""}
                  </div>
                </details>` : ""}
                ${cnRenderWorkActions(w)}
              </article>`;
              }
            )
            .join("")
        : `<div class="py-12 text-center text-xs text-stone-400">当前检索条件下暂无匹配记录，请调整关键词或扩大归属范围。</div>`;

      $("cn-s-pager").innerHTML =
        total > 25
          ? `<button type="button" id="cn-s-prev" ${state.searchPage <= 1 ? "disabled" : ""} class="px-3 py-1.5 border border-[#cbd5e1] bg-white disabled:opacity-40 hover:border-[#002147]">上一页</button>
             <span class="font-mono text-stone-600">第 ${state.searchPage} / ${pages} 页</span>
             <button type="button" id="cn-s-next" ${state.searchPage >= pages ? "disabled" : ""} class="px-3 py-1.5 border border-[#cbd5e1] bg-white disabled:opacity-40 hover:border-[#002147]">下一页</button>`
          : "";
      $("cn-s-prev")?.addEventListener("click", () => loadSearch(Math.max(1, state.searchPage - 1), { scrollTop: true }));
      $("cn-s-next")?.addEventListener("click", () => loadSearch(Math.min(pages, state.searchPage + 1), { scrollTop: true }));

      if (opts.scrollTop && summaryEl) {
        summaryEl.scrollIntoView({ behavior: "smooth", block: "start" });
        summaryEl.focus({ preventScroll: true });
      }
    });
  }

  function jumpToSearch(opts = {}) {
    if ($("cn-s-q")) $("cn-s-q").value = opts.q || "";
    state.searchPage = 1;
    $("cn-s-rel").value = opts.rel || "inherit";
    searchScopeChanged();
    if ($("cn-s-jgroup")) $("cn-s-jgroup").value = opts.jgroup || "";
    if ($("cn-s-journal")) $("cn-s-journal").value = opts.journal_id ? String(opts.journal_id) : "";
    $("cn-s-atype").value = opts.article_type || $("cn-frontier-article-type").value;
    if ($("cn-s-object")) $("cn-s-object").value = opts.research_object || "";
    if ($("cn-s-disc")) $("cn-s-disc").value = opts.discipline_code || "";
    state.searchExactYear = opts.exact_year || null;
    switchView("search");
  }

  // ==================== View 3: 学科定位与边界 ====================
  async function loadPositioning() {
    return runViewLoad("positioning", async ({ signal, isStale }) => {
      const p = new URLSearchParams({
        from_year: $("cn-frontier-from")?.value || "2016",
        to_year: $("cn-frontier-to")?.value || "2026",
        data_mode: $("cn-frontier-data-mode")?.value || "all",
      });
      if ($("cn-frontier-exclude-general")?.checked) p.set("exclude_general", "true");
      const data = await api(`/api/cn-frontier/positioning?${p}`, { signal });
      if (isStale()) return;

      const di = data.dual_indicators || {};
      const cards = [
        {
          title: di.comm_core_13?.label || "核心新传刊（CN-L4）",
          shareLabel: "新传刊中出版议题占比",
          shareVal: pct(di.comm_core_13?.pub_share_in_comm),
          shareDesc: `${fmt(di.comm_core_13?.comm_pub)} / ${fmt(di.comm_core_13?.comm_total)} 篇新传研究`,
          crossLabel: "出版研究跨刊发于新传比例",
          crossVal: pct(di.comm_core_13?.cross_pub_rate),
          crossDesc: `${fmt(di.comm_core_13?.comm_pub)} / ${fmt(data.all_pub_total)} 篇出版研究`,
          color: "border-[#b87a24]",
        },
        {
          title: di.comm_extended_19?.label || "扩展新传刊群（19 刊）",
          shareLabel: "扩展新传刊群出版议题占比",
          shareVal: pct(di.comm_extended_19?.pub_share_in_comm),
          shareDesc: `${fmt(di.comm_extended_19?.comm_pub)} / ${fmt(di.comm_extended_19?.comm_total)} 篇新传与传媒研究`,
          crossLabel: "出版研究发于扩展新传刊群比例",
          crossVal: pct(di.comm_extended_19?.cross_pub_rate),
          crossDesc: `${fmt(di.comm_extended_19?.comm_pub)} / ${fmt(data.all_pub_total)} 篇出版研究`,
          color: "border-[#002147]",
        },
        {
          title: di.lis_13?.label || "信息资源管理 / 图情刊群（CN-L3）",
          shareLabel: "图情刊中出版议题占比",
          shareVal: pct(di.lis_13?.pub_share_in_lis),
          shareDesc: `${fmt(di.lis_13?.lis_pub)} / ${fmt(di.lis_13?.lis_total)} 篇图情研究`,
          crossLabel: "出版研究跨刊发于图情比例",
          crossVal: pct(di.lis_13?.cross_pub_rate),
          crossDesc: `${fmt(di.lis_13?.lis_pub)} / ${fmt(data.all_pub_total)} 篇出版研究`,
          color: "border-[#2d6a6a]",
        },
      ];
      $("cn-pos-dual-cards").innerHTML = cards
        .map(
          (c) => `<div class="border-l-4 ${c.color} border border-[#cbd5e1] bg-[#f8fafc] p-3.5 space-y-2">
            <div class="font-bold text-[#111827]">${esc(c.title)}</div>
            <div class="grid grid-cols-2 gap-2 pt-1">
              <div class="bg-white border border-stone-200 p-2">
                <div class="text-[10px] text-stone-500">${esc(c.shareLabel)}</div>
                <div class="font-editorial text-lg font-bold text-[#002147] mt-0.5">${c.shareVal}</div>
                <div class="text-[10px] text-stone-400 font-mono">${c.shareDesc}</div>
              </div>
              <div class="bg-white border border-stone-200 p-2">
                <div class="text-[10px] text-stone-500">${esc(c.crossLabel)}</div>
                <div class="font-editorial text-lg font-bold text-[#111827] mt-0.5">${c.crossVal}</div>
                <div class="text-[10px] text-stone-400 font-mono">${c.crossDesc}</div>
              </div>
            </div>
          </div>`
        )
        .join("");

      await ensureEcharts();
      if (isStale()) return;

      const objs = data.research_objects || [];
      if (!objs.length) {
        emptyChart("cn-pos-object-chart");
      } else {
        mountChart(
          "cn-pos-object-chart",
          {
            tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, formatter: (arr) => `${esc(arr[0].name)}：<b>${fmt(arr[0].value)}</b> 篇 (${pct(objs[arr[0].dataIndex].share)})` },
            grid: { left: 138, right: 24, top: 14, bottom: 24 },
            xAxis: { type: "value", name: "篇数" },
            yAxis: { type: "category", inverse: true, data: objs.map((x) => x.name), axisLabel: { fontSize: 11 } },
            series: [{ type: "bar", data: objs.map((x) => ({ value: x.works, code: x.code, itemStyle: { color: x.code === "journal" ? "#bf462b" : "#002147" } })) }],
          },
          (p) => { if (p.data?.code) openWorksDrawer(`研究对象：${p.name}`, { research_object: p.data.code }); }
        );
      }

      const atypes = data.article_types || [];
      if (!atypes.length) {
        emptyChart("cn-pos-atype-chart");
      } else {
        mountChart(
          "cn-pos-atype-chart",
          {
            tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, formatter: (arr) => `${esc(arr[0].name)}：<b>${fmt(arr[0].value)}</b> 篇 (${pct(atypes[arr[0].dataIndex].share)})` },
            grid: { left: 128, right: 24, top: 14, bottom: 24 },
            xAxis: { type: "value", name: "篇数" },
            yAxis: { type: "category", inverse: true, data: atypes.map((x) => x.name), axisLabel: { fontSize: 11 } },
            series: [{ type: "bar", data: atypes.map((x) => ({ value: x.works, code: x.code, itemStyle: { color: x.code === "empirical" || x.code === "theoretical" ? "#2a6f68" : "#1f5a8a" } })) }],
          },
          (p) => { if (p.data?.code) openWorksDrawer(`文章类型：${p.name}`, { article_type: p.data.code }); }
        );
      }

      const discs = data.adjacent_disciplines || [];
      if (!discs.length) {
        emptyChart("cn-pos-disc-chart");
      } else {
        mountChart(
          "cn-pos-disc-chart",
          {
            tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, formatter: (arr) => `出版学 × ${esc(arr[0].name)}：<b>${fmt(arr[0].value)}</b> 篇 (${pct(discs[arr[0].dataIndex].share)})` },
            grid: { left: 126, right: 24, top: 14, bottom: 24 },
            xAxis: { type: "value", name: "共现篇数" },
            yAxis: { type: "category", inverse: true, data: discs.map((x) => x.name), axisLabel: { fontSize: 11 } },
            series: [{ type: "bar", itemStyle: { color: "#1b2a4a" }, data: discs.map((x) => ({ value: x.works, code: x.code })) }],
          },
          (p) => { if (p.data?.code) openWorksDrawer(`交叉学科：出版学 × ${p.name}`, { discipline_code: p.data.code }); }
        );
      }

      const ann = data.annual_positioning || [];
      if (!ann.length) {
        emptyChart("cn-pos-annual-chart");
      } else {
        mountChart("cn-pos-annual-chart", {
          tooltip: {
            trigger: "axis",
            formatter: (arr) => {
              const row = ann[arr[0].dataIndex];
              if (!row.coverage_adequate) return `<b>${row.year} 年</b><br/>新传核心入库仅 ${row.comm_total} 篇（&lt;20），样本不足暂不计算比例`;
              return `<b>${row.year} 年</b>（新传样本 ${row.comm_total} 篇 / ${row.comm_journals} 刊）<br/>新传刊出版议题占比：<b>${pct(row.pub_share_in_comm)}</b><br/>出版研究跨刊发新传比：<b>${pct(row.cross_pub_rate)}</b>`;
            },
          },
          legend: { top: 0, type: "scroll", textStyle: { fontSize: 11 } },
          grid: { left: 48, right: 20, top: 50, bottom: 26 },
          xAxis: { type: "category", data: ann.map((r) => r.year) },
          yAxis: { type: "value", name: "比例 (%)", nameGap: 10 },
          series: [
            { name: "新传刊出版议题占比(%)", type: "line", connectNulls: false, itemStyle: { color: "#b87a24" }, data: ann.map((r) => (r.pub_share_in_comm != null ? Number((r.pub_share_in_comm * 100).toFixed(2)) : null)) },
            { name: "出版研究跨刊发新传比例(%)", type: "line", connectNulls: false, itemStyle: { color: "#002147" }, data: ann.map((r) => (r.cross_pub_rate != null ? Number((r.cross_pub_rate * 100).toFixed(2)) : null)) },
          ],
        });
      }

      const ex = data.boundary_examples || {};
      $("cn-pos-rescued-list").innerHTML = (ex.rescued_cross_journal || [])
        .map(
          (r) => `<div class="py-2 space-y-0.5">
            <div class="font-medium text-[#111827]">${esc(r.title)}</div>
            <div class="text-[11px] text-stone-500">${layerBadge(r.layer)} 《${esc(r.journal_name)}》（${esc(r.pub_year)}）· ${esc(r.object_label || "")} · ${esc(r.scope_reason)}</div>
          </div>`
        )
        .join("") || `<div class="py-4 text-stone-400">暂无跨刊召回案例</div>`;

      $("cn-pos-filtered-list").innerHTML = (ex.filtered_out_hybrid || [])
        .map(
          (r) => `<div class="py-2 space-y-0.5">
            <div class="font-medium text-[#111827]">${esc(r.title)}</div>
            <div class="text-[11px] text-stone-500">${layerBadge(r.layer)} 《${esc(r.journal_name)}》（${esc(r.pub_year)}）· ${esc(r.scope_reason)}</div>
          </div>`
        )
        .join("") || `<div class="py-4 text-stone-400">暂无传媒普刊剥离案例</div>`;
    });
  }

  // ==================== View 8: 引文互引网络 ====================
  const MAX_CIT_NODES = 40;
  const MAX_CIT_LINKS = 160;

  function renderCitationGraph() {
    const data = state.citationsData;
    if (!data) return;
    const g = data.graph || {};
    const rawNodes = g.nodes || [];
    const rawLinks = g.links || [];
    const filteredLinks = state.citCrossLayerOnly ? rawLinks.filter((l) => l.is_cross_layer) : rawLinks;
    const capNote = $("cn-cit-graph-cap-note");
    const showAllBtn = $("cn-cit-show-all-btn");
    if (!rawNodes.length || !filteredLinks.length) {
      if (capNote) capNote.textContent = "";
      if (showAllBtn) showAllBtn.classList.add("hidden");
      emptyChart("cn-cit-graph-chart", state.citCrossLayerOnly ? "当前筛选范围内暂无跨层级定向互引边。" : "当前筛选范围内暂无已解析的 50 刊互引网络数据。");
      return;
    }
    const activeIds = new Set();
    filteredLinks.forEach((l) => {
      activeIds.add(l.source);
      activeIds.add(l.target);
    });
    const activeNodes = rawNodes.filter((n) => activeIds.has(n.id));
    const needsCap = activeNodes.length > MAX_CIT_NODES || filteredLinks.length > MAX_CIT_LINKS;
    let nodes = activeNodes;
    let links = filteredLinks;
    if (needsCap && !state.citShowAllNodes) {
      nodes = [...activeNodes]
        .sort((a, b) => Number(b.degree_score || 0) - Number(a.degree_score || 0) || Number(b.in_cross || 0) - Number(a.in_cross || 0))
        .slice(0, MAX_CIT_NODES);
      const keepIds = new Set(nodes.map((n) => n.id));
      links = filteredLinks
        .filter((l) => keepIds.has(l.source) && keepIds.has(l.target))
        .sort((a, b) => (b.is_cross_layer ? 1 : 0) - (a.is_cross_layer ? 1 : 0) || Number(b.value || 1) - Number(a.value || 1))
        .slice(0, MAX_CIT_LINKS);
      const linkedIds = new Set();
      links.forEach((l) => { linkedIds.add(l.source); linkedIds.add(l.target); });
      nodes = nodes.filter((n) => linkedIds.has(n.id));
    }
    if (capNote) {
      capNote.textContent = needsCap
        ? (state.citShowAllNodes
          ? `当前全量 ${nodes.length} 节点 · ${links.length} 条连边`
          : `精选核心 ${nodes.length}/${activeNodes.length} 节点 · ${links.length}/${filteredLinks.length} 条强连边`)
        : `${nodes.length} 节点 · ${links.length} 条连边`;
    }
    if (showAllBtn) {
      showAllBtn.classList.toggle("hidden", !needsCap);
      showAllBtn.textContent = state.citShowAllNodes ? "收起至核心节点" : "显示全部节点";
    }
    const cats = ["cn_l1_core", "cn_l2_general", "cn_l3_lis", "cn_l4_comm"].map((lc) => ({
      name: LAYER_STYLES[lc]?.label || lc,
      itemStyle: { color: LAYER_STYLES[lc]?.color || "#475569" },
    }));
    const catIdx = { cn_l1_core: 0, cn_l2_general: 1, cn_l3_lis: 2, cn_l4_comm: 3 };
    const maxScore = Math.max(1, ...nodes.map((n) => Number(n.degree_score || 0)));
    const maxEdge = Math.max(1, ...links.map((l) => Number(l.value || 1)));

    mountChart(
      "cn-cit-graph-chart",
      {
        tooltip: {
          trigger: "item",
          formatter: (p) => {
            if (p.dataType === "edge") {
              const d = p.data || {};
              return `<b>${esc(d.source)}</b> → <b>${esc(d.target)}</b><br/>引用频次：<b>${fmt(d.value)}</b> 次` + (d.is_cross_layer ? "<br/><span style='color:#059669'>跨层级引用</span>" : "");
            }
            const n = p.data?._raw || {};
            return `<b>《${esc(n.name)}》</b> (${esc(n.layer_code)})<br/>出引已解析：<b>${fmt(n.parsed_works)}</b> 篇<br/>库内跨刊出引：${fmt(n.out_cross)} · 跨刊被引：<b>${fmt(n.in_cross)}</b><br/>同刊自引率：${pct(n.self_cite_rate)}`;
          },
        },
        legend: { top: 4, left: "center", data: cats.map((c) => c.name), textStyle: { fontSize: 11 } },
        series: [
          {
            type: "graph",
            layout: "force",
            roam: true,
            draggable: true,
            top: 38,
            categories: cats,
            edgeSymbol: ["none", "arrow"],
            edgeSymbolSize: [4, 9],
            force: { repulsion: 420, edgeLength: [85, 220], gravity: 0.09 },
            label: { show: true, position: "right", fontSize: 11, color: "#111827" },
            emphasis: { focus: "adjacency", lineStyle: { width: 3.5 } },
            data: nodes.map((n) => ({
              id: n.id,
              name: n.name,
              category: catIdx[n.layer] ?? 1,
              symbolSize: 16 + Math.round(28 * Math.sqrt(Number(n.degree_score || 0) / maxScore)),
              value: n.degree_score,
              itemStyle: { color: n.color, borderColor: n.parsed_works > 0 ? "#ffffff" : "#fbbf24", borderWidth: n.parsed_works > 0 ? 1.5 : 2 },
              _raw: n,
            })),
            links: links.map((l) => ({
              source: l.source,
              target: l.target,
              value: l.value,
              is_cross_layer: l.is_cross_layer,
              lineStyle: {
                width: Math.max(1, 1 + 4.5 * Math.sqrt(Number(l.value || 1) / maxEdge)),
                curveness: 0.18,
                opacity: l.is_cross_layer ? 0.72 : 0.45,
                color: l.is_cross_layer ? "#002147" : "#94a3b8",
              },
            })),
          },
        ],
      },
      (p) => {
        if (p.dataType === "node" && p.data?.name) {
          const jObj = (state.meta?.journals || []).find((j) => j.name === p.data.name);
          if (jObj) openWorksDrawer(`期刊引文节点：《${jObj.name}》`, { journal_id: jObj.id });
        }
      }
    );
  }

  async function loadCitations() {
    return runViewLoad("citations", async ({ signal, isStale }) => {
      const data = await api(`/api/cn-frontier/citations?${params()}`, { signal });
      if (isStale()) return;
      state.citationsData = data;
      const cov = data.coverage || {};

      const layerCovParts = (cov.by_layer || [])
        .map((r) => `${esc(r.code)} ${fmt(r.parsed_works)}/${fmt(r.total_works)} (${pct(r.parse_rate)})`)
        .join(" · ");
      $("cn-cit-coverage-banner").innerHTML = `
        <div class="flex flex-wrap items-start justify-between gap-2">
          <div>
            <span class="font-bold">参考文献口径说明：</span>
            当前切片共有 <b>${fmt(cov.parsed_works)} / ${fmt(cov.total_works)} 篇</b>（${pct(cov.parse_rate)}）已解析参考文献（覆盖 <b>${fmt(cov.parsed_journals)} 刊</b>官方 OA/OpenAlex 源），共抽取 <b>${fmt(cov.total_edges)}</b> 条引文；
            未解析出引的期刊仍可作为<b>被引目标</b>。缺失出引不代表零引用，跨刊比较仅反映已解析样本（已匹配库内文献 <b>${fmt(cov.linked_local_works)}</b> 次）。
            <div class="mt-1 text-[11px] font-mono text-[#92400e]">分层解析覆盖：${layerCovParts || "暂无"} · 后台支持上传 CSSCI【参考文献】导出文本持续增补</div>
          </div>
          <button type="button" data-cn-jump-view="quality" class="px-2.5 py-1 bg-white border text-[#92400e] hover:bg-amber-50 text-[11px] shrink-0" style="border-color:#d97706;">查看年度覆盖 →</button>
        </div>
      `;

      const kpiItems = [
        { lbl: "已解析参考文献论文", val: fmt(cov.parsed_works), sub: `覆盖 ${fmt(cov.parsed_journals)} 刊 (${pct(cov.parse_rate)})` },
        { lbl: "参考文献总边数", val: fmt(cov.total_edges), sub: `涉及被引目标刊 ${fmt(cov.cited_target_journals)} 刊` },
        { lbl: "50 刊库内互引边", val: fmt(cov.internal_50_edges), sub: `含跨刊互引 ${fmt(cov.cross_journal_edges)} 条` },
        { lbl: "指向库内论文的引次", val: fmt(cov.linked_local_works), sub: "按 DOI 或题名匹配" },
        { lbl: "外部学科与专著引文", val: fmt(cov.external_edges), sub: "图情/AI/法学/经管/外刊/专著" },
      ];
      $("cn-cit-kpis").innerHTML = kpiItems
        .map(
          (k) => `<div class="bg-white border border-[#cbd5e1] p-3">
            <div class="text-[11px] text-stone-500">${esc(k.lbl)}</div>
            <div class="font-editorial text-xl font-bold text-[#002147] mt-0.5">${k.val}</div>
            <div class="text-[10px] text-stone-500 font-mono mt-0.5">${esc(k.sub)}</div>
          </div>`
        )
        .join("");

      // 4x4 layer matrix
      const lm = data.layer_matrix || [];
      const colCodes = lm.map((r) => ({ layer: r.layer, code: r.code }));
      $("cn-cit-layer-matrix").innerHTML = `
        <thead>
          <tr class="border-b border-[#cbd5e1] bg-[#f8fafc] text-[#374151]">
            <th class="text-left py-2 px-2">施引层级 (行)</th>
            ${colCodes.map((c) => `<th class="text-right py-2 px-2">${esc(c.code)}</th>`).join("")}
            <th class="text-right py-2 px-2">库内合计</th>
            <th class="text-right py-2 px-2">外部引文</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-stone-200">
          ${lm
            .map((row) => {
              const denom = Math.max(1, row.total_edges);
              return `<tr class="hover:bg-stone-50">
                <td class="py-2 px-2 font-medium text-[#111827] whitespace-nowrap">${layerBadge(row.layer)} <span class="text-[10px] text-stone-400 font-mono">(${fmt(row.parsed_works)}篇)</span></td>
                ${colCodes
                  .map((c) => {
                    const v = Number((row.cells || {})[c.layer] || 0);
                    const isSelf = c.layer === row.layer;
                    return `<td class="py-2 px-2 text-right font-mono ${isSelf ? "bg-[#fffbeb] font-semibold text-[#92400e]" : v > 0 ? "text-[#002147] font-semibold" : "text-stone-300"}">${fmt(v)}<div class="text-[10px] text-stone-400">${v > 0 ? pct(v / denom) : "-"}</div></td>`;
                  })
                  .join("")}
                <td class="py-2 px-2 text-right font-mono font-bold text-[#111827]">${fmt(row.internal_edges)}<div class="text-[10px] text-stone-400">${pct(row.internal_edges / denom)}</div></td>
                <td class="py-2 px-2 text-right font-mono text-stone-600">${fmt(row.external_edges)}<div class="text-[10px] text-stone-400">${pct(row.external_edges / denom)}</div></td>
              </tr>`;
            })
            .join("")}
        </tbody>
      `;

      // Ref types chips & external discipline inflow stacked chart
      const rts = data.ref_types || [];
      $("cn-cit-reftypes").innerHTML = rts
        .map((r) => `<span class="px-2 py-0.5 border border-[#cbd5e1] bg-[#f8fafc] text-[#374151]">${esc(r.label)} <b>${fmt(r.edges)}</b> (${pct(r.share)})</span>`)
        .join("");

      await ensureEcharts();
      if (isStale()) return;

      const discs = (data.external_disciplines || []).slice(0, 10);
      if (!discs.length) {
        emptyChart("cn-cit-ext-chart");
      } else {
        const layerOrder = ["cn_l1_core", "cn_l2_general", "cn_l3_lis", "cn_l4_comm"];
        mountChart("cn-cit-ext-chart", {
          tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
          legend: { top: 0, textStyle: { fontSize: 10 }, data: layerOrder.map((l) => LAYER_STYLES[l]?.label || l) },
          grid: { left: 126, right: 20, top: 28, bottom: 22 },
          xAxis: { type: "value", name: "引次" },
          yAxis: { type: "category", inverse: true, data: discs.map((d) => d.discipline), axisLabel: { fontSize: 10 } },
          series: layerOrder.map((l) => ({
            name: LAYER_STYLES[l]?.label || l,
            type: "bar",
            stack: "ext",
            itemStyle: { color: LAYER_STYLES[l]?.color || "#475569" },
            data: discs.map((d) => Number((d.by_layer || {})[l] || 0)),
          })),
        });
      }

      renderCitationGraph();

      // Journal x Journal Matrix
      const jm = data.journal_matrix || {};
      const cols = jm.cited_columns || [];
      const mrows = jm.rows || [];
      if (!mrows.length || !cols.length) {
        $("cn-cit-journal-matrix").innerHTML = `<tr><td class="p-4 text-center text-stone-400">当前切片暂无期刊间互引矩阵数据</td></tr>`;
      } else {
        let maxCell = 1;
        mrows.forEach((r) => (r.cells || []).forEach((v) => { if (v > maxCell) maxCell = v; }));
        $("cn-cit-journal-matrix").innerHTML = `
          <thead>
            <tr class="bg-[#f8fafc] border-b border-[#cbd5e1] text-[#374151]">
              <th class="sticky z-10 bg-[#f8fafc] text-left py-2 px-2 border-r border-[#cbd5e1]" style="left:0;min-width:155px;">施引刊 \\ 被引刊</th>
              ${cols.map((c) => `<th class="py-1.5 px-1.5 text-center font-medium truncate" style="min-width:54px;max-width:78px;" title="${esc(c.journal_name)} (${esc(c.layer_code)})">${esc(c.journal_name)}</th>`).join("")}
              <th class="py-1.5 px-2 text-right font-semibold bg-stone-100">自引率</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-stone-200">
            ${mrows
              .map(
                (r) => `<tr>
                  <td class="sticky z-10 bg-white border-r border-[#cbd5e1] py-1.5 px-2 font-medium text-[#111827] whitespace-nowrap" style="left:0;">${layerBadge(r.layer)} ${esc(r.journal_name)}</td>
                  ${(r.cells || [])
                    .map((v, idx) => {
                      const targetName = cols[idx]?.journal_name;
                      const isSelf = targetName === r.journal_name;
                      const alpha = v > 0 ? Math.min(0.88, 0.12 + 0.76 * Math.sqrt(v / maxCell)) : 0;
                      const bg = isSelf ? "background:#fef3c7;border:1px solid #f59e0b;color:#92400e;font-weight:700;" : v > 0 ? `background:rgba(0,33,71,${alpha.toFixed(2)});color:${alpha > 0.45 ? "#fff" : "#002147"};font-weight:600;` : "color:#d6d3d1;";
                      return `<td class="py-1.5 px-1 text-center font-mono" style="${bg}" title="${esc(r.journal_name)} → ${esc(targetName)}: ${fmt(v)}次">${v > 0 ? fmt(v) : "·"}</td>`;
                    })
                    .join("")}
                  <td class="py-1.5 px-2 text-right font-mono bg-[#f8fafc] text-[#374151]">${pct(r.self_cite_rate)}</td>
                </tr>`
              )
              .join("")}
          </tbody>
        `;
      }

      // Top local works
      const lworks = data.top_local_works || [];
      $("cn-cit-local-works").innerHTML = lworks.length
        ? tableShell(
            ["排名", "被引论文与作者", "刊物与年份", "本地被引", "跨刊被引", "跨层被引"],
            lworks.map(
              (w, idx) => `<tr class="hover:bg-stone-50">
                <td class="py-2 px-2 font-mono text-stone-500">${idx + 1}</td>
                <td class="py-2 px-2">
                  <button type="button" data-cn-example="${esc(w.title)}" class="text-left font-medium text-[#002147] hover:underline">${esc(w.title)}</button>
                  <div class="text-[11px] text-stone-500">${esc((w.authors || []).join("；") || "作者未详")}</div>
                </td>
                <td class="py-2 px-2 whitespace-nowrap">${layerBadge(w.layer)} 《${esc(w.journal_name)}》（${w.pub_year || "-"}）</td>
                <td class="py-2 px-2 text-right font-mono font-bold text-[#002147]">${fmt(w.local_citations)}</td>
                <td class="py-2 px-2 text-right font-mono text-stone-700">${fmt(w.cross_journal_citations)}</td>
                <td class="py-2 px-2 text-right font-mono font-semibold text-emerald-700">${fmt(w.cross_layer_citations)}</td>
              </tr>`
            )
          )
        : `<div class="py-6 text-center text-stone-400">暂无匹配本地库内实体的高被引论文</div>`;

      // Top external journals
      const ej = data.top_external_journals || [];
      $("cn-cit-ext-journals").innerHTML = ej.length
        ? tableShell(
            ["#", "外部来源期刊", "学科归属", "总引次"],
            ej.map(
              (r, idx) => `<tr class="hover:bg-stone-50">
                <td class="py-1.5 px-2 font-mono text-stone-400">${idx + 1}</td>
                <td class="py-1.5 px-2 font-medium text-[#111827]">${esc(r.name)}</td>
                <td class="py-1.5 px-2 text-[11px] text-stone-600 whitespace-nowrap">${esc(r.discipline || "-")}</td>
                <td class="py-1.5 px-2 text-right font-mono font-semibold text-[#002147]">${fmt(r.edges)}</td>
              </tr>`
            )
          )
        : `<div class="py-4 text-center text-stone-400">暂无外部期刊引用统计</div>`;

      // Top books
      const tb = data.top_books || [];
      $("cn-cit-top-books").innerHTML = tb.length
        ? tableShell(
            ["#", "专著书名与编著者", "出版社/年份", "引次"],
            tb.map(
              (b, idx) => `<tr class="hover:bg-stone-50">
                <td class="py-1.5 px-2 font-mono text-stone-400">${idx + 1}</td>
                <td class="py-1.5 px-2">
                  <div class="font-medium text-[#111827]">《${esc(b.title)}》</div>
                  <div class="text-[10px] text-stone-500">${esc(b.authors || "-")}</div>
                </td>
                <td class="py-1.5 px-2 text-[11px] text-stone-600 whitespace-nowrap">${esc(b.publisher || "-")}${b.cited_year ? ` (${b.cited_year})` : ""}</td>
                <td class="py-1.5 px-2 text-right font-mono font-semibold text-[#002147]">${fmt(b.cited_count)}</td>
              </tr>`
            )
          )
        : `<div class="py-4 text-center text-stone-400">暂无专著引用统计</div>`;

      // Coverage audit table inside <details>
      const jcov = cov.journals || [];
      $("cn-cit-cov-table").innerHTML = tableShell(
        ["期刊", "层级", "切片总篇数", "已解析参考文献篇数", "解析覆盖率", "出引总条数", "库内被引用(含自引)", "被跨刊引用"],
        jcov.map(
          (r) => `<tr class="hover:bg-stone-50">
            <td class="py-1.5 px-2 font-medium text-[#111827]">《${esc(r.journal_name)}》</td>
            <td class="py-1.5 px-2">${layerBadge(r.layer)}</td>
            <td class="py-1.5 px-2 text-right font-mono">${fmt(r.total_works)}</td>
            <td class="py-1.5 px-2 text-right font-mono ${r.parsed_works > 0 ? "text-emerald-700 font-semibold" : "text-stone-400"}">${fmt(r.parsed_works)}</td>
            <td class="py-1.5 px-2 text-right font-mono">${pct(r.parse_rate)}</td>
            <td class="py-1.5 px-2 text-right font-mono">${fmt(r.refs_sum)}</td>
            <td class="py-1.5 px-2 text-right font-mono">${fmt(r.in_internal)}</td>
            <td class="py-1.5 px-2 text-right font-mono font-semibold text-[#002147]">${fmt(r.in_cross)}</td>
          </tr>`
        )
      );
    });
  }

  // ==================== View 9: 五维单点漫游知识图谱 ====================
  const KG_DIM_ORDER = ["concept", "theory", "method", "author", "institution", "journal", "cited_ref"];
  const KG_SYMBOLS = {
    concept: "circle",
    theory: "roundRect",
    method: "triangle",
    author: "circle",
    institution: "rect",
    journal: "diamond",
    cited_ref: "roundRect",
  };

  function kgTriggerDownload(filename, content, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function getActiveKgPayload() {
    if (state.kgMode === "hotspots") return { data: state.kgHotData, name: `hotspots_${state.kgHotWin}y` };
    if (state.kgMode === "institution") return { data: state.kgInstData, name: `institutions_${state.kgInstMode}` };
    if (state.kgMode === "publishing") return { data: state.kgPubData, name: `publishing_${state.kgPubMode}` };
    if (state.kgMode === "method") return { data: state.kgMethData, name: `methods_${state.kgMethMode}` };
    return {
      data: state.kgData,
      name: (state.kgData?.center?.entity_value || "kg").replace(/[^\u4e00-\u9fa5a-zA-Z0-9_-]+/g, "_"),
    };
  }

  function exportKgGexf() {
    const { data, name } = getActiveKgPayload();
    if (!data || !(data.nodes || []).length) return;
    const xmlEsc = (s) =>
      String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    const isEgo = state.kgMode === "ego";
    const visNodes = isEgo
      ? (data.nodes || []).filter((n) => n.is_center || !state.kgHiddenDims[n.entity_type])
      : (data.nodes || []);
    const visIds = new Set(visNodes.map((n) => n.id));
    const visLinks = (data.links || []).filter(
      (l) => visIds.has(l.source) && visIds.has(l.target) && (!isEgo || state.kgShowCross || l.edge_kind !== "cross")
    );
    const lines = [
      '<?xml version="1.0" encoding="UTF-8"?>',
      '<gexf xmlns="http://www.gexf.net/1.2draft" version="1.2">',
      '  <graph defaultedgetype="undirected">',
      '    <attributes class="node">',
      '      <attribute id="0" title="node_type" type="string"/>',
      '      <attribute id="1" title="works" type="integer"/>',
      '      <attribute id="2" title="is_center" type="boolean"/>',
      '    </attributes>',
      '    <nodes>',
    ];
    visNodes.forEach((n) => {
      lines.push(
        `      <node id="${xmlEsc(n.id)}" label="${xmlEsc(n.label)}"><attvalues>` +
          `<attvalue for="0" value="${xmlEsc(n.entity_type || n.node_type || "")}"/>` +
          `<attvalue for="1" value="${Number(n.co_works ?? n.recent_works ?? n.works ?? 0)}"/>` +
          `<attvalue for="2" value="${n.is_center ? "true" : "false"}"/>` +
          `</attvalues></node>`
      );
    });
    lines.push("    </nodes>", "    <edges>");
    visLinks.forEach((l, i) => {
      lines.push(
        `      <edge id="${i}" source="${xmlEsc(l.source)}" target="${xmlEsc(l.target)}" weight="${Number(l.weight || 1)}" label="${xmlEsc(l.relation || "")}"/>`
      );
    });
    lines.push("    </edges>", "  </graph>", "</gexf>");
    kgTriggerDownload(`cn_publishing_kg_${name}.gexf`, lines.join("\n"), "application/gexf+xml;charset=utf-8");
  }

  function exportKgJson() {
    const { data, name } = getActiveKgPayload();
    if (!data) return;
    kgTriggerDownload(`cn_publishing_kg_${name}.json`, JSON.stringify(data, null, 2), "application/json;charset=utf-8");
  }

  function renderKgTrail() {
    const el = $("cn-kg-trail");
    if (!el) return;
    if (!state.kgTrail.length) {
      el.classList.add("hidden");
      return;
    }
    el.classList.remove("hidden");
    const cats = state.kgData?.categories || {};
    el.innerHTML =
      `<span class="text-stone-500 shrink-0">漫游轨迹：</span>` +
      state.kgTrail
        .map((step, idx) => {
          const isLast = idx === state.kgTrail.length - 1;
          const col = cats[step.entity_type]?.color || "#002147";
          const sep = idx > 0 ? `<span class="text-stone-300">→</span>` : "";
          return `${sep}<button type="button" data-cn-kg-trail-idx="${idx}" class="px-2 py-0.5 border ${isLast ? "border-[#002147] bg-[#eef3f8] font-semibold text-[#002147]" : "border-[#cbd5e1] bg-white text-[#374151] hover:border-[#002147]"} transition"><span class="inline-block rounded-full mr-1 align-middle" style="width:7px;height:7px;background:${col}"></span>${esc(step.label)}</button>`;
        })
        .join("") +
      (state.kgTrail.length > 1
        ? `<button type="button" id="cn-kg-trail-clear" class="ml-auto text-stone-400 hover:text-[#111827] underline">清空轨迹</button>`
        : "");
    $("cn-kg-trail-clear")?.addEventListener("click", () => {
      if (state.kgTrail.length) state.kgTrail = [state.kgTrail[state.kgTrail.length - 1]];
      renderKgTrail();
    });
  }

  function renderKgInspector(nodeId) {
    const el = $("cn-kg-inspector");
    const data = state.kgData;
    if (!el || !data) return;
    const cats = data.categories || {};
    const node = (data.nodes || []).find((n) => n.id === nodeId) || (data.nodes || [])[0];
    if (!node) {
      el.innerHTML = `<div class="text-stone-400 py-4 text-center">暂无节点详情</div>`;
      return;
    }
    state.kgSelectedNodeId = node.id;
    const cInfo = cats[node.entity_type] || { label: node.entity_type, color: "#002147" };

    if (node.is_center) {
      const c = data.center || {};
      const lbars = (data.layer_breakdown || [])
        .filter((r) => r.works > 0)
        .map(
          (r) => `<div class="space-y-0.5">
            <div class="flex items-center justify-between text-[11px]">
              <span>${layerBadge(r.layer)} ${esc(r.label)}</span>
              <span class="font-mono text-[#111827]"><b>${fmt(r.works)}</b> 篇 (${pct(r.share)})</span>
            </div>
            <div class="h-1.5 bg-stone-100 overflow-hidden"><div class="h-full" style="width:${Math.max(2, Math.round(r.share * 100))}%;background:${r.color}"></div></div>
          </div>`
        )
        .join("");

      el.innerHTML = `
        <div class="flex items-start justify-between gap-2 pb-2 border-b border-stone-100">
          <div>
            <span class="inline-block px-2 py-0.5 text-[10px] font-semibold text-white" style="background:${cInfo.color}">当前圆心 · ${esc(cInfo.label)}</span>
            <h4 class="font-editorial text-base font-bold text-[#111827] mt-1">${esc(c.label)}</h4>
            <div class="text-[11px] text-stone-500">${esc(c.subtitle || "")}</div>
          </div>
        </div>
        <div class="grid grid-cols-2 gap-2">
          <div class="bg-[#f8fafc] border border-stone-200 p-2">
            <div class="text-[10px] text-stone-500">切片关联论文</div>
            <div class="font-editorial text-lg font-bold text-[#002147]">${fmt(c.total_works)}</div>
            <div class="text-[10px] text-stone-400 font-mono">占当前切片 ${pct(c.share_of_slice)}</div>
          </div>
          <div class="bg-[#f8fafc] border border-stone-200 p-2">
            <div class="text-[10px] text-stone-500">引文解析 / 均年</div>
            <div class="font-editorial text-lg font-bold text-[#111827]">${fmt(c.parsed_citation_works)} <span class="text-xs font-normal text-stone-500">篇</span></div>
            <div class="text-[10px] text-stone-400 font-mono">均年 ${c.avg_year || "-"} · 跨环边 ${fmt(data.cross_links_count)}</div>
          </div>
        </div>
        <div class="space-y-1.5 pt-1">
          <div class="text-[11px] font-semibold text-[#374151]">四层刊群分布</div>
          ${lbars || '<div class="text-stone-400 text-[11px]">暂无分布数据</div>'}
        </div>
        <div class="pt-1 flex flex-wrap gap-2">
          <button type="button" id="cn-kg-insp-drill" class="flex-1 px-3 py-1.5 bg-[#002147] hover:bg-[#111827] text-white text-xs font-semibold transition">下钻查看全部论文 (${fmt(c.total_works)})</button>
        </div>
      `;
      $("cn-kg-insp-drill")?.addEventListener("click", () => {
        openWorksDrawer(`知识图谱圆心：${c.label}`, c.drill_params || {});
      });
      return;
    }

    // Satellite node inspector
    const neighbors = [];
    const nodeMap = new Map((data.nodes || []).map((n) => [n.id, n]));
    (data.links || []).forEach((l) => {
      if (l.edge_kind !== "cross") return;
      if (l.source === node.id && nodeMap.has(l.target)) neighbors.push({ node: nodeMap.get(l.target), rel: l.relation, w: l.weight });
      else if (l.target === node.id && nodeMap.has(l.source)) neighbors.push({ node: nodeMap.get(l.source), rel: l.relation, w: l.weight });
    });

    const meta = node.meta || {};
    const extraMetaHtml =
      node.entity_type === "cited_ref"
        ? `<div class="bg-[#f8fafc] border border-stone-200 p-2.5 space-y-1 text-[11px]">
            <div class="font-semibold text-[#111827]">${esc(meta.full_title || node.label)}</div>
            <div class="text-stone-600">作者：${esc(meta.authors || "未详")}</div>
            <div class="text-stone-600">来源：${esc(meta.journal_name || "未详")}${meta.year ? `（${meta.year}）` : ""}</div>
            <div class="text-[#002147] font-mono">在「${esc(data.center?.label)}」已解析引文中被引用 <b>${fmt(node.co_works)}</b> 篇次</div>
          </div>`
        : `<div class="grid grid-cols-2 gap-2">
            <div class="bg-[#f8fafc] border border-stone-200 p-2">
              <div class="text-[10px] text-stone-500">与圆心共现论文</div>
              <div class="font-editorial text-lg font-bold text-[#002147]">${fmt(node.co_works)}</div>
            </div>
            <div class="bg-[#f8fafc] border border-stone-200 p-2">
              <div class="text-[10px] text-stone-500">占圆心篇数比例</div>
              <div class="font-editorial text-lg font-bold text-[#111827]">${pct(node.share)}</div>
            </div>
          </div>`;

    const neighHtml = neighbors.length
      ? `<div class="space-y-1.5 pt-1">
          <div class="text-[11px] font-semibold text-[#374151]">本图谱跨环关联节点（${neighbors.length}）</div>
          <div class="flex flex-wrap gap-1.5">
            ${neighbors
              .slice(0, 8)
              .map((nb) => {
                const nCol = cats[nb.node.entity_type]?.color || "#475569";
                return `<button type="button" data-cn-kg-select="${esc(nb.node.id)}" class="px-2 py-0.5 border border-[#cbd5e1] bg-white hover:border-[#002147] text-[11px] text-[#374151] transition"><span class="inline-block rounded-full mr-1 align-middle" style="width:7px;height:7px;background:${nCol}"></span>${esc(nb.node.label)} <span class="text-stone-400 font-mono">(${nb.w})</span></button>`;
              })
              .join("")}
          </div>
        </div>`
      : "";

    el.innerHTML = `
      <div class="flex items-start justify-between gap-2 pb-2 border-b border-stone-100">
        <div>
          <span class="inline-block px-2 py-0.5 text-[10px] font-semibold text-white" style="background:${cInfo.color}">${esc(cInfo.label)}</span>
          <h4 class="font-editorial text-sm font-bold text-[#111827] mt-1">${esc(node.label)}</h4>
          <div class="text-[11px] text-stone-500">${esc(node.subtitle || "")}</div>
        </div>
        <button type="button" id="cn-kg-insp-back" class="text-[11px] text-stone-500 hover:text-[#002147] shrink-0">返回圆心</button>
      </div>
      ${extraMetaHtml}
      ${neighHtml}
      <div class="pt-1 flex flex-col gap-2">
        ${
          node.can_recenter
            ? `<button type="button" data-cn-kg-pivot="1" data-cn-kg-type="${esc(node.entity_type)}" data-cn-kg-val="${esc(node.entity_value)}" data-cn-kg-label="${esc(node.label)}" class="w-full px-3 py-1.5 bg-[#002147] hover:bg-[#111827] text-white text-xs font-semibold transition">以此节点「换心漫游」展开五维图谱 →</button>`
            : ""
        }
        <button type="button" id="cn-kg-insp-drill" class="w-full px-3 py-1.5 border border-[#002147] bg-white hover:bg-[#eef3f8] text-[#002147] text-xs font-semibold transition">${
          node.entity_type === "cited_ref" ? "在检索库中查找该文献题录" : `下钻查看交集论文（${esc(data.center?.label)} ∩ ${esc(node.label)}）`
        }</button>
      </div>
    `;
    $("cn-kg-insp-back")?.addEventListener("click", () => renderKgInspector(data.center?.id));
    $("cn-kg-insp-drill")?.addEventListener("click", () => {
      if (node.entity_type === "cited_ref") {
        jumpToSearch({ q: meta.full_title || node.label, rel: "all_research" });
      } else {
        openWorksDrawer(`交集下钻：${data.center?.label} ∩ ${node.label}`, node.drill_params || {});
      }
    });
    el.querySelectorAll("[data-cn-kg-select]").forEach((btn) => {
      btn.addEventListener("click", () => renderKgInspector(btn.dataset.cnKgSelect));
    });
  }

  function renderKgChart() {
    const data = state.kgData;
    if (!data) return;
    const allNodes = data.nodes || [];
    const allLinks = data.links || [];
    const cats = data.categories || {};

    const visNodes = allNodes.filter((n) => n.is_center || !state.kgHiddenDims[n.entity_type]);
    const visIds = new Set(visNodes.map((n) => n.id));
    const visLinks = allLinks.filter(
      (l) => visIds.has(l.source) && visIds.has(l.target) && (state.kgShowCross || l.edge_kind !== "cross")
    );

    if ($("cn-kg-edge-stat")) {
      const pCnt = visLinks.filter((l) => l.edge_kind !== "cross").length;
      const cCnt = visLinks.filter((l) => l.edge_kind === "cross").length;
      $("cn-kg-edge-stat").textContent = `节点 ${visNodes.length} · 主关联 ${pCnt} · 跨环边 ${cCnt}`;
    }

    if (visNodes.length <= 1) {
      emptyChart("cn-kg-chart", "当前圆心在所选语料与年份范围内暂无关联节点，请尝试放宽时间窗或切换其他热点概念。");
      return;
    }

    const catList = KG_DIM_ORDER.map((k) => ({
      name: cats[k]?.short || k,
      itemStyle: { color: cats[k]?.color || "#475569" },
    }));
    const catIdx = Object.fromEntries(KG_DIM_ORDER.map((k, i) => [k, i]));

    const satMax = Math.max(1, ...visNodes.filter((n) => !n.is_center).map((n) => Number(n.co_works || 1)));
    const edgeMax = Math.max(1, ...visLinks.map((l) => Number(l.weight || 1)));

    // Compute clean radial coordinates when layout === "radial"
    const coords = {};
    const labelPos = {};
    if (state.kgLayout === "radial") {
      coords[data.center.id] = [0, 0];
      const byDim = {};
      KG_DIM_ORDER.forEach((d) => { byDim[d] = []; });
      visNodes.forEach((n) => {
        if (!n.is_center && byDim[n.entity_type]) byDim[n.entity_type].push(n);
      });
      const activeDims = KG_DIM_ORDER.filter((d) => byDim[d].length > 0);
      const totalWeight = activeDims.reduce((acc, d) => acc + byDim[d].length + 1.4, 0) || 1;
      let cursor = -Math.PI / 2;
      activeDims.forEach((dim) => {
        const arr = byDim[dim];
        const span = ((arr.length + 1.4) / totalWeight) * Math.PI * 2;
        const pad = span * 0.14;
        const innerSpan = Math.max(0.08, span - pad * 2);
        arr.forEach((n, idx) => {
          const frac = arr.length === 1 ? 0.5 : idx / (arr.length - 1);
          const theta = cursor + pad + frac * innerSpan;
          const r = dim === "cited_ref" ? 268 : 252;
          coords[n.id] = [Math.round(Math.cos(theta) * r), Math.round(Math.sin(theta) * r)];
          labelPos[n.id] = Math.cos(theta) >= -0.05 ? "right" : "left";
        });
        cursor += span;
      });
    }

    const eNodes = visNodes.map((n) => {
      const col = cats[n.entity_type]?.color || "#002147";
      const isCenter = Boolean(n.is_center);
      const sz = isCenter ? 52 : 16 + Math.round(22 * Math.sqrt(Number(n.co_works || 1) / satMax));
      const baseNode = {
        id: n.id,
        name: n.label,
        category: catIdx[n.entity_type] ?? 0,
        symbol: isCenter ? "circle" : (KG_SYMBOLS[n.entity_type] || "circle"),
        symbolSize: sz,
        value: n.co_works,
        itemStyle: {
          color: col,
          borderColor: isCenter ? "#fbbf24" : "#ffffff",
          borderWidth: isCenter ? 3.5 : 1.5,
          shadowBlur: isCenter ? 14 : 4,
          shadowColor: isCenter ? "rgba(0,33,71,0.35)" : "rgba(15,23,42,0.12)",
        },
        label: {
          show: true,
          position: isCenter ? "bottom" : (labelPos[n.id] || "right"),
          distance: isCenter ? 8 : 6,
          fontSize: isCenter ? 13 : 11,
          fontWeight: isCenter ? "bold" : "normal",
          color: isCenter ? "#002147" : "#1f2937",
          backgroundColor: isCenter ? "rgba(255,255,255,0.92)" : "rgba(255,255,255,0.72)",
          padding: isCenter ? [2, 6] : [1, 3],
          formatter: (p) => {
            const txt = String(p.name || "");
            if (isCenter) return txt;
            return txt.length > 13 ? `${txt.slice(0, 12)}…` : txt;
          },
        },
        _raw: n,
      };
      if (state.kgLayout === "radial" && coords[n.id]) {
        baseNode.x = coords[n.id][0];
        baseNode.y = coords[n.id][1];
      }
      return baseNode;
    });

    const eLinks = visLinks.map((l) => {
      const isCross = l.edge_kind === "cross";
      return {
        source: l.source,
        target: l.target,
        value: l.weight,
        relation: l.relation,
        edge_kind: l.edge_kind,
        lineStyle: {
          width: isCross ? 1.15 : Math.max(1.2, 1.2 + 3.8 * Math.sqrt(Number(l.weight || 1) / edgeMax)),
          type: isCross ? "dashed" : "solid",
          curveness: isCross ? 0.22 : 0.08,
          opacity: isCross ? 0.42 : 0.62,
          color: isCross ? "#94a3b8" : "#64748b",
        },
      };
    });

    const inst = mountChart(
      "cn-kg-chart",
      {
        tooltip: {
          trigger: "item",
          formatter: (p) => {
            if (p.dataType === "edge") {
              const d = p.data || {};
              return `<b>${esc(d.relation || "关联")}</b><br/>共现频次：<b>${fmt(d.value)}</b> 篇`;
            }
            const raw = p.data?._raw || {};
            const cl = cats[raw.entity_type]?.label || raw.entity_type;
            if (raw.is_center) {
              return `<b>${esc(raw.label)}</b>（${esc(cl)}）<br/>切片论文总数：<b>${fmt(raw.co_works)}</b> 篇`;
            }
            return `<b>${esc(raw.label)}</b>（${esc(cl)}）<br/>与圆心共现：<b>${fmt(raw.co_works)}</b> 篇 (${pct(raw.share)})<br/><span style="color:#64748b;font-size:11px">${raw.can_recenter ? "单击看详情 · 双击「换心漫游」" : "单击查看引文详情"}</span>`;
          },
        },
        series: [
          {
            type: "graph",
            layout: state.kgLayout === "radial" ? "none" : "force",
            left: "19%",
            right: "19%",
            top: "10%",
            bottom: "10%",
            roam: true,
            draggable: true,
            labelLayout: { moveOverlap: "shiftY", hideOverlap: true },
            categories: catList,
            force: { repulsion: 460, edgeLength: [105, 225], gravity: 0.08 },
            emphasis: {
              focus: "adjacency",
              lineStyle: { width: 3.2, opacity: 0.95 },
            },
            data: eNodes,
            links: eLinks,
          },
        ],
      },
      (p) => {
        if (p.dataType === "node" && p.data?._raw) {
          renderKgInspector(p.data._raw.id);
        }
      }
    );

    if (inst) {
      inst.on("dblclick", (p) => {
        const raw = p?.data?._raw;
        if (p.dataType === "node" && raw && raw.can_recenter) {
          pivotKg(raw.entity_type, raw.entity_value, raw.label);
        }
      });
    }
    renderKgMobileList();
    syncKgViewModeUI();
  }

  function renderKgMobileList() {
    const box = $("cn-kg-mobile-list");
    const data = state.kgData;
    if (!box || !data) return;
    const cats = data.categories || {};
    const allNodes = (data.nodes || []).filter((n) => !n.is_center && !state.kgHiddenDims[n.entity_type]);
    const sections = KG_DIM_ORDER.map((dim) => {
      const items = allNodes.filter((n) => n.entity_type === dim).sort((a, b) => Number(b.co_works || 0) - Number(a.co_works || 0));
      if (!items.length) return "";
      const info = cats[dim] || { label: dim, color: "#475569" };
      return `<div class="border border-[#cbd5e1] bg-[#f8fafc] p-2.5 space-y-1.5">
        <div class="flex items-center justify-between text-[11px] font-semibold" style="color:${info.color}">
          <span>${esc(info.label)}</span>
          <span class="font-mono text-stone-500">${items.length} 项</span>
        </div>
        <div class="divide-y divide-stone-200">${items
          .map(
            (n) => `<div class="py-1.5 flex items-center justify-between gap-2">
              <div class="min-w-0">
                <div class="font-medium text-[#111827] truncate">${esc(n.label)}</div>
                <div class="text-[10px] text-stone-500">共现 ${fmt(n.co_works)} 篇（${pct(n.share)}）</div>
              </div>
              <div class="flex items-center gap-1 shrink-0 text-[10px]">
                ${n.can_recenter ? `<button type="button" data-cn-kg-pivot="1" data-cn-kg-type="${esc(n.entity_type)}" data-cn-kg-val="${esc(n.entity_value)}" data-cn-kg-label="${esc(n.label)}" class="px-2 py-0.5 bg-[#002147] text-white">换心</button>` : ""}
                <button type="button" data-cn-kg-list-drill="${esc(n.id)}" class="px-2 py-0.5 border border-[#002147] bg-white text-[#002147]">论文</button>
              </div>
            </div>`
          )
          .join("")}</div>
      </div>`;
    }).filter(Boolean).join("");
    box.innerHTML = sections || `<div class="py-6 text-center text-stone-400">当前筛选条件下暂无关联节点。</div>`;
    box.querySelectorAll("[data-cn-kg-list-drill]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const hit = (data.nodes || []).find((n) => n.id === btn.dataset.cnKgListDrill);
        if (!hit) return;
        if (hit.entity_type === "cited_ref") {
          jumpToSearch({ q: hit.meta?.full_title || hit.label, rel: "all_research" });
        } else {
          openWorksDrawer(`交集下钻：${data.center?.label} ∩ ${hit.label}`, hit.drill_params || {});
        }
      });
    });
  }

  function syncKgViewModeUI() {
    const isList = state.kgViewMode === "list";
    document.querySelectorAll(".cn-kg-viewmode-btn").forEach((b) => {
      const on = b.dataset.cnKgViewmode === state.kgViewMode;
      b.classList.toggle("bg-[#002147]", on);
      b.classList.toggle("text-white", on);
      b.classList.toggle("text-[#374151]", !on);
      b.classList.toggle("hover:bg-white", !on);
    });
    $("cn-kg-mobile-list")?.classList.toggle("hidden", !isList);
    $("cn-kg-chart")?.classList.toggle("hidden", isList);
    if (!isList && state.charts["cn-kg-chart"]) {
      setTimeout(() => { try { state.charts["cn-kg-chart"]?.resize(); } catch (_) {} }, 60);
    }
  }

  function toggleCardFullscreen(cardId, btnId, chartDomId) {
    const card = $(cardId);
    const btn = $(btnId);
    if (!card) return;
    const isPseudo = card.dataset.pseudoFs === "1";
    const isNative = document.fullscreenElement === card;
    const applyPseudo = (enable) => {
      card.dataset.pseudoFs = enable ? "1" : "0";
      if (enable) {
        card.dataset.prevStyle = card.getAttribute("style") || "";
        card.setAttribute("style", "position:fixed;inset:0;z-index:80;background:#ffffff;padding:16px;overflow-y:auto;width:100vw;height:100vh;max-width:none;margin:0;");
        document.body.style.overflow = "hidden";
      } else {
        card.setAttribute("style", card.dataset.prevStyle || "");
        document.body.style.overflow = "";
      }
      if (btn) btn.textContent = enable ? "退出全屏" : "全屏查看";
      setTimeout(() => { try { if (chartDomId) state.charts[chartDomId]?.resize(); } catch (_) {} }, 120);
    };
    if (isNative) {
      document.exitFullscreen?.();
      return;
    }
    if (isPseudo) {
      applyPseudo(false);
      return;
    }
    if (typeof card.requestFullscreen === "function" && !/iPhone|iPad|iPod/i.test(navigator.userAgent)) {
      card.requestFullscreen().then(() => {
        if (btn) btn.textContent = "退出全屏";
        setTimeout(() => { try { if (chartDomId) state.charts[chartDomId]?.resize(); } catch (_) {} }, 120);
      }).catch(() => applyPseudo(true));
    } else {
      applyPseudo(true);
    }
  }

  function pivotKg(entityType, entityValue, displayLabel, fromTrailIdx = null) {
    state.kgType = entityType || "concept";
    state.kgValue = entityValue || "AIGC";
    if ($("cn-kg-input")) $("cn-kg-input").value = "";
    $("cn-kg-suggest-list")?.classList.add("hidden");

    if (fromTrailIdx !== null && fromTrailIdx >= 0 && fromTrailIdx < state.kgTrail.length) {
      state.kgTrail = state.kgTrail.slice(0, fromTrailIdx + 1);
    } else {
      const last = state.kgTrail[state.kgTrail.length - 1];
      if (!last || last.entity_type !== state.kgType || last.entity_value !== state.kgValue) {
        state.kgTrail.push({ entity_type: state.kgType, entity_value: state.kgValue, label: displayLabel || state.kgValue });
        if (state.kgTrail.length > 8) state.kgTrail = state.kgTrail.slice(-8);
      }
    }
    saveCnState();
    loadKg();
  }

  function renderKgEgoWorks() {
    const data = state.kgData;
    const box = $("cn-kg-works-list");
    if (!box || !data) return;
    const isRecent = state.kgWorkTab !== "cited";
    const sw = isRecent
      ? (data.recent_hot_works?.length ? data.recent_hot_works : (data.sample_works || []))
      : (data.sample_works || []);
    box.innerHTML = sw.length
      ? sw
          .map(
            (w) => `<div class="py-2 space-y-0.5">
              <button type="button" data-cn-example="${esc(w.title)}" class="text-left font-medium text-[#002147] hover:underline leading-snug">${esc(w.title)}</button>
              <div class="text-[10px] text-stone-500">${layerBadge(w.layer)} 《${esc(w.journal_name)}》（${w.pub_year || "-"}）· ${esc((w.authors || []).join("；") || "作者未详")}${w.downloads ? ` · 载 ${fmt(w.downloads)}` : ""}${w.citations ? ` · 引 ${fmt(w.citations)}` : ""}</div>
            </div>`
          )
          .join("")
      : `<div class="py-4 text-center text-stone-400">当前筛选条件下暂无代表文献</div>`;
  }

  function setKgMode(mode, shouldLoad = true) {
    const valid = ["ego", "hotspots", "institution", "publishing", "method"];
    const nextMode = valid.includes(mode) ? mode : "ego";
    if (state.kgMode && state.kgMode !== nextMode) {
      disposeAllCharts();
    }
    state.kgMode = nextMode;
    document.querySelectorAll(".cn-kg-mode-btn").forEach((b) => {
      const on = b.dataset.cnKgMode === state.kgMode;
      b.classList.toggle("bg-[#002147]", on);
      b.classList.toggle("text-white", on);
      b.classList.toggle("border-[#002147]", on);
      b.classList.toggle("font-semibold", on);
      b.classList.toggle("bg-white", !on);
      b.classList.toggle("text-[#374151]", !on);
      b.classList.toggle("border-[#cbd5e1]", !on);
    });
    document.querySelectorAll(".cn-kg-panel").forEach((p) => {
      p.classList.toggle("hidden", p.id !== `cn-kg-panel-${state.kgMode}`);
    });
    saveCnState();
    if (shouldLoad) loadKg();
  }

  function kgTrunc(s, n = 13) {
    const t = String(s || "");
    return t.length > n ? `${t.slice(0, n - 1)}…` : t;
  }

  function kgMountLayeredColumns(domId, cols, links, opts = {}) {
    const el = $(domId);
    if (el && opts.heightPx) {
      disposeChart(domId);
      el.style.height = `${opts.heightPx}px`;
    }
    const nodes = [];
    const colXs = cols.length === 3 ? [0, 50, 100] : [0, 100];
    const maxColLen = Math.max(1, ...cols.map((c) => (c.items || []).length));
    const compact = maxColLen > 24;
    cols.forEach((col, cIdx) => {
      const arr = col.items || [];
      const step = arr.length > 1 ? 100 / (arr.length - 1) : 0;
      const maxW = Math.max(1, ...arr.map((it) => Number(it.works || it.recent_works || 1)));
      const minSym = col.minSym ?? (compact && cIdx === 0 ? 7 : 11);
      const maxSym = col.maxSym ?? (compact && cIdx === 0 ? 15 : 22);
      arr.forEach((it, idx) => {
        const y = arr.length === 1 ? 50 : Number((idx * step).toFixed(3));
        const sz = minSym + Math.round((maxSym - minSym) * Math.sqrt(Number(it.works || it.recent_works || 1) / maxW));
        const pos = cIdx === 0 ? "left" : (cIdx === cols.length - 1 ? "right" : "top");
        nodes.push({
          id: it.id,
          name: it.label,
          value: [colXs[cIdx], y, it.works || it.recent_works || 1],
          symbol: col.symbol || "circle",
          symbolSize: sz,
          itemStyle: { color: it.color || col.color || "#002147", borderColor: "#ffffff", borderWidth: compact && cIdx === 0 ? 1 : 1.5 },
          label: {
            show: true,
            position: pos,
            distance: compact && cIdx === 0 ? 5 : 6,
            fontSize: col.fontSize || (compact && cIdx === 0 ? 10 : 11),
            color: "#1f2937",
            backgroundColor: "rgba(255,255,255,0.84)",
            padding: [0, 2],
            formatter: () => kgTrunc(it.label, col.maxChars || 13),
          },
          _raw: it,
        });
      });
    });
    const maxEdge = Math.max(1, ...links.map((l) => Number(l.weight || 1)));
    const eLinks = links.map((l) => ({
      source: l.source,
      target: l.target,
      value: l.weight,
      relation: l.relation,
      lineStyle: {
        width: l.edge_kind === "cross" ? 1 : Math.max(0.8, 0.7 + (compact ? 2.6 : 3.8) * Math.sqrt(Number(l.weight || 1) / maxEdge)),
        type: l.edge_kind === "cross" ? "dashed" : "solid",
        curveness: l.edge_kind === "cross" ? 0.25 : 0.12,
        opacity: l.edge_kind === "cross" ? 0.34 : (compact ? 0.32 : 0.54),
        color: l.edge_kind === "cross" ? "#94a3b8" : "#64748b",
      },
    }));
    const topPad = opts.top || (opts.heightPx > 700 ? 22 : 34);
    const botPad = opts.bottom || (opts.heightPx > 700 ? 22 : 34);
    const inst = mountChart(
      domId,
      {
        tooltip: {
          trigger: "item",
          formatter: (p) => {
            if (p.dataType === "edge") return `<b>${esc(p.data.relation || "关联")}</b><br/>权重：<b>${fmt(p.data.value)}</b>`;
            const raw = p.data?._raw || {};
            return opts.tooltipFn ? opts.tooltipFn(raw) : `<b>${esc(raw.label)}</b><br/>篇数：<b>${fmt(raw.works || raw.recent_works || 0)}</b>`;
          },
        },
        grid: {
          left: opts.left || "18%",
          right: opts.right || "18%",
          top: topPad,
          bottom: botPad,
          containLabel: false,
        },
        xAxis: { type: "value", min: 0, max: 100, show: false },
        yAxis: { type: "value", min: 0, max: 100, inverse: true, show: false },
        series: [
          {
            type: "graph",
            coordinateSystem: "cartesian2d",
            layout: "none",
            roam: false,
            emphasis: { focus: "adjacency", lineStyle: { width: 3, opacity: 0.95 } },
            data: nodes,
            links: eLinks,
          },
        ],
      },
      (p) => {
        if (p.dataType === "node" && p.data?._raw && opts.onSelect) opts.onSelect(p.data._raw);
      }
    );
    if (inst && opts.heightPx) {
      requestAnimationFrame(() => { try { inst.resize(); } catch (_) {} });
    }
    if (inst && opts.onPivot) {
      inst.on("dblclick", (p) => {
        const raw = p?.data?._raw;
        if (p.dataType === "node" && raw?.pivot) opts.onPivot(raw.pivot);
      });
    }
    return inst;
  }

  function kgRenderSubInspector(boxId, node, opts = {}) {
    const box = $(boxId);
    if (!box) return;
    if (!node) {
      box.innerHTML = `<div class="text-stone-400 py-4 text-center">点击左侧图谱节点查看详情</div>`;
      return;
    }
    const metaRows = (opts.rows || [])
      .map(
        ([lbl, val]) => `<div class="bg-[#f8fafc] border border-stone-200 p-2">
          <div class="text-[10px] text-stone-500">${esc(lbl)}</div>
          <div class="font-mono text-sm font-bold text-[#111827] mt-0.5">${val}</div>
        </div>`
      )
      .join("");
    box.innerHTML = `
      <div class="pb-2 border-b border-stone-200">
        <span class="inline-block px-2 py-0.5 text-[10px] font-semibold text-white" style="background:${node.color || "#002147"}">${esc(opts.badge || "节点")}</span>
        <h4 class="font-editorial text-sm font-bold text-[#111827] mt-1">${esc(node.label)}</h4>
        ${opts.subtitle ? `<div class="text-[11px] text-stone-500 mt-0.5">${esc(opts.subtitle)}</div>` : ""}
      </div>
      ${metaRows ? `<div class="grid grid-cols-2 gap-2">${metaRows}</div>` : ""}
      ${opts.extraHtml || ""}
      <div class="pt-1 flex flex-col gap-1.5">
        ${node.drill_params ? `<button type="button" data-kg-sub-drill="1" class="w-full px-3 py-1.5 bg-[#002147] hover:bg-[#111827] text-white text-xs font-semibold transition">下钻查看关联论文</button>` : ""}
        ${node.pivot ? `<button type="button" data-kg-sub-pivot="1" class="w-full px-3 py-1.5 border border-[#002147] bg-white hover:bg-stone-50 text-[#002147] text-xs font-semibold transition">以此节点「换心漫游」五维图谱 →</button>` : ""}
      </div>
    `;
    box.querySelector("[data-kg-sub-drill]")?.addEventListener("click", () => {
      openWorksDrawer(`${opts.badge || "图谱节点"}：${node.label}`, node.drill_params);
    });
    box.querySelector("[data-kg-sub-pivot]")?.addEventListener("click", () => {
      setKgMode("ego", false);
      pivotKg(node.pivot.entity_type, node.pivot.entity_value, node.pivot.label);
    });
  }

  function renderKgHotWorks() {
    const data = state.kgHotData;
    const box = $("cn-kg-hot-works");
    if (!box || !data) return;
    const list = state.kgHotList === "downloads" ? (data.recent_works_downloads || []) : (data.recent_works_latest || []);
    box.innerHTML = list.length
      ? list
          .map(
            (w) => `<div class="py-2 space-y-0.5">
              <button type="button" data-cn-example="${esc(w.title)}" class="text-left font-medium text-[#002147] hover:underline leading-snug">${esc(w.title)}</button>
              <div class="text-[10px] text-stone-500">${layerBadge(w.layer)} 《${esc(w.journal_name)}》（${w.pub_year || "-"}${w.issue ? `(${esc(w.issue)})` : ""}）${w.downloads ? ` · 载 ${fmt(w.downloads)}` : ""}${w.citations ? ` · 引 ${fmt(w.citations)}` : ""}</div>
            </div>`
          )
          .join("")
      : `<div class="py-4 text-center text-stone-400">当前近期窗口暂无匹配文献</div>`;
  }

  async function loadKgHotspots() {
    return runViewLoad("kg", async ({ signal, isStale }) => {
      const data = await api(`/api/cn-frontier/kg/hotspots?${params({ recent_years: state.kgHotWin, max_nodes: state.kgHotCap })}`, { signal });
      if (isStale()) return;
      state.kgHotData = data;
      const win = data.window || {};
      const cov = data.coverage || {};
      if ($("cn-kg-hot-banner")) {
        $("cn-kg-hot-banner").innerHTML =
          `<b>热点口径：</b>近期窗口 <b>${win.recent_start}–${win.recent_end}</b>（共 <b>${fmt(win.recent_total)}</b> 篇，覆盖 <b>${fmt(cov.recent_journals)}</b> 刊；含详情题录 ${fmt(cov.recent_full_meta)} 篇、目录补采 ${fmt(cov.recent_toc_catalog)} 篇）` +
          (win.base_years > 0 ? `，对比基期 <b>${win.base_start}–${win.base_end}</b>（${fmt(win.base_total)} 篇）计算年均增速。` : "（当前时间窗较短，按绝对发文量展示）。") +
          ` 近期有被引论文仅 ${fmt(cov.cit_nonzero)} 篇，故按发文动量与下载呈现热点。`;
      }
      if ($("cn-kg-hot-rank-sub")) $("cn-kg-hot-rank-sub").textContent = `${win.recent_start}–${win.recent_end}`;
      const stMeta = data.statuses || {};
      if ($("cn-kg-hot-legend")) {
        $("cn-kg-hot-legend").innerHTML = Object.entries(stMeta)
          .map(([, v]) => `<span class="inline-flex items-center px-2 py-0.5 border border-[#cbd5e1] bg-white"><span class="inline-block rounded-full mr-1.5" style="width:8px;height:8px;background:${v.color}"></span>${esc(v.label)}</span>`)
          .join("");
      }
      const rank = data.surging_ranking || [];
      if ($("cn-kg-hot-ranking")) {
        $("cn-kg-hot-ranking").innerHTML = rank.length
          ? rank
              .map(
                (r, i) => `<button type="button" data-kg-hot-pick="${esc(r.id)}" class="w-full py-2 text-left hover:bg-stone-50 flex items-center justify-between gap-2">
                  <span class="min-w-0 truncate text-[#111827]"><span class="font-mono text-stone-400 mr-1.5">${i + 1}.</span><span class="inline-block rounded-full mr-1 align-middle" style="width:7px;height:7px;background:${r.color}"></span>${esc(r.label)}</span>
                  <span class="font-mono text-[10px] shrink-0" style="color:${r.color};">${r.status === "emerging" ? "新涌现" : signedPct(r.growth_rate)} · ${fmt(r.recent_works)}篇</span>
                </button>`
              )
              .join("")
          : `<div class="py-4 text-center text-stone-400">暂无升温热点</div>`;
      }
      const selectHot = (node) => {
        kgRenderSubInspector("cn-kg-hot-inspector", node, {
          badge: `${node.status_label} · ${node.node_type === "topic" ? "细分议题" : (node.node_type === "concept" ? "本土概念" : "高频新词")}`,
          subtitle: `对比基期 ${win.base_years > 0 ? `${win.base_start}–${win.base_end}` : "无"}`,
          rows: [
            [`${win.recent_start}–${win.recent_end} 篇数`, `${fmt(node.recent_works)} 篇`],
            ["年均增速", node.status === "emerging" ? "新涌现" : (win.base_years > 0 ? signedPct(node.growth_rate) : "—")],
            ["基期篇数", `${fmt(node.base_works)} 篇`],
            ["近期占比", pct(node.share)],
          ],
        });
      };
      $("cn-kg-hot-ranking")?.querySelectorAll("[data-kg-hot-pick]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const hit = (data.nodes || []).find((x) => x.id === btn.dataset.kgHotPick) || rank.find((x) => x.id === btn.dataset.kgHotPick);
          if (hit) selectHot(hit);
        });
      });
      if ((data.nodes || []).length) selectHot(rank[0] || data.nodes[0]);
      renderKgHotWorks();

      await ensureEcharts();
      if (isStale()) return;

      const nodes = data.nodes || [];
      const links = data.links || [];
      if ($("cn-kg-hot-stat")) $("cn-kg-hot-stat").textContent = `热点节点 ${nodes.length} · 共现连边 ${links.length}`;
      if (!nodes.length) {
        emptyChart("cn-kg-hot-chart", "当前时间窗暂无足够热点数据。");
      } else {
        const maxW = Math.max(1, ...nodes.map((n) => Number(n.recent_works || 1)));
        const maxE = Math.max(1, ...links.map((l) => Number(l.weight || 1)));
        const inst = mountChart(
          "cn-kg-hot-chart",
          {
            tooltip: {
              trigger: "item",
              formatter: (p) => {
                if (p.dataType === "edge") return `<b>${esc(p.data.relation || "共现")}</b><br/>近期同篇：<b>${fmt(p.data.value)}</b> 篇`;
                const r = p.data?._raw || {};
                return `<b>${esc(r.label)}</b>（${esc(r.status_label)}）<br/>近期：<b>${fmt(r.recent_works)}</b> 篇 · 基期：${fmt(r.base_works)} 篇<br/>年均增速：<b>${r.status === "emerging" ? "新涌现" : (win.base_years > 0 ? signedPct(r.growth_rate) : "—")}</b>`;
              },
            },
            series: [
              {
                type: "graph",
                layout: "force",
                roam: true,
                draggable: true,
                labelLayout: { moveOverlap: "shiftY" },
                force: { repulsion: 420, edgeLength: [85, 190], gravity: 0.1 },
                emphasis: { focus: "adjacency", lineStyle: { width: 3.2, opacity: 0.95 } },
                data: nodes.map((n) => ({
                  id: n.id,
                  name: n.label,
                  symbol: n.node_type === "topic" ? "circle" : (n.node_type === "concept" ? "roundRect" : "diamond"),
                  symbolSize: 18 + Math.round(30 * Math.sqrt(Number(n.recent_works || 1) / maxW)),
                  value: n.recent_works,
                  itemStyle: { color: n.color, borderColor: "#ffffff", borderWidth: 1.5 },
                  label: {
                    show: true,
                    position: "right",
                    fontSize: 11,
                    color: "#111827",
                    backgroundColor: "rgba(255,255,255,0.75)",
                    padding: [1, 3],
                    formatter: () => kgTrunc(n.label, 12),
                  },
                  _raw: n,
                })),
                links: links.map((l) => ({
                  source: l.source,
                  target: l.target,
                  value: l.weight,
                  relation: l.relation,
                  lineStyle: { width: Math.max(1, 0.8 + 3.6 * Math.sqrt(Number(l.weight || 1) / maxE)), color: "#94a3b8", opacity: 0.55, curveness: 0.14 },
                })),
              },
            ],
          },
          (p) => { if (p.dataType === "node" && p.data?._raw) selectHot(p.data._raw); }
        );
        if (inst) {
          inst.on("dblclick", (p) => {
            const raw = p?.data?._raw;
            if (p.dataType === "node" && raw?.pivot) {
              setKgMode("ego", false);
              pivotKg(raw.pivot.entity_type, raw.pivot.entity_value, raw.pivot.label);
            }
          });
        }
      }

      const evo = data.annual_evolution || { years: [], series: [] };
      if (!evo.years.length || !evo.series.length) {
        emptyChart("cn-kg-hot-trend-chart");
      } else {
        mountChart("cn-kg-hot-trend-chart", {
          tooltip: {
            trigger: "axis",
            formatter: (arr) =>
              `<b>${arr[0].axisValue} 年</b><br/>` +
              arr.map((it) => `${it.marker}${esc(it.seriesName)}：<b>${it.value}%</b>`).join("<br/>"),
          },
          legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
          grid: { left: 48, right: 20, top: 50, bottom: 26 },
          xAxis: { type: "category", data: evo.years },
          yAxis: { type: "value", name: "占比 (%)", nameGap: 10 },
          series: evo.series.map((s) => ({
            name: s.name,
            type: "line",
            smooth: true,
            symbolSize: 5,
            data: s.data.map((v) => Number((v * 100).toFixed(2))),
          })),
        });
      }
    });
  }

  function renderKgInstRanking(selectInst) {
    const data = state.kgInstData;
    const box = $("cn-kg-inst-ranking");
    if (!box || !data) return;
    const tc = data.type_colors || {};
    const ranking = data.ranking || [];
    const kw = (state.kgInstRankFilter || "").trim().toLowerCase();
    const filtered = kw
      ? ranking.filter((r) => (r.institution || "").toLowerCase().includes(kw) || (r.province || "").toLowerCase().includes(kw) || (r.top_topic_name || "").toLowerCase().includes(kw))
      : ranking;
    box.innerHTML = filtered.length
      ? filtered
          .map(
            (r) => {
              const rankIdx = r.rank || (ranking.indexOf(r) + 1);
              return `<button type="button" data-kg-inst-pick="${esc(r.institution)}" class="w-full py-1.5 text-left hover:bg-stone-50 flex items-start justify-between gap-2">
                <div class="min-w-0">
                  <div class="truncate font-medium text-[#111827]"><span class="font-mono text-stone-400 mr-1">${rankIdx}.</span>${esc(r.institution)}</div>
                  <div class="text-[10px] text-stone-500 truncate">${esc(r.province || "未知")} · ${esc(r.inst_type_label)}${r.top_topic_name ? ` · ${esc(r.top_topic_name)}` : ""}</div>
                </div>
                <span class="font-mono text-[11px] font-semibold text-[#002147] shrink-0">${fmt(r.works)}</span>
              </button>`;
            }
          )
          .join("")
      : `<div class="py-4 text-center text-stone-400">${kw ? "榜单中未匹配到该关键词，可到「综合漫游」按名检索" : "暂无有效机构数据"}</div>`;
    box.querySelectorAll("[data-kg-inst-pick]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const hit = (data.nodes || []).find((x) => x.label === btn.dataset.kgInstPick);
        if (hit && selectInst) selectInst(hit);
        else if (selectInst) {
          const rk = ranking.find((x) => x.institution === btn.dataset.kgInstPick);
          if (rk) selectInst({ label: rk.institution, node_type: "institution", inst_type_label: rk.inst_type_label, province: rk.province, works: rk.works, recent_works: rk.recent_works, collab_peers: rk.collab_peers, top_topic: rk.top_topic_name, color: tc[rk.inst_type] || "#1d4ed8", drill_params: { institution: rk.drill_name || rk.institution, affiliation_type: state.kgInstType }, pivot: { entity_type: "institution", entity_value: rk.drill_name || rk.institution, label: rk.institution } });
        }
      });
    });
  }

  let _instSelectFn = null;

  function renderInstSecondaryCharts(data) {
    const provs = data.province_top || [];
    if (!provs.length) emptyChart("cn-kg-inst-prov-chart");
    else {
      mountChart("cn-kg-inst-prov-chart", {
        tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
        grid: { left: 56, right: 20, top: 14, bottom: 24 },
        xAxis: { type: "value", name: "篇数" },
        yAxis: { type: "category", inverse: true, data: provs.map((x) => x.province), axisLabel: { fontSize: 11 } },
        series: [{ type: "bar", itemStyle: { color: "#1d4ed8" }, data: provs.map((x) => x.works) }],
      });
    }
    const types = data.type_breakdown || [];
    if (!types.length) emptyChart("cn-kg-inst-type-chart");
    else {
      mountChart("cn-kg-inst-type-chart", {
        tooltip: { trigger: "item", formatter: (p) => `<b>${esc(p.name)}</b><br/>${fmt(p.value)} 篇（${p.percent}%）` },
        series: [
          {
            type: "pie",
            radius: ["42%", "70%"],
            label: { fontSize: 11, formatter: "{b}: {d}%" },
            data: types.map((t) => ({ name: t.label, value: t.works, itemStyle: { color: t.color } })),
          },
        ],
      });
    }
  }

  async function loadKgInstitutions() {
    return runViewLoad("kg", async ({ signal, isStale }) => {
      const isAllPaged = state.kgInstCap === "all";
      const limit = isAllPaged ? 50 : Number(state.kgInstCap || 50);
      const offset = isAllPaged ? Number(state.kgInstOffset || 0) : 0;
      const p = params({ sub_mode: state.kgInstMode, inst_type: state.kgInstType, max_insts: limit, offset });
      const data = await api(`/api/cn-frontier/kg/institutions?${p}`, { signal });
      if (isStale()) return;
      state.kgInstData = data;
      const cov = data.coverage || {};
      const matchTot = Number(cov.total_matching_insts || 0);
      const shownCnt = Number(cov.shown_insts || 0);
      const effOff = Number(cov.offset || 0);
      const mergedCnt = Number(cov.merged_variants || 0);
      const unitLbl = state.kgInstType === "university" ? "所高校" : "家机构";
      const rangeTxt = isAllPaged && matchTot
        ? `第 <b>${fmt(effOff + 1)}–${fmt(Math.min(effOff + shownCnt, matchTot))}</b> / 共 <b>${fmt(matchTot)}</b> ${unitLbl}`
        : `<b>Top ${fmt(shownCnt)}</b> / 共 <b>${fmt(matchTot)}</b> ${unitLbl}`;

      if ($("cn-kg-inst-banner")) {
        $("cn-kg-inst-banner").innerHTML =
          `<b>机构元数据口径：</b>当前切片共有 <b>${fmt(cov.inst_covered)} / ${fmt(cov.total_works)}</b> 篇（<b>${pct(cov.inst_rate)}</b>）含规范署名机构；` +
          `当前展示 ${rangeTxt}${mergedCnt ? `（已自动归并 ${fmt(mergedCnt)} 条编号/异常前缀变体）` : ""}。`;
      }
      if ($("cn-kg-inst-rank-title")) {
        const prefix = state.kgInstType === "university" ? "核心高校榜" : "核心机构榜";
        $("cn-kg-inst-rank-title").textContent = isAllPaged ? `${prefix}（#${effOff + 1}–${effOff + (data.ranking || []).length}）` : `${prefix} Top ${(data.ranking || []).length}`;
      }
      if ($("cn-kg-inst-rank-sub")) {
        $("cn-kg-inst-rank-sub").textContent = matchTot ? `共 ${fmt(matchTot)} ${unitLbl}` : "";
      }

      // Inline pager bar (shown when viewing "全部（分页 50/页）")
      const pager = $("cn-kg-inst-pager");
      if (pager) {
        if (isAllPaged && matchTot > limit) {
          const curPage = Math.floor(effOff / limit) + 1;
          const totalPages = Math.max(1, Math.ceil(matchTot / limit));
          pager.classList.remove("hidden");
          pager.innerHTML =
            `<span class="text-stone-600">当前页：第 <b>${curPage} / ${totalPages}</b> 页（${fmt(effOff + 1)}–${fmt(Math.min(effOff + limit, matchTot))} / 共 ${fmt(matchTot)} ${unitLbl}）</span>` +
            `<div class="flex items-center gap-2">
              <button type="button" id="cn-kg-inst-prev" ${curPage <= 1 ? "disabled" : ""} class="px-2.5 py-1 border border-[#cbd5e1] bg-white disabled:opacity-40 hover:border-[#002147]">← 上一页</button>
              <button type="button" id="cn-kg-inst-next" ${curPage >= totalPages ? "disabled" : ""} class="px-2.5 py-1 border border-[#cbd5e1] bg-white disabled:opacity-40 hover:border-[#002147]">下一页 →</button>
            </div>`;
          $("cn-kg-inst-prev")?.addEventListener("click", () => {
            state.kgInstOffset = Math.max(0, effOff - limit);
            loadKgInstitutions();
          });
          $("cn-kg-inst-next")?.addEventListener("click", () => {
            state.kgInstOffset = Math.min((totalPages - 1) * limit, effOff + limit);
            loadKgInstitutions();
          });
        } else {
          pager.classList.add("hidden");
          pager.innerHTML = "";
        }
      }
      const tc = data.type_colors || {};
      const tl = data.type_labels || {};
      if ($("cn-kg-inst-legend")) {
        const items = Object.keys(tc).filter((k) => k !== "other");
        $("cn-kg-inst-legend").innerHTML =
          items.map((k) => `<span class="inline-flex items-center px-2 py-0.5 border border-[#cbd5e1] bg-white"><span class="inline-block mr-1.5" style="width:8px;height:8px;background:${tc[k]}"></span>${esc(tl[k] || k)}</span>`).join("") +
          (state.kgInstMode === "topic" ? `<span class="inline-flex items-center px-2 py-0.5 border border-[#cbd5e1] bg-white"><span class="inline-block rounded-full mr-1.5" style="width:8px;height:8px;background:#002147"></span>主攻细分议题</span>` : "");
      }
      const selectInst = (node) => {
        if (node.node_type === "topic") {
          kgRenderSubInspector("cn-kg-inst-inspector", node, {
            badge: "细分议题",
            rows: [["覆盖机构论文次", `${fmt(node.works)}`]],
          });
        } else {
          kgRenderSubInspector("cn-kg-inst-inspector", node, {
            badge: node.inst_type_label || "研究机构",
            subtitle: node.province ? `所属地区：${node.province}` : "地区未详",
            rows: [
              ["切片发文", `${fmt(node.works)} 篇`],
              ["近两年发文", `${fmt(node.recent_works)} 篇`],
              ["合作机构数", `${fmt(node.collab_peers)} 家`],
              ["主攻议题", `<span class="text-[11px] font-normal">${esc(node.top_topic || "—")}</span>`],
            ],
          });
        }
      };
      _instSelectFn = selectInst;
      renderKgInstRanking(selectInst);
      if ((data.nodes || []).length) selectInst(data.nodes[0]);

      await ensureEcharts();
      if (isStale()) return;

      const nodes = data.nodes || [];
      const links = data.links || [];
      if ($("cn-kg-inst-stat")) $("cn-kg-inst-stat").textContent = `节点 ${nodes.length} · 连边 ${links.length}`;
      if (!nodes.length) {
        emptyChart("cn-kg-inst-chart", "当前筛选条件下暂无规范机构记录，请放宽年份或切换至「全部数据」。");
      } else if (state.kgInstMode === "topic") {
        const instNodes = nodes.filter((n) => n.node_type === "institution");
        const topicNodes = nodes.filter((n) => n.node_type === "topic");
        const mob = window.innerWidth < 640;
        const dynH = Math.max(mob ? 620 : 580, Math.min(3400, instNodes.length * (mob ? 24 : 22) + 90));
        kgMountLayeredColumns(
          "cn-kg-inst-chart",
          [
            { items: instNodes, symbol: "rect", maxChars: mob ? 8 : 13, fontSize: mob ? 9 : 10 },
            { items: topicNodes, symbol: "circle", maxChars: mob ? 7 : 12, minSym: mob ? 12 : 16, maxSym: mob ? 22 : 28, fontSize: mob ? 9 : 11 },
          ],
          links,
          {
            heightPx: dynH,
            roam: false,
            left: mob ? "31%" : "21%",
            right: mob ? "32%" : "28%",
            onSelect: selectInst,
            onPivot: (pv) => { setKgMode("ego", false); pivotKg(pv.entity_type, pv.entity_value, pv.label); },
            tooltipFn: (r) => r.node_type === "topic"
              ? `<b>${esc(r.label)}</b><br/>机构关联篇次：<b>${fmt(r.works)}</b>`
              : `<b>${esc(r.label)}</b>（${esc(r.inst_type_label)}）<br/>发文：<b>${fmt(r.works)}</b> 篇 · 近两年：${fmt(r.recent_works)} 篇<br/>地区：${esc(r.province || "未详")}`,
          }
        );
      } else {
        disposeChart("cn-kg-inst-chart");
        const collabH = Math.max(560, Math.min(860, 480 + nodes.length * 4));
        const chartEl = $("cn-kg-inst-chart");
        if (chartEl) chartEl.style.height = `${collabH}px`;
        const maxW = Math.max(1, ...nodes.map((n) => Number(n.works || 1)));
        const maxE = Math.max(1, ...links.map((l) => Number(l.weight || 1)));
        const compactC = nodes.length > 36;
        const inst = mountChart(
          "cn-kg-inst-chart",
          {
            tooltip: {
              trigger: "item",
              formatter: (p) => p.dataType === "edge"
                ? `跨机构合著：<b>${fmt(p.data.value)}</b> 篇`
                : `<b>${esc(p.data._raw.label)}</b>（${esc(p.data._raw.inst_type_label)}）<br/>发文：<b>${fmt(p.data._raw.works)}</b> 篇 · 合作伙伴：${fmt(p.data._raw.collab_peers)} 家`,
            },
            series: [
              {
                type: "graph",
                layout: "force",
                roam: true,
                draggable: true,
                labelLayout: { moveOverlap: "shiftY" },
                force: { repulsion: 320 + nodes.length * 7, edgeLength: [75, 195], gravity: compactC ? 0.08 : 0.1 },
                emphasis: { focus: "adjacency", lineStyle: { width: 3.2, opacity: 0.95 } },
                data: nodes.map((n) => ({
                  id: n.id,
                  name: n.label,
                  symbol: "rect",
                  symbolSize: (compactC ? 10 : 14) + Math.round((compactC ? 16 : 22) * Math.sqrt(Number(n.works || 1) / maxW)),
                  value: n.works,
                  itemStyle: { color: n.color, borderColor: "#ffffff", borderWidth: 1.5 },
                  label: { show: true, position: "right", fontSize: compactC ? 10 : 11, color: "#111827", backgroundColor: "rgba(255,255,255,0.78)", padding: [0, 2], formatter: () => kgTrunc(n.label, 12) },
                  _raw: n,
                })),
                links: links.map((l) => ({
                  source: l.source,
                  target: l.target,
                  value: l.weight,
                  lineStyle: { width: Math.max(0.8, 0.8 + 3.6 * Math.sqrt(Number(l.weight || 1) / maxE)), color: "#64748b", opacity: compactC ? 0.42 : 0.62, curveness: 0.16 },
                })),
              },
            ],
          },
          (p) => { if (p.dataType === "node" && p.data?._raw) selectInst(p.data._raw); }
        );
        if (inst) {
          requestAnimationFrame(() => { try { inst.resize(); } catch (_) {} });
          inst.on("dblclick", (p) => {
            const raw = p?.data?._raw;
            if (p.dataType === "node" && raw?.pivot) {
              setKgMode("ego", false);
              pivotKg(raw.pivot.entity_type, raw.pivot.entity_value, raw.pivot.label);
            }
          });
        }
      }

      renderInstSecondaryCharts(data);
    });
  }

  async function loadKgPublishing() {
    return runViewLoad("kg", async ({ signal, isStale }) => {
      const p = params({ sub_mode: state.kgPubMode, max_journals: state.kgPubCap });
      const data = await api(`/api/cn-frontier/kg/publishing?${p}`, { signal });
      if (isStale()) return;
      state.kgPubData = data;

      if ($("cn-kg-pub-legend")) {
        $("cn-kg-pub-legend").innerHTML =
          Object.values(LAYER_STYLES)
            .map((st) => `<span class="inline-flex items-center px-2 py-0.5 border border-[#cbd5e1] bg-white"><span class="inline-block mr-1.5" style="width:8px;height:8px;background:${st.color}"></span>${esc(st.label)}</span>`)
            .join("") +
          (state.kgPubMode === "flow" ? `<span class="inline-flex items-center px-2 py-0.5 border border-[#cbd5e1] bg-white"><span class="inline-block rounded-full mr-1.5" style="width:8px;height:8px;background:#334155"></span>本土领域 / 细分议题</span>` : "");
      }
      const selectPub = (node) => {
        if (node.node_type === "journal") {
          kgRenderSubInspector("cn-kg-pub-inspector", node, {
            badge: `${node.layer_code || "期刊"} · ${node.core_tier || "刊物"}`,
            subtitle: `主力领域：${node.top_domain || "—"}`,
            rows: [
              ["切片发文", `${fmt(node.works)} 篇`],
              ["近两年发文", `${fmt(node.recent_works)} 篇`],
              ["年均增速", signedPct(node.growth_rate)],
              ["第一议题", `<span class="text-[11px] font-normal">${esc(node.top_topic || "—")}</span>`],
            ],
          });
        } else {
          kgRenderSubInspector("cn-kg-pub-inspector", node, {
            badge: node.node_type === "domain" ? "本土领域" : "细分议题",
            rows: [["关联篇次", `${fmt(node.works)} 篇`]],
          });
        }
      };
      const ranking = data.ranking || [];
      if ($("cn-kg-pub-ranking")) {
        $("cn-kg-pub-ranking").innerHTML = ranking.length
          ? ranking
              .map(
                (r, i) => `<button type="button" data-kg-pub-pick="${esc(r.journal_name)}" class="w-full py-2 text-left hover:bg-stone-50 flex items-start justify-between gap-2">
                  <div class="min-w-0">
                    <div class="truncate font-medium text-[#111827]"><span class="font-mono text-stone-400 mr-1">${i + 1}.</span>${layerBadge(r.layer)} 《${esc(r.journal_name)}》</div>
                    <div class="text-[10px] text-stone-500 truncate mt-0.5">${esc(r.top_domain_name || "—")}${r.recent_works ? ` · 近2年 ${fmt(r.recent_works)}篇` : ""}</div>
                  </div>
                  <span class="font-mono text-[11px] font-semibold text-[#002147] shrink-0">${fmt(r.works)}</span>
                </button>`
              )
              .join("")
          : `<div class="py-4 text-center text-stone-400">暂无发文统计</div>`;
      }
      $("cn-kg-pub-ranking")?.querySelectorAll("[data-kg-pub-pick]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const hit = (data.nodes || []).find((x) => x.raw_name === btn.dataset.kgPubPick);
          if (hit) selectPub(hit);
        });
      });
      if ((data.nodes || []).length) selectPub(data.nodes[0]);

      await ensureEcharts();
      if (isStale()) return;

      const nodes = data.nodes || [];
      const links = data.links || [];
      if ($("cn-kg-pub-stat")) $("cn-kg-pub-stat").textContent = `节点 ${nodes.length} · 连边 ${links.length}`;
      if (!nodes.length) {
        emptyChart("cn-kg-pub-chart");
      } else if (state.kgPubMode === "flow") {
        kgMountLayeredColumns(
          "cn-kg-pub-chart",
          [
            { items: nodes.filter((n) => n.node_type === "journal"), symbol: "diamond", maxChars: 11 },
            { items: nodes.filter((n) => n.node_type === "domain"), symbol: "roundRect", maxChars: 11 },
            { items: nodes.filter((n) => n.node_type === "topic"), symbol: "circle", maxChars: 13 },
          ],
          links,
          {
            left: "16%",
            right: "18%",
            onSelect: selectPub,
            onPivot: (pv) => { setKgMode("ego", false); pivotKg(pv.entity_type, pv.entity_value, pv.label); },
            tooltipFn: (r) => r.node_type === "journal"
              ? `<b>${esc(r.label)}</b>（${esc(r.layer_code)}）<br/>发文：<b>${fmt(r.works)}</b> 篇 · 近2年：${fmt(r.recent_works)} 篇<br/>主力议题：${esc(r.top_topic || "—")}`
              : `<b>${esc(r.label)}</b><br/>关联篇次：<b>${fmt(r.works)}</b>`,
          }
        );
      } else {
        const maxW = Math.max(1, ...nodes.map((n) => Number(n.works || 1)));
        const inst = mountChart(
          "cn-kg-pub-chart",
          {
            tooltip: {
              trigger: "item",
              formatter: (p) => p.dataType === "edge"
                ? `<b>${esc(p.data.relation)}</b>`
                : `<b>${esc(p.data._raw.label)}</b>（${esc(p.data._raw.layer_code)}）<br/>发文：<b>${fmt(p.data._raw.works)}</b> 篇<br/>主力领域：${esc(p.data._raw.top_domain || "—")}`,
            },
            series: [
              {
                type: "graph",
                layout: "force",
                roam: true,
                draggable: true,
                labelLayout: { moveOverlap: "shiftY" },
                force: { repulsion: 460, edgeLength: [80, 185], gravity: 0.1 },
                emphasis: { focus: "adjacency", lineStyle: { width: 3.2, opacity: 0.95 } },
                data: nodes.map((n) => ({
                  id: n.id,
                  name: n.label,
                  symbol: "diamond",
                  symbolSize: 18 + Math.round(28 * Math.sqrt(Number(n.works || 1) / maxW)),
                  value: n.works,
                  itemStyle: { color: n.color, borderColor: "#ffffff", borderWidth: 1.5 },
                  label: { show: true, position: "right", fontSize: 11, color: "#111827", backgroundColor: "rgba(255,255,255,0.78)", padding: [1, 3] },
                  _raw: n,
                })),
                links: links.map((l) => ({
                  source: l.source,
                  target: l.target,
                  value: l.weight,
                  relation: l.relation,
                  lineStyle: { width: Math.max(1, 0.8 + (Number(l.similarity || 0.4) - 0.3) * 6), color: "#94a3b8", opacity: 0.62, curveness: 0.15 },
                })),
              },
            ],
          },
          (p) => { if (p.dataType === "node" && p.data?._raw) selectPub(p.data._raw); }
        );
        if (inst) {
          inst.on("dblclick", (p) => {
            const raw = p?.data?._raw;
            if (p.dataType === "node" && raw?.pivot) {
              setKgMode("ego", false);
              pivotKg(raw.pivot.entity_type, raw.pivot.entity_value, raw.pivot.label);
            }
          });
        }
      }

      const mat = data.layer_domain_matrix || { domains: [], layers: [] };
      if (!mat.layers.length) emptyChart("cn-kg-pub-layer-chart");
      else {
        mountChart("cn-kg-pub-layer-chart", {
          tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
          legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
          grid: { left: 105, right: 20, top: 32, bottom: 24 },
          xAxis: { type: "value", name: "占比 (%)" },
          yAxis: { type: "category", inverse: true, data: mat.layers.map((l) => `${l.code} ${l.label}`), axisLabel: { fontSize: 11 } },
          series: mat.domains.map((d, dIdx) => ({
            name: d.name,
            type: "bar",
            stack: "dom",
            itemStyle: { color: d.color },
            data: mat.layers.map((l) => Number(((l.shares[dIdx] || 0) * 100).toFixed(1))),
          })),
        });
      }
    });
  }

  async function loadKgMethods() {
    return runViewLoad("kg", async ({ signal, isStale }) => {
      const p = params({ sub_mode: state.kgMethMode });
      const data = await api(`/api/cn-frontier/kg/methods?${p}`, { signal });
      if (isStale()) return;
      state.kgMethData = data;
      const cov = data.coverage || {};
      if ($("cn-kg-meth-banner")) {
        $("cn-kg-meth-banner").innerHTML =
          `<b>方法识别口径：</b>当前切片共识别研究方法论文 <b>${fmt(cov.method_covered)} / ${fmt(cov.total_works)}</b> 篇（<b>${pct(cov.method_rate)}</b>），理论框架论文 <b>${fmt(cov.theory_covered)}</b> 篇（${pct(cov.theory_rate)}）；基于题名、摘要与关键词联合识别。`;
      }
      if ($("cn-kg-meth-legend")) {
        $("cn-kg-meth-legend").innerHTML =
          state.kgMethMode === "journal"
            ? `<span class="inline-flex items-center px-2 py-0.5 border border-[#cbd5e1] bg-white"><span class="inline-block mr-1.5" style="width:8px;height:8px;background:#0f766e"></span>研究方法 (CM01–CM08)</span>` +
              Object.values(LAYER_STYLES).map((st) => `<span class="inline-flex items-center px-2 py-0.5 border border-[#cbd5e1] bg-white"><span class="inline-block mr-1.5" style="width:8px;height:8px;background:${st.color}"></span>${esc(st.code)}</span>`).join("")
            : `<span class="inline-flex items-center px-2 py-0.5 border border-[#cbd5e1] bg-white"><span class="inline-block mr-1.5" style="width:8px;height:8px;background:#0f766e"></span>研究方法 (CM01–CM08)</span>
               <span class="inline-flex items-center px-2 py-0.5 border border-[#cbd5e1] bg-white"><span class="inline-block rounded-full mr-1.5" style="width:8px;height:8px;background:#002147"></span>核心议题 (Top 12)</span>
               <span class="inline-flex items-center px-2 py-0.5 border border-[#cbd5e1] bg-white"><span class="inline-block mr-1.5" style="width:8px;height:8px;background:#5b3e7a"></span>理论框架 (TH01–TH10)</span>`;
      }
      const mStats = data.methods_stats || [];
      const selectMeth = (node) => {
        if (node.node_type === "method") {
          const st = mStats.find((x) => x.code === node.code) || {};
          kgRenderSubInspector("cn-kg-meth-inspector", node, {
            badge: `研究方法 · ${node.code}`,
            rows: [
              ["识别篇数", `${fmt(node.works)} 篇`],
              ["切片占比", pct(node.share)],
              ["近两年篇数", `${fmt(node.recent_works)} 篇`],
              ["年均增速", signedPct(node.growth_rate)],
            ],
            extraHtml: `<div class="bg-[#f8fafc] border border-stone-200 p-2 text-[11px] space-y-0.5 text-stone-600">
              <div>高频议题：<b>${esc(st.top_topic_name || "—")}</b></div>
              <div>常见理论：<b>${esc(st.top_theory_name || "—")}</b></div>
              <div>主力期刊：<b>${st.top_journal_name ? `《${esc(st.top_journal_name)}》` : "—"}</b></div>
            </div>`,
          });
        } else {
          kgRenderSubInspector("cn-kg-meth-inspector", node, {
            badge: node.node_type === "theory" ? "理论框架" : (node.node_type === "journal" ? `${node.layer_code || ""} 期刊` : "细分议题"),
            rows: [["关联篇次", `${fmt(node.works)} 篇`]],
          });
        }
      };
      if ($("cn-kg-meth-ranking")) {
        $("cn-kg-meth-ranking").innerHTML = mStats
          .map(
            (m) => `<button type="button" data-kg-meth-pick="${esc(m.code)}" class="w-full py-2 text-left hover:bg-stone-50 flex items-start justify-between gap-2">
              <div class="min-w-0">
                <div class="truncate font-medium text-[#111827]"><span class="inline-block mr-1.5 align-middle" style="width:7px;height:7px;background:${m.color}"></span>${esc(m.name)}</div>
                <div class="text-[10px] text-stone-500 truncate mt-0.5">${esc(m.top_topic_name || "—")} · 近2年 ${fmt(m.recent_works)}篇</div>
              </div>
              <span class="font-mono text-[10px] shrink-0 text-right"><b class="text-[#002147]">${fmt(m.works)}</b><br/><span class="${m.growth_rate >= 0 ? "text-emerald-700" : "text-stone-400"}">${signedPct(m.growth_rate)}</span></span>
            </button>`
          )
          .join("");
      }
      $("cn-kg-meth-ranking")?.querySelectorAll("[data-kg-meth-pick]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const hit = (data.nodes || []).find((x) => x.code === btn.dataset.kgMethPick && x.node_type === "method");
          if (hit) selectMeth(hit);
        });
      });
      if ((data.nodes || []).length) selectMeth(data.nodes[0]);

      await ensureEcharts();
      if (isStale()) return;

      const nodes = data.nodes || [];
      const links = data.links || [];
      if ($("cn-kg-meth-stat")) $("cn-kg-meth-stat").textContent = `节点 ${nodes.length} · 连边 ${links.length}`;
      if (!nodes.length) {
        emptyChart("cn-kg-meth-chart", "当前筛选条件下暂无已识别方法样本。");
      } else if (state.kgMethMode === "journal") {
        kgMountLayeredColumns(
          "cn-kg-meth-chart",
          [
            { items: nodes.filter((n) => n.node_type === "method"), symbol: "triangle", maxChars: 13 },
            { items: nodes.filter((n) => n.node_type === "journal"), symbol: "diamond", maxChars: 12 },
          ],
          links,
          {
            left: "20%",
            right: "18%",
            onSelect: selectMeth,
            onPivot: (pv) => { setKgMode("ego", false); pivotKg(pv.entity_type, pv.entity_value, pv.label); },
          }
        );
      } else {
        kgMountLayeredColumns(
          "cn-kg-meth-chart",
          [
            { items: nodes.filter((n) => n.node_type === "method"), symbol: "triangle", maxChars: 12 },
            { items: nodes.filter((n) => n.node_type === "topic"), symbol: "circle", maxChars: 12 },
            { items: nodes.filter((n) => n.node_type === "theory"), symbol: "roundRect", maxChars: 12 },
          ],
          links,
          {
            left: "18%",
            right: "18%",
            onSelect: selectMeth,
            onPivot: (pv) => { setKgMode("ego", false); pivotKg(pv.entity_type, pv.entity_value, pv.label); },
          }
        );
      }

      const ann = data.annual_method_shares || { years: [], series: [] };
      if (!ann.years.length || !ann.series.length) emptyChart("cn-kg-meth-trend-chart");
      else {
        mountChart("cn-kg-meth-trend-chart", {
          tooltip: {
            trigger: "axis",
            formatter: (arr) =>
              `<b>${arr[0].axisValue} 年</b><br/>` +
              arr.map((it) => `${it.marker}${esc(it.seriesName)}：<b>${it.value}%</b>`).join("<br/>"),
          },
          legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
          grid: { left: 48, right: 20, top: 50, bottom: 26 },
          xAxis: { type: "category", data: ann.years },
          yAxis: { type: "value", name: "占比 (%)", nameGap: 10 },
          series: ann.series.map((s) => ({
            name: s.name,
            type: "line",
            smooth: true,
            symbolSize: 4,
            itemStyle: { color: s.color },
            data: s.data.map((v) => Number((v * 100).toFixed(2))),
          })),
        });
      }
    });
  }

  async function loadKg() {
    if (state.kgMode === "hotspots") return loadKgHotspots();
    if (state.kgMode === "institution") return loadKgInstitutions();
    if (state.kgMode === "publishing") return loadKgPublishing();
    if (state.kgMode === "method") return loadKgMethods();
    return runViewLoad("kg", async ({ signal, isStale }) => {
      const p = params({
        entity_type: state.kgType,
        entity_value: state.kgValue,
        max_per_dim: state.kgDensity,
      });
      const data = await api(`/api/cn-frontier/kg/ego?${p}`, { signal });
      if (isStale()) return;
      state.kgData = data;
      const c = data.center || {};
      const cats = data.categories || {};

      // Sync latest trail label to canonical label returned by backend
      if (!state.kgTrail.length) {
        state.kgTrail = [{ entity_type: c.entity_type, entity_value: c.entity_value, label: c.label }];
      } else {
        const last = state.kgTrail[state.kgTrail.length - 1];
        if (last.entity_type === c.entity_type && last.entity_value === c.entity_value) {
          last.label = c.label;
        }
      }
      renderKgTrail();

      // Quick starter seeds
      $("cn-kg-seeds").innerHTML = (data.hot_seeds || [])
        .map((s) => {
          const on = s.entity_type === c.entity_type && s.entity_value === c.entity_value;
          const col = cats[s.entity_type]?.color || "#002147";
          return `<button type="button" data-cn-kg-pivot="1" data-cn-kg-type="${esc(s.entity_type)}" data-cn-kg-val="${esc(s.entity_value)}" data-cn-kg-label="${esc(s.label)}" class="px-2 py-0.5 border ${on ? "border-[#002147] bg-[#002147] text-white font-semibold" : "border-[#cbd5e1] bg-[#f8fafc] text-[#374151] hover:border-[#002147]"} transition"><span class="inline-block rounded-full mr-1 align-middle" style="width:7px;height:7px;background:${on ? "#fbbf24" : col}"></span>${esc(s.label)}</button>`;
        })
        .join("");

      $("cn-kg-center-summary").innerHTML = `圆心：<b class="text-[#002147]">${esc(c.label)}</b> · 匹配 <b>${fmt(c.total_works)}</b> 篇（占切片 ${pct(c.share_of_slice)}）`;

      // Interactive dimension toggle pills
      const dims = data.dimensions || {};
      $("cn-kg-dim-pills").innerHTML = KG_DIM_ORDER.map((k) => {
        const info = cats[k] || { label: k, short: k, color: "#475569" };
        const cnt = Number(dims[k] || 0);
        const hidden = Boolean(state.kgHiddenDims[k]);
        return `<button type="button" data-cn-kg-dim-toggle="${k}" class="px-2 py-0.5 border transition ${hidden ? "border-stone-200 bg-stone-50 text-stone-400 line-through" : "border-[#cbd5e1] bg-white text-[#111827] hover:border-[#002147]"}"><span class="inline-block w-2 h-2 rounded-full mr-1 align-middle" style="background:${hidden ? "#cbd5e1" : info.color}"></span>${esc(info.short)} <span class="font-mono text-stone-500">${cnt}</span></button>`;
      }).join("");

      renderKgInspector(c.id);

      // Representative works list (recent hotspots + classic high-cited toggle)
      renderKgEgoWorks();

      await ensureEcharts();
      if (isStale()) return;

      renderKgChart();

      const ann = data.annual_trend || [];
      if ($("cn-kg-trend-sub")) {
        $("cn-kg-trend-sub").textContent = ann.length ? `${ann[0].year}–${ann[ann.length - 1].year}` : "";
      }
      if (!ann.length) {
        emptyChart("cn-kg-trend-chart", "暂无年度序列");
      } else {
        mountChart("cn-kg-trend-chart", {
          tooltip: { trigger: "axis", formatter: (arr) => `${arr[0].name} 年：<b>${fmt(arr[0].value)}</b> 篇` },
          grid: { left: 36, right: 12, top: 12, bottom: 22 },
          xAxis: { type: "category", data: ann.map((r) => r.year), axisLabel: { fontSize: 10 } },
          yAxis: { type: "value", axisLabel: { fontSize: 10 }, splitNumber: 3 },
          series: [
            {
              type: "line",
              smooth: true,
              symbolSize: 5,
              itemStyle: { color: "#002147" },
              areaStyle: { color: "rgba(0,33,71,0.10)" },
              data: ann.map((r) => r.works),
            },
          ],
        });
      }
    });
  }

  async function loadKgSuggest(qText) {
    const box = $("cn-kg-suggest-list");
    if (!box) return;
    const q = (qText || "").trim();
    if (!q) {
      box.classList.add("hidden");
      return;
    }
    try {
      const et = $("cn-kg-type")?.value || "";
      const sp = new URLSearchParams({ q, limit: "14" });
      if (et) sp.set("entity_type", et);
      const res = await api(`/api/cn-frontier/kg/suggest?${sp}`);
      const items = res.items || [];
      if (!items.length) {
        box.classList.add("hidden");
        return;
      }
      box.innerHTML = items
        .map(
          (it) => `<button type="button" data-cn-kg-pivot="1" data-cn-kg-type="${esc(it.entity_type)}" data-cn-kg-val="${esc(it.entity_value)}" data-cn-kg-label="${esc(it.label)}" class="w-full px-3 py-2 text-left hover:bg-[#f8fafc] flex items-center justify-between gap-2">
            <span class="truncate text-[#111827]"><span class="inline-block px-1.5 py-0.5 text-[10px] text-white mr-1.5" style="background:${it.color || "#002147"}">${esc(it.type_label || it.entity_type)}</span>${esc(it.label)}</span>
            ${it.count ? `<span class="text-[10px] font-mono text-stone-400 shrink-0">${fmt(it.count)} 篇</span>` : ""}
          </button>`
        )
        .join("");
      box.classList.remove("hidden");
    } catch (_) {
      box.classList.add("hidden");
    }
  }

  // ==================== View 4: 议题、共词与概念供给 ====================
  async function loadTopics() {
    return runViewLoad("topics", async ({ signal, isStale }) => {
      const data = await api(`/api/cn-frontier/journals-topics?${params()}`, { signal });
      if (isStale()) return;

      const topics = (data.topics || []).filter((t) => t.works > 0);
      if (!topics.length) {
        emptyChart("cn-topic-quadrant-chart");
        emptyChart("cn-topic-evo-chart");
      } else {
        await ensureEcharts();
        if (isStale()) return;
        const qColors = { "主流热点": "#002147", "新兴前沿": "#bf462b", "成熟议题": "#2a6f68", "长尾专题": "#64748b" };
        mountChart(
          "cn-topic-quadrant-chart",
          {
            tooltip: {
              formatter: (p) => {
                const d = p.data;
                return `<b>${esc(d.topic_name)}</b>（${esc(d.quadrant)}）<br/>篇数：${fmt(d.works)} 篇（占比 ${pct(d.share)}）<br/>近两年增速：${signedPct(d.growth_rate)}<br/>篇均被引：${d.mean_citations} / 下载：${d.mean_downloads}`;
              },
            },
            grid: { left: 56, right: 26, top: 24, bottom: 42 },
            xAxis: { type: "value", name: "文献占比 (%)", nameLocation: "middle", nameGap: 26 },
            yAxis: { type: "value", name: "近两年增速 (%)" },
            series: [
              {
                type: "scatter",
                symbolSize: (v) => Math.max(12, Math.min(44, Math.sqrt(v[2] || 1) * 4.5)),
                label: { show: true, position: "top", formatter: (p) => p.data.topic_name.slice(0, 8), fontSize: 10, color: "#111827" },
                data: topics.map((t) => ({
                  ...t,
                  value: [Number((t.share * 100).toFixed(2)), Number((t.growth_rate * 100).toFixed(1)), t.works],
                  itemStyle: { color: qColors[t.quadrant] || "#475569", opacity: 0.85 },
                })),
              },
            ],
          },
          (p) => { if (p.data?.topic_code) openWorksDrawer(`国内议题：${p.data.topic_name}`, { topic_code: p.data.topic_code }); }
        );

        const evo = data.topic_evolution || { topics: [], rows: [] };
        if (!evo.rows.length) {
          emptyChart("cn-topic-evo-chart");
        } else {
          mountChart("cn-topic-evo-chart", {
            tooltip: { trigger: "axis" },
            legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
            grid: { left: 46, right: 18, top: 50, bottom: 26 },
            xAxis: { type: "category", data: evo.rows.map((r) => r.year) },
            yAxis: { type: "value", name: "篇数", nameGap: 10 },
            series: evo.topics.map((t) => ({ name: t.name, type: "line", smooth: true, data: evo.rows.map((r) => r[t.code] || 0) })),
          });
        }
      }

      $("cn-concept-supply-grid").innerHTML = (data.concepts || [])
        .map(
          (c) => `<button type="button" class="text-left border border-[#cbd5e1] bg-[#f8fafc] hover:border-[#002147] p-2.5 transition" data-cn-search-concept="${esc(c.code)}" data-cn-concept-name="${esc(c.name)}">
            <div class="font-semibold text-[#111827]">${esc(c.name)}</div>
            <div class="flex items-baseline justify-between mt-1">
              <span class="font-mono font-bold text-[#002147]">${fmt(c.works)} 篇 <span class="text-[10px] text-stone-400 font-normal">(${pct(c.share)})</span></span>
              <span class="text-[10px] text-stone-500">2023+: ${fmt(c.recent_2023_2026)}</span>
            </div>
          </button>`
        )
        .join("");

      const cw = data.keyword_coword || { nodes: [], links: [] };
      if (!cw.nodes.length) {
        emptyChart("cn-coword-chart", "暂无足够关键词共现样本。");
      } else {
        await ensureEcharts();
        if (isStale()) return;
        const maxW = Math.max(1, ...cw.nodes.map((n) => n.works || 1));
        mountChart(
          "cn-coword-chart",
          {
            tooltip: {
              formatter: (p) => {
                if (p.dataType === "edge") return `${esc(p.data.source)} ↔ ${esc(p.data.target)}<br/>共现：<b>${fmt(p.data.weight)}</b> 篇`;
                return `<b>${esc(p.data.name)}</b><br/>频次：${fmt(p.data.works)} 篇<br/>主属领域：${esc(p.data.domain_label)}`;
              },
            },
            series: [
              {
                type: "graph",
                layout: "force",
                roam: true,
                draggable: true,
                force: { repulsion: 170, edgeLength: [45, 120] },
                label: { show: true, position: "right", fontSize: 11, color: "#111827" },
                data: cw.nodes.map((n) => ({
                  ...n,
                  symbolSize: 12 + (n.works / maxW) * 26,
                  itemStyle: { color: DOMAIN_COLORS[n.domain] || "#94a3b8" },
                })),
                links: cw.links.map((l) => ({
                  ...l,
                  lineStyle: { width: Math.min(5, 1 + Math.log2(1 + l.weight)), color: "#94a3b8", opacity: 0.65, curveness: 0.14 },
                })),
              },
            ],
          },
          (p) => { if (p.dataType === "node" && p.data?.name) openWorksDrawer(`关键词：${p.data.name}`, { keyword: p.data.name }); }
        );
      }

      const fmtRate = (r, denom) => (r == null ? `<span class="text-stone-400" title="该刊暂无官网详情/知网完整基金字段">未采基金</span>` : `<span title="有效详情样本 ${fmt(denom)} 篇">${pct(r)}</span>`);
      $("cn-journals-table").innerHTML = tableShell(
        ["期刊名称", "渠道分层", "收录级别", "入库总量", "出版纳入", "纳入率", "篇均被引", "篇均下载", "有效基金率"],
        (data.journals || []).map(
          (j) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-cn-drill-journal="${esc(j.journal_id)}" data-cn-drill-title="国内期刊：《${esc(j.name)}》">
            <td class="px-3 py-2 font-medium text-[#111827]">《${esc(j.name)}》</td>
            <td class="px-3 py-2">${layerBadge(j.layer)} <span class="text-stone-500 ml-1">${esc(j.layer_label)}</span></td>
            <td class="px-3 py-2 text-stone-500">${esc(j.core_tier || "普刊")}</td>
            <td class="px-3 py-2 font-mono text-stone-500">${fmt(j.raw_works)}</td>
            <td class="px-3 py-2 font-mono font-semibold text-[#002147]">${fmt(j.works)}</td>
            <td class="px-3 py-2 font-mono">${pct(j.inclusion_rate)}</td>
            <td class="px-3 py-2 font-mono">${Number(j.mean_citations || 0).toFixed(1)}</td>
            <td class="px-3 py-2 font-mono">${Number(j.mean_downloads || 0).toFixed(0)}</td>
            <td class="px-3 py-2 font-mono">${fmtRate(j.funded_rate, j.fund_checked_works)}</td>
          </tr>`
        )
      );

      $("cn-topics-table").innerHTML = tableShell(
        ["前沿议题", "象限", "篇数", "占比", "近两年增速", "篇均被引", "篇均下载"],
        (data.topics || []).map(
          (t) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-cn-drill-topic="${esc(t.topic_code)}" data-cn-drill-title="国内议题：${esc(t.topic_name)}">
            <td class="px-3 py-2 font-medium text-[#111827]">${esc(t.topic_code)} ${esc(t.topic_name)}</td>
            <td class="px-3 py-2 text-stone-600">${esc(t.quadrant)}</td>
            <td class="px-3 py-2 font-mono font-semibold text-[#002147]">${fmt(t.works)}</td>
            <td class="px-3 py-2 font-mono">${pct(t.share)}</td>
            <td class="px-3 py-2 font-mono ${t.growth_rate >= 0 ? "text-emerald-700" : "text-stone-500"}">${signedPct(t.growth_rate)}</td>
            <td class="px-3 py-2 font-mono">${Number(t.mean_citations || 0).toFixed(1)}</td>
            <td class="px-3 py-2 font-mono">${Number(t.mean_downloads || 0).toFixed(0)}</td>
          </tr>`
        )
      );
    });
  }

  // ==================== View 5: 学术共同体（省市、机构与学者） ====================
  // ==================== View 5: 省市、机构与学者共同体（含 CSSCI/北核/普刊三层合著对比） ====================
  async function renderTierCoauth(tco) {
    const insBox = $("cn-tier-coauth-insights");
    const grid = $("cn-tier-coauth-grid");
    const brBox = $("cn-tier-coauth-bridges");
    if (!grid || !tco) return;

    const tiers = tco.tiers || [];
    const insights = tco.insights || [];
    if (insBox) {
      insBox.innerHTML = insights.length
        ? insights.map((s) => `<div>• ${esc(s)}</div>`).join("")
        : `<div class="text-stone-400">当前切片下暂无足够作者数据用于三层对比。</div>`;
    }

    grid.innerHTML = tiers
      .map((t, idx) => {
        const pairHtml = (t.top_pairs || [])
          .slice(0, 3)
          .map((p) => `<span class="inline-flex items-center px-1.5 py-0.5 bg-[#f8fafc] border border-stone-200 text-[10px] text-stone-600">${esc(p.a)}↔${esc(p.b)} (${p.works})</span>`)
          .join(" ");
        return `<div class="border border-[#cbd5e1] bg-white flex flex-col">
          <div class="px-3 py-2.5 border-b border-stone-200 flex items-center justify-between gap-2" style="border-top:3px solid ${esc(t.color)};">
            <div class="min-w-0">
              <div class="font-bold text-xs text-[#111827] truncate">${esc(t.label)} <span class="font-mono font-normal text-[11px] text-stone-400">(${t.journal_count} 刊)</span></div>
              <div class="text-[10px] text-stone-500 truncate mt-0.5">${esc(t.desc)}</div>
            </div>
            <div class="text-right shrink-0">
              <div class="font-mono font-bold text-sm" style="color:${esc(t.color)};">${fmt(t.works)}</div>
              <div class="text-[10px] text-stone-400">${fmt(t.unique_authors)} 学者</div>
            </div>
          </div>
          <div class="grid grid-cols-4 divide-x divide-stone-100 border-b border-stone-200 bg-[#f8fafc] text-center py-1.5">
            <div><div class="text-[10px] text-stone-500">合著率</div><div class="font-mono text-xs font-bold text-[#111827]">${pct(t.coauth_rate)}</div></div>
            <div><div class="text-[10px] text-stone-500">篇均作者</div><div class="font-mono text-xs font-bold text-[#111827]">${t.avg_authors_per_work}</div></div>
            <div><div class="text-[10px] text-stone-500">最大核心团</div><div class="font-mono text-xs font-bold text-[#111827]">${pct(t.giant_component_share)}</div></div>
            <div><div class="text-[10px] text-stone-500">人均合作</div><div class="font-mono text-xs font-bold text-[#111827]">${t.avg_degree}</div></div>
          </div>
          <div id="cn-tier-graph-${idx}" class="h-64 w-full"></div>
          <div class="px-3 py-2 border-t border-stone-100 bg-[#fcfdfd] space-y-1 text-[10px] text-stone-500">
            <div class="flex justify-between font-mono"><span>核心网密度 ${(t.core_density * 100).toFixed(1)}% · ${t.components_count} 个社群</span><span>跨层学者 ${fmt(t.bridge_authors_in_tier)} 人</span></div>
            <div class="flex flex-wrap gap-1 pt-0.5">${pairHtml || `<span class="text-stone-400">暂无高频合著对</span>`}</div>
          </div>
        </div>`;
      })
      .join("");

    await ensureEcharts();
    tiers.forEach((t, idx) => {
      const domId = `cn-tier-graph-${idx}`;
      const g = t.coauth_graph || { nodes: [], links: [] };
      if (!g.nodes.length) {
        emptyChart(domId, "该层级在当前切片下暂无足够合著样本。");
        return;
      }
      const maxW = Math.max(1, ...g.nodes.map((n) => n.works || 1));
      mountChart(
        domId,
        {
          tooltip: {
            formatter: (p) => {
              if (p.dataType === "edge") return `${esc(p.data.source)} ↔ ${esc(p.data.target)}<br/>${esc(t.label)}合著：<b>${fmt(p.data.works)}</b> 篇`;
              const d = p.data;
              const brTag = d.is_bridge ? `<br/><span style="color:#b45309;font-weight:600;">★ 跨层桥接学者（活跃于 ${d.bridge_tiers.length} 个梯队）</span>` : "";
              return `<b>${esc(d.name)}</b>${d.institution ? ` · ${esc(d.institution)}` : ""}<br/>${esc(t.label)}发文：<b>${fmt(d.works)}</b> 篇 · 合作者：${fmt(d.total_coauthors)} 人${brTag}`;
            },
          },
          series: [
            {
              type: "graph",
              layout: "force",
              roam: true,
              draggable: true,
              force: { repulsion: 115, edgeLength: [28, 80], gravity: 0.14 },
              label: { show: true, position: "right", fontSize: 9.5, color: "#111827" },
              data: g.nodes.map((n) => ({
                ...n,
                symbolSize: 8 + (n.works / maxW) * 18,
                itemStyle: {
                  color: t.color,
                  borderColor: n.is_bridge ? "#d97706" : "#ffffff",
                  borderWidth: n.is_bridge ? 2.2 : 1,
                },
              })),
              links: g.links.map((l) => ({
                ...l,
                lineStyle: { width: Math.min(4.5, 0.9 + Math.log2(1 + l.works)), color: "#94a3b8", opacity: 0.65 },
              })),
            },
          ],
        },
        (p) => {
          if (p.dataType === "node" && p.data?.name) {
            openWorksDrawer(`${t.label} · 学者：${p.data.name}`, { author_name: p.data.name, index_tier: t.filter_code });
          }
        }
      );
    });

    if (brBox) {
      const ov = tco.overlap || {};
      const brs = tco.bridge_scholars || [];
      const k0 = tiers[0]?.tier_key || "cssci";
      const k1 = tiers[1]?.tier_key || "pkucore_only";
      const k2 = tiers[2]?.tier_key || "general";
      const s0 = tiers[0]?.label?.split("（")[0] || "CSSCI";
      const s1 = tiers[1]?.label?.split("（")[0] || "北核/C扩";
      const s2 = tiers[2]?.label?.split("（")[0] || "其他";
      brBox.innerHTML = `<div class="flex flex-wrap items-center justify-between gap-2 mb-2">
          <div class="font-semibold text-[#111827]">跨层级桥接学者（同时活跃在核心与其他层级期刊的共同体枢纽）</div>
          <div class="text-[11px] text-stone-500 font-mono">C刊∩北核 ${fmt(ov.cssci_vs_pku?.count)} (${pct(ov.cssci_vs_pku?.jaccard)}) · C刊∩其他 ${fmt(ov.cssci_vs_general?.count)} (${pct(ov.cssci_vs_general?.jaccard)}) · 横跨三层 ${fmt(ov.all_three_count)} 人</div>
        </div>
        <div class="flex flex-wrap gap-1.5">
          ${brs.length
            ? brs
                .slice(0, 12)
                .map(
                  (b) => `<button type="button" class="px-2 py-1 border border-stone-200 bg-[#f8fafc] hover:border-[#002147] text-[11px] text-left transition" data-cn-drill-author="${esc(b.name)}" data-cn-drill-title="跨层学者：${esc(b.name)}">
                    <span class="font-semibold text-[#111827]">${esc(b.name)}</span>
                    <span class="font-mono text-[10px] text-stone-500 ml-1">${esc(s0)}:${b.counts?.[k0] || 0} / ${esc(s1)}:${b.counts?.[k1] || 0} / ${esc(s2)}:${b.counts?.[k2] || 0}</span>
                  </button>`
                )
                .join("")
            : `<span class="text-stone-400">当前切片下暂无横跨多层的桥接学者。</span>`}
        </div>`;
    }
  }

  async function loadTierCoauthOnly() {
    const data = await api(`/api/cn-frontier/tier-coauth?${params({ compare_mode: state.tierCompareMode })}`);
    await renderTierCoauth(data);
  }

  async function loadCommunity() {
    return runViewLoad("community", async ({ signal, isStale }) => {
      const instType = $("cn-inst-type-filter")?.value || "";
      const sortBy = $("cn-author-sort")?.value || "works";
      const [ri, au, tco] = await Promise.all([
        api(`/api/cn-frontier/regions-insts?${params({ inst_type: instType })}`, { signal }),
        api(`/api/cn-frontier/authors?${params({ sort_by: sortBy })}`, { signal }),
        api(`/api/cn-frontier/tier-coauth?${params({ compare_mode: state.tierCompareMode })}`, { signal }),
      ]);
      if (isStale()) return;

      await renderTierCoauth(tco);
      if (isStale()) return;

      const cov = ri.metadata_coverage || {};
      $("cn-comm-coverage-notice").innerHTML =
        `<b>元数据有效分母提示：</b>当前切片共 ${fmt(ri.total_works)} 篇，其中已识别第一机构 <b>${fmt(cov.inst_covered)} 篇（${pct(cov.inst_rate)}）</b>、已识别省市 <b>${fmt(cov.province_covered)} 篇（${pct(cov.province_rate)}）</b>，高校与出版/期刊行业合著 <b>${fmt(ri.industry_academia_coauth_works)} 篇</b>。下方机构类型饼图与省市占比均以有效标注记录为分母计算。`;

      await ensureEcharts();
      if (isStale()) return;

      const provs = (ri.provinces || []).slice(0, 20);
      if (!provs.length) {
        emptyChart("cn-province-chart");
      } else {
        mountChart(
          "cn-province-chart",
          {
            tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
            grid: { left: 68, right: 26, top: 14, bottom: 26 },
            xAxis: { type: "value", name: "论文数" },
            yAxis: { type: "category", inverse: true, data: provs.map((p) => p.province) },
            series: [{ type: "bar", itemStyle: { color: "#002147" }, data: provs.map((p) => p.works) }],
          },
          (p) => { if (p.name) openWorksDrawer(`省份：${p.name}`, { province: p.name }); }
        );
      }

      const itypes = (ri.inst_types || []).filter((x) => x.works > 0);
      if (!itypes.length) {
        emptyChart("cn-inst-type-chart");
      } else {
        mountChart("cn-inst-type-chart", {
          tooltip: { trigger: "item", formatter: "{b}：{c} 篇 ({d}%)" },
          legend: { bottom: 0, textStyle: { fontSize: 11 } },
          series: [{ type: "pie", radius: ["42%", "70%"], center: ["50%", "44%"], data: itypes.map((x) => ({ name: x.label, value: x.works })) }],
        });
      }

      const ig = ri.inst_coauth_graph || { nodes: [], links: [] };
      if (!ig.nodes.length) {
        emptyChart("cn-inst-graph-chart", "暂无机构跨单位合著样本。");
      } else {
        const maxW = Math.max(1, ...ig.nodes.map((n) => n.works || 1));
        const typeColor = { university: "#002147", publisher: "#bf462b", journal_office: "#9a5b13", research_inst: "#2a6f68", other: "#64748b" };
        mountChart(
          "cn-inst-graph-chart",
          {
            tooltip: {
              formatter: (p) => {
                if (p.dataType === "edge") return `${esc(p.data.source)} ↔ ${esc(p.data.target)}<br/>合著：<b>${fmt(p.data.works)}</b> 篇`;
                return `<b>${esc(p.data.name)}</b><br/>省份：${esc(p.data.province)} · ${esc(p.data.inst_type_label)}<br/>发文：${fmt(p.data.works)} 篇`;
              },
            },
            series: [
              {
                type: "graph",
                layout: "force",
                roam: true,
                draggable: true,
                force: { repulsion: 210, edgeLength: [50, 140] },
                label: { show: true, position: "right", fontSize: 10, color: "#111827" },
                data: ig.nodes.map((n) => ({ ...n, symbolSize: 12 + (n.works / maxW) * 26, itemStyle: { color: typeColor[n.inst_type] || "#475569" } })),
                links: ig.links.map((l) => ({ ...l, lineStyle: { width: Math.min(5, 1 + Math.log2(1 + l.works)), color: "#94a3b8", opacity: 0.65 } })),
              },
            ],
          },
          (p) => { if (p.dataType === "node" && p.data?.name) openWorksDrawer(`机构：${p.data.name}`, { institution: p.data.name }); }
        );
      }

      const ag = au.coauth_graph || { nodes: [], links: [] };
      if (!ag.nodes.length) {
        emptyChart("cn-author-graph-chart", "暂无足够学者合著连线样本。");
      } else {
        const maxA = Math.max(1, ...ag.nodes.map((n) => n.works || 1));
        mountChart(
          "cn-author-graph-chart",
          {
            tooltip: {
              formatter: (p) => {
                if (p.dataType === "edge") return `${esc(p.data.source)} ↔ ${esc(p.data.target)}<br/>合著：<b>${fmt(p.data.works)}</b> 篇`;
                return `<b>${esc(p.data.name)}</b><br/>${esc(p.data.institution || "机构未详")}（${esc(p.data.province || "—")}）<br/>论文：${fmt(p.data.works)} 篇 · 被引：${fmt(p.data.citations)}`;
              },
            },
            series: [
              {
                type: "graph",
                layout: "force",
                roam: true,
                draggable: true,
                force: { repulsion: 160, edgeLength: [45, 120] },
                label: { show: true, position: "right", fontSize: 11, color: "#111827" },
                data: ag.nodes.map((n) => ({ ...n, symbolSize: 12 + (n.works / maxA) * 24, itemStyle: { color: "#002147" } })),
                links: ag.links.map((l) => ({ ...l, lineStyle: { width: Math.min(5, 1 + l.works), color: "#94a3b8", opacity: 0.65 } })),
              },
            ],
          },
          (p) => { if (p.dataType === "node" && p.data?.name) openWorksDrawer(`学者：${p.data.name}`, { author_name: p.data.name }); }
        );
      }

      const fmtInstFund = (r, chk) => (r == null ? `<span class="text-stone-400">未采</span>` : `<span title="已核详情 ${fmt(chk)} 篇">${pct(r)}</span>`);
      $("cn-insts-table").innerHTML = tableShell(
        ["机构名称", "省市", "机构类型", "发文量", "有效基金率", "L1 占比"],
        (ri.institutions || []).map(
          (x) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-cn-drill-inst="${esc(x.name)}" data-cn-drill-title="机构：${esc(x.name)}">
            <td class="px-3 py-2 font-medium text-[#111827]">${esc(x.name)}</td>
            <td class="px-3 py-2 text-stone-500">${esc(x.province)}</td>
            <td class="px-3 py-2 text-stone-500">${esc(x.inst_type_label)}</td>
            <td class="px-3 py-2 font-mono font-semibold text-[#002147]">${fmt(x.works)}</td>
            <td class="px-3 py-2 font-mono">${fmtInstFund(x.funded_rate, x.fund_checked_works)}</td>
            <td class="px-3 py-2 font-mono">${pct(x.l1_share)}</td>
          </tr>`
        )
      );

      $("cn-authors-table").innerHTML = tableShell(
        ["学者", "代表机构", "省市", "发文量", "被引", "下载"],
        (au.items || []).map(
          (a) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-cn-drill-author="${esc(a.name)}" data-cn-drill-title="学者：${esc(a.name)}">
            <td class="px-3 py-2 font-medium text-[#111827]">${esc(a.name)}</td>
            <td class="px-3 py-2 text-stone-600">${esc(a.primary_institution || "—")}</td>
            <td class="px-3 py-2 text-stone-500">${esc(a.province || "—")}</td>
            <td class="px-3 py-2 font-mono font-semibold text-[#002147]">${fmt(a.works)}</td>
            <td class="px-3 py-2 font-mono">${fmt(a.citations)}</td>
            <td class="px-3 py-2 font-mono">${fmt(a.downloads)}</td>
          </tr>`
        )
      );
    });
  }

  // ==================== View 6: 理论、方法与基金高引 ====================
  async function loadMethodsTheory() {
    return runViewLoad("methods_theory", async ({ signal, isStale }) => {
      const metric = $("cn-cited-metric")?.value || "downloads";
      const data = await api(`/api/cn-frontier/funds-cited?${params({ metric })}`, { signal });
      if (isStale()) return;

      const cov = data.metadata_coverage || {};
      if ($("cn-theory-cov-note")) $("cn-theory-cov-note").textContent = `显式理论识别 ${fmt(cov.theory_covered)} 篇 (${pct(cov.theory_rate)})`;
      if ($("cn-method-cov-note")) $("cn-method-cov-note").textContent = `方法识别 ${fmt(cov.method_covered)} 篇 (${pct(cov.method_rate)})`;
      if ($("cn-cited-cov-note")) {
        $("cn-cited-cov-note").textContent = `有效覆盖提示：非零下载 ${pct(cov.download_rate)}（${fmt(cov.download_nonzero)} 篇），非零被引 ${pct(cov.citation_rate)}（${fmt(cov.citation_nonzero)} 篇），已核详情样本基金率 ${pct(cov.fund_rate)}（占全部切片 ${pct(cov.fund_raw_rate)}）。`;
      }
      if ($("cn-fund-cov-note")) {
        const unknNoAbs = Number(cov.fund_unknown_no_abs || 0);
        const unknExt = Number(cov.fund_unknown_ext || 0);
        $("cn-fund-cov-note").innerHTML =
          `<b>识别前提：</b>没有摘要或官网/知网详情字段无法识别基金。当前切片已核可识别样本 <b>${fmt(cov.fund_identifiable)}</b> 篇，其中有基金标注 <b class="text-[#002147]">${fmt(cov.fund_covered)}</b> 篇（有效基金率 <b>${pct(cov.fund_rate)}</b>）；另有 <button type="button" class="underline text-[#002147] font-semibold" data-cn-drill-fund="unknown" data-cn-drill-title="缺摘要或未采基金字段文献">${fmt(cov.fund_unknown)} 篇无法识别</button>（缺摘要/目录补采 ${fmt(unknNoAbs)} 篇 · 外源无基金字段 ${fmt(unknExt)} 篇），默认不计入无基金统计。`;
      }

      const ths = data.theories || [];
      const maxTh = Math.max(1, ...ths.map((x) => x.works || 0));
      $("cn-theories-list").innerHTML = ths
        .map(
          (t) => `<button type="button" class="w-full text-left group" data-cn-drill-theory="${esc(t.code)}" data-cn-drill-title="理论谱系：${esc(t.name)}">
            <div class="flex justify-between text-xs mb-0.5"><span class="text-stone-700 group-hover:text-[#002147]">${esc(t.code)} ${esc(t.name)}</span><span class="font-mono text-stone-500">${fmt(t.works)} 篇 (${pct(t.share)})</span></div>
            <div class="h-2 bg-stone-100 overflow-hidden"><div class="h-full bg-[#002147]" style="width:${Math.max(2, ((t.works || 0) / maxTh) * 100)}%"></div></div>
          </button>`
        )
        .join("");

      const ms = data.methods || [];
      const maxM = Math.max(1, ...ms.map((x) => x.works || 0));
      $("cn-methods-list").innerHTML = ms
        .map(
          (m) => `<button type="button" class="w-full text-left group" data-cn-drill-method="${esc(m.code)}" data-cn-drill-title="研究方法：${esc(m.name)}">
            <div class="flex justify-between text-xs mb-0.5"><span class="text-stone-700 group-hover:text-[#002147]">${esc(m.code)} ${esc(m.name)}</span><span class="font-mono text-stone-500">${fmt(m.works)} 篇 (${pct(m.share)})</span></div>
            <div class="h-2 bg-stone-100 overflow-hidden"><div class="h-full bg-[#2d6a6a]" style="width:${Math.max(2, ((m.works || 0) / maxM) * 100)}%"></div></div>
          </button>`
        )
        .join("");

      const fbAll = data.fund_breakdown || [];
      const fbPlot = state.fundChartMode === "all" ? fbAll : fbAll.filter((x) => x.code !== "unknown");
      state.lastFundsData = data;
      if (!data.total_works) {
        emptyChart("cn-fund-chart");
        emptyChart("cn-cited-scatter");
      } else {
        await ensureEcharts();
        if (isStale()) return;
        mountChart(
          "cn-fund-chart",
          {
            tooltip: {
              trigger: "axis",
              axisPointer: { type: "shadow" },
              formatter: (arr) => {
                const d = arr[0]?.data;
                if (!d) return "";
                const idShare = d.identifiable_share != null ? `<br/>占已核详情样本：<b>${pct(d.identifiable_share)}</b>` : "";
                const fnShare = d.funded_share != null ? `<br/>占全部有基金论文：<b>${pct(d.funded_share)}</b>` : "";
                return `<b>${esc(d.label)}</b><br/>论文数：<b>${fmt(d.value)}</b> 篇（占切片 ${pct(d.share)}）${idShare}${fnShare}`;
              },
            },
            grid: { left: 126, right: 24, top: 14, bottom: 24 },
            xAxis: { type: "value", name: "论文数" },
            yAxis: { type: "category", inverse: true, data: fbPlot.map((x) => x.label) },
            series: [
              {
                type: "bar",
                data: fbPlot.map((x) => ({
                  value: x.works,
                  code: x.code,
                  label: x.label,
                  share: x.share,
                  identifiable_share: x.identifiable_share,
                  funded_share: x.funded_share,
                  itemStyle: {
                    color: x.code === "unknown" ? "#cbd5e1" : (x.code === "unfunded" ? "#64748b" : "#1f5a8a"),
                  },
                })),
              },
            ],
          },
          (p) => { if (p.data?.code) openWorksDrawer(`基金类别：${p.data.label}`, { fund_level: p.data.code }); }
        );

        const pts = data.scatter || [];
        if (!pts.length) {
          emptyChart("cn-cited-scatter", "当前样本未包含被引或下载量数值。");
        } else {
          mountChart("cn-cited-scatter", {
            tooltip: {
              formatter: (p) => {
                const d = p.data;
                return `<b>${esc((d.title || "").slice(0, 48))}</b><br/>《${esc(d.journal_name)}》（${esc(d.pub_year)}）<br/>被引：<b>${fmt(d.citations)}</b> · 下载：<b>${fmt(d.downloads)}</b>`;
              },
            },
            grid: { left: 56, right: 24, top: 20, bottom: 40 },
            xAxis: { type: "value", name: "下载频次", nameLocation: "middle", nameGap: 26 },
            yAxis: { type: "value", name: "被引频次" },
            series: [{ type: "scatter", symbolSize: 10, data: pts.map((w) => ({ ...w, value: [w.downloads || 0, w.citations || 0], itemStyle: { color: LAYER_STYLES[w.layer]?.color || "#002147", opacity: 0.8 } })) }],
          });
        }
      }

      $("cn-cited-table").innerHTML = tableShell(
        ["篇名与作者", "来源期刊", "类型", "年份", "基金类别", "被引", "下载"],
        (data.items || []).map(
          (w) => `<tr class="border-t border-stone-100 hover:bg-stone-50">
            <td class="px-3 py-2.5 max-w-md">
              <div class="font-medium text-[#111827] leading-snug">${w.cnki_url ? `<a href="${esc(safeHttpUrl(w.cnki_url) || "#")}" target="_blank" rel="noopener" class="hover:text-[#002147] underline-offset-2 hover:underline">${esc(w.title)}</a>` : esc(w.title)}</div>
              <div class="text-[11px] text-stone-500 mt-0.5">${esc((w.authors || []).slice(0, 4).join("、"))}${w.first_institution ? ` · ${esc(w.first_institution)}` : ""}</div>
            </td>
            <td class="px-3 py-2 text-stone-600 whitespace-nowrap">${layerBadge(w.layer)} 《${esc(w.journal_name)}》</td>
            <td class="px-3 py-2 text-stone-500 whitespace-nowrap">${esc(w.article_type_label || "—")}</td>
            <td class="px-3 py-2 font-mono text-stone-500">${esc(w.pub_year || "—")}</td>
            <td class="px-3 py-2 text-stone-600 whitespace-nowrap">${esc(w.fund_label)}</td>
            <td class="px-3 py-2 font-mono font-semibold text-[#002147]">${fmt(w.citations)}</td>
            <td class="px-3 py-2 font-mono text-stone-600">${fmt(w.downloads)}</td>
          </tr>`
        )
      );
    });
  }

  // ==================== View 7: 中外学科画像对照（P0 全面修复） ====================
  async function loadCompareIntl() {
    return runViewLoad("compare_intl", async ({ signal, isStale }) => {
      const data = await api(`/api/cn-frontier/compare-intl?${params()}`, { signal });
      if (isStale()) return;

      if ($("cn-compare-meta")) {
        $("cn-compare-meta").textContent = `${data.from_year}–${data.to_year}：国内 ${fmt(data.cn_total_works)} 篇 vs 国际 L1+L2 ${fmt(data.intl_total_works)} 篇`;
      }
      if ($("cn-compare-filter-note") && data.filter_note) {
        $("cn-compare-filter-note").textContent = data.filter_note;
      }

      await ensureEcharts();
      if (isStale()) return;

      const orients = data.orientation_compare || [];
      if (!orients.length) {
        emptyChart("cn-compare-orient-chart");
      } else {
        mountChart("cn-compare-orient-chart", {
          tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
            formatter: (arr) => {
              const r = orients[arr[0].dataIndex];
              return `<b>${esc(r.label)}</b><br/>中国国内：${pct(r.cn_share)}（${fmt(r.cn_works)} 篇）<br/>国际 L1+L2：${pct(r.intl_share)}（${fmt(r.intl_works)} 篇）`;
            },
          },
          legend: { top: 0, textStyle: { fontSize: 11 } },
          grid: { left: 130, right: 24, top: 32, bottom: 24 },
          xAxis: { type: "value", name: "占比 (%)" },
          yAxis: { type: "category", inverse: true, data: orients.map((x) => x.label), axisLabel: { fontSize: 11 } },
          series: [
            { name: "中国国内", type: "bar", itemStyle: { color: "#002147" }, data: orients.map((x) => Number((x.cn_share * 100).toFixed(1))) },
            { name: "国际核心（L1+L2）", type: "bar", itemStyle: { color: "#2a6f68" }, data: orients.map((x) => Number((x.intl_share * 100).toFixed(1))) },
          ],
        });
      }

      const items = data.items || [];
      const comparableItems = items.filter((x) => x.comparability !== "unmapped");
      if (!comparableItems.length) {
        emptyChart("cn-compare-chart");
      } else {
        mountChart("cn-compare-chart", {
          tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
            formatter: (arr) => {
              const row = comparableItems[arr[0].dataIndex];
              return `<b>${esc(row.label)}</b>（${row.comparability === "direct" ? "直接可比" : "部分可比"}）<br/>国际编码：${esc((row.intl_topic_codes || []).join(" ∪ "))}<br/>中国国内占比：${pct(row.cn_share)}（${fmt(row.cn_works)} 篇）<br/>国际 L1+L2 占比：${pct(row.intl_share)}（${fmt(row.intl_works)} 篇）<br/>差值：${signedPct(row.diff_cn_minus_intl)}`;
            },
          },
          legend: { top: 0, textStyle: { fontSize: 11 } },
          grid: { left: 185, right: 28, top: 34, bottom: 26 },
          xAxis: { type: "value", name: "文献占比 (%)" },
          yAxis: { type: "category", inverse: true, data: comparableItems.map((x) => x.label), axisLabel: { fontSize: 11 } },
          series: [
            { name: "中国国内", type: "bar", itemStyle: { color: "#002147" }, data: comparableItems.map((x) => Number((x.cn_share * 100).toFixed(2))) },
            { name: "国际核心（L1+L2）", type: "bar", itemStyle: { color: "#2a6f68" }, data: comparableItems.map((x) => Number(((x.intl_share || 0) * 100).toFixed(2))) },
          ],
        });
      }

      const compBadge = (c) =>
        c === "direct"
          ? `<span class="px-1.5 py-0.5 bg-emerald-50 border border-emerald-200 text-emerald-800 text-[10px]">直接可比</span>`
          : c === "partial"
            ? `<span class="px-1.5 py-0.5 bg-amber-50 border border-amber-200 text-amber-800 text-[10px]">部分可比</span>`
            : `<span class="px-1.5 py-0.5 bg-stone-100 text-stone-500 text-[10px]">未建立可比口径</span>`;

      $("cn-compare-table").innerHTML = tableShell(
        ["对照议题", "口径状态", "实际国际编码", "国内篇数 / 占比", "国际 L1+L2 篇数 / 占比", "差值（国内 − 国际）", "口径说明"],
        items.map(
          (r) => `<tr class="border-t border-stone-100 hover:bg-stone-50">
            <td class="px-3 py-2 font-medium text-[#111827] whitespace-nowrap">${esc(r.label)}</td>
            <td class="px-3 py-2 whitespace-nowrap">${compBadge(r.comparability)}</td>
            <td class="px-3 py-2 font-mono text-[11px] text-stone-500 whitespace-nowrap">${r.intl_topic_codes?.length ? esc(r.intl_topic_codes.join(" + ")) : "—"}</td>
            <td class="px-3 py-2 font-mono text-[#002147] font-semibold whitespace-nowrap">${fmt(r.cn_works)} (${pct(r.cn_share)})</td>
            <td class="px-3 py-2 font-mono text-[#2d6a6a] whitespace-nowrap">${r.intl_works != null ? `${fmt(r.intl_works)} (${pct(r.intl_share)})` : "未映射"}</td>
            <td class="px-3 py-2 font-mono whitespace-nowrap ${r.diff_cn_minus_intl != null && r.diff_cn_minus_intl >= 0 ? "text-[#002147] font-semibold" : "text-[#2d6a6a]"}">${r.diff_cn_minus_intl != null ? signedPct(r.diff_cn_minus_intl) : "—"}</td>
            <td class="px-3 py-2 text-[11px] text-stone-500">${esc(r.comparability_note || "")}</td>
          </tr>`
        )
      );
    });
  }

  // ==================== View 8: 数据质量与逐刊覆盖矩阵 ====================
  function renderQualityHeatmap() {
    const data = state.qualityCache;
    if (!data) return;
    const mode = $("cn-quality-heat-mode")?.value || "all";
    const years = data.years || [];
    const heatBg = (v) => {
      if (!v) return "background:#f3f5f6;color:#9aaabd;";
      if (v < 10) return "background:#deedf0;color:#111827;";
      if (v < 50) return "background:#add9d6;color:#111827;";
      if (v < 100) return "background:#388e8d;color:#ffffff;";
      return "background:#002147;color:#ffffff;";
    };

    const head = `<thead class="bg-[#eef3f8] text-[#002147] sticky top-0 z-10">
      <tr>
        <th class="px-2.5 py-2 text-left border-b border-stone-300 sticky left-0 bg-[#eef3f8] z-20 whitespace-nowrap">期刊（分层）</th>
        ${years.map((y) => `<th class="px-1.5 py-2 text-center border-b border-stone-300 font-mono">${y}</th>`).join("")}
        <th class="px-2 py-2 text-right border-b border-stone-300 font-mono">合计</th>
      </tr>
    </thead>`;

    const totCells = years.map((y) => {
      const v = data.year_totals?.[String(y)]?.[mode] || 0;
      return `<td class="px-1.5 py-1.5 text-center font-mono font-bold bg-[#eef3f8] border-b border-stone-300">${v || "—"}</td>`;
    });
    const grandTot = years.reduce((acc, y) => acc + (data.year_totals?.[String(y)]?.[mode] || 0), 0);

    const rows = (data.journals || []).map((j) => {
      const rowTot = years.reduce((acc, y) => acc + (j.by_year?.[String(y)]?.[mode] || 0), 0);
      const foundedYr = Number(j.founded_year || 0);
      const cells = years
        .map((y) => {
          const v = j.by_year?.[String(y)]?.[mode] || 0;
          if (!v && foundedYr && y < foundedYr) {
            return `<td class="p-0.5 border-b border-stone-100 text-center">
              <span title="《${esc(j.name)}》创刊于 ${foundedYr} 年" class="block w-full py-1 px-0.5 text-[10px] rounded-xs select-none" style="background:#f8fafc;color:#cbd5e1;">未创刊</span>
            </td>`;
          }
          return `<td class="p-0.5 border-b border-stone-100 text-center">
            <button type="button" ${v ? `data-cn-heat-jid="${j.journal_id}" data-cn-heat-yr="${y}" data-cn-heat-mode="${mode}"` : "disabled"} class="w-full py-1 px-1 font-mono text-[11px] rounded-xs transition" style="${heatBg(v)}">${v || "—"}</button>
          </td>`;
        })
        .join("");
      return `<tr class="hover:bg-stone-50">
        <td class="px-2.5 py-1 border-b border-stone-100 sticky left-0 bg-white whitespace-nowrap z-10">
          <button type="button" class="text-left hover:text-[#002147] font-medium" data-cn-heat-jid="${j.journal_id}" data-cn-heat-mode="${mode}">${layerBadge(j.layer)} 《${esc(j.name)}》${foundedYr ? `<span class="ml-1 text-[10px] text-stone-400 font-mono">(${foundedYr}创)</span>` : ""}</button>
        </td>
        ${cells}
        <td class="px-2 py-1 text-right font-mono font-semibold text-[#002147] border-b border-stone-100">${fmt(rowTot)}</td>
      </tr>`;
    });

    $("cn-quality-heatmap").innerHTML = `${head}<tbody>
      <tr><td class="px-2.5 py-1.5 font-bold bg-[#eef3f8] border-b border-stone-300 sticky left-0 z-10">全部期刊年度合计</td>${totCells.join("")}<td class="px-2 py-1.5 text-right font-mono font-bold bg-[#eef3f8] border-b border-stone-300">${fmt(grandTot)}</td></tr>
      ${rows.join("")}
    </tbody>`;
  }

  async function loadQuality() {
    return runViewLoad("quality", async ({ signal, isStale }) => {
      const p = new URLSearchParams({
        from_year: $("cn-frontier-from")?.value || "2016",
        to_year: $("cn-frontier-to")?.value || "2026",
        data_mode: $("cn-frontier-data-mode")?.value || "all",
      });
      const data = await api(`/api/cn-frontier/quality-matrix?${p}`, { signal });
      if (isStale() || state.view !== "quality") return;
      state.qualityCache = data;

      const cov = data.global_coverage || {};
      const missing = (data.journals || []).filter(j => !j.raw_works && (!j.founded_year || j.founded_year <= data.to_year));
      $("cn-scope-note").textContent = "数据覆盖按全部启用期刊统计，仅受年份和数据层级影响。" +
        (missing.length ? `所选范围暂无题录（${missing.length} 刊）${missing.map(j => "《" + j.name + "》").join("、")}` : "");
      const qCards = [
        ["启用期刊 / 2024–2026 活跃", `${fmt(data.enabled_journals)} 刊 / ${fmt(data.recent_2024_2026_journals)} 刊`, `全区间有记录 ${fmt(data.active_journals)} 刊`],
        ["详情题录 / 目录补采", `${fmt(cov.full_meta_count)} / ${fmt(cov.toc_catalog_count)}`, `全库合计 ${fmt(cov.total)} 篇`],
        ["详情题录摘要 / 关键词", `${pct(cov.full_meta_abstract_rate)} / ${pct(cov.full_meta_keyword_rate)}`, `全库摘要 ${pct(cov.abstract_rate)}`],
        ["详情题录机构 / 有效基金", `${pct(cov.full_meta_inst_rate)} / ${pct(cov.fund_rate)}`, `可识别样本 ${fmt(cov.fund_identifiable)} · 未采 ${fmt(cov.fund_unknown)}`],
      ];
      $("cn-quality-kpis").innerHTML = qCards
        .map(
          ([label, val, note]) => `<div class="bg-white border border-[#cbd5e1] p-3.5">
            <div class="text-[11px] text-stone-500">${esc(label)}</div>
            <div class="font-editorial text-xl font-bold text-[#002147] mt-1">${val}</div>
            <div class="text-[11px] text-stone-400 mt-1">${esc(note)}</div>
          </div>`
        )
        .join("");

      if ($("cn-quality-heatmap-title")) {
        $("cn-quality-heatmap-title").textContent = `${fmt(data.enabled_journals)} 种现刊 × 年度（${data.from_year}–${data.to_year}）覆盖热力矩阵`;
      }
      renderQualityHeatmap();

      $("cn-quality-audit-table").innerHTML = tableShell(
        ["期刊名称", "ISSN", "分层", "覆盖年份", "总计 / 纳入", "完整 / 目录", "摘要率", "机构率", "基金率"],
        (data.journals || []).map((j) => `<tr class="border-t border-stone-100 hover:bg-stone-50">
            <td class="px-2.5 py-2 font-medium text-[#111827] whitespace-nowrap">《${esc(j.name)}》${j.hybrid_filter ? `<span class="ml-1 text-[10px] text-amber-800">(逐篇)</span>` : ""}</td>
            <td class="px-2.5 py-2 font-mono text-[11px] text-stone-500 whitespace-nowrap">${esc(j.issn || "—")}</td>
            <td class="px-2.5 py-2 whitespace-nowrap">${layerBadge(j.layer)}</td>
            <td class="px-2.5 py-2 font-mono text-stone-600 whitespace-nowrap">${j.min_year ? `${j.min_year}–${j.max_year} (${j.years_covered}年)` : "—"}</td>
            <td class="px-2.5 py-2 font-mono whitespace-nowrap">${fmt(j.raw_works)} / <b class="text-[#002147]">${fmt(j.included_works)}</b></td>
            <td class="px-2.5 py-2 font-mono text-stone-600 whitespace-nowrap">${fmt(j.full_meta_works || 0)} / ${fmt(j.toc_catalog_works || 0)}</td>
            <td class="px-2.5 py-2 font-mono">${pct(j.abstract_rate)}</td>
            <td class="px-2.5 py-2 font-mono">${pct(j.inst_rate)}</td>
            <td class="px-2.5 py-2 font-mono">${j.fund_rate == null ? '<span class="text-stone-400">未采</span>' : pct(j.fund_rate)}</td>
          </tr>`)
      );
    });
  }

  // ==================== Chinese Works Evidence Drawer ====================
  function ensureDrawer() {
    if ($("cn-frontier-drawer")) return;
    const bd = document.createElement("div");
    bd.id = "cn-frontier-drawer-backdrop";
    bd.className = "hidden fixed inset-0 bg-black/35 z-40";
    document.body.appendChild(bd);

    const aside = document.createElement("aside");
    aside.id = "cn-frontier-drawer";
    aside.setAttribute("role", "dialog");
    aside.setAttribute("aria-modal", "true");
    aside.setAttribute("aria-labelledby", "cn-drawer-heading");
    aside.className = "hidden fixed top-0 right-0 h-full w-full sm:w-[540px] bg-white border-l border-[#cbd5e1] z-50 shadow-2xl overflow-y-auto";
    aside.innerHTML = `
      <div class="sticky top-0 bg-white/95 border-b border-[#cbd5e1] px-4 sm:px-5 py-3.5 flex items-center justify-between gap-2 z-10">
        <div class="font-editorial text-sm sm:text-base font-bold text-[#111827] truncate" id="cn-drawer-heading">中文证据论文</div>
        <button type="button" id="cn-drawer-close" class="px-3 py-1.5 border border-stone-300 text-xs text-stone-600 hover:border-[#002147] shrink-0">关闭</button>
      </div>
      <div id="cn-drawer-body" class="p-4 sm:p-5 pb-24 space-y-3"></div>`;
    document.body.appendChild(aside);

    const close = () => {
      aside.classList.add("hidden");
      bd.classList.add("hidden");
    };
    bd.addEventListener("click", close);
    $("cn-drawer-close").addEventListener("click", close);
  }

  async function openWorksDrawer(title, extraParams = {}, page = 1) {
    const seq = ++state.drawerSeq;
    ensureDrawer();
    const curPage = Math.max(1, Number(page) || 1);
    const perPage = 30;
    state.drawerState = { title, extraParams, page: curPage };
    const aside = $("cn-frontier-drawer");
    $("cn-drawer-heading").textContent = title;
    $("cn-drawer-body").innerHTML = `<div class="py-10 text-center text-xs text-stone-400">正在加载第 ${curPage} 页中文论文列表…</div>`;
    aside.classList.remove("hidden");
    $("cn-frontier-drawer-backdrop").classList.remove("hidden");
    try {
      const qParams = params({ ...extraParams, page: curPage, per_page: perPage });
      if (extraParams.layer && state.view === "overview") {
        // The four channel cards show the entire screening funnel.
        for (const key of ["index_tier", "domain_code", "fund_level", "article_type", "exclude_lis", "exclude_comm", "exclude_general"]) qParams.delete(key);
        qParams.set("scope_mode", "filtered");
      }
      if (state.view === "community" && !extraParams.index_tier && $("cn-inst-type-filter")?.value && (extraParams.institution || extraParams.province)) {
        qParams.set("inst_type", $("cn-inst-type-filter").value);
      }
      const exportParams = new URLSearchParams(qParams);
      exportParams.delete("page");
      exportParams.delete("per_page");
      const data = await api(`/api/cn-frontier/works?${qParams}`);
      if (seq !== state.drawerSeq) return;
      const items = data.items || [];
      const total = Number(data.total || 0);
      const pages = Math.max(1, Math.ceil(total / perPage));
      const startIdx = total ? (curPage - 1) * perPage + 1 : 0;
      const endIdx = total ? Math.min((curPage - 1) * perPage + items.length, total) : 0;
      const canJump = Boolean(extraParams.q || extraParams.keyword || extraParams.journal_id || extraParams.article_type || extraParams.research_object || extraParams.discipline_code);
      $("cn-drawer-body").innerHTML =
        `<div class="flex flex-wrap items-center justify-between gap-2 text-xs text-stone-500 pb-2 border-b border-stone-200">
          <span>共匹配 <b class="text-[#002147]">${fmt(total)}</b> 篇（第 ${curPage} / ${pages} 页 · ${fmt(startIdx)}–${fmt(endIdx)}）</span>
          <div class="flex flex-wrap items-center gap-2.5">
            ${canJump ? `<button type="button" id="cn-drawer-jump-search" class="text-[#002147] hover:underline font-medium">在检索页查看 →</button>` : ""}
            <a href="/api/cn-frontier/export/works.csv?${exportParams}" class="text-[#002147] hover:underline font-medium">CSV ↓</a>
            <a href="/api/cn-frontier/export/bibtex?${exportParams}" class="text-[#002147] hover:underline font-medium">BibTeX ↓</a>
          </div>
        </div>` +
        (items
          .map(
            (w) => {
              const url = cnWorkUrl(w);
              return `<article class="border border-[#cbd5e1] bg-[#f8fafc] p-3 space-y-1.5 text-xs">
              <div class="flex flex-wrap items-center gap-1.5">
                ${layerBadge(w.layer)}
                ${relBadge(w.pub_relevance)}
                <span class="font-semibold text-[#002147]">《${esc(w.journal_name)}》</span>
                <span class="font-mono text-stone-400">${esc(w.pub_year || "—")}${w.issue ? `(${esc(w.issue)})` : ""}${w.pages ? `:${esc(w.pages)}` : ""}</span>
                ${w.data_tier === "toc_catalog" ? `<span class="px-1.5 py-0.5 bg-white border border-stone-200 text-stone-500 text-[10px]">目录补采</span>` : `<span class="text-stone-400">· 引 ${fmt(w.citations)} / 载 ${fmt(w.downloads)}</span>`}
              </div>
              <div class="font-semibold text-sm text-[#111827] leading-snug">
                ${url ? `<a href="${esc(url)}" target="_blank" rel="noopener" class="hover:text-[#002147] hover:underline">${esc(w.title)}</a>` : esc(w.title)}
              </div>
              <div class="text-[11px] text-stone-600">${esc((w.authors || []).join("、"))}${w.first_institution ? ` · ${esc(w.first_institution)}` : ""}${w.province ? `（${esc(w.province)}）` : ""}</div>
              <div class="flex flex-wrap gap-1 text-[10px]">
                ${w.article_type_label ? `<span class="px-1.5 py-0.5 bg-white border border-stone-200 text-stone-600">${esc(w.article_type_label)}</span>` : ""}
                ${w.object_label ? `<span class="px-1.5 py-0.5 bg-white border border-stone-200 text-stone-600">${esc(w.object_label)}</span>` : ""}
              </div>
              ${w.keywords?.length ? `<div class="flex flex-wrap gap-1">${w.keywords.map((k) => `<span class="px-1.5 py-0.5 bg-white border border-stone-200 text-[10px] text-stone-600">${esc(k)}</span>`).join("")}</div>` : ""}
              ${w.abstract ? `<p class="text-xs text-stone-600 leading-relaxed line-clamp-2">${esc(w.abstract)}</p>` : ""}
              ${cnAbstractCredit(w)}
              ${w.fund_raw ? `<div class="text-[10px] text-[#2d6a6a]">基金：${esc(w.fund_raw)}</div>` : ""}
              ${cnRenderWorkActions(w)}
            </article>`;
            }
          )
          .join("") || `<div class="py-10 text-center text-xs text-stone-400">当前筛选条件下暂无已导入论文。</div>`) +
        (total > perPage
          ? `<div class="pt-3 flex items-center justify-center gap-3 text-xs border-t border-stone-200">
              <button type="button" id="cn-drawer-prev" ${curPage <= 1 ? "disabled" : ""} class="px-3 py-1.5 border border-[#cbd5e1] bg-white disabled:opacity-40 hover:border-[#002147]">← 上一页</button>
              <span class="font-mono text-stone-600">第 ${curPage} / ${pages} 页</span>
              <button type="button" id="cn-drawer-next" ${curPage >= pages ? "disabled" : ""} class="px-3 py-1.5 border border-[#cbd5e1] bg-white disabled:opacity-40 hover:border-[#002147]">下一页 →</button>
            </div>`
          : "");
      $("cn-drawer-prev")?.addEventListener("click", () => {
        openWorksDrawer(title, extraParams, Math.max(1, curPage - 1));
        aside.scrollTo({ top: 0, behavior: "smooth" });
      });
      $("cn-drawer-next")?.addEventListener("click", () => {
        openWorksDrawer(title, extraParams, Math.min(pages, curPage + 1));
        aside.scrollTo({ top: 0, behavior: "smooth" });
      });
      $("cn-drawer-jump-search")?.addEventListener("click", () => {
        closeDrawers();
        jumpToSearch({
          q: extraParams.q || extraParams.keyword || "",
          journal_id: extraParams.journal_id || "",
          article_type: extraParams.article_type || "",
          research_object: extraParams.research_object || "",
          discipline_code: extraParams.discipline_code || "",
          exact_year: extraParams.exact_year || null,
          rel: "all_research",
        });
      });
    } catch (err) {
      if (seq !== state.drawerSeq) return;
      $("cn-drawer-body").innerHTML = `<div class="py-10 text-center text-xs text-red-600">${esc(err?.message || "加载失败")}</div>`;
    }
  }

  function setTopicPane(pane) {
    const nextPane = pane === "methods" ? "methods" : "topics";
    if (state.topicPane && state.topicPane !== nextPane) {
      disposeAllCharts();
    }
    state.topicPane = nextPane;
    $("cn-pane-topics")?.classList.toggle("hidden", state.topicPane !== "topics");
    $("cn-pane-methods")?.classList.toggle("hidden", state.topicPane !== "methods");
    document.querySelectorAll(".cn-topic-pane-btn").forEach((b) => {
      const on = b.dataset.cnTopicPane === state.topicPane;
      b.classList.toggle("bg-[#002147]", on);
      b.classList.toggle("text-white", on);
      b.classList.toggle("text-[#374151]", !on);
      b.classList.toggle("hover:bg-white", !on);
    });
    if (state.topicPane === "methods") loadMethodsTheory();
    else loadTopics();
  }

  function switchView(view) {
    // Map legacy view names seamlessly into the streamlined 7-tab structure
    const wantMethodsPane = view === "methods_theory" || view === "funds_cited";
    const alias = { journals_topics: "topics", regions_insts: "community", authors: "community", funds_cited: "topics", methods_theory: "topics" };
    const nextView = alias[view] || view || "overview";
    if (state.view && state.view !== nextView) {
      disposeAllCharts();
    }
    state.view = nextView;
    document.querySelectorAll(".cn-frontier-view").forEach((el) => el.classList.add("hidden"));
    $(`cn-frontier-view-${state.view}`)?.classList.remove("hidden");
    document.querySelectorAll(".cn-frontier-sub-btn").forEach((btn) => {
      const active = btn.dataset.cnView === state.view;
      btn.classList.toggle("sub-tab-active", active);
      btn.classList.toggle("border-[#cbd5e1]", !active);
      btn.classList.toggle("bg-white", !active);
      btn.classList.toggle("text-[#374151]", !active);
    });
    const fixed = ["quality", "positioning"].includes(state.view);
    const note = $("cn-scope-note");
    note.classList.toggle("hidden", !fixed);
    note.textContent = state.view === "quality"
      ? "数据覆盖按全部启用期刊统计，仅受年份和数据层级影响。点击单元格可查看相应题录。"
      : "学科定位使用固定参照组，仅应用年份、数据层级和排除 L2 选项。";
    for (const id of ["scope", "index-tier", "domain", "fund", "article-type", "exclude-lis", "exclude-comm", "exclude-general"]) {
      const field = $(`cn-frontier-${id}`);
      field.disabled = fixed && (id !== "exclude-general" || state.view === "quality");
      field.style.opacity = field.disabled ? "0.45" : "";
    }
    if (state.view === "overview") loadOverview();
    if (state.view === "search") loadSearch(state.searchPage || 1);
    if (state.view === "positioning") loadPositioning();
    if (state.view === "citations") loadCitations();
    if (state.view === "kg") loadKg();
    if (state.view === "topics") setTopicPane(wantMethodsPane ? "methods" : state.topicPane);
    if (state.view === "community") loadCommunity();
    if (state.view === "compare_intl") loadCompareIntl();
    if (state.view === "quality") loadQuality();
    saveCnState();
  }

  function closeDrawers() {
    let closed = false;
    ["cn-kg-ego-card", "cn-kg-inst-card"].forEach((cid) => {
      const card = $(cid);
      if (card && card.dataset.pseudoFs === "1") {
        card.dataset.pseudoFs = "0";
        card.setAttribute("style", card.dataset.prevStyle || "");
        document.body.style.overflow = "";
        const btnId = cid === "cn-kg-ego-card" ? "cn-kg-fullscreen-btn" : "cn-kg-inst-fullscreen-btn";
        if ($(btnId)) $(btnId).textContent = "全屏查看";
        closed = true;
      }
    });
    const el = $("cn-frontier-drawer");
    if (el && !el.classList.contains("hidden")) {
      el.classList.add("hidden");
      $("cn-frontier-drawer-backdrop")?.classList.add("hidden");
      return true;
    }
    return closed;
  }

  async function mount(initialView) {
    let restoredView = "";
    if (!state.mounted) {
      state.meta = await api("/api/cn-frontier/meta");
      renderMetaBanner();
      const restored = restoreCnState();
      if (restored?.view) restoredView = restored.view;
      if (restored?.s_journal && $("cn-s-journal")) $("cn-s-journal").value = String(restored.s_journal);

      document.querySelectorAll(".cn-frontier-sub-btn").forEach((btn) => {
        btn.addEventListener("click", () => switchView(btn.dataset.cnView));
      });
      document.querySelectorAll(".cn-topic-pane-btn").forEach((btn) => {
        btn.addEventListener("click", () => setTopicPane(btn.dataset.cnTopicPane));
      });
      document.querySelectorAll(".cn-fund-mode-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.fundChartMode = btn.dataset.cnFundMode || "identifiable";
          document.querySelectorAll(".cn-fund-mode-btn").forEach((b) => {
            const on = b.dataset.cnFundMode === state.fundChartMode;
            b.classList.toggle("bg-[#002147]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-[#374151]", !on);
          });
          loadMethodsTheory();
        });
      });
      $("cn-filter-more-btn")?.addEventListener("click", () => {
        const panel = $("cn-filter-more-panel");
        if (!panel) return;
        const hidden = panel.classList.toggle("hidden");
        $("cn-filter-more-btn").setAttribute("aria-expanded", String(!hidden));
        $("cn-filter-more-btn").textContent = hidden ? "更多筛选 ▾" : "收起筛选 ▴";
      });
      $("cn-s-adv-btn")?.addEventListener("click", () => {
        const panel = $("cn-s-adv-panel");
        if (!panel) return;
        const hidden = panel.classList.toggle("hidden");
        $("cn-s-adv-btn").textContent = hidden ? "按刊群 / 学科 / 类型筛选 ▾" : "收起高级筛选 ▴";
      });
      function refreshFilters(yearChange = false) {
        state.searchPage = 1;
        state.kgInstOffset = 0;
        if (yearChange) state.searchExactYear = null;
        switchView(state.view);
      }
      $("cn-frontier-apply")?.addEventListener("click", () => refreshFilters(true));
      ["cn-frontier-scope", "cn-frontier-index-tier", "cn-frontier-data-mode", "cn-frontier-domain", "cn-frontier-article-type", "cn-frontier-fund", "cn-frontier-exclude-general", "cn-frontier-exclude-lis", "cn-frontier-exclude-comm"].forEach((id) => {
        $(id)?.addEventListener("change", () => {
          if (id === "cn-frontier-scope") $("cn-s-rel").value = "inherit";
          if (id === "cn-frontier-article-type") $("cn-s-atype").value = $(id).value;
          refreshFilters();
        });
      });
      document.querySelectorAll(".cn-tier-mode-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.tierCompareMode = btn.dataset.cnTierMode || "exclusive";
          document.querySelectorAll(".cn-tier-mode-btn").forEach((b) => {
            const on = b.dataset.cnTierMode === state.tierCompareMode;
            b.classList.toggle("bg-[#002147]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-[#374151]", !on);
          });
          loadTierCoauthOnly().catch((e) => console.error("[CN tier-coauth]", e));
        });
      });
      document.querySelectorAll(".cn-year-preset").forEach((btn) => {
        btn.addEventListener("click", () => {
          const [fy, ty] = (btn.dataset.cnYearPreset || "2016-2026").split("-");
          if ($("cn-frontier-from")) $("cn-frontier-from").value = fy;
          if ($("cn-frontier-to")) $("cn-frontier-to").value = ty;
          document.querySelectorAll(".cn-year-preset").forEach((b) => {
            const on = b.dataset.cnYearPreset === btn.dataset.cnYearPreset;
            b.classList.toggle("bg-[#002147]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("border-[#002147]", on);
            b.classList.toggle("bg-white", !on);
            b.classList.toggle("text-[#374151]", !on);
          });
          refreshFilters(true);
        });
      });

      // Search panel listeners
      $("cn-s-run")?.addEventListener("click", () => loadSearch(1));
      $("cn-s-q")?.addEventListener("keydown", (e) => { if (e.key === "Enter") loadSearch(1); });
      ["cn-s-qmode", "cn-s-rel", "cn-s-jgroup", "cn-s-journal", "cn-s-atype", "cn-s-object", "cn-s-disc", "cn-s-sort"].forEach((id) => {
        $(id)?.addEventListener("change", () => {
          if (id === "cn-s-rel") searchScopeChanged();
          if (id === "cn-s-atype") $("cn-frontier-article-type").value = $(id).value;
          loadSearch(1);
        });
      });
      $("cn-s-reset")?.addEventListener("click", () => {
        if ($("cn-s-q")) $("cn-s-q").value = "";
        $("cn-s-rel").value = "inherit";
        $("cn-s-sort").value = "year_desc";
        $("cn-s-qmode").value = "or";
        $("cn-frontier-article-type").value = "";
        if ($("cn-s-jgroup")) $("cn-s-jgroup").value = "";
        if ($("cn-s-journal")) $("cn-s-journal").value = "";
        if ($("cn-s-atype")) $("cn-s-atype").value = "";
        if ($("cn-s-object")) $("cn-s-object").value = "";
        if ($("cn-s-disc")) $("cn-s-disc").value = "";
        state.searchExactYear = null;
        loadSearch(1);
      });
      $("cn-s-clear-year")?.addEventListener("click", () => {
        state.searchExactYear = null;
        loadSearch(1);
      });
      $("cn-search-export-csv")?.addEventListener("click", () => {
        exportWorks("works.csv");
      });
      $("cn-search-export-bib")?.addEventListener("click", () => {
        exportWorks("bibtex");
      });

      $("cn-inst-type-filter")?.addEventListener("change", loadCommunity);
      $("cn-author-sort")?.addEventListener("change", loadCommunity);
      $("cn-cited-metric")?.addEventListener("change", loadMethodsTheory);
      $("cn-quality-heat-mode")?.addEventListener("change", renderQualityHeatmap);
      $("cn-cit-show-all-btn")?.addEventListener("click", () => {
        state.citShowAllNodes = !state.citShowAllNodes;
        renderCitationGraph();
      });
      $("cn-cit-cross-layer-btn")?.addEventListener("click", () => {
        state.citCrossLayerOnly = !state.citCrossLayerOnly;
        $("cn-cit-cross-layer-btn").textContent = `仅看跨层级互引：${state.citCrossLayerOnly ? "开" : "关"}`;
        $("cn-cit-cross-layer-btn").classList.toggle("bg-[#002147]", state.citCrossLayerOnly);
        $("cn-cit-cross-layer-btn").classList.toggle("text-white", state.citCrossLayerOnly);
        $("cn-cit-cross-layer-btn").classList.toggle("border-[#002147]", state.citCrossLayerOnly);
        renderCitationGraph();
      });

      // KG view controls
      const runKgSearchInput = async () => {
        const val = ($("cn-kg-input")?.value || "").trim() || state.kgValue || "AIGC";
        let et = $("cn-kg-type")?.value || "";
        let targetVal = val;
        let targetLbl = val;
        if (!et) {
          try {
            const sug = await api(`/api/cn-frontier/kg/suggest?${new URLSearchParams({ q: val, limit: "5" })}`);
            const best = (sug.items || []).find((x) => x.entity_value === val || x.label === val || x.label === `《${val}》`) || (sug.items || [])[0];
            if (best) {
              et = best.entity_type;
              targetVal = best.entity_value;
              targetLbl = best.label;
            }
          } catch (_) {}
        }
        pivotKg(et || "concept", targetVal, targetLbl);
      };
      $("cn-kg-go")?.addEventListener("click", runKgSearchInput);
      $("cn-kg-input")?.addEventListener("keydown", (e) => {
        if (e.key === "Enter") runKgSearchInput();
      });
      $("cn-kg-input")?.addEventListener("input", (e) => {
        if (state.kgSuggestTimer) clearTimeout(state.kgSuggestTimer);
        state.kgSuggestTimer = setTimeout(() => loadKgSuggest(e.target.value), 200);
      });
      document.addEventListener("click", (e) => {
        if (!e.target.closest("#cn-kg-input") && !e.target.closest("#cn-kg-suggest-list")) {
          $("cn-kg-suggest-list")?.classList.add("hidden");
        }
      });
      document.querySelectorAll(".cn-kg-layout-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.kgLayout = btn.dataset.cnKgLayout || "radial";
          document.querySelectorAll(".cn-kg-layout-btn").forEach((b) => {
            const on = b.dataset.cnKgLayout === state.kgLayout;
            b.classList.toggle("bg-[#002147]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-[#374151]", !on);
          });
          renderKgChart();
        });
      });
      $("cn-kg-cross-btn")?.addEventListener("click", () => {
        state.kgShowCross = !state.kgShowCross;
        $("cn-kg-cross-btn").textContent = `跨环连边：${state.kgShowCross ? "开" : "关"}`;
        $("cn-kg-cross-btn").classList.toggle("bg-[#002147]", state.kgShowCross);
        $("cn-kg-cross-btn").classList.toggle("text-white", state.kgShowCross);
        $("cn-kg-cross-btn").classList.toggle("border-[#002147]", state.kgShowCross);
        $("cn-kg-cross-btn").classList.toggle("bg-white", !state.kgShowCross);
        $("cn-kg-cross-btn").classList.toggle("text-[#374151]", !state.kgShowCross);
        $("cn-kg-cross-btn").classList.toggle("border-[#cbd5e1]", !state.kgShowCross);
        renderKgChart();
      });
      $("cn-kg-density")?.addEventListener("change", () => {
        state.kgDensity = Number($("cn-kg-density")?.value || 6);
        loadKg();
      });
      document.querySelectorAll(".cn-kg-viewmode-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.kgViewMode = btn.dataset.cnKgViewmode === "list" ? "list" : "graph";
          state.kgViewModeUserSet = true;
          syncKgViewModeUI();
        });
      });
      $("cn-kg-fullscreen-btn")?.addEventListener("click", () => {
        if (state.kgViewMode === "list") {
          state.kgViewMode = "graph";
          state.kgViewModeUserSet = true;
          syncKgViewModeUI();
        }
        toggleCardFullscreen("cn-kg-ego-card", "cn-kg-fullscreen-btn", "cn-kg-chart");
      });
      $("cn-kg-inst-fullscreen-btn")?.addEventListener("click", () => {
        toggleCardFullscreen("cn-kg-inst-card", "cn-kg-inst-fullscreen-btn", "cn-kg-inst-chart");
      });
      document.addEventListener("fullscreenchange", () => {
        const fsEl = document.fullscreenElement;
        if ($("cn-kg-fullscreen-btn")) $("cn-kg-fullscreen-btn").textContent = fsEl?.id === "cn-kg-ego-card" ? "退出全屏" : "全屏查看";
        if ($("cn-kg-inst-fullscreen-btn")) $("cn-kg-inst-fullscreen-btn").textContent = fsEl?.id === "cn-kg-inst-card" ? "退出全屏" : "全屏查看";
        setTimeout(() => {
          Object.values(state.charts).forEach((c) => { try { c.resize(); } catch (_) {} });
        }, 120);
      });
      // Single-item work action delegation (works in BOTH search results and slide-over drawer!)
      document.addEventListener("click", (e) => {
        const actBtn = e.target.closest("[data-cn-act]");
        if (!actBtn) return;
        const wid = String(actBtn.dataset.cnWid || "");
        const w = state.workCache[wid];
        if (!w) return;
        const act = actBtn.dataset.cnAct;
        if (act === "copy-cite") {
          const text = cnFormatGb7714(w);
          const done = () => typeof showToast === "function" && showToast("已复制 GB/T 7714 引用");
          if (navigator.clipboard?.writeText) {
            navigator.clipboard.writeText(text).then(done).catch(() => {
              const ta = document.createElement("textarea");
              ta.value = text;
              document.body.appendChild(ta);
              ta.select();
              try { document.execCommand("copy"); done(); } catch (_) {}
              ta.remove();
            });
          } else {
            const ta = document.createElement("textarea");
            ta.value = text;
            document.body.appendChild(ta);
            ta.select();
            try { document.execCommand("copy"); done(); } catch (_) {}
            ta.remove();
          }
        } else if (act === "dl-bib") {
          const blob = new Blob([cnFormatBibtex(w)], { type: "application/x-bibtex;charset=utf-8" });
          const u = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = u;
          a.download = `cn_pub_${w.id}.bib`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(u), 1000);
        } else if (act === "save") {
          if (typeof window.saveExternalPaper === "function") {
            window.saveExternalPaper(cnBuildSavedPaper(w), actBtn);
          }
        }
      });
      syncKgViewModeUI();
      // Multi-graph mode switchers (Ego / Hotspots / Institution / Publishing / Method)
      document.querySelectorAll(".cn-kg-mode-btn").forEach((btn) => {
        btn.addEventListener("click", () => setKgMode(btn.dataset.cnKgMode || "ego"));
      });
      document.querySelectorAll(".cn-kg-worktab-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.kgWorkTab = btn.dataset.cnKgWorktab || "recent";
          document.querySelectorAll(".cn-kg-worktab-btn").forEach((b) => {
            const on = b.dataset.cnKgWorktab === state.kgWorkTab;
            b.classList.toggle("bg-[#002147]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-[#374151]", !on);
          });
          renderKgEgoWorks();
        });
      });
      document.querySelectorAll(".cn-kg-hotwin-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.kgHotWin = Number(btn.dataset.cnKgHotwin || 2);
          document.querySelectorAll(".cn-kg-hotwin-btn").forEach((b) => {
            const on = Number(b.dataset.cnKgHotwin) === state.kgHotWin;
            b.classList.toggle("bg-[#002147]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-[#374151]", !on);
          });
          loadKgHotspots();
        });
      });
      $("cn-kg-hot-cap")?.addEventListener("change", () => {
        state.kgHotCap = Number($("cn-kg-hot-cap")?.value || 24);
        loadKgHotspots();
      });
      document.querySelectorAll(".cn-kg-hotlist-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.kgHotList = btn.dataset.cnKgHotlist || "latest";
          document.querySelectorAll(".cn-kg-hotlist-btn").forEach((b) => {
            const on = b.dataset.cnKgHotlist === state.kgHotList;
            b.classList.toggle("bg-[#002147]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-[#374151]", !on);
          });
          renderKgHotWorks();
        });
      });
      document.querySelectorAll(".cn-kg-instmode-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.kgInstMode = btn.dataset.cnKgInstmode || "topic";
          document.querySelectorAll(".cn-kg-instmode-btn").forEach((b) => {
            const on = b.dataset.cnKgInstmode === state.kgInstMode;
            b.classList.toggle("bg-[#002147]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-[#374151]", !on);
          });
          loadKgInstitutions();
        });
      });
      $("cn-kg-inst-type")?.addEventListener("change", () => {
        state.kgInstType = $("cn-kg-inst-type")?.value || "";
        state.kgInstOffset = 0;
        loadKgInstitutions();
      });
      $("cn-kg-inst-cap")?.addEventListener("change", () => {
        state.kgInstCap = $("cn-kg-inst-cap")?.value || "50";
        state.kgInstOffset = 0;
        loadKgInstitutions();
      });
      $("cn-kg-inst-rank-filter")?.addEventListener("input", (e) => {
        state.kgInstRankFilter = e.target.value || "";
        renderKgInstRanking(_instSelectFn);
      });
      $("cn-kg-inst-export-csv")?.addEventListener("click", () => {
        window.location.href = `/api/cn-frontier/kg/institutions/export.csv?${params({ inst_type: state.kgInstType })}`;
      });
      document.querySelectorAll(".cn-kg-pubmode-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.kgPubMode = btn.dataset.cnKgPubmode || "flow";
          document.querySelectorAll(".cn-kg-pubmode-btn").forEach((b) => {
            const on = b.dataset.cnKgPubmode === state.kgPubMode;
            b.classList.toggle("bg-[#002147]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-[#374151]", !on);
          });
          loadKgPublishing();
        });
      });
      $("cn-kg-pub-cap")?.addEventListener("change", () => {
        state.kgPubCap = Number($("cn-kg-pub-cap")?.value || 20);
        loadKgPublishing();
      });
      document.querySelectorAll(".cn-kg-methmode-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.kgMethMode = btn.dataset.cnKgMethmode || "theory_topic";
          document.querySelectorAll(".cn-kg-methmode-btn").forEach((b) => {
            const on = b.dataset.cnKgMethmode === state.kgMethMode;
            b.classList.toggle("bg-[#002147]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-[#374151]", !on);
          });
          loadKgMethods();
        });
      });
      $("cn-kg-export-gexf")?.addEventListener("click", exportKgGexf);
      $("cn-kg-export-json")?.addEventListener("click", exportKgJson);
      $("cn-export-csv")?.addEventListener("click", () => {
        exportWorks("works.csv");
      });
      $("cn-export-bib")?.addEventListener("click", () => {
        exportWorks("bibtex");
      });

      // Delegated clicks across the whole CN workspace
      $("frontier-workspace-cn")?.addEventListener("click", (e) => {
        const jumpBtn = e.target.closest("[data-cn-jump-view]");
        if (jumpBtn) return switchView(jumpBtn.dataset.cnJumpView);

        const kgPivot = e.target.closest("[data-cn-kg-pivot]");
        if (kgPivot) {
          setKgMode("ego", false);
          if (state.view !== "kg") switchView("kg");
          return pivotKg(kgPivot.dataset.cnKgType, kgPivot.dataset.cnKgVal, kgPivot.dataset.cnKgLabel);
        }

        const kgTrailBtn = e.target.closest("[data-cn-kg-trail-idx]");
        if (kgTrailBtn) {
          const idx = Number(kgTrailBtn.dataset.cnKgTrailIdx);
          const step = state.kgTrail[idx];
          if (step) return pivotKg(step.entity_type, step.entity_value, step.label, idx);
        }

        const kgDimBtn = e.target.closest("[data-cn-kg-dim-toggle]");
        if (kgDimBtn) {
          const dim = kgDimBtn.dataset.cnKgDimToggle;
          state.kgHiddenDims[dim] = !state.kgHiddenDims[dim];
          const hidden = Boolean(state.kgHiddenDims[dim]);
          const col = state.kgData?.categories?.[dim]?.color || "#475569";
          kgDimBtn.classList.toggle("border-stone-200", hidden);
          kgDimBtn.classList.toggle("bg-stone-50", hidden);
          kgDimBtn.classList.toggle("text-stone-400", hidden);
          kgDimBtn.classList.toggle("line-through", hidden);
          kgDimBtn.classList.toggle("border-[#cbd5e1]", !hidden);
          kgDimBtn.classList.toggle("bg-white", !hidden);
          kgDimBtn.classList.toggle("text-[#111827]", !hidden);
          const dot = kgDimBtn.querySelector("span");
          if (dot) dot.style.background = hidden ? "#cbd5e1" : col;
          return renderKgChart();
        }

        const exBtn = e.target.closest("[data-cn-example]");
        if (exBtn) {
          if (state.view === "search") {
            $("cn-s-q").value = exBtn.dataset.cnExample;
            return loadSearch(1);
          }
          return jumpToSearch({ q: exBtn.dataset.cnExample, rel: "all_research" });
        }

        const cBtn = e.target.closest("[data-cn-search-concept]");
        if (cBtn) return openWorksDrawer(`本土概念：${cBtn.dataset.cnConceptName}`, { tracked_concept: cBtn.dataset.cnSearchConcept });

        const jJump = e.target.closest("[data-cn-jump-journal]");
        if (jJump) return jumpToSearch({ journal_id: jJump.dataset.cnJumpJournal, rel: "all_research" });

        const heatBtn = e.target.closest("[data-cn-heat-jid]");
        if (heatBtn) {
          const m = heatBtn.dataset.cnHeatMode || "all";
          const rel = m === "in" ? "publishing_all" : (m === "out" ? "excluded" : "all_raw");
          for (const key of ["domain", "fund", "article-type", "index-tier"]) $("cn-frontier-" + key).value = "";
          for (const key of ["general", "lis", "comm"]) $("cn-frontier-exclude-" + key).checked = false;
          return jumpToSearch({
            journal_id: heatBtn.dataset.cnHeatJid,
            exact_year: heatBtn.dataset.cnHeatYr ? Number(heatBtn.dataset.cnHeatYr) : null,
            rel,
          });
        }

        const el = e.target.closest("[data-cn-drill-journal],[data-cn-drill-layer],[data-cn-drill-domain],[data-cn-drill-topic],[data-cn-drill-method],[data-cn-drill-theory],[data-cn-drill-object],[data-cn-drill-atype],[data-cn-drill-inst],[data-cn-drill-author],[data-cn-drill-fund]");
        if (!el) return;
        const title = el.dataset.cnDrillTitle || "中文论文下钻";
        if (el.dataset.cnDrillFund) return openWorksDrawer(title, { fund_level: el.dataset.cnDrillFund });
        if (el.dataset.cnDrillJournal) return openWorksDrawer(title, { journal_id: el.dataset.cnDrillJournal });
        if (el.dataset.cnDrillLayer) return openWorksDrawer(title, { layer: el.dataset.cnDrillLayer });
        if (el.dataset.cnDrillDomain) return openWorksDrawer(title, { domain_code: el.dataset.cnDrillDomain });
        if (el.dataset.cnDrillTopic) return openWorksDrawer(title, { topic_code: el.dataset.cnDrillTopic });
        if (el.dataset.cnDrillMethod) return openWorksDrawer(title, { method_code: el.dataset.cnDrillMethod });
        if (el.dataset.cnDrillTheory) return openWorksDrawer(title, { theory_code: el.dataset.cnDrillTheory });
        if (el.dataset.cnDrillObject) return openWorksDrawer(title, { research_object: el.dataset.cnDrillObject });
        if (el.dataset.cnDrillAtype) return openWorksDrawer(title, { article_type: el.dataset.cnDrillAtype });
        if (el.dataset.cnDrillInst) return openWorksDrawer(title, { institution: el.dataset.cnDrillInst });
        if (el.dataset.cnDrillAuthor) return openWorksDrawer(title, { author_name: el.dataset.cnDrillAuthor });
      });

      let rTimer = null;
      window.addEventListener("resize", () => {
        if (rTimer) clearTimeout(rTimer);
        rTimer = setTimeout(() => {
          if (!state.kgViewModeUserSet) {
            state.kgViewMode = window.innerWidth < 640 ? "list" : "graph";
            syncKgViewModeUI();
          }
          Object.values(state.charts).forEach((c) => { try { c.resize(); } catch (_) {} });
        }, 120);
      });

      state.mounted = true;
    }
    const targetView = initialView || restoredView || state.view || "overview";
    if (targetView === "kg" && state.kgMode !== "ego") setKgMode(state.kgMode, false);
    switchView(targetView);
  }

  window.CnFrontierWorkspace = { mount, switchView, closeDrawers, jumpToSearch, disposeCharts: disposeAllCharts };
})();
