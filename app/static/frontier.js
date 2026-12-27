/* Global Publishing Studies Frontier Workspace — lazy-loaded only on Tab 5. */
(function () {
  "use strict";

  const state = {
    mounted: false,
    view: "overview",
    meta: null,
    vipLocked: false,
    charts: {},
    chartObservers: {},
    echartsLoading: null,
    worldMapLoading: null,
    quadScale: "log", // log | linear
    evoMode: "share", // share | count
    lastTopicsRes: null,
    flowData: null,
    flowSocialMode: "refined", // refined | refined_no_lis | macro
    ssHideLis: false,
    nsFocus: "mirror", // mirror | south | north
    nsData: null,
    methodCompareMode: "group", // group | layer
    methodsData: null,
    aiDrawerReturnFocus: null,
    aiDrawerScrollLocked: false,
    viewReqSeq: {},
    viewControllers: {},
    jstageMode: "corpus",
    jstagePage: 1,
    jstageCache: {},
  };

  const $ = (id) => document.getElementById(id);
  const isMobile = () => window.innerWidth < 640;
  const compactAxis = (v) => {
    const n = Number(v || 0);
    if (Math.abs(n) >= 10000) return `${(n / 1000).toFixed(0)}k`;
    if (Math.abs(n) >= 1000) return `${(n / 1000).toFixed(n % 1000 === 0 ? 0 : 1)}k`;
    return String(n);
  };
  const fmt = (n) => Number(n || 0).toLocaleString("zh-CN");
  const pct = (n) => `${(Number(n || 0) * 100).toFixed(1)}%`;
  const signedPct = (n) => {
    const v = Number(n || 0) * 100;
    return `${v > 0 ? "+" : ""}${v.toFixed(1)}%`;
  };

  const PALETTE = {
    accent: "#002147",
    ink: "#111827",
    navy: "#1f5a8a",
    teal: "#2a6f68",
    ochre: "#9a5b13",
    slate: "#64748b",
    muted: "#94a3b8",
    paper: "#f4f6f9",
  };

  function params(extra = {}) {
    const p = new URLSearchParams({
      scope_mode: $("frontier-scope")?.value || "filtered",
      from_year: $("frontier-from")?.value || "2016",
      to_year: $("frontier-to")?.value || "2026",
      types: $("frontier-types")?.value || "article,review",
    });
    const orientation = $("frontier-orientation")?.value || "";
    if (orientation) p.set("orientation", orientation);
    const domain = $("frontier-domain")?.value || "";
    if (domain) p.set("domain_code", domain);
    const method = $("frontier-method")?.value || "";
    if (method) p.set("method_code", method);
    if ($("frontier-exclude-pub")?.checked) p.set("exclude_publications", "true");
    if ($("frontier-exclude-bh")?.checked) p.set("exclude_book_history", "true");
    if ($("frontier-exclude-l3")?.checked) p.set("exclude_l3_comm", "true");
    if ($("frontier-exclude-l4")?.checked) p.set("exclude_latam", "true");
    if ($("frontier-exclude-l5")?.checked) p.set("exclude_africa", "true");
    Object.entries(extra).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
    });
    return p;
  }

  async function ensureEcharts() {
    if (window.echarts) return;
    if (!state.echartsLoading) {
      state.echartsLoading = new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = "/static/echarts.min.js?v=20261209_06";
        script.onload = resolve;
        script.onerror = (err) => {
          state.echartsLoading = null;
          script.remove();
          reject(err || new Error("ECharts 加载失败"));
        };
        document.body.appendChild(script);
      });
    }
    await state.echartsLoading;
  }

  async function ensureWorldMap() {
    await ensureEcharts();
    if (window.echarts?.getMap?.("world")) return;
    if (!state.worldMapLoading) {
      state.worldMapLoading = fetch("/static/world.geojson?v=1")
        .then((r) => {
          if (!r.ok) throw new Error("world.geojson load failed");
          return r.json();
        })
        .then((geo) => {
          window.echarts.registerMap("world", geo);
        })
        .catch((err) => {
          state.worldMapLoading = null;
          throw err;
        });
    }
    await state.worldMapLoading;
  }

  async function runViewLoad(viewName, loader) {
    if (state.viewControllers[viewName]) {
      try { state.viewControllers[viewName].abort(); } catch (_) {}
    }
    const ctrl = typeof AbortController === "function" ? new AbortController() : null;
    state.viewControllers[viewName] = ctrl;
    const seq = (state.viewReqSeq[viewName] || 0) + 1;
    state.viewReqSeq[viewName] = seq;
    const viewEl = $(`frontier-view-${viewName}`);
    const badge = $("frontier-loading-indicator");
    viewEl?.classList.add("frontier-view-loading");
    badge?.classList.remove("hidden");
    const isStale = () => state.viewReqSeq[viewName] !== seq;
    try {
      await loader({ signal: ctrl?.signal, isStale });
    } catch (err) {
      if (err?.name === "AbortError" || isStale()) return;
      if (typeof showToast === "function") showToast(err?.message || "前沿数据加载失败，请稍后重试", true);
    } finally {
      if (!isStale()) {
        viewEl?.classList.remove("frontier-view-loading");
        if (state.viewControllers[viewName] === ctrl) delete state.viewControllers[viewName];
        if (!Object.keys(state.viewControllers).length) badge?.classList.add("hidden");
      }
    }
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

  const MAX_FRONTIER_GRAPH_NODES = 60;
  const MAX_FRONTIER_GRAPH_LINKS = 180;

  function capGraphData(graph, maxNodes = MAX_FRONTIER_GRAPH_NODES, maxLinks = MAX_FRONTIER_GRAPH_LINKS) {
    const rawNodes = graph?.nodes || [];
    const rawLinks = graph?.links || [];
    const nodes = rawNodes.length > maxNodes
      ? [...rawNodes].sort((a, b) => Number(b.works || 0) - Number(a.works || 0)).slice(0, maxNodes)
      : rawNodes;
    const keepIds = new Set(nodes.map((n) => n.id));
    let links = rawLinks.filter((l) => keepIds.has(l.source) && keepIds.has(l.target));
    if (links.length > maxLinks) {
      links = [...links].sort((a, b) => Number(b.works || 0) - Number(a.works || 0)).slice(0, maxLinks);
    }
    return {
      nodes,
      links,
      capped: nodes.length < rawNodes.length || links.length < rawLinks.length,
      rawNodeCount: rawNodes.length,
      rawLinkCount: rawLinks.length,
    };
  }

  function mountChart(domId, option, onClick) {
    const el = $(domId);
    if (!el || !window.echarts) return null;
    disposeChart(domId);
    el.classList.remove("frontier-mosaic-fit");
    const finalOpt = option && typeof option === "object" ? { ...option } : option;
    if (finalOpt && finalOpt.tooltip && typeof finalOpt.tooltip === "object") {
      finalOpt.tooltip = { confine: true, ...finalOpt.tooltip };
    }
    if (isMobile() && finalOpt && finalOpt.grid && !Array.isArray(finalOpt.grid) && !el.className.includes("min-w-[")) {
      finalOpt.grid = {
        ...finalOpt.grid,
        containLabel: true,
        left: Math.min(Number(finalOpt.grid.left ?? 10), 10),
        right: Math.min(Number(finalOpt.grid.right ?? 12), 14),
      };
    }
    const inst = window.echarts.init(el);
    inst.setOption(finalOpt);
    if (typeof onClick === "function") {
      inst.on("click", onClick);
    }
    state.charts[domId] = inst;
    requestAnimationFrame(() => {
      if (state.charts[domId] === inst && !inst.isDisposed()) {
        try { inst.resize(); } catch (_) {}
      }
    });
    if (typeof ResizeObserver === "function") {
      const ro = new ResizeObserver(() => {
        if (state.charts[domId] === inst && !inst.isDisposed() && el.clientWidth > 0) {
          try { inst.resize(); } catch (_) {}
        }
      });
      ro.observe(el);
      state.chartObservers[domId] = ro;
    }
    return inst;
  }

  function emptyChart(domId, text = "暂无数据，请先在管理后台同步 OpenAlex 语料。") {
    const el = $(domId);
    if (!el) return;
    disposeChart(domId);
    el.classList.add("frontier-mosaic-fit");
    el.innerHTML = `<div class="h-full flex items-center justify-center text-xs text-stone-400 border border-dashed border-stone-200 rounded bg-[#faf9f6] px-4 text-center">${esc(text)}</div>`;
  }

  function syncVipBanner() {
    $("frontier-vip-banner")?.classList.add("hidden");
    $("frontier-vip-login-btn")?.classList.add("hidden");
    ["frontier-export-csv", "frontier-export-bib", "frontier-export-prisma"].forEach((id) => {
      $(id)?.classList.remove("opacity-60");
    });
    document.querySelectorAll(".frontier-ai-vip-pill").forEach((el) => el.classList.add("hidden"));
  }

  function renderMosaicChart(domId, variant, title) {
    const el = $(domId);
    if (!el) return;
    disposeChart(domId);
    el.classList.add("frontier-mosaic-fit");
    if (el.parentElement?.classList.contains("overflow-x-auto")) {
      el.parentElement.scrollLeft = 0;
    }
    const loggedIn = typeof window.isUserLoggedIn === "function" ? window.isUserLoggedIn() : false;
    const cols = variant === "heatmap" ? 14 : variant === "sankey" ? 12 : 16;
    const rows = variant === "heatmap" ? 8 : 7;
    const colors = {
      bar: ["#f1f5f9", "#dbe6f0", "#7ba4cc", "#1f5a8a", "#002147"],
      scatter: ["#f1f5f9", "#e2e8f0", "#2a6f68", "#1f5a8a", "#002147"],
      heatmap: ["#f8fafc", "#dbe6f0", "#93b8dc", "#1f5a8a", "#002147"],
      sankey: ["#f1f5f9", "#dbe6f0", "#2a6f68", "#1f5a8a", "#002147"],
      divergence: ["#f1f5f9", "#e2e8f0", "#1f5a8a", "#64748b", "#002147"],
    }[variant] || ["#f1f5f9", "#dbe6f0", "#7ba4cc", "#1f5a8a", "#002147"];

    const cells = [];
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        let level = 0;
        if (variant === "bar") {
          const barH = ((c * 5 + 3) % (rows - 1)) + 1;
          level = rows - r <= barH ? (c % 3 === 0 ? 4 : 3) : ((r + c) % 4 === 0 ? 1 : 0);
        } else if (variant === "scatter") {
          const hash = (r * 17 + c * 31) % 19;
          level = hash < 2 ? 3 : hash < 4 ? 4 : hash < 6 ? 2 : 0;
        } else if (variant === "heatmap") {
          level = (r * 7 + c * 11 + (r ^ c)) % 5;
        } else if (variant === "sankey") {
          if (c < 2 || c >= cols - 2) level = (r % 2 === 0 ? 4 : 3);
          else if (c >= Math.floor(cols / 2) - 1 && c <= Math.floor(cols / 2)) level = 3;
          else level = ((r + c) % 3 === 0 ? 2 : 1);
        } else {
          const mid = Math.floor(cols / 2);
          const span = ((r * 3 + 2) % 4) + 1;
          if (r % 2 === 0 && c >= mid && c < mid + span) level = 4;
          else if (r % 2 === 1 && c < mid && c >= mid - span) level = 2;
          else level = 0;
        }
        cells.push(`<span style="background:${colors[level]};border-radius:2px;"></span>`);
      }
    }

    const actionHtml = loggedIn
      ? `<div class="mt-2 inline-block px-2.5 py-1 bg-[#f3f4f6] text-[#4b5563] text-[11px]">当前账号暂未开通 Plus</div>`
      : `<button type="button" onclick="openAuthModal()" class="mt-2 px-3.5 py-1.5 bg-[#111827] hover:bg-[#002147] text-white text-[11px] font-semibold transition">已开通 Plus？登录查看</button>`;

    el.innerHTML = `
      <div class="frontier-mosaic-stage">
        <div class="frontier-mosaic-pixels" style="grid-template-columns:repeat(${cols},minmax(0,1fr));grid-template-rows:repeat(${rows},minmax(0,1fr));">
          ${cells.join("")}
        </div>
        <div class="frontier-mosaic-veil">
          <div class="bg-white/95 border border-[#cbd5e1] shadow-xs px-3 py-3 sm:px-4 sm:py-3.5 w-full max-w-[260px] sm:max-w-xs text-center">
            <div class="inline-flex items-center gap-1.5 px-2 py-0.5 bg-[#002147] text-white text-[10px] font-semibold tracking-wider">Plus 专属图表</div>
            <div class="text-xs sm:text-sm font-bold text-[#111827] mt-1.5 leading-snug">${esc(title || "图表已锁定")}</div>
            <div class="text-[10px] sm:text-[11px] text-[#4b5563] mt-1 leading-relaxed">仅限管理员授予的 Plus 账号查看完整图表与下钻</div>
            ${actionHtml}
          </div>
        </div>
      </div>`;
  }

  function vipTableTail(colspan, shown, total) {
    if (!state.vipLocked || !total || total <= shown) return "";
    const fakeCells = (seed) =>
      Array.from({ length: colspan }, (_, idx) => {
        const w = idx === 0 ? 55 + ((seed * 17) % 30) : 34 + (((seed + idx) * 19) % 40);
        return `<td class="px-3 py-2.5"><span class="frontier-mosaic-bar" style="width:${w}%"></span></td>`;
      }).join("");
    return `
      <tr class="border-t border-stone-100 bg-stone-50/40 select-none pointer-events-none">${fakeCells(1)}</tr>
      <tr class="border-t border-stone-100 bg-stone-50/40 select-none pointer-events-none">${fakeCells(2)}</tr>
      <tr class="border-t border-[#e6c8ba] bg-[#faf9f6]">
        <td colspan="${colspan}" class="px-3 py-3 text-center text-xs text-stone-600">
          <span class="px-1.5 py-0.5 rounded bg-[#faf0ec] border border-[#e6c8ba] text-[#bf462b] text-[10px] font-semibold mr-1.5">Plus</span>
          已试看前 <b>${fmt(shown)}</b> 项 · 完整榜单共 <b>${fmt(total)}</b> 项（仅限管理员授予的 Plus 账号查看）
        </td>
      </tr>`;
  }

  function vipListTail(shown, total, unit = "项") {
    if (!state.vipLocked || !total || total <= shown) return "";
    return `<div class="mt-2 rounded border border-dashed border-[#e6c8ba] bg-[#faf9f6] px-3 py-2.5 text-center text-[11px] text-stone-500">
      <span class="px-1.5 py-0.5 rounded bg-[#faf0ec] text-[#bf462b] text-[10px] font-semibold mr-1">Plus</span>
      已试看前 ${fmt(shown)} ${unit}（完整共 ${fmt(total)} ${unit}）· Plus 账号解锁全量与下钻
    </div>`;
  }

  function tableShell(headers, rows, totalCount = null) {
    if (!rows.length) {
      return `<tbody><tr><td colspan="${headers.length}" class="py-10 text-center text-stone-400">暂无数据，请先在管理后台启动同步或放宽筛选条件。</td></tr></tbody>`;
    }
    const tail = totalCount !== null ? vipTableTail(headers.length, rows.length, totalCount) : "";
    return `<thead><tr class="bg-stone-50 text-stone-500 border-b border-[#e5e2dc]">${headers
      .map((h) => `<th class="px-3 py-2 text-left font-medium whitespace-nowrap">${esc(h)}</th>`)
      .join("")}</tr></thead><tbody>${rows.join("")}${tail}</tbody>`;
  }

  function setSnapshot() {
    const s = state.meta?.snapshot;
    const c = state.meta?.counts || {};
    $("frontier-snapshot-label").textContent = s
      ? `快照 #${s.id} · 入库 ${fmt(c.total_works)} 篇（核心 ${fmt(c.core_candidates)} / 外部文献 ${fmt(c.external_works_enriched)}）· ${s.created_at}`
      : "尚未同步文献（请登录 /admin → 出版学前沿 启动同步）";
    renderL1L2Standards();
  }

  function renderL1L2Standards() {
    const journals = (state.meta?.journals || []).filter(
      (j) => Number(j.enabled ?? 1) === 1 && (j.layer === "core_seed" || j.layer === "adjacent_filtered")
    );
    const l1 = journals.filter((j) => j.layer === "core_seed");
    const l2 = journals.filter((j) => j.layer === "adjacent_filtered");

    const rulesBadge = $("frontier-rules-badge");
    if (rulesBadge && state.meta?.boundary_rules_version) {
      rulesBadge.textContent = `边界规则 v${state.meta.boundary_rules_version} · L1+L2 共 ${journals.length} 种来源刊`;
    }
    if ($("frontier-l1-count")) $("frontier-l1-count").textContent = `${l1.length} 种`;
    if ($("frontier-l2-count")) $("frontier-l2-count").textContent = `${l2.length} 种`;

    const cardHtml = (j, accentCls) => {
      const issnTip = [
        j.issn ? `pISSN ${j.issn}` : "",
        j.eissn && j.eissn !== j.issn ? `eISSN ${j.eissn}` : "",
        j.owner ? `Owner: ${j.owner}` : "",
        j.publisher ? `Publisher: ${j.publisher}` : "",
      ].filter(Boolean).join(" · ");
      return `
      <button type="button" title="${esc(issnTip)}" class="w-full text-left rounded bg-white border border-stone-200 hover:border-[#bf462b] px-3 py-2 transition group" data-drill-source="${esc(j.openalex_source_id)}" data-drill-title="期刊：${esc(j.name)}">
        <div class="flex items-baseline justify-between gap-2">
          <span class="font-semibold text-[#1c1917] group-hover:text-[#bf462b] leading-snug">${esc(j.name)}</span>
          <span class="text-[10px] font-mono ${accentCls} shrink-0">${esc(j.issn || j.eissn || "")}</span>
        </div>
        <div class="text-[11px] text-stone-500 mt-0.5 leading-snug">${esc(j.name_zh || "")}${j.note ? ` · ${esc(j.note)}` : ""}</div>
      </button>`;
    };

    const l1Box = $("frontier-l1-journal-list");
    if (l1Box) {
      l1Box.innerHTML = l1.map((j) => cardHtml(j, "text-[#bf462b]")).join("") || `<div class="text-stone-400">暂无启用的 L1 核心刊</div>`;
    }
    const l2Box = $("frontier-l2-journal-list");
    if (l2Box) {
      l2Box.innerHTML = l2.map((j) => cardHtml(j, "text-stone-400")).join("") || `<div class="text-stone-400">暂无启用的 L2 交叉刊</div>`;
    }
    renderValidityAudit();
  }

  function renderValidityAudit() {
    const box = $("frontier-validity-audit");
    if (!box) return;
    const va = state.meta?.validity_audit;
    if (!va) return;
    const sm = va.sample_metrics || {};
    const pm = va.population_weighted_metrics || {};
    const ci = va.coder_kappa_ci95 || [0.773, 0.910];
    const strata = va.strata || [];
    const notes = va.error_notes || [];
    box.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span class="px-1.5 py-0.5 bg-[#002147] text-white text-[10px] font-semibold tracking-wide">双盲人工审计</span>
          <h4 class="font-editorial text-sm font-bold text-[#111827] inline ml-1.5">L1+L2 分类规则独立双盲人工效度检验（Seed ${esc(va.random_seed)}）</h4>
        </div>
        <span class="text-[11px] font-mono text-[#4b5563]">主体抽样 N=${fmt(va.sample_size)}（全批 ${fmt(va.full_audit_sample_size || 240)} 篇）· ${esc(va.audit_date)}</span>
      </div>
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-2.5 mt-3 text-xs">
        <div class="bg-white border border-[#cbd5e1] px-3 py-2">
          <div class="text-[11px] text-stone-500">双人盲审一致性</div>
          <div class="font-mono text-base font-bold text-[#002147] mt-0.5">κ = ${Number(va.coder_kappa || 0).toFixed(3)}</div>
          <div class="text-[10px] text-stone-500">一致率 ${pct(va.coder_agreement_rate)}（${fmt(va.coder_agreed_count)}/${fmt(va.full_audit_sample_size || 240)}），95% CI ${ci[0]}–${ci[1]}</div>
        </div>
        <div class="bg-white border border-[#cbd5e1] px-3 py-2">
          <div class="text-[11px] text-stone-500">L1+L2 抽样表现（N=${fmt(va.sample_size)}）</div>
          <div class="font-mono text-base font-bold text-[#2d6a6a] mt-0.5">F1 ${pct(sm.f1)}</div>
          <div class="text-[10px] text-stone-500">准确 ${pct(sm.accuracy)} · 精确 ${pct(sm.precision)} · 召回 ${pct(sm.recall)}</div>
        </div>
        <div class="bg-white border border-[#cbd5e1] px-3 py-2">
          <div class="text-[11px] text-stone-500">全库逆概率加权推算</div>
          <div class="font-mono text-base font-bold text-[#111827] mt-0.5">精确 ${pct(pm.precision)}</div>
          <div class="text-[10px] text-stone-500">准确 ${pct(pm.accuracy)} · 召回 ${pct(pm.recall)} · F1 ${pct(pm.f1)}</div>
        </div>
        <div class="bg-white border border-[#cbd5e1] px-3 py-2">
          <div class="text-[11px] text-stone-500">四条负向边界门特异性</div>
          <div class="font-mono text-base font-bold text-[#002147] mt-0.5">漏检 ${pct(va.negative_gate_fn_rate)}</div>
          <div class="text-[10px] text-stone-500">排除池 ${fmt(va.negative_gate_pool)} 篇抽检未见误杀</div>
        </div>
      </div>
      ${strata.length ? `<div class="mt-3 overflow-x-auto"><table class="w-full min-w-[520px] text-[11px] bg-white border border-[#cbd5e1]">
        <thead><tr class="bg-[#eef3f8] text-[#374151] border-b border-[#cbd5e1]">
          <th class="px-2.5 py-1.5 text-left font-semibold">分层口径</th>
          <th class="px-2.5 py-1.5 text-right font-semibold">抽样</th>
          <th class="px-2.5 py-1.5 text-right font-semibold">精确率</th>
          <th class="px-2.5 py-1.5 text-right font-semibold">召回率</th>
          <th class="px-2.5 py-1.5 text-right font-semibold">F1</th>
          <th class="px-2.5 py-1.5 text-right font-semibold">准确率</th>
        </tr></thead>
        <tbody>${strata.map((s) => `<tr class="border-t border-stone-100">
          <td class="px-2.5 py-1.5 text-[#111827] font-medium">${esc(s.label)}</td>
          <td class="px-2.5 py-1.5 text-right font-mono">${fmt(s.n)}</td>
          <td class="px-2.5 py-1.5 text-right font-mono">${pct(s.precision)}</td>
          <td class="px-2.5 py-1.5 text-right font-mono">${pct(s.recall)}</td>
          <td class="px-2.5 py-1.5 text-right font-mono font-semibold text-[#002147]">${pct(s.f1)}</td>
          <td class="px-2.5 py-1.5 text-right font-mono">${pct(s.accuracy)}</td>
        </tr>`).join("")}</tbody>
      </table></div>` : ""}
      ${notes.length ? `<ul class="mt-2.5 space-y-1 text-[11px] text-[#4b5563] leading-relaxed">${notes.map((n) => `<li>· ${esc(n)}</li>`).join("")}</ul>` : ""}
    `;
  }

  // ==================== View 1: Overview & PRISMA ====================
  async function loadOverview() {
    return runViewLoad("overview", async ({ signal, isStale }) => {
    const data = await api(`/api/frontier/overview?${params()}`, { signal });
    if (isStale()) return;
    state.vipLocked = !!data.vip_locked;
    syncVipBanner();
    updatePrimaryChartCard("overview_annual", data);
    const t = data.totals || {};
    const dq = data.data_quality_audit || {};
    const dedupNote = [];
    if (Number(dq.duplicate_dois_collapsed || 0) > 0) dedupNote.push(`已去重 ${fmt(dq.duplicate_dois_collapsed)} 篇重复 DOI`);
    if (Number(dq.paratext_excluded || 0) > 0) dedupNote.push(`已剔除 ${fmt(dq.paratext_excluded)} 篇刊务/奖项信息`);
    const csvBtn = $("frontier-export-csv");
    const bibBtn = $("frontier-export-bib");
    if (csvBtn) {
      csvBtn.textContent = `CSV（${fmt(t.works)}）`;
      csvBtn.title = `按当前筛选导出全部 ${fmt(t.works)} 篇题录（CSV，按发表年与被引排序）`;
    }
    if (bibBtn) {
      bibBtn.textContent = `BibTeX（${fmt(t.works)}）`;
      bibBtn.title = `按当前筛选导出全部 ${fmt(t.works)} 篇题录（BibTeX，与 CSV 同口径同顺序）`;
    }
    const cards = [
      ["当前切片文献", `${fmt(t.works)} 篇`, dedupNote.length ? dedupNote.join(" · ") : `OA 占比 ${pct(t.oa_share)}`],
      ["本地被引（LCS）", fmt(t.local_citations), "学科内部互引总和"],
      ["全局被引（GCS）", fmt(t.citations), `篇均 ${Number(t.mean_citations || 0).toFixed(1)}`],
      ["活跃学者", `${fmt(t.authors)} 人`, "已规范作者实体"],
      ["作者机构国家", `${fmt(t.countries)} 国`, "按去重论文覆盖"],
    ];
    $("frontier-kpis").innerHTML = cards
      .map(
        ([label, val, note], idx) => `
        <button type="button" onclick="const d=document.getElementById('frontier-summary-details');if(d){d.open=!d.open;d.scrollIntoView({behavior:'smooth',block:'nearest'});}" title="${esc(note)}" class="text-left bg-white border border-[#e5e2dc] hover:border-[#002147] rounded px-3.5 py-2.5 transition ${idx === 0 ? "col-span-2 lg:col-span-1" : ""}">
          <div class="text-xs text-stone-500">${esc(label)}</div>
          <div class="font-editorial text-xl sm:text-2xl font-bold ${idx === 0 ? "text-[#002147]" : "text-[#1c1917]"} mt-0.5 leading-tight">${esc(val)}</div>
        </button>`
      )
      .join("");
    if ($("frontier-summary-inline")) {
      const parts = [`OA ${pct(t.oa_share)}`, `篇均被引 ${Number(t.mean_citations || 0).toFixed(1)}`];
      if (dedupNote.length) parts.push(...dedupNote);
      $("frontier-summary-inline").textContent = `${parts.join(" · ")} · 展开 ▾`;
    }
    if ($("frontier-kpi-details")) {
      $("frontier-kpi-details").innerHTML = cards
        .map(
          ([label, val, note]) => `<div class="bg-[#f8fafc] border border-stone-200 px-3 py-2">
            <div class="font-semibold text-[#111827]">${esc(label)}：${esc(val)}</div>
            <div class="text-stone-500 mt-0.5">${esc(note)}</div>
          </div>`
        )
        .join("");
    }

    // PRISMA Funnel
    const prisma = data.prisma || [];
    const maxIn = Math.max(1, ...prisma.map((r) => r.input_count || 0));
    $("frontier-prisma").innerHTML =
      prisma
        .map((r) => {
          const outW = Math.max(3, ((r.output_count || 0) / maxIn) * 100);
          const rate = r.input_count ? pct(r.output_count / r.input_count) : "0.0%";
          return `<div>
            <div class="flex items-center justify-between text-xs mb-1">
              <span class="font-medium text-stone-700">${esc(r.stage_name)}</span>
              <span class="text-stone-500 font-mono">${fmt(r.output_count)} / ${fmt(r.input_count)} (${rate})</span>
            </div>
            <div class="h-2.5 rounded bg-stone-100 overflow-hidden">
              <div class="h-full bg-[#bf462b]" style="width:${outW}%"></div>
            </div>
          </div>`;
        })
        .join("") || `<div class="text-xs text-stone-400">暂无筛库记录。</div>`;

    const purity = data.layer_purity || [];
    $("frontier-layer-purity").innerHTML = purity
      .map((p) => {
        const label =
          p.layer === "core_seed"
            ? "L1 核心刊纳入率"
            : p.layer === "comm_ssci_targeted"
            ? "L3 新传 SSCI 通过率"
            : p.layer === "latam_ssci_targeted"
            ? "L4 拉美刊通过率"
            : p.layer === "africa_ssci_targeted"
            ? "L5 非洲刊通过率"
            : "L2 交叉刊纳入率";
        const rate = p.raw_eligible ? pct(p.included / p.raw_eligible) : "—";
        return `<div class="rounded bg-[#faf9f6] border border-[#e5e2dc] p-2.5">
          <div class="text-[11px] text-stone-500">${esc(label)}</div>
          <div class="text-sm font-bold text-[#1c1917] mt-0.5">${rate} <span class="text-[11px] font-normal text-stone-400">(${fmt(p.included)}/${fmt(p.raw_eligible)})</span></div>
        </div>`;
      })
      .join("");

    // 9 Core Publishing Studies Domains
    const domRows = data.domains || [];
    const maxDom = Math.max(1, ...domRows.map((d) => d.works || 0));
    const domBox = $("frontier-domains");
    if (domBox) {
      const domCards = domRows
        .map((d) => {
          const w = Math.max(3, ((d.works || 0) / maxDom) * 100);
          return `<button type="button" class="text-left rounded border border-[#e5e2dc] hover:border-[#002147] bg-[#faf9f6] px-2.5 py-2 transition group" title="${esc(d.desc || "")}" data-drill-domain="${esc(d.code)}" data-drill-title="出版学核心领域：${esc(d.name)}">
            <div class="flex items-center justify-between gap-2 text-xs">
              <span class="font-semibold text-[#1c1917] group-hover:text-[#002147] truncate">${esc(d.code)} ${esc(d.name)}</span>
              <span class="font-mono text-[#bf462b] font-semibold shrink-0">${fmt(d.works)}</span>
            </div>
            <div class="h-1.5 rounded bg-stone-200 overflow-hidden mt-1.5"><div class="h-full bg-[#bf462b]" style="width:${w}%"></div></div>
          </button>`;
        })
        .join("");
      const domTail =
        state.vipLocked && (data.domains_total || 0) > domRows.length
          ? `<div class="sm:col-span-2 lg:col-span-3">${vipListTail(domRows.length, data.domains_total, "大领域")}</div>`
          : "";
      domBox.innerHTML = domCards + domTail;
    }

    // Orientations (clickable)
    const oriRows = data.orientations || [];
    const maxOri = Math.max(1, ...oriRows.map((r) => r.works || 0));
    $("frontier-orientations").innerHTML =
      (oriRows
        .map((r) => {
          const label = state.meta?.research_orientations?.[r.orientation] || r.orientation;
          const w = Math.max(3, (r.works / maxOri) * 100);
          return `<button type="button" class="w-full text-left group" data-drill-orientation="${esc(r.orientation)}" data-drill-title="研究取向：${esc(label)}">
            <div class="flex items-center justify-between text-xs mb-1">
              <span class="text-stone-700 group-hover:text-[#bf462b]">${esc(label)}</span>
              <span class="text-stone-500 font-mono">${fmt(r.works)}</span>
            </div>
            <div class="h-2 rounded bg-stone-100 overflow-hidden"><div class="h-full bg-[#1b2a4a]" style="width:${w}%"></div></div>
          </button>`;
        })
        .join("") || `<div class="text-xs text-stone-400">暂无数据</div>`) +
      vipListTail(oriRows.length, data.orientations_total || oriRows.length, "类取向");

    // Countries Top 15 (clickable)
    const cRows = (data.countries || []).slice(0, 15);
    const maxC = Math.max(1, ...cRows.map((r) => r.works || 0));
    $("frontier-countries").innerHTML =
      (cRows
        .map((r) => {
          const w = Math.max(3, (r.works / maxC) * 100);
          return `<button type="button" class="w-full text-left group" data-drill-country="${esc(r.country)}" data-drill-title="作者机构国：${esc(r.name_zh)} (${esc(r.country)})">
            <div class="flex items-center justify-between text-xs mb-0.5">
              <span class="text-stone-700 group-hover:text-[#bf462b]">${esc(r.name_zh)} <span class="text-stone-400">(${esc(r.country)})</span></span>
              <span class="text-stone-500 font-mono">${fmt(r.works)} 篇</span>
            </div>
            <div class="h-1.5 rounded bg-stone-100 overflow-hidden"><div class="h-full bg-[#bf462b]" style="width:${w}%"></div></div>
          </button>`;
        })
        .join("") || `<div class="text-xs text-stone-400">暂无数据</div>`) +
      vipListTail(cRows.length, data.countries_total || cRows.length, "个国家");

    // Annual Chart + Domain x Orientation Matrix + Orientation Annual Shift
    if (state.vipLocked) {
      renderMosaicChart("frontier-annual-chart", "bar", "年度发文量与全局被引演进图");
      renderMosaicChart("frontier-dom-ori-chart", "heatmap", "9 大领域 × 4 类研究取向交叉矩阵");
      renderMosaicChart("frontier-ori-annual-chart", "bar", "研究取向年度演进（方法论迁移）");
      return;
    }
    const annual = data.annual || [];
    if (!annual.length) {
      emptyChart("frontier-annual-chart");
    } else {
      await ensureEcharts();
      const mob = isMobile();
      mountChart("frontier-annual-chart", {
        tooltip: { trigger: "axis" },
        legend: { top: 0, textStyle: { fontSize: mob ? 10 : 11 } },
        grid: { left: mob ? 38 : 48, right: mob ? 40 : 56, top: 34, bottom: 26 },
        xAxis: { type: "category", data: annual.map((r) => r.year), axisLabel: { fontSize: mob ? 10 : 11 } },
        yAxis: [
          { type: "value", name: mob ? "篇" : "发文量", nameTextStyle: { fontSize: mob ? 10 : 11 }, axisLabel: { fontSize: mob ? 10 : 11, formatter: compactAxis }, splitLine: { lineStyle: { color: "#f1efe9" } } },
          { type: "value", name: mob ? "被引" : "总被引", nameTextStyle: { fontSize: mob ? 10 : 11 }, axisLabel: { fontSize: mob ? 10 : 11, formatter: compactAxis }, splitLine: { show: false } },
        ],
        series: [
          { name: "发文量", type: "bar", data: annual.map((r) => r.works), itemStyle: { color: PALETTE.accent, borderRadius: [3, 3, 0, 0] }, barMaxWidth: mob ? 18 : 28 },
          { name: "全局被引", type: "line", yAxisIndex: 1, smooth: 0.25, data: annual.map((r) => r.citations), itemStyle: { color: PALETTE.navy }, lineStyle: { width: 2 } },
        ],
      });
    }

    // Chart #7a: 9 Domains x 4 Research Orientations Heatmap
    const domMat = data.domain_orientation_matrix || { domains: [], orientations: [], cells: [] };
    if (!domMat.cells || !domMat.cells.length) {
      emptyChart("frontier-dom-ori-chart", "当前切片暂无足够领域 × 取向交叉样本。");
    } else {
      await ensureEcharts();
      const mob = isMobile();
      const xOri = domMat.orientations.map((o) => (mob ? o.label.slice(0, 4) : o.label));
      const yDom = domMat.domains.map((d) => `${d.code} ${d.name.slice(0, mob ? 5 : 8)}`);
      mountChart(
        "frontier-dom-ori-chart",
        {
          tooltip: {
            formatter: (p) => {
              const d = p.data;
              return `<b>${esc(d.domainCode)} ${esc(d.domainName)} × ${esc(d.oriLabel)}</b><br/>文献数：${fmt(d.works)} 篇<br/>占该领域比例：<b>${pct(d.share)}</b>`;
            },
          },
          grid: { left: mob ? 98 : 132, right: 18, top: 14, bottom: 52 },
          xAxis: { type: "category", data: xOri, axisLabel: { fontSize: 10, rotate: mob ? 16 : 0 }, splitArea: { show: true } },
          yAxis: { type: "category", data: yDom, axisLabel: { fontSize: 10 }, splitArea: { show: true } },
          visualMap: {
            min: 0,
            max: 70,
            orient: "horizontal",
            left: "center",
            bottom: 0,
            itemHeight: 110,
            itemWidth: 10,
            textStyle: { fontSize: 10 },
            inRange: { color: ["#f8fafc", "#dbe6f0", "#8fb4d8", "#1f5a8a", "#002147"] },
          },
          series: [
            {
              type: "heatmap",
              data: domMat.cells.map((c) => ({
                value: [c.ori_idx, c.domain_idx, Number((c.share * 100).toFixed(1))],
                works: c.works,
                share: c.share,
                domainCode: c.domain_code,
                domainName: c.domain_name,
                orientation: c.orientation,
                oriLabel: c.orientation_label,
              })),
              label: {
                show: true,
                formatter: (p) => (p.data.works > 0 ? `${Math.round(p.data.value[2])}%` : ""),
                fontSize: 10,
                color: "#1c1917",
              },
            },
          ],
        },
        (p) => {
          const d = p.data;
          if (d?.works) {
            openWorksList(`${d.domainName} × ${d.oriLabel}`, params({ domain_code: d.domainCode, orientation: d.orientation, per_page: 100 }).toString());
          }
        }
      );
    }

    // Chart #7b: Research Orientation Annual Evolution
    const oriAnn = data.orientation_annual || [];
    if (!oriAnn.length) {
      emptyChart("frontier-ori-annual-chart", "暂无年度研究取向数据。");
    } else {
      await ensureEcharts();
      const mob = isMobile();
      const oriDefs = [
        ["practice_workflow", "实践案例与工作流", PALETTE.accent],
        ["policy_industry_governance", "政策与行业治理", PALETTE.navy],
        ["empirical_publishing_system", "出版系统实证", PALETTE.teal],
        ["theory_critique", "理论建构与批判", PALETTE.ochre],
      ];
      mountChart("frontier-ori-annual-chart", {
        tooltip: { trigger: "axis" },
        legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
        grid: { left: mob ? 38 : 44, right: 14, top: 34, bottom: 26 },
        xAxis: { type: "category", data: oriAnn.map((r) => r.year), axisLabel: { fontSize: mob ? 10 : 11 } },
        yAxis: { type: "value", name: "篇", nameTextStyle: { fontSize: 10 }, axisLabel: { fontSize: mob ? 10 : 11, formatter: compactAxis }, splitLine: { lineStyle: { color: "#f1efe9" } } },
        series: oriDefs.map(([k, lbl, col]) => ({
          name: lbl,
          type: "line",
          stack: "ori",
          smooth: 0.25,
          areaStyle: { opacity: 0.35 },
          symbol: "none",
          itemStyle: { color: col },
          data: oriAnn.map((r) => r[k] || 0),
        })),
      });
    }
    });
  }

  // ==================== View 2: Journals & Topic Momentum ====================
  async function renderTopicQuadrant(tItems) {
    const quadColors = {
      "新兴前沿": PALETTE.accent,
      "主流热点": PALETTE.navy,
      "成熟基石": PALETTE.teal,
      "缓行/小众": PALETTE.muted,
    };
    const activeTopics = (tItems || []).filter((t) => t.works > 0);
    if (state.vipLocked) {
      renderMosaicChart("frontier-topic-quadrant-chart", "scatter", "前沿议题动量四象限散点图");
      return;
    }
    if (!activeTopics.length) {
      emptyChart("frontier-topic-quadrant-chart");
      return;
    }
    await ensureEcharts();
    const mob = isMobile();
    const useLog = state.quadScale === "log";
    const shares = activeTopics.map((t) => Number((t.share * 100).toFixed(2))).sort((a, b) => a - b);
    const medianShare = shares[Math.floor(shares.length / 2)] || 2.5;
    const maxShare = Math.max(25, Math.ceil((shares[shares.length - 1] || 20) * 1.18));

    const seriesGroups = ["新兴前沿", "主流热点", "成熟基石", "缓行/小众"].map((q, qIdx) => ({
      name: q,
      type: "scatter",
      symbolSize: (val) =>
        mob
          ? Math.max(8, Math.min(24, Math.sqrt(val[2] || 1) * 1.8))
          : Math.max(10, Math.min(34, Math.sqrt(val[2] || 1) * 2.5)),
      itemStyle: { color: quadColors[q], opacity: 0.86, borderColor: "#ffffff", borderWidth: 1 },
      label: {
        show: true,
        position: "top",
        distance: 4,
        formatter: (p) => p.data.shortName,
        fontSize: mob ? 9 : 10,
        color: "#292524",
      },
      labelLayout: { hideOverlap: true, moveOverlap: "shiftY" },
      markLine:
        qIdx === 0
          ? {
              silent: true,
              symbol: "none",
              lineStyle: { type: "dashed", color: "#d6d3cd", width: 1 },
              label: { fontSize: 10, color: "#78716c" },
              data: [
                { yAxis: 15, name: "增速 +15%" },
                { xAxis: Math.max(useLog ? 0.25 : 0.1, Number(medianShare.toFixed(1))), name: "占比中位" },
              ],
            }
          : undefined,
      data: activeTopics
        .filter((t) => t.quadrant === q)
        .map((t) => {
          const sharePct = Number((t.share * 100).toFixed(2));
          return {
            value: [
              useLog ? Math.max(0.2, sharePct) : sharePct,
              Number((Math.max(-1, Math.min(3, t.growth_rate)) * 100).toFixed(1)),
              t.works,
            ],
            rawSharePct: sharePct,
            topicCode: t.topic_code,
            topicName: t.topic_name,
            shortName: t.topic_name.slice(0, mob ? 6 : 9),
            works: t.works,
            rawGrowth: t.growth_rate,
          };
        }),
    }));

    mountChart(
      "frontier-topic-quadrant-chart",
      {
        tooltip: {
          formatter: (p) => {
            const d = p.data;
            return `<b>${esc(d.topicName)}</b> (${esc(d.topicCode)})<br/>文献量：${fmt(d.works)} 篇<br/>占比：${d.rawSharePct}%<br/>年均增速：${signedPct(d.rawGrowth)}`;
          },
        },
        legend: { top: 0, type: "scroll", textStyle: { fontSize: mob ? 10 : 11 } },
        dataZoom: [
          { type: "inside", xAxisIndex: 0 },
          { type: "inside", yAxisIndex: 0 },
        ],
        grid: { left: mob ? 44 : 56, right: mob ? 18 : 28, top: 42, bottom: 42 },
        xAxis: useLog
          ? {
              type: "log",
              min: 0.18,
              max: Math.max(30, maxShare),
              name: "占比 (% · 对数刻度)",
              nameLocation: "middle",
              nameGap: 24,
              axisLabel: { fontSize: mob ? 10 : 11, formatter: (v) => `${v}%` },
              splitLine: { lineStyle: { color: "#f1efe9" } },
            }
          : {
              type: "value",
              min: 0,
              max: maxShare,
              name: "占比 (%)",
              nameLocation: "middle",
              nameGap: 24,
              axisLabel: { fontSize: mob ? 10 : 11, formatter: "{value}%" },
              splitLine: { lineStyle: { color: "#f1efe9" } },
            },
        yAxis: {
          type: "value",
          name: mob ? "增速%" : "年均增速 (%)",
          nameTextStyle: { fontSize: mob ? 10 : 11 },
          axisLabel: { fontSize: mob ? 10 : 11, formatter: "{value}%" },
          splitLine: { lineStyle: { color: "#f1efe9" } },
        },
        series: seriesGroups,
      },
      (p) => {
        if (p.data?.topicCode) {
          openWorksList(`主题：${p.data.topicName}`, params({ topic_code: p.data.topicCode, per_page: 100 }).toString());
        }
      }
    );
  }

  async function renderTopicEvolution(evo) {
    if (state.vipLocked) {
      renderMosaicChart("frontier-topic-evolution-chart", "bar", "议题代际演进趋势图（Top 8 主题）");
      return;
    }
    const years = evo?.years || [];
    const topics = evo?.topics || [];
    const rows = evo?.rows || [];
    if (!years.length || !topics.length) {
      emptyChart("frontier-topic-evolution-chart", "当前时间窗暂无议题年度演进数据。");
      return;
    }
    await ensureEcharts();
    const mob = isMobile();
    const isShare = state.evoMode === "share";
    const colors = [PALETTE.accent, PALETTE.navy, PALETTE.teal, PALETTE.ochre, "#7c3aed", "#0284c7", "#be123c", "#64748b"];
    mountChart("frontier-topic-evolution-chart", {
      tooltip: {
        trigger: "axis",
        valueFormatter: (v) => (isShare ? `${Number(v).toFixed(1)}%` : `${fmt(v)} 篇`),
      },
      legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
      grid: { left: mob ? 38 : 46, right: 14, top: 34, bottom: 26 },
      xAxis: { type: "category", data: years, axisLabel: { fontSize: mob ? 10 : 11 } },
      yAxis: {
        type: "value",
        name: isShare ? "占比%" : "篇",
        nameTextStyle: { fontSize: 10 },
        axisLabel: { fontSize: mob ? 10 : 11, formatter: isShare ? "{value}%" : compactAxis },
        splitLine: { lineStyle: { color: "#f1efe9" } },
      },
      series: topics.map((tp, idx) => ({
        name: tp.name.slice(0, 8),
        type: "line",
        stack: "topics",
        smooth: 0.25,
        symbol: "none",
        areaStyle: { opacity: 0.34 },
        itemStyle: { color: colors[idx % colors.length] },
        data: rows.map((r) => (isShare ? Number(((r.shares?.[tp.code] || 0) * 100).toFixed(1)) : r.counts?.[tp.code] || 0)),
      })),
    });
  }

  async function renderTopicBursts(bursts, evoYears) {
    if (state.vipLocked) {
      renderMosaicChart("frontier-topic-burst-chart", "divergence", "前沿议题突现时间轴（Burst Detection）");
      return;
    }
    if (!bursts || !bursts.length) {
      emptyChart("frontier-topic-burst-chart", "当前时间窗跨度较短（建议切到 2000–2026 或 2016–2026）暂无显著突现。");
      return;
    }
    await ensureEcharts();
    const mob = isMobile();
    const items = [...bursts].slice(0, 12).reverse();
    const minY = Math.min(...(evoYears || items.map((b) => b.start_year)));
    const maxY = Math.max(...(evoYears || items.map((b) => b.end_year)));
    mountChart(
      "frontier-topic-burst-chart",
      {
        tooltip: {
          formatter: (p) => {
            const d = p.data;
            return `<b>${esc(d.topicName)}</b><br/>突现窗口：<b>${d.startYear}–${d.endYear}</b>（峰值 ${d.peakYear}）<br/>突现强度：<b>${d.strength}</b> · 窗口发文 ${fmt(d.burstWorks)} 篇<br/>状态：${d.activeNow ? "仍在爆发的当下前沿" : "历史阶段性热点"}`;
          },
        },
        grid: { left: mob ? 88 : 116, right: mob ? 14 : 20, top: 14, bottom: 26 },
        xAxis: { type: "value", min: minY, max: maxY + 0.6, axisLabel: { fontSize: 10, formatter: (v) => String(Math.round(v)) }, splitLine: { lineStyle: { color: "#f1efe9" } } },
        yAxis: { type: "category", data: items.map((b) => b.topic_name.slice(0, mob ? 6 : 8)), axisLabel: { fontSize: 10 } },
        series: [
          {
            type: "custom",
            renderItem: (params, api) => {
              const yIdx = api.value(0);
              const startPt = api.coord([api.value(1), yIdx]);
              const endPt = api.coord([api.value(2) + 0.45, yIdx]);
              const peakPt = api.coord([api.value(3) + 0.22, yIdx]);
              const active = api.value(4) === 1;
              const barH = mob ? 9 : 11;
              const fill = active ? PALETTE.accent : PALETTE.navy;
              return {
                type: "group",
                children: [
                  {
                    type: "rect",
                    shape: { x: startPt[0], y: startPt[1] - barH / 2, width: Math.max(8, endPt[0] - startPt[0]), height: barH, r: 3 },
                    style: { fill, opacity: active ? 0.88 : 0.68 },
                  },
                  {
                    type: "circle",
                    shape: { cx: peakPt[0], cy: peakPt[1], r: 3.5 },
                    style: { fill: "#ffffff", stroke: fill, lineWidth: 1.8 },
                  },
                ],
              };
            },
            data: items.map((b, idx) => ({
              value: [idx, b.start_year, b.end_year, b.peak_year, b.active_now ? 1 : 0],
              topicCode: b.topic_code,
              topicName: b.topic_name,
              startYear: b.start_year,
              endYear: b.end_year,
              peakYear: b.peak_year,
              strength: b.strength,
              burstWorks: b.burst_works,
              activeNow: b.active_now,
            })),
          },
        ],
      },
      (p) => {
        if (p.data?.topicCode) {
          openWorksList(`突现议题：${p.data.topicName}`, params({ topic_code: p.data.topicCode, per_page: 100 }).toString());
        }
      }
    );
  }

  async function renderJournalCitationMatrix(cmat) {
    const metaEl = $("frontier-jcite-meta");
    if (state.vipLocked) {
      if (metaEl) metaEl.textContent = "Plus 专属矩阵";
      renderMosaicChart("frontier-journal-cite-matrix-chart", "heatmap", "L1 × L2 期刊内部互引矩阵");
      return;
    }
    const journals = cmat?.journals || [];
    const cells = cmat?.cells || [];
    if (metaEl) metaEl.textContent = `语料内部互引边：${fmt(cmat?.total_edges || 0)} 条`;
    if (!journals.length || !cells.length) {
      emptyChart("frontier-journal-cite-matrix-chart", "当前切片暂无足够期刊内部互引边。");
      return;
    }
    await ensureEcharts();
    const shortJ = (j) =>
      `${
        j.layer === "core_seed"
          ? "[L1] "
          : j.layer === "comm_ssci_targeted"
          ? "[L3] "
          : j.layer === "latam_ssci_targeted"
          ? "[L4] "
          : j.layer === "africa_ssci_targeted"
          ? "[L5] "
          : ""
      }${(j.name_zh || j.name).slice(0, 9)}`;
    const labels = journals.map(shortJ);
    const nonSelf = cells.filter((c) => c.citing_idx !== c.cited_idx).map((c) => c.edges).sort((a, b) => a - b);
    const vmax = Math.max(10, nonSelf[Math.floor(nonSelf.length * 0.92)] || 50);
    mountChart(
      "frontier-journal-cite-matrix-chart",
      {
        tooltip: {
          formatter: (p) => {
            const d = p.data;
            return `<b>施引：</b>${esc(d.citingName)}<br/><b>被引：</b>${esc(d.citedName)}<br/>互引次数：<b>${fmt(d.edges)}</b> 条`;
          },
        },
        grid: { left: 132, right: 20, top: 14, bottom: 92 },
        xAxis: { type: "category", data: labels, axisLabel: { rotate: 34, fontSize: 10 }, splitArea: { show: true } },
        yAxis: { type: "category", data: labels, axisLabel: { fontSize: 10 }, splitArea: { show: true } },
        visualMap: {
          min: 0,
          max: vmax,
          orient: "horizontal",
          left: "center",
          bottom: 0,
          itemHeight: 130,
          itemWidth: 10,
          textStyle: { fontSize: 10 },
          inRange: { color: ["#faf9f6", "#e6d8cc", "#d88a6c", "#bf462b", "#7c2312"] },
        },
        series: [
          {
            type: "heatmap",
            data: cells.map((c) => ({
              value: [c.cited_idx, c.citing_idx, c.edges],
              edges: c.edges,
              citingName: c.citing_name,
              citedName: c.cited_name,
              citingSourceId: c.citing_source_id,
            })),
            label: { show: true, formatter: (p) => (p.data.edges >= 5 ? fmt(p.data.edges) : ""), fontSize: 9, color: "#1c1917" },
          },
        ],
      },
      (p) => {
        if (p.data?.citingSourceId) {
          openWorksList(`施引期刊：${p.data.citingName}`, params({ source_id: p.data.citingSourceId, per_page: 100 }).toString());
        }
      }
    );
  }

  async function loadJournals() {
    return runViewLoad("journals", async ({ signal, isStale }) => {
    const [jRes, tRes] = await Promise.all([
      api(`/api/frontier/journals?${params()}`, { signal }),
      api(`/api/frontier/topics?${params()}`, { signal }),
    ]);
    if (isStale()) return;
    state.vipLocked = !!(jRes.vip_locked || tRes.vip_locked);
    state.lastTopicsRes = tRes;
    syncVipBanner();
    const jItems = jRes.items || [];
    const tItems = tRes.items || [];
    updatePrimaryChartCard("journals_quadrant", { items: tItems });

    $("frontier-journals-table").innerHTML = tableShell(
      ["期刊", "层级", "同窗原始量", "核心纳入", "纳入率", "OA 占比", "篇均被引", "年均增速"],
      jItems.map(
        (j) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-drill-source="${esc(j.openalex_source_id)}" data-drill-title="期刊：${esc(j.name)}">
          <td class="px-3 py-2.5"><div class="font-medium text-[#1c1917]">${esc(j.name)}</div><div class="text-[11px] text-stone-400">${esc(j.name_zh || "")} · ${esc(j.issn)}</div></td>
          <td class="px-3 py-2.5 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded text-[10px] ${
            j.layer === "core_seed"
              ? "bg-[#faf0ec] text-[#bf462b]"
              : j.layer === "comm_ssci_targeted"
              ? "bg-[#e7f4ee] text-[#2d6a6a]"
              : j.layer === "latam_ssci_targeted"
              ? "bg-amber-50 text-amber-800"
              : j.layer === "africa_ssci_targeted"
              ? "bg-purple-50 text-purple-800"
              : "bg-stone-100 text-stone-600"
          }">${
            j.layer === "core_seed"
              ? "L1 核心"
              : j.layer === "comm_ssci_targeted"
              ? "L3 新传 SSCI"
              : j.layer === "latam_ssci_targeted"
              ? "L4 拉美刊"
              : j.layer === "africa_ssci_targeted"
              ? "L5 非洲刊"
              : "L2 交叉"
          }</span></td>
          <td class="px-3 py-2.5 font-mono">${fmt(j.raw_works)}</td>
          <td class="px-3 py-2.5 font-mono font-semibold text-[#bf462b]">${fmt(j.core_works)}</td>
          <td class="px-3 py-2.5 font-mono">${pct(j.inclusion_rate)}</td>
          <td class="px-3 py-2.5 font-mono">${pct(j.oa_share)}</td>
          <td class="px-3 py-2.5 font-mono">${Number(j.mean_citations || 0).toFixed(1)}</td>
          <td class="px-3 py-2.5 font-mono ${j.growth_rate >= 0 ? "text-emerald-700" : "text-stone-500"}">${signedPct(j.growth_rate)}</td>
        </tr>`
      ),
      jRes.total_count ?? jItems.length
    );

    await Promise.all([
      renderTopicQuadrant(tItems),
      renderTopicEvolution(tRes.evolution),
      renderTopicBursts(tRes.bursts, tRes.evolution?.years),
      renderJournalCitationMatrix(jRes.citation_matrix),
    ]);

    $("frontier-topics-table").innerHTML = tableShell(
      ["代码", "出版学二级主题", "象限", "文献量", "占比", "篇均被引", "近 2 年量", "年均增速"],
      tItems.map(
        (t) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-drill-topic="${esc(t.topic_code)}" data-drill-title="主题：${esc(t.topic_name)}">
          <td class="px-3 py-2 text-stone-400 font-mono">${esc(t.topic_code)}</td>
          <td class="px-3 py-2 font-medium text-[#1c1917]">${esc(t.topic_name)}</td>
          <td class="px-3 py-2 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded text-[10px] ${
            t.quadrant === "新兴前沿"
              ? "bg-[#faf0ec] text-[#bf462b]"
              : t.quadrant === "主流热点"
              ? "bg-slate-100 text-[#1b2a4a]"
              : "bg-stone-100 text-stone-500"
          }">${esc(t.quadrant)}</span></td>
          <td class="px-3 py-2 font-mono font-semibold">${fmt(t.works)}</td>
          <td class="px-3 py-2 font-mono">${pct(t.share)}</td>
          <td class="px-3 py-2 font-mono">${Number(t.mean_citations || 0).toFixed(1)}</td>
          <td class="px-3 py-2 font-mono">${fmt(t.recent_works)}</td>
          <td class="px-3 py-2 font-mono ${t.growth_rate >= 0 ? "text-emerald-700" : "text-stone-500"}">${signedPct(t.growth_rate)}</td>
        </tr>`
      ),
      tRes.total_count ?? tItems.length
    );
    });
  }

  // ==================== View 3: Countries & Topics (RCA + Dual Perspective) ====================
  async function loadCountries() {
    return runViewLoad("countries", async ({ signal, isStale }) => {
    const perspective = $("frontier-country-perspective")?.value || "producer";
    const counting = $("frontier-country-counting")?.value || "full";
    const data = await api(`/api/frontier/countries?${params({ perspective, counting })}`, { signal });
    if (isStale()) return;
    state.vipLocked = !!data.vip_locked;
    syncVipBanner();
    updatePrimaryChartCard("countries_rca", { data, perspective, counting });
    $("frontier-country-coverage").textContent = `覆盖 ${fmt(data.coverage_works)} / ${fmt(data.total_works)} 篇（${pct(data.coverage_rate)}）`;

    // Chart #6: Dual-Perspective World Choropleth Map
    const mapRows = data.map_countries || [];
    const mapBadge = $("frontier-world-map-badge");
    if (mapBadge) {
      mapBadge.textContent = perspective === "producer" ? "当前视角：作者所在国（谁在写）" : "当前视角：研究对象国（在写谁）";
    }
    if (state.vipLocked) {
      renderMosaicChart("frontier-world-map-chart", "heatmap", "全球出版研究地理分布世界地图");
    } else if (!mapRows.length) {
      emptyChart("frontier-world-map-chart", "当前视角暂无国家分布数据。");
    } else {
      try {
        await ensureWorldMap();
        const vals = mapRows.map((c) => Number(c.works || 0)).sort((a, b) => a - b);
        const capMax = Math.max(10, vals[Math.max(0, vals.length - 2)] || vals[vals.length - 1] || 50);
        mountChart(
          "frontier-world-map-chart",
          {
            tooltip: {
              trigger: "item",
              formatter: (p) => {
                const d = p.data;
                if (!d || !d.works) return `${esc(p.name)}：当前切片暂无文献`;
                return `<b>${esc(d.nameZh)} (${esc(d.code)})</b><br/>${perspective === "producer" ? "作者发文" : "被研究篇数"}：<b>${fmt(d.works)}</b> 篇（${pct(d.share)}）<br/>篇均被引：${Number(d.meanCitations || 0).toFixed(1)} · OA 占比：${pct(d.oaShare)}`;
              },
            },
            visualMap: {
              min: 0,
              max: capMax,
              left: 10,
              bottom: 10,
              itemWidth: 10,
              itemHeight: 84,
              text: ["高", "低"],
              textStyle: { fontSize: 10 },
              inRange: { color: ["#f3efe9", "#e8c4b0", "#d97757", "#bf462b", "#7c2312"] },
            },
            series: [
              {
                type: "map",
                map: "world",
                roam: true,
                zoom: 1.15,
                emphasis: { label: { show: false }, itemStyle: { areaColor: "#1b2a4a" } },
                itemStyle: { areaColor: "#f5f4f0", borderColor: "#d6d3cd", borderWidth: 0.6 },
                data: mapRows.map((c) => ({
                  name: c.code,
                  value: c.works,
                  code: c.code,
                  nameZh: c.name_zh,
                  works: c.works,
                  share: c.share,
                  meanCitations: c.mean_citations,
                  oaShare: c.oa_share,
                })),
              },
            ],
          },
          (p) => {
            const d = p.data;
            if (!d?.code || !d.works) return;
            const extra = perspective === "producer" ? { country: d.code, per_page: 100 } : { study_country: d.code, per_page: 100 };
            openWorksList(`${perspective === "producer" ? "作者国" : "研究对象国"}：${d.nameZh}`, params(extra).toString());
          }
        );
      } catch (_) {
        emptyChart("frontier-world-map-chart", "世界地图底图加载失败，请刷新重试。");
      }
    }

    // Chart #3b: International Country Co-authorship Network Graph
    const cGraph = capGraphData(data.coauthorship_graph || { nodes: [], links: [] });
    if (state.vipLocked) {
      renderMosaicChart("frontier-country-graph-chart", "scatter", "国际合著国家网络图谱");
    } else if (!cGraph.nodes.length || !cGraph.links.length) {
      emptyChart("frontier-country-graph-chart", "当前切片暂无足够国际合著连线。");
    } else {
      await ensureEcharts();
      const campCats = [
        { name: "全球北方", itemStyle: { color: PALETTE.navy } },
        { name: "中国", itemStyle: { color: PALETTE.accent } },
        { name: "全球南方", itemStyle: { color: PALETTE.teal } },
        { name: "其他", itemStyle: { color: PALETTE.muted } },
      ];
      const catIdx = (g) => (g === "global_north" || g === "high_income" ? 0 : g === "china" ? 1 : g === "global_south" || g === "global_south_excluding_china" || g === "middle_low_income" ? 2 : 3);
      mountChart(
        "frontier-country-graph-chart",
        {
          tooltip: {
            formatter: (p) => {
              if (p.dataType === "edge") return `<b>${esc(p.data.sourceName)} ↔ ${esc(p.data.targetName)}</b><br/>跨国合著：<b>${fmt(p.data.works)}</b> 篇`;
              return `<b>${esc(p.data.name)} (${esc(p.data.code)})</b><br/>核心产出：${fmt(p.data.works)} 篇`;
            },
          },
          legend: { top: 0, textStyle: { fontSize: 10 } },
          series: [
            {
              type: "graph",
              layout: "force",
              roam: true,
              draggable: true,
              categories: campCats,
              force: isMobile() ? { repulsion: 90, edgeLength: [26, 68], gravity: 0.28 } : { repulsion: 160, edgeLength: [42, 110], gravity: 0.14 },
              label: { show: true, position: "right", fontSize: 10, color: "#1c1917" },
              labelLayout: { hideOverlap: true },
              emphasis: { focus: "adjacency" },
              lineStyle: { color: "source", curveness: 0.16, opacity: 0.45 },
              data: cGraph.nodes.map((n) => ({
                id: n.id,
                code: n.code,
                name: n.name,
                works: n.works,
                category: catIdx(n.group),
                symbolSize: Math.max(10, Math.min(34, Math.sqrt(n.works || 1) * 1.9)),
              })),
              links: cGraph.links.map((l) => {
                const sn = cGraph.nodes.find((x) => x.id === l.source)?.name || l.source;
                const tn = cGraph.nodes.find((x) => x.id === l.target)?.name || l.target;
                return {
                  source: l.source,
                  target: l.target,
                  works: l.works,
                  sourceName: sn,
                  targetName: tn,
                  lineStyle: { width: Math.max(1, Math.min(6, Math.sqrt(l.works) * 0.9)) },
                };
              }),
            },
          ],
        },
        (p) => {
          if (p.dataType === "node" && p.data?.code) {
            openWorksList(`国家论文：${p.data.name}`, params({ country: p.data.code, per_page: 100 }).toString());
          }
        }
      );
    }

    const hm = data.rca_heatmap || { countries: [], topics: [], cells: [] };
    if (state.vipLocked) {
      renderMosaicChart("frontier-rca-chart", "heatmap", "国家 × 出版议题 RCA 比较优势热力图");
    } else if (!hm.countries.length || !hm.topics.length) {
      emptyChart("frontier-rca-chart", "当前视角暂无足够国家 × 主题交叉样本。");
    } else {
      await ensureEcharts();
      const yLabels = hm.countries.map((c) => `${c.name_zh} (${c.code})`);
      const xLabels = hm.topics.map((t) => t.name.slice(0, 7));
      const matrixData = hm.cells.map((c) => ({
        value: [c.topic_idx, c.country_idx, c.rca],
        works: c.works,
        country: c.country,
        countryZh: c.country_zh,
        topicCode: c.topic_code,
        topicName: c.topic_name,
      }));
      mountChart(
        "frontier-rca-chart",
        {
          tooltip: {
            formatter: (p) => {
              const d = p.data;
              return `<b>${esc(d.countryZh)} × ${esc(d.topicName)}</b><br/>RCA 比较优势：<b>${d.value[2]}</b><br/>文献数：${d.works}`;
            },
          },
          grid: { left: 118, right: 24, top: 18, bottom: 72 },
          xAxis: { type: "category", data: xLabels, axisLabel: { rotate: 28, fontSize: 10 }, splitArea: { show: true } },
          yAxis: { type: "category", data: yLabels, axisLabel: { fontSize: 11 }, splitArea: { show: true } },
          visualMap: {
            min: 0,
            max: 2.5,
            calculable: false,
            orient: "horizontal",
            left: "center",
            bottom: 0,
            itemHeight: 120,
            itemWidth: 10,
            textStyle: { fontSize: 10 },
            inRange: { color: ["#f5f4f0", "#e6d8cc", "#d88a6c", "#bf462b", "#7c2312"] },
          },
          series: [
            {
              type: "heatmap",
              data: matrixData,
              label: { show: true, formatter: (p) => (p.data.works > 0 ? p.data.value[2].toFixed(1) : ""), fontSize: 10, color: "#1c1917" },
            },
          ],
        },
        (p) => {
          const d = p.data;
          if (!d || !d.works) return;
          const extra =
            perspective === "producer"
              ? { country: d.country, topic_code: d.topicCode, per_page: 100 }
              : { study_country: d.country, topic_code: d.topicCode, per_page: 100 };
          openWorksList(`${d.countryZh} × ${d.topicName}`, params(extra).toString());
        }
      );
    }

    const attrKey = perspective === "producer" ? "data-drill-country" : "data-drill-study-country";
    const mncsNoteEl = $("frontier-mncs-note");
    if (mncsNoteEl) {
      const out = data.mncs_outlier;
      if (out) {
        const shifts = (out.country_shifts || [])
          .map((s) => `${esc(s.name_zh)} MNCS 由 <b>${Number(s.mncs).toFixed(2)}</b> 降至 <b>${Number(s.mncs_ex_outlier).toFixed(2)}</b>`)
          .join("；");
        const leader = out.top15_ex_leader
          ? `；剔除后前 15 发文国中 <b>${esc(out.top15_ex_leader.name_zh)}</b> 居首（${Number(out.top15_ex_leader.mncs_ex_outlier).toFixed(2)}）`
          : "";
        mncsNoteEl.innerHTML = `<span class="font-semibold text-[#002147]">MNCS 口径与极端值稳健性：</span>MNCS 以同年切片论文均值为 1.00。当前切片包含单篇极端高引文《${esc((out.title || "").slice(0, 64))}》（${esc(out.year)}，<i>${esc(out.journal_name)}</i>，被引 ${fmt(out.cited_by_count)} 次）${shifts ? `，剔除该篇后 ${shifts}` : ""}${leader}。`;
      } else {
        mncsNoteEl.innerHTML = `<span class="font-semibold text-[#002147]">MNCS 口径说明：</span>MNCS（年份标准化被引）以同年切片核心论文平均被引为 1.00，&gt; 1.00 表示高于同期全球均值，便于跨年代公平对比。`;
      }
    }
    $("frontier-countries-table").innerHTML = tableShell(
      ["国家/区域", "M49 区域", "分析阵营", counting === "fractional" ? "分数篇数" : "论文数", "占比", "篇均被引", "MNCS", "OA 占比"],
      (data.top_countries || []).map((c) => {
        const mncsVal = Number(c.mncs || 0);
        const mncsEx = c.mncs_ex_outlier !== undefined && c.mncs_ex_outlier !== null && Math.abs(Number(c.mncs_ex_outlier) - mncsVal) >= 0.05
          ? ` <span class="text-[10px] text-stone-400" title="剔除单篇极端高引文后的 MNCS">(${Number(c.mncs_ex_outlier).toFixed(2)})</span>`
          : "";
        return `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" ${attrKey}="${esc(c.code)}" data-drill-title="${perspective === "producer" ? "作者国" : "研究对象国"}：${esc(c.name_zh)}">
          <td class="px-3 py-2 font-medium text-[#1c1917]">${esc(c.name_zh)} <span class="text-stone-400 font-normal">(${esc(c.code)})</span></td>
          <td class="px-3 py-2 text-stone-500">${esc(c.m49_label)}</td>
          <td class="px-3 py-2 text-stone-500">${esc(c.group_label)}</td>
          <td class="px-3 py-2 font-mono font-semibold text-[#bf462b]">${c.works}</td>
          <td class="px-3 py-2 font-mono">${pct(c.share)}</td>
          <td class="px-3 py-2 font-mono">${Number(c.mean_citations || 0).toFixed(1)}</td>
          <td class="px-3 py-2 font-mono ${mncsVal >= 1 ? "font-semibold text-[#002147]" : "text-stone-600"}">${mncsVal.toFixed(2)}${mncsEx}</td>
          <td class="px-3 py-2 font-mono">${pct(c.oa_share)}</td>
        </tr>`;
      }),
      data.top_countries_total ?? (data.top_countries || []).length
    );

    $("frontier-self-ext-table").innerHTML = tableShell(
      ["研究对象国", "被研究总篇", "本国自研", "他国观察", "他国占比"],
      (data.self_vs_external || []).map(
        (r) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-drill-study-country="${esc(r.code)}" data-drill-title="研究对象国：${esc(r.name_zh)}">
          <td class="px-2.5 py-2 font-medium text-[#1c1917]">${esc(r.name_zh)}</td>
          <td class="px-2.5 py-2 font-mono">${fmt(r.total_studied)}</td>
          <td class="px-2.5 py-2 font-mono text-emerald-700">${fmt(r.self_studied)}</td>
          <td class="px-2.5 py-2 font-mono text-[#bf462b]">${fmt(r.externally_studied)}</td>
          <td class="px-2.5 py-2 font-mono">${pct(r.external_share)}</td>
        </tr>`
      ),
      data.self_vs_external_total ?? (data.self_vs_external || []).length
    );

    const pairs = (data.coauthorship_pairs || []).slice(0, 15);
    const maxP = Math.max(1, ...pairs.map((p) => p.works));
    $("frontier-coauth-pairs").innerHTML =
      (pairs
        .map(
          (p) => `<div>
          <div class="flex justify-between mb-0.5"><span class="text-stone-700">${esc(p.source_zh)} ↔ ${esc(p.target_zh)}</span><span class="font-mono text-stone-500">${fmt(p.works)} 篇</span></div>
          <div class="h-1.5 rounded bg-stone-100 overflow-hidden"><div class="h-full bg-[#1b2a4a]" style="width:${Math.max(4, (p.works / maxP) * 100)}%"></div></div>
        </div>`
        )
        .join("") || `<div class="text-stone-400">暂无跨国合著样本。</div>`) +
      vipListTail(pairs.length, data.coauthorship_pairs_total || pairs.length, "组连线");
    });
  }

  // ==================== View 4: Authors & Community ====================
  async function loadAuthors() {
    return runViewLoad("authors", async ({ signal, isStale }) => {
    const sortBy = $("frontier-author-sort")?.value || "prolific";
    const data = await api(`/api/frontier/authors?${params({ sort_by: sortBy, limit: 100 })}`, { signal });
    if (isStale()) return;
    state.vipLocked = !!data.vip_locked;
    syncVipBanner();

    // Chart #3a: Core Scholar Co-authorship Force Graph
    const aGraph = capGraphData(data.coauthorship_graph || { nodes: [], links: [] });
    updatePrimaryChartCard("authors_graph", { graph: aGraph, sortBy });
    const agMeta = $("frontier-author-graph-meta");
    if (state.vipLocked) {
      if (agMeta) agMeta.textContent = "Plus 专属图谱";
      renderMosaicChart("frontier-author-graph-chart", "scatter", "核心学者合著网络图谱");
    } else if (!aGraph.nodes.length) {
      if (agMeta) agMeta.textContent = "";
      emptyChart("frontier-author-graph-chart", "当前切片暂无足够核心学者样本。");
    } else {
      if (agMeta) {
        agMeta.textContent = aGraph.capped
          ? `精选 ${aGraph.nodes.length}/${aGraph.rawNodeCount} 位学者 · ${aGraph.links.length}/${aGraph.rawLinkCount} 条连线`
          : `节点 ${aGraph.nodes.length} 位学者 · 合著连线 ${aGraph.links.length} 条`;
      }
      await ensureEcharts();
      const campCats = [
        { name: "全球北方", itemStyle: { color: PALETTE.navy } },
        { name: "中国", itemStyle: { color: PALETTE.accent } },
        { name: "全球南方", itemStyle: { color: PALETTE.teal } },
        { name: "其他/未知", itemStyle: { color: PALETTE.muted } },
      ];
      const catIdx = (g) => (g === "global_north" ? 0 : g === "china" ? 1 : g === "global_south_excluding_china" || g === "global_south" ? 2 : 3);
      const nameById = Object.fromEntries(aGraph.nodes.map((n) => [n.id, n.name]));
      mountChart(
        "frontier-author-graph-chart",
        {
          tooltip: {
            formatter: (p) => {
              if (p.dataType === "edge") return `<b>${esc(nameById[p.data.source] || "")} ↔ ${esc(nameById[p.data.target] || "")}</b><br/>共同发文：<b>${fmt(p.data.works)}</b> 篇`;
              const d = p.data;
              return `<b>${esc(d.name)}</b>${d.country ? ` [${esc(d.country)}]` : ""}<br/>${d.institution ? `${esc(d.institution)}<br/>` : ""}核心发文：<b>${fmt(d.works)}</b> 篇 · 本地被引 LCS：<b>${fmt(d.lcs)}</b>`;
            },
          },
          legend: { top: 0, textStyle: { fontSize: 10 } },
          series: [
            {
              type: "graph",
              layout: "force",
              roam: true,
              draggable: true,
              categories: campCats,
              force: isMobile() ? { repulsion: 95, edgeLength: [28, 72], gravity: 0.26 } : { repulsion: 180, edgeLength: [48, 125], gravity: 0.12 },
              label: { show: true, position: "right", fontSize: 10, color: "#1c1917" },
              labelLayout: { hideOverlap: true },
              emphasis: { focus: "adjacency" },
              lineStyle: { color: "#a8a29e", curveness: 0.14, opacity: 0.55 },
              data: aGraph.nodes.map((n) => ({
                id: n.id,
                authorId: n.author_id,
                name: n.name,
                works: n.works,
                lcs: n.local_citations,
                country: n.country,
                institution: n.institution,
                category: catIdx(n.group),
                symbolSize: Math.max(11, Math.min(34, Math.sqrt(n.works || 1) * 4.2)),
              })),
              links: aGraph.links.map((l) => ({
                source: l.source,
                target: l.target,
                works: l.works,
                lineStyle: { width: Math.max(1.2, Math.min(6, l.works * 1.1)) },
              })),
            },
          ],
        },
        (p) => {
          if (p.dataType === "node" && p.data?.authorId) {
            openAuthor(p.data.authorId);
          }
        }
      );
    }

    $("frontier-authors-table").innerHTML = tableShell(
      ["作者与主机构", "核心发文", "L1 专精度", "本地被引 LCS", "全局被引 GCS", "近三年", "涉主题数", "跨国数 / 国家"],
      (data.items || []).map(
        (a) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-open-author="${a.id}">
          <td class="px-3 py-2.5">
            <div class="font-medium text-[#1c1917]">${esc(a.display_name)}</div>
            <div class="text-[11px] text-stone-400">${esc(a.primary_institution || a.orcid || "")}</div>
          </td>
          <td class="px-3 py-2.5 font-mono font-semibold text-[#bf462b]">${fmt(a.works)}</td>
          <td class="px-3 py-2.5 font-mono">${pct(a.core_ratio)}</td>
          <td class="px-3 py-2.5 font-mono font-semibold">${fmt(a.local_citations)}</td>
          <td class="px-3 py-2.5 font-mono">${fmt(a.global_citations)}</td>
          <td class="px-3 py-2.5 font-mono">${fmt(a.recent_works)}</td>
          <td class="px-3 py-2.5 font-mono">${fmt(a.topic_count)}</td>
          <td class="px-3 py-2.5 text-stone-500">${fmt(a.country_count)} · ${esc(a.countries || "—")}</td>
        </tr>`
      ),
      data.total_count ?? (data.items || []).length
    );
    });
  }

  // ==================== View 5: Dual-Metric Highly Cited ====================
  async function loadCited() {
    return runViewLoad("cited", async ({ signal, isStale }) => {
    const metric = $("frontier-cited-metric")?.value || "lcs";
    const data = await api(`/api/frontier/highly-cited?${params({ metric, limit: 100 })}`, { signal });
    if (isStale()) return;
    state.vipLocked = !!data.vip_locked;
    syncVipBanner();
    const items = data.items || [];
    updatePrimaryChartCard("cited_scatter", { scatter: data.scatter || [], metric });

    if (metric === "external_seminal") {
      $("frontier-scatter-wrap").classList.add("hidden");
      $("frontier-cited-table").innerHTML = tableShell(
        ["外部共引基石文献", "来源期刊/出版物", "外部学科", "语料共引频次", "全网被引", "链接"],
        items.map((w) => {
          const url = w.doi ? `https://doi.org/${encodeURIComponent(w.doi)}` : `https://openalex.org/${encodeURIComponent(w.openalex_id)}`;
          return `<tr class="border-t border-stone-100 hover:bg-stone-50">
            <td class="px-3 py-2.5">
              <div class="font-medium text-[#1c1917]">${esc(w.title)}</div>
              <div class="text-[11px] text-stone-400">${esc(w.authors_short || (w.enriched ? "" : "尚未执行外部文献补全，可在后台一键补全元数据"))} ${w.publication_year ? `· ${w.publication_year}` : ""}</div>
            </td>
            <td class="px-3 py-2.5 text-stone-600">${esc(w.source_name || "—")}</td>
            <td class="px-3 py-2.5 text-stone-500">${esc(w.primary_field || "—")}</td>
            <td class="px-3 py-2.5 font-mono font-semibold text-[#bf462b]">${fmt(w.cocite_count)}</td>
            <td class="px-3 py-2.5 font-mono">${fmt(w.cited_by_count)}</td>
            <td class="px-3 py-2.5 whitespace-nowrap"><a class="text-[#bf462b] hover:underline" href="${url}" target="_blank" rel="noopener">查看 ↗</a></td>
          </tr>`;
        }),
        data.total_count ?? items.length
      );
      return;
    }

    $("frontier-scatter-wrap").classList.remove("hidden");
    const scatter = data.scatter || [];
    if (state.vipLocked) {
      renderMosaicChart("frontier-cited-scatter", "scatter", "GCS vs LCS 双口径被引定位散点图");
    } else if (!scatter.length) {
      emptyChart("frontier-cited-scatter");
    } else {
      await ensureEcharts();
      const mob = isMobile();
      mountChart(
        "frontier-cited-scatter",
        {
          tooltip: {
            formatter: (p) => {
              const d = p.data;
              return `<b>${esc(d.title)}</b><br/>${esc(d.journal)} (${d.year || ""})<br/>GCS 全局被引：${fmt(d.gcs)}<br/>LCS 本地被引：${fmt(d.lcs)}`;
            },
          },
          grid: { left: mob ? 42 : 56, right: mob ? 14 : 24, top: 20, bottom: 36 },
          xAxis: { type: "value", name: "GCS 全局被引", nameLocation: "middle", nameGap: 22, axisLabel: { fontSize: mob ? 10 : 11, formatter: compactAxis }, splitLine: { lineStyle: { color: "#f1efe9" } } },
          yAxis: { type: "value", name: mob ? "LCS" : "LCS 本地被引", nameTextStyle: { fontSize: mob ? 10 : 11 }, axisLabel: { fontSize: mob ? 10 : 11 }, splitLine: { lineStyle: { color: "#f1efe9" } } },
          series: [
            {
              type: "scatter",
              symbolSize: mob ? 8 : 10,
              itemStyle: { color: PALETTE.accent, opacity: 0.78 },
              data: scatter.map((s) => ({
                value: [s.gcs, s.lcs],
                workId: s.id,
                title: s.title,
                journal: s.journal_name,
                year: s.publication_year,
                gcs: s.gcs,
                lcs: s.lcs,
              })),
            },
          ],
        },
        (p) => {
          if (p.data?.workId) openWork(p.data.workId);
        }
      );
    }

    $("frontier-cited-table").innerHTML = tableShell(
      ["文献", "LCS 本地", "GCS 全局", "年均被引", "语言", "OA"],
      items.map(
        (w) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-open-work="${w.id}">
          <td class="px-3 py-2.5"><div class="font-medium text-[#1c1917]">${esc(w.title)}</div><div class="text-[11px] text-stone-400">${esc(w.journal_name || "")} · ${esc(w.publication_year || "")}</div></td>
          <td class="px-3 py-2.5 font-mono font-semibold text-[#bf462b]">${fmt(w.local_citation_count)}</td>
          <td class="px-3 py-2.5 font-mono">${fmt(w.cited_by_count)}</td>
          <td class="px-3 py-2.5 font-mono">${Number(w.cites_per_year || 0).toFixed(1)}</td>
          <td class="px-3 py-2.5">${esc(w.language || "—")}</td>
          <td class="px-3 py-2.5">${esc(w.oa_status || "—")}</td>
        </tr>`
      ),
      data.total_count ?? items.length
    );
    });
  }

  // ==================== View 6: Knowledge Flow & Theories ====================
  function renderDiffusionChart(code) {
    if (state.vipLocked) {
      renderMosaicChart("frontier-diffusion-chart", "bar", "L2 交叉刊 → L1 核心刊概念扩散滞后图");
      $("frontier-diffusion-summary").textContent = "Plus 账号可切换全部前沿概念查看 L2 → L1 扩散时差";
      return;
    }
    const list = state.flowData?.diffusion_lag || [];
    const item = list.find((x) => x.code === code) || list[0];
    if (!item || (!item.l1_total && !item.l2_total)) {
      emptyChart("frontier-diffusion-chart", "当前时间窗内该概念暂无足够命中样本。");
      $("frontier-diffusion-summary").textContent = "";
      return;
    }
    const years = item.l1_series.map((p) => p.year);
    const mob = isMobile();
    mountChart("frontier-diffusion-chart", {
      tooltip: { trigger: "axis" },
      legend: { top: 0, type: "scroll", textStyle: { fontSize: mob ? 10 : 11 } },
      grid: { left: mob ? 38 : 46, right: mob ? 12 : 20, top: 32, bottom: 26 },
      xAxis: { type: "category", data: years, axisLabel: { fontSize: mob ? 10 : 11 } },
      yAxis: { type: "value", name: "占比%", nameTextStyle: { fontSize: mob ? 10 : 11 }, axisLabel: { fontSize: 10 }, splitLine: { lineStyle: { color: "#f1efe9" } } },
      series: [
        { name: "L2 邻近交叉刊", type: "line", smooth: 0.25, data: item.l2_series.map((p) => Number((p.share * 100).toFixed(2))), itemStyle: { color: PALETTE.navy } },
        { name: "L1 出版核心刊", type: "line", smooth: 0.25, data: item.l1_series.map((p) => Number((p.share * 100).toFixed(2))), itemStyle: { color: PALETTE.accent }, lineStyle: { width: 2.5 } },
      ],
    });
    const lagText =
      item.lag_years === null
        ? "仅在单层出现，暂无法测算跨层滞后"
        : item.lag_years > 0
        ? `L2 上游比 L1 核心早出现 ${item.lag_years} 年（L2 始于 ${item.l2_first_year}，L1 始于 ${item.l1_first_year}）`
        : item.lag_years < 0
        ? `L1 核心比 L2 早出现 ${Math.abs(item.lag_years)} 年（L1 始于 ${item.l1_first_year}，L2 始于 ${item.l2_first_year}）`
        : `L1 与 L2 同年出现（${item.l1_first_year}）`;
    $("frontier-diffusion-summary").textContent = `总命中：L1 ${fmt(item.l1_total)} 篇 / L2 ${fmt(item.l2_total)} 篇 · ${lagText}`;
  }

  async function renderSocialSciencesBreakdown(data) {
    const ssb = data?.social_sciences_breakdown || {};
    const allSubs = ssb.subfields || [];
    const sumEl = $("frontier-ss-flow-summary");
    if (sumEl) {
      if (ssb.inflow_total_edges || ssb.outflow_total_works) {
        const outPart = ssb.has_outflow_subfields
          ? `外溢施引 ${fmt(ssb.outflow_total_works)} 篇（图书情报学占 ${pct(ssb.lis_outflow_share)}）`
          : "外溢二级学科待采样";
        if (ssb.lis_excluded) {
          sumEl.textContent = `已排除图书情报学，以下占比以非图情社会科学为分母：共识别 ${fmt(ssb.subfields_total || allSubs.length)} 个二级学科，引用流入 ${fmt(ssb.inflow_total_edges)} 条引文边，${outPart}。两侧单位与样本范围不同，仅比较各侧内部占比，不计算净差。`;
        } else {
          sumEl.textContent = `社会科学内部共识别 ${fmt(ssb.subfields_total || allSubs.length)} 个二级学科：引用流入 ${fmt(ssb.inflow_total_edges)} 条引文边（图书情报学占 ${pct(ssb.lis_inflow_share)}），${outPart}。两侧单位与样本范围不同，仅比较各侧内部占比，不计算净差。`;
        }
      } else {
        sumEl.textContent = "把社会科学按 OpenAlex 二级学科拆开，分别观察各分支的引用流入与施引外溢；两侧单位不同，不直接比较绝对量。";
      }
    }

    const displaySubs = state.ssHideLis ? allSubs.filter((x) => !x.is_lis) : allSubs;
    $("frontier-ss-breakdown-table").innerHTML = tableShell(
      ["社科二级学科", "输入引文边", ssb.lis_excluded ? "占非图情社科输入" : "占社科输入", "外溢施引文献", ssb.lis_excluded ? "占非图情社科外溢" : "占社科外溢"],
      displaySubs.slice(0, 14).map(
        (sf) => `<tr class="border-t border-stone-100">
          <td class="px-2.5 py-2"><div class="font-medium text-[#1c1917]">${esc(sf.label_zh)}</div><div class="text-[10px] text-stone-400">${esc(sf.subfield)}</div></td>
          <td class="px-2.5 py-2 font-mono font-semibold text-[#bf462b]">${fmt(sf.inflow_edges)}</td>
          <td class="px-2.5 py-2 font-mono text-stone-600">${pct(sf.inflow_share)}</td>
          <td class="px-2.5 py-2 font-mono font-semibold text-[#1b2a4a]">${fmt(sf.outflow_works)}</td>
          <td class="px-2.5 py-2 font-mono text-stone-600">${ssb.has_outflow_subfields ? pct(sf.outflow_share) : "—"}</td>
        </tr>`
      ),
      ssb.subfields_total ?? allSubs.length
    );

    if (state.vipLocked) {
      renderMosaicChart("frontier-ss-breakdown-chart", "bar", "社会科学内部二级学科输入与外溢对比图");
      return;
    }
    const chartRows = displaySubs.slice(0, 10);
    if (!chartRows.length) {
      emptyChart("frontier-ss-breakdown-chart", "当前切片暂无社会科学二级学科流向数据。");
      return;
    }
    await ensureEcharts();
    const mob = isMobile();
    mountChart("frontier-ss-breakdown-chart", {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      legend: { top: 0, textStyle: { fontSize: 10 } },
      grid: { left: mob ? 82 : 108, right: 16, top: 32, bottom: 24 },
      xAxis: { type: "value", axisLabel: { fontSize: 10, formatter: compactAxis }, splitLine: { lineStyle: { color: "#f1efe9" } } },
      yAxis: {
        type: "category",
        inverse: true,
        data: chartRows.map((r) => (mob ? r.label_zh.slice(0, 6) : r.label_zh)),
        axisLabel: { fontSize: 10 },
      },
      series: [
        {
          name: "引用流入（引文边）",
          type: "bar",
          data: chartRows.map((r) => r.inflow_edges || 0),
          itemStyle: { color: PALETTE.accent, borderRadius: [0, 3, 3, 0] },
          barMaxWidth: 14,
        },
        ...(ssb.has_outflow_subfields
          ? [
              {
                name: "施引外溢（去重文献）",
                type: "bar",
                data: chartRows.map((r) => r.outflow_works || 0),
                itemStyle: { color: PALETTE.teal, borderRadius: [0, 3, 3, 0] },
                barMaxWidth: 14,
              },
            ]
          : []),
      ],
    });
  }

  async function loadFlow() {
    return runViewLoad("flow", async ({ signal, isStale }) => {
    const data = await api(`/api/frontier/knowledge-flow?${params({ social_mode: state.flowSocialMode || "refined" })}`, { signal });
    if (isStale()) return;
    state.flowData = data;
    state.vipLocked = !!data.vip_locked;
    syncVipBanner();
    if (!state.vipLocked) await ensureEcharts();

    const modeTag = state.flowSocialMode === "macro" ? "宏观大类" : state.flowSocialMode === "refined_no_lis" ? "社科细化（不含图情）" : "社科细化";
    const inflowCnt = data.inflow_fields_total ?? (data.inflow_fields || []).length;
    $("frontier-flow-meta").textContent =
      `${modeTag} · 流入 ${fmt(inflowCnt)} 类 · 外溢源样本 ${fmt(data.outflow_sampled_works)} 篇`;

    const sankey = data.sankey || { nodes: [], links: [] };
    updatePrimaryChartCard("flow_sankey", data);
    if (state.vipLocked) {
      renderMosaicChart("frontier-sankey-chart", "sankey", "学科知识流入 / 外溢桑基图");
    } else if (!sankey.links.length) {
      emptyChart("frontier-sankey-chart", "尚未补全外部参考文献学科或施引外溢采样；请到 /admin → 出版学前沿 点击「补全外部文献与外溢采样」。");
    } else {
      const styledNodes = (sankey.nodes || []).map((n) => {
        const name = n.name || "";
        let color = PALETTE.navy;
        if (name === "国际出版学核心语料") color = "#1c1917";
        else if (name.includes("社科·")) color = PALETTE.teal;
        else if (name.startsWith("流入 ·")) color = PALETTE.accent;
        return { ...n, itemStyle: { color } };
      });
      mountChart("frontier-sankey-chart", {
        tooltip: { trigger: "item", triggerOn: "mousemove" },
        series: [
          {
            type: "sankey",
            left: 8,
            right: 162,
            top: 12,
            bottom: 12,
            layoutIterations: 32,
            emphasis: { focus: "adjacency" },
            nodeAlign: "justify",
            data: styledNodes,
            links: sankey.links,
            lineStyle: { color: "gradient", curveness: 0.45, opacity: 0.45 },
            label: { fontSize: 10, color: "#1c1917", width: 150, overflow: "truncate" },
          },
        ],
      });
    }

    await renderSocialSciencesBreakdown(data);

    const ann = data.inflow_annual || { fields: [], rows: [] };
    if (state.vipLocked) {
      renderMosaicChart("frontier-inflow-trend-chart", "bar", "外部学科年度知识输入趋势图");
    } else if (!ann.rows.length) {
      emptyChart("frontier-inflow-trend-chart", "等待外部参考文献学科补全后呈现年度输入趋势。");
    } else {
      const colors = [PALETTE.accent, PALETTE.navy, PALETTE.teal, PALETTE.ochre, "#7c3aed", "#64748b"];
      const mob = isMobile();
      mountChart("frontier-inflow-trend-chart", {
        tooltip: { trigger: "axis" },
        legend: { top: 0, textStyle: { fontSize: 10 }, type: "scroll" },
        grid: { left: mob ? 38 : 44, right: 14, top: 34, bottom: 24 },
        xAxis: { type: "category", data: ann.rows.map((r) => r.year), axisLabel: { fontSize: mob ? 10 : 11 } },
        yAxis: { type: "value", axisLabel: { fontSize: mob ? 10 : 11, formatter: compactAxis }, splitLine: { lineStyle: { color: "#f1efe9" } } },
        series: ann.fields.map((f, idx) => ({
          name: f,
          type: "line",
          smooth: 0.25,
          data: ann.rows.map((r) => r[f] || 0),
          itemStyle: { color: colors[idx % colors.length] },
        })),
      });
    }

    const sel = $("frontier-diffusion-concept");
    const list = data.diffusion_lag || [];
    if (sel) {
      if (state.vipLocked) {
        sel.innerHTML = `<option value="">Plus 专属概念扩散追踪</option>`;
        renderDiffusionChart("");
      } else {
        const prev = sel.value;
        sel.innerHTML = list.map((d) => `<option value="${esc(d.code)}">${esc(d.name)} (L1:${d.l1_total}/L2:${d.l2_total})</option>`).join("");
        if (prev && list.some((d) => d.code === prev)) sel.value = prev;
        renderDiffusionChart(sel.value);
      }
    }

    // Chart #8: 24 Theories Adoption & Lifecycle Dumbbell Timeline
    const tl = data.theory_timeline || [];
    if (state.vipLocked) {
      renderMosaicChart("frontier-theory-timeline-chart", "divergence", "理论框架引入与生命周期时间线");
    } else if (!tl.length) {
      emptyChart("frontier-theory-timeline-chart", "当前切片暂无足够理论框架命中样本。");
    } else {
      const mob = isMobile();
      const rows = [...tl].slice(0, 16).reverse();
      const minYr = Math.min(...rows.map((t) => t.first_year));
      const maxYr = Math.max(...rows.map((t) => t.latest_year));
      mountChart(
        "frontier-theory-timeline-chart",
        {
          tooltip: {
            formatter: (p) => {
              const d = p.data;
              return `<b>${esc(d.theoryName)}</b>（${esc(d.sourceDisc)}）<br/>首现年份：${d.firstYear} · 峰值年份：<b>${d.peakYear}</b> · 最新年份：${d.latestYear}<br/>累计命中：<b>${fmt(d.works)}</b> 篇 · 近两年：${fmt(d.recentWorks)} 篇 · 被引 ${fmt(d.citations)}`;
            },
          },
          grid: { left: mob ? 92 : 126, right: 20, top: 14, bottom: 26 },
          xAxis: { type: "value", min: Math.max(1998, minYr - 1), max: maxYr + 1, axisLabel: { fontSize: 10, formatter: (v) => String(Math.round(v)) }, splitLine: { lineStyle: { color: "#f1efe9" } } },
          yAxis: { type: "category", data: rows.map((t) => t.theory_name.slice(0, mob ? 6 : 9)), axisLabel: { fontSize: 10 } },
          series: [
            {
              type: "custom",
              renderItem: (params, api) => {
                const yIdx = api.value(0);
                const pFirst = api.coord([api.value(1), yIdx]);
                const pPeak = api.coord([api.value(2), yIdx]);
                const pLast = api.coord([api.value(3), yIdx]);
                const works = api.value(4);
                const rPeak = Math.max(4.5, Math.min(11, Math.sqrt(works) * 1.1));
                return {
                  type: "group",
                  children: [
                    {
                      type: "line",
                      shape: { x1: pFirst[0], y1: pFirst[1], x2: pLast[0], y2: pLast[1] },
                      style: { stroke: "#cbd5e1", lineWidth: 2.5 },
                    },
                    {
                      type: "circle",
                      shape: { cx: pFirst[0], cy: pFirst[1], r: 3.5 },
                      style: { fill: "#ffffff", stroke: PALETTE.navy, lineWidth: 1.6 },
                    },
                    {
                      type: "circle",
                      shape: { cx: pLast[0], cy: pLast[1], r: 3.5 },
                      style: { fill: PALETTE.teal },
                    },
                    {
                      type: "circle",
                      shape: { cx: pPeak[0], cy: pPeak[1], r: rPeak },
                      style: { fill: PALETTE.accent, opacity: 0.9, stroke: "#ffffff", lineWidth: 1 },
                    },
                  ],
                };
              },
              data: rows.map((t, idx) => ({
                value: [idx, t.first_year, t.peak_year || t.latest_year, t.latest_year, t.works],
                theoryCode: t.theory_code,
                theoryName: t.theory_name,
                sourceDisc: t.source_discipline,
                firstYear: t.first_year,
                peakYear: t.peak_year || t.latest_year,
                latestYear: t.latest_year,
                works: t.works,
                recentWorks: t.recent_works || 0,
                citations: t.citations,
              })),
            },
          ],
        },
        (p) => {
          if (p.data?.theoryCode) {
            openWorksList(`理论框架：${p.data.theoryName}`, params({ theory_code: p.data.theoryCode, per_page: 100 }).toString());
          }
        }
      );
    }

    $("frontier-theories-table").innerHTML = tableShell(
      ["理论 / 分析框架", "来源学科", "命中篇数", "首现年份", "最新年份", "累计被引", "年均增速"],
      (data.theories || []).map(
        (th) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-drill-theory="${esc(th.theory_code)}" data-drill-title="理论框架：${esc(th.theory_name)}">
          <td class="px-3 py-2.5"><div class="font-medium text-[#1c1917]">${esc(th.theory_name)}</div><div class="text-[11px] text-stone-400">${esc(th.theory_name_en)}</div></td>
          <td class="px-3 py-2.5 text-stone-600">${esc(th.source_discipline)}</td>
          <td class="px-3 py-2.5 font-mono font-semibold text-[#bf462b]">${fmt(th.works)}</td>
          <td class="px-3 py-2.5 font-mono">${th.first_year || "—"}</td>
          <td class="px-3 py-2.5 font-mono">${th.latest_year || "—"}</td>
          <td class="px-3 py-2.5 font-mono">${fmt(th.citations)}</td>
          <td class="px-3 py-2.5 font-mono ${th.growth_rate >= 0 ? "text-emerald-700" : "text-stone-500"}">${signedPct(th.growth_rate)}</td>
        </tr>`
      ),
      data.theories_total ?? (data.theories || []).length
    );
    });
  }

  // ==================== View 7: Global South vs Global North ====================
  async function loadNorthSouth() {
    return runViewLoad("north_south", async ({ signal, isStale }) => {
    const scheme = $("frontier-ns-scheme")?.value || "china_separate";
    const data = await api(`/api/frontier/north-south?${params({ geography_scheme: scheme })}`, { signal });
    if (isStale()) return;
    state.nsData = data;
    state.vipLocked = !!data.vip_locked;
    syncVipBanner();
    await renderNorthSouth(data, scheme);
    });
  }

  async function renderNorthSouth(data, scheme) {
    updatePrimaryChartCard("ns_divergence", { data, scheme });
    if (!state.vipLocked) await ensureEcharts();
    const groups = data.groups || [];
    const filteredGroups =
      state.nsFocus === "south"
        ? groups.filter((g) => g.group !== "global_north" && g.group !== "high_income")
        : state.nsFocus === "north"
        ? groups.filter((g) => g.group === "global_north" || g.group === "high_income")
        : groups;

    $("frontier-ns-kpis").innerHTML = filteredGroups
      .map(
        (g) => `<div class="bg-white border border-[#e5e2dc] rounded p-4 cursor-pointer hover:border-[#bf462b] transition" data-drill-group="${esc(g.group)}" data-drill-scheme="${esc(scheme)}" data-drill-title="阵营：${esc(g.label)}">
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-[#bf462b]">${esc(g.label)}</span>
            <span class="text-[11px] text-stone-400">占比 ${pct(g.share)}</span>
          </div>
          <div class="font-editorial text-2xl font-bold text-[#1c1917] mt-1">${fmt(g.works)} <span class="text-xs font-normal text-stone-400">篇</span></div>
          <div class="grid grid-cols-2 gap-1.5 mt-3 text-[11px] text-stone-600">
            <div>一作占比：<b>${pct(g.first_author_share)}</b></div>
            <div>篇均被引：<b>${Number(g.mean_citations || 0).toFixed(1)}</b></div>
            <div>OA 占比：<b>${pct(g.oa_share)}</b></div>
            <div>中位 APC：<b>${g.median_apc_usd ? `$${fmt(g.median_apc_usd)}` : "—"}</b></div>
          </div>
        </div>`
      )
      .join("");

    // Topic Divergence Mirror Bar
    const mob = isMobile();
    const divRows = (data.topic_divergence || []).slice(0, 14).reverse();
    if (state.vipLocked) {
      renderMosaicChart("frontier-ns-divergence-chart", "divergence", "南北议题偏好镜像差图");
    } else if (!divRows.length) {
      emptyChart("frontier-ns-divergence-chart");
    } else {
      mountChart(
        "frontier-ns-divergence-chart",
        {
          tooltip: {
            formatter: (p) => {
              const d = p.data;
              return `<b>${esc(d.topicName)}</b><br/>南方占比：${pct(d.southShare)} (${fmt(d.southWorks)} 篇)<br/>北方占比：${pct(d.northShare)} (${fmt(d.northWorks)} 篇)<br/>差值（南−北）：<b>${signedPct(d.diff)}</b>`;
            },
          },
          grid: { left: mob ? 86 : 126, right: mob ? 14 : 24, top: 14, bottom: 26 },
          xAxis: { type: "value", axisLabel: { formatter: "{value}%", fontSize: 10 }, splitLine: { lineStyle: { color: "#f1efe9" } } },
          yAxis: { type: "category", data: divRows.map((r) => r.topic_name.slice(0, mob ? 6 : 9)), axisLabel: { fontSize: mob ? 10 : 11 } },
          series: [
            {
              type: "bar",
              data: divRows.map((r) => ({
                value: Number((r.diff_south_minus_north * 100).toFixed(2)),
                topicCode: r.topic_code,
                topicName: r.topic_name,
                southShare: r.south_share,
                northShare: r.north_share,
                southWorks: r.south_works,
                northWorks: r.north_works,
                diff: r.diff_south_minus_north,
                itemStyle: { color: r.diff_south_minus_north >= 0 ? PALETTE.accent : PALETTE.navy },
              })),
            },
          ],
        },
        (p) => {
          if (p.data?.topicCode) {
            openWorksList(`议题对比：${p.data.topicName}`, params({ topic_code: p.data.topicCode, per_page: 100 }).toString());
          }
        }
      );
    }

    // Parachute Research
    const pr = data.parachute_research || { total_south_studies: 0, breakdown: {}, annual: [] };
    const b = pr.breakdown || {};
    const prTot = Math.max(pr.total_south_studies || 0, 1);
    const prCards = [
      ["纯南方团队", b.south_only || 0, "text-emerald-700"],
      ["南北合著（南一作）", b.collab_south_lead || 0, "text-[#2d6a6a]"],
      ["南北合著（北一作）", b.collab_north_lead || 0, "text-[#b87a24]"],
      ["纯北方代写", b.north_only || 0, "text-[#bf462b]"],
    ];
    $("frontier-ns-parachute-kpis").innerHTML = prCards
      .map(
        ([label, cnt, cls]) => `<div class="rounded bg-[#faf9f6] border border-[#e5e2dc] p-2">
          <div class="text-[10px] text-stone-500">${esc(label)}</div>
          <div class="text-sm font-bold ${cls}">${fmt(cnt)}</div>
          <div class="text-[10px] text-stone-400">${pr.total_south_studies ? pct(cnt / prTot) : "0.0%"}</div>
        </div>`
      )
      .join("");

    if (state.vipLocked) {
      renderMosaicChart("frontier-ns-parachute-chart", "bar", "降落伞研究逐年团队构成图");
    } else if (!pr.annual || !pr.annual.length) {
      emptyChart("frontier-ns-parachute-chart", "当前切片内研究全球南方的样本较少，暂无法绘制逐年构成。");
    } else {
      mountChart("frontier-ns-parachute-chart", {
        tooltip: { trigger: "axis" },
        legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
        grid: { left: mob ? 32 : 38, right: 12, top: 32, bottom: 24 },
        xAxis: { type: "category", data: pr.annual.map((r) => r.year), axisLabel: { fontSize: mob ? 10 : 11 } },
        yAxis: { type: "value", axisLabel: { fontSize: mob ? 10 : 11 }, splitLine: { lineStyle: { color: "#f1efe9" } } },
        series: [
          { name: "纯南方团队", type: "bar", stack: "p", data: pr.annual.map((r) => r.south_only), itemStyle: { color: PALETTE.teal } },
          { name: "合著（南一作）", type: "bar", stack: "p", data: pr.annual.map((r) => r.collab_south_lead), itemStyle: { color: "#6aa89b" } },
          { name: "合著（北一作）", type: "bar", stack: "p", data: pr.annual.map((r) => r.collab_north_lead), itemStyle: { color: PALETTE.ochre } },
          { name: "纯北方代写", type: "bar", stack: "p", data: pr.annual.map((r) => r.north_only), itemStyle: { color: PALETTE.accent } },
        ],
      });
    }

    // OA Breakdown Stacked 100% Bar
    const oaRows = data.oa_breakdown || [];
    if (state.vipLocked) {
      renderMosaicChart("frontier-ns-oa-chart", "bar", "南北 OA 模式与 APC 结构图");
    } else if (!oaRows.length) {
      emptyChart("frontier-ns-oa-chart");
    } else {
      const oaBuckets = [
        ["diamond", "Diamond OA（免费开放）", "#2d6a6a"],
        ["gold", "Gold OA（APC）", "#d97706"],
        ["hybrid", "Hybrid OA", "#6366f1"],
        ["green", "Green OA", "#16a34a"],
        ["bronze", "Bronze OA", "#a16207"],
        ["closed", "订阅闭源 Closed", "#78716c"],
      ];
      mountChart("frontier-ns-oa-chart", {
        tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
        legend: { top: 0, textStyle: { fontSize: 10 }, type: "scroll" },
        grid: { left: mob ? 72 : 96, right: 14, top: 34, bottom: 24 },
        xAxis: { type: "value", max: 100, axisLabel: { formatter: "{value}%", fontSize: mob ? 10 : 11 } },
        yAxis: { type: "category", data: oaRows.map((r) => (mob ? r.label.slice(0, 6) : r.label)), axisLabel: { fontSize: mob ? 10 : 11 } },
        series: oaBuckets.map(([k, lbl, color]) => ({
          name: lbl,
          type: "bar",
          stack: "oa",
          itemStyle: { color },
          data: oaRows.map((r) => (r.total ? Number(((r[k] / r.total) * 100).toFixed(1)) : 0)),
        })),
      });
    }

    // Local Citation Flow Matrix
    const cm = data.citation_matrix || [];
    if (cm.length) {
      const cols = ["施引阵营 \\ 被引阵营", ...cm[0].targets.map((t) => t.to_label), "总引出边"];
      $("frontier-ns-cite-matrix").innerHTML = tableShell(
        cols,
        cm.map(
          (row) => `<tr class="border-t border-stone-100">
            <td class="px-2.5 py-2 font-medium text-[#1c1917]">${esc(row.from_label)}</td>
            ${row.targets.map((t) => `<td class="px-2.5 py-2 font-mono">${fmt(t.edges)} <span class="text-stone-400">(${pct(t.share)})</span></td>`).join("")}
            <td class="px-2.5 py-2 font-mono font-semibold">${fmt(row.total_out)}</td>
          </tr>`
        )
      );
    } else {
      $("frontier-ns-cite-matrix").innerHTML = tableShell(["互引矩阵"], []);
    }

    // Publisher Gatekeeping Table
    const pg = data.publisher_gatekeeping || [];
    $("frontier-ns-pub-table").innerHTML = tableShell(
      ["阵营", "五大商业集团", "大学社/高校", "学会/非营利", "其他商业/OA"],
      pg.map((r) => {
        const tot = Math.max(r.total || 0, 1);
        const otherCnt = Number(r.other_commercial || 0) + Number(r.other || 0);
        return `<tr class="border-t border-stone-100">
          <td class="px-2.5 py-2 font-medium text-[#1c1917]">${esc(r.label)}</td>
          <td class="px-2.5 py-2 font-mono">${pct(r.big5_commercial / tot)}</td>
          <td class="px-2.5 py-2 font-mono">${pct(r.university_press / tot)}</td>
          <td class="px-2.5 py-2 font-mono">${pct(r.society_nonprofit / tot)}</td>
          <td class="px-2.5 py-2 font-mono">${pct(otherCnt / tot)}</td>
        </tr>`;
      })
    );

    // Chart #5a: Annual OA Mode Share + Median APC Price Trajectory
    const oaAnn = data.oa_apc_annual || [];
    if (state.vipLocked) {
      renderMosaicChart("frontier-ns-apc-annual-chart", "bar", "OA 模式占比与中位 APC 逐年演进图");
    } else if (!oaAnn.length) {
      emptyChart("frontier-ns-apc-annual-chart", "当前切片暂无年度 OA/APC 演进样本。");
    } else {
      mountChart("frontier-ns-apc-annual-chart", {
        tooltip: { trigger: "axis" },
        legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
        grid: { left: mob ? 38 : 44, right: mob ? 44 : 52, top: 34, bottom: 24 },
        xAxis: { type: "category", data: oaAnn.map((r) => r.year), axisLabel: { fontSize: mob ? 10 : 11 } },
        yAxis: [
          { type: "value", name: "占比%", max: 100, nameTextStyle: { fontSize: 10 }, axisLabel: { fontSize: 10, formatter: "{value}%" }, splitLine: { lineStyle: { color: "#f1efe9" } } },
          { type: "value", name: "APC($)", nameTextStyle: { fontSize: 10 }, axisLabel: { fontSize: 10, formatter: (v) => `$${compactAxis(v)}` }, splitLine: { show: false } },
        ],
        series: [
          { name: "Diamond OA（免费）", type: "line", smooth: 0.25, itemStyle: { color: PALETTE.teal }, data: oaAnn.map((r) => Number((r.diamond_share * 100).toFixed(1))) },
          { name: "Gold OA（付费）", type: "line", smooth: 0.25, itemStyle: { color: "#d97706" }, data: oaAnn.map((r) => Number((r.gold_share * 100).toFixed(1))) },
          { name: "闭源订阅", type: "line", smooth: 0.25, itemStyle: { color: "#78716c" }, data: oaAnn.map((r) => Number((r.closed_share * 100).toFixed(1))) },
          {
            name: "中位 APC (USD)",
            type: "line",
            yAxisIndex: 1,
            smooth: 0.25,
            connectNulls: true,
            itemStyle: { color: PALETTE.accent },
            lineStyle: { width: 2.5, type: "dashed" },
            data: oaAnn.map((r) => (r.median_apc_usd != null ? Math.round(r.median_apc_usd) : null)),
          },
        ],
      });
    }

    // Chart #5b: Annual Publisher Concentration Trajectory
    const pubAnn = data.publisher_annual || [];
    if (state.vipLocked) {
      renderMosaicChart("frontier-ns-pub-annual-chart", "bar", "出版商阵营集中度逐年趋势图");
    } else if (!pubAnn.length) {
      emptyChart("frontier-ns-pub-annual-chart", "当前切片暂无出版商阵营年度趋势。");
    } else {
      mountChart("frontier-ns-pub-annual-chart", {
        tooltip: { trigger: "axis", valueFormatter: (v) => `${Number(v).toFixed(1)}%` },
        legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
        grid: { left: mob ? 38 : 44, right: 14, top: 34, bottom: 24 },
        xAxis: { type: "category", data: pubAnn.map((r) => r.year), axisLabel: { fontSize: mob ? 10 : 11 } },
        yAxis: { type: "value", max: 100, name: "份额%", nameTextStyle: { fontSize: 10 }, axisLabel: { fontSize: 10, formatter: "{value}%" }, splitLine: { lineStyle: { color: "#f1efe9" } } },
        series: [
          { name: "五大商业集团", type: "line", stack: "pub", smooth: 0.25, symbol: "none", areaStyle: { opacity: 0.45 }, itemStyle: { color: PALETTE.accent }, data: pubAnn.map((r) => Number((r.big5_share * 100).toFixed(1))) },
          { name: "大学社/高校", type: "line", stack: "pub", smooth: 0.25, symbol: "none", areaStyle: { opacity: 0.45 }, itemStyle: { color: PALETTE.navy }, data: pubAnn.map((r) => Number((r.university_press_share * 100).toFixed(1))) },
          { name: "学会/非营利", type: "line", stack: "pub", smooth: 0.25, symbol: "none", areaStyle: { opacity: 0.45 }, itemStyle: { color: PALETTE.teal }, data: pubAnn.map((r) => Number((r.society_share * 100).toFixed(1))) },
          { name: "其他商业/OA", type: "line", stack: "pub", smooth: 0.25, symbol: "none", areaStyle: { opacity: 0.45 }, itemStyle: { color: PALETTE.ochre }, data: pubAnn.map((r) => Number((r.other_share * 100).toFixed(1))) },
        ],
      });
    }

    // M49 Regional Sub-slices
    $("frontier-ns-regions-table").innerHTML = tableShell(
      ["UN M49 区域", "参与论文数", "第一作者篇数", "OA 占比", "篇均被引", "首要研究议题"],
      (data.regional_slices || []).map(
        (r) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-drill-region="${esc(r.region)}" data-drill-title="M49 区域：${esc(r.label)}">
          <td class="px-3 py-2 font-medium text-[#1c1917]">${esc(r.label)}</td>
          <td class="px-3 py-2 font-mono font-semibold text-[#bf462b]">${fmt(r.works)}</td>
          <td class="px-3 py-2 font-mono">${fmt(r.first_author_works)}</td>
          <td class="px-3 py-2 font-mono">${pct(r.oa_share)}</td>
          <td class="px-3 py-2 font-mono">${Number(r.mean_citations || 0).toFixed(1)}</td>
          <td class="px-3 py-2 text-stone-600">${esc(r.top_topic)}</td>
        </tr>`
      ),
      data.regional_slices_total ?? (data.regional_slices || []).length
    );
  }

  // ==================== View 8: Research Methods ====================
  const METHOD_SERIES_DEFS = [
    ["M03", "问卷与访谈", PALETTE.accent],
    ["M08", "史料与理论建构", PALETTE.ochre],
    ["M02", "数据库与平台挖掘", PALETTE.navy],
    ["M01", "文献计量与引文", PALETTE.teal],
    ["M04", "案例与民族志", "#475569"],
    ["M05", "内容与政策文本", "#7c3aed"],
    ["M06", "统计与实验审计", "#16a34a"],
    ["M07", "系统综述与元分析", "#94a3b8"],
  ];

  async function renderMethodComparison(data, mode) {
    if (state.vipLocked) {
      renderMosaicChart("frontier-m-compare-chart", "bar", "南北阵营与期刊层级方法结构对比图");
      return;
    }
    const rows = mode === "layer" ? data.layer_comparison || [] : data.group_comparison || [];
    if (!rows.length) {
      emptyChart("frontier-m-compare-chart", "当前切片暂无足够对比样本。");
      return;
    }
    await ensureEcharts();
    const mob = isMobile();
    mountChart("frontier-m-compare-chart", {
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        valueFormatter: (v) => `${Number(v || 0).toFixed(1)}%`,
      },
      legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
      grid: { left: mob ? 92 : 118, right: 14, top: 36, bottom: 24 },
      xAxis: { type: "value", max: 100, axisLabel: { formatter: "{value}%", fontSize: 10 } },
      yAxis: {
        type: "category",
        inverse: true,
        data: rows.map((r) => `${r.label} (${fmt(r.tagged_works)})`),
        axisLabel: { fontSize: 10 },
      },
      series: METHOD_SERIES_DEFS.map(([code, lbl, col]) => ({
        name: `${code} ${lbl}`,
        type: "bar",
        stack: "mcmp",
        barMaxWidth: 26,
        itemStyle: { color: col },
        data: rows.map((r) => Number((((r.shares || {})[code] || 0) * 100).toFixed(1))),
      })),
    });
  }

  async function loadMethods() {
    return runViewLoad("methods", async ({ signal, isStale }) => {
    const scheme = $("frontier-ns-scheme")?.value || "china_separate";
    const data = await api(`/api/frontier/methods?${params({ geography_scheme: scheme })}`, { signal });
    if (isStale()) return;
    state.vipLocked = !!data.vip_locked;
    state.methodsData = data;
    syncVipBanner();
    updatePrimaryChartCard("methods_country", data);

    const t = data.totals || {};
    const items = data.items || [];
    $("frontier-m-kpi-total").textContent = fmt(t.works || 0);
    $("frontier-m-kpi-tagged").textContent = fmt(t.tagged_works || 0);
    $("frontier-m-kpi-coverage").textContent = `方法覆盖率 ${pct(t.coverage_rate || 0)}`;
    $("frontier-m-kpi-mixed").textContent = fmt(t.mixed_method_works || 0);
    $("frontier-m-kpi-mixed-rate").textContent = `占方法识别论文 ${pct(t.mixed_rate || 0)}`;
    const topItem = items[0];
    $("frontier-m-kpi-top").textContent = topItem ? `${topItem.code} ${topItem.name}` : "--";
    $("frontier-m-kpi-top-share").textContent = topItem ? `${fmt(topItem.works)} 篇（方法内占比 ${pct(topItem.tagged_share)}）` : "暂无数据";

    const covEl = $("frontier-m-coverage-note");
    if (covEl) {
      covEl.textContent = t.works ? `显式命中 ${fmt(t.tagged_works)}/${fmt(t.works)} (${pct(t.coverage_rate)})` : "";
    }

    // 8 Methods Distribution bars (Top 3 preview in non-Plus)
    const maxW = Math.max(1, ...items.map((m) => m.works || 0));
    $("frontier-m-dist-list").innerHTML =
      (items
        .map((m) => {
          const w = Math.max(3, ((m.works || 0) / maxW) * 100);
          return `<button type="button" class="w-full text-left group" data-drill-method="${esc(m.code)}" data-drill-title="研究方法：${esc(m.name)}">
            <div class="flex items-center justify-between text-xs mb-1 gap-2">
              <span class="text-stone-700 group-hover:text-[#bf462b] truncate">${esc(m.code)} ${esc(m.name)}</span>
              <span class="text-stone-500 font-mono shrink-0">${fmt(m.works)} <span class="text-[10px] text-stone-400">(${pct(m.tagged_share)})</span></span>
            </div>
            <div class="h-2 rounded bg-stone-100 overflow-hidden"><div class="h-full bg-[#2d6a6a]" style="width:${w}%"></div></div>
          </button>`;
        })
        .join("") || `<div class="text-xs text-stone-400">暂无研究方法命中数据</div>`) +
      vipListTail(items.length, data.items_total || items.length, "类方法");

    // Country Leading Methods Summary Table (Top 3 preview in non-Plus)
    const methodShortName = {
      M01: "文献计量",
      M02: "数据挖掘",
      M03: "问卷访谈",
      M04: "案例民族志",
      M05: "文本政策",
      M06: "统计实验",
      M07: "综述元分析",
      M08: "史料思辨",
    };
    const cRows = data.country_methods || [];
    $("frontier-m-countries-table").innerHTML = tableShell(
      ["国家/地区", "方法论文", "覆盖率", "主导方法", "前三类方法结构"],
      cRows.map((r) => {
        const top3 = Object.entries(r.shares || {})
          .filter(([, s]) => s > 0)
          .sort((a, b) => b[1] - a[1])
          .slice(0, 3)
          .map(([mc, s]) => `${mc} ${methodShortName[mc] || mc} ${(s * 100).toFixed(0)}%`)
          .join(" / ");
        return `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-drill-country="${esc(r.country)}" data-drill-title="国家研究方法：${esc(r.name_zh)} (${esc(r.country)})">
          <td class="px-2.5 py-2 font-medium text-[#1c1917] whitespace-nowrap">${esc(r.name_zh)} <span class="text-stone-400 font-mono text-[10px]">${esc(r.country)}</span></td>
          <td class="px-2.5 py-2 font-mono font-semibold text-[#bf462b]">${fmt(r.tagged_works)} <span class="text-[10px] text-stone-400 font-normal">/ ${fmt(r.total_works)}</span></td>
          <td class="px-2.5 py-2 font-mono">${pct(r.coverage_rate)}</td>
          <td class="px-2.5 py-2 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded bg-[#e7f4ee] text-[#2d6a6a] text-[10px] font-medium">${esc(r.dominant_method_code)} ${esc(methodShortName[r.dominant_method_code] || "")}</span></td>
          <td class="px-2.5 py-2 text-[11px] text-stone-600">${esc(top3 || "—")}</td>
        </tr>`;
      }),
      data.country_methods_total ?? cRows.length
    );

    // Full 8-Method Metrics Table (Top 3 preview in non-Plus)
    $("frontier-m-table").innerHTML = tableShell(
      ["代码", "研究方法", "说明", "论文数", "全语料占比", "方法内占比", "篇均被引", "OA 占比", "近 2 年增速"],
      items.map(
        (m) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-drill-method="${esc(m.code)}" data-drill-title="研究方法：${esc(m.name)}">
          <td class="px-2.5 py-2 font-mono text-stone-500">${esc(m.code)}</td>
          <td class="px-2.5 py-2 font-medium text-[#1c1917] whitespace-nowrap">${esc(m.name)}</td>
          <td class="px-2.5 py-2 text-stone-500 max-w-xs">${esc(m.desc || "")}</td>
          <td class="px-2.5 py-2 font-mono font-semibold text-[#bf462b]">${fmt(m.works)}</td>
          <td class="px-2.5 py-2 font-mono">${pct(m.share)}</td>
          <td class="px-2.5 py-2 font-mono">${pct(m.tagged_share)}</td>
          <td class="px-2.5 py-2 font-mono">${Number(m.mean_citations || 0).toFixed(1)}</td>
          <td class="px-2.5 py-2 font-mono">${pct(m.oa_share)}</td>
          <td class="px-2.5 py-2 font-mono ${m.growth_rate >= 0 ? "text-emerald-700" : "text-stone-500"}">${signedPct(m.growth_rate)}</td>
        </tr>`
      ),
      data.items_total ?? items.length
    );

    if (state.vipLocked) {
      renderMosaicChart("frontier-m-annual-chart", "bar", "研究方法年度演进图");
      renderMosaicChart("frontier-m-country-chart", "heatmap", "国家 × 研究方法分布矩阵");
      renderMosaicChart("frontier-m-domain-chart", "heatmap", "9 大领域 × 8 类研究方法矩阵");
      renderMosaicChart("frontier-m-compare-chart", "bar", "南北阵营与期刊层级方法结构对比图");
      return;
    }

    await ensureEcharts();
    const mob = isMobile();

    // Chart A: Method Annual Evolution
    const methodAnn = data.annual || [];
    if (!methodAnn.length) {
      emptyChart("frontier-m-annual-chart", "暂无年度研究方法数据。");
    } else {
      mountChart("frontier-m-annual-chart", {
        tooltip: { trigger: "axis" },
        legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
        grid: { left: mob ? 38 : 44, right: 14, top: 34, bottom: 26 },
        xAxis: { type: "category", data: methodAnn.map((r) => r.year), axisLabel: { fontSize: mob ? 10 : 11 } },
        yAxis: { type: "value", name: "篇", nameTextStyle: { fontSize: 10 }, axisLabel: { fontSize: mob ? 10 : 11, formatter: compactAxis }, splitLine: { lineStyle: { color: "#f1efe9" } } },
        series: METHOD_SERIES_DEFS.map(([k, lbl, col]) => ({
          name: `${k} ${lbl}`,
          type: "line",
          stack: "method",
          smooth: 0.25,
          areaStyle: { opacity: 0.34 },
          symbol: "none",
          itemStyle: { color: col },
          data: methodAnn.map((r) => r[k] || 0),
        })),
      });
    }

    // Chart B: Top 15 Countries x 8 Methods Heatmap
    const cm = data.country_method_matrix || { countries: [], methods: [], cells: [] };
    if (!cm.cells || !cm.cells.length) {
      emptyChart("frontier-m-country-chart", "当前切片暂无足够国家 × 研究方法交叉样本。");
    } else {
      mountChart(
        "frontier-m-country-chart",
        {
          tooltip: {
            formatter: (p) => {
              const d = p.data;
              return `<b>${esc(d.nameZh)} (${esc(d.countryCode)}) × ${esc(d.methodCode)} ${esc(d.methodName)}</b><br/>论文数：${fmt(d.works)} 篇<br/>占该国已识别方法论文：<b>${pct(d.share)}</b>`;
            },
          },
          grid: { left: mob ? 88 : 112, right: 16, top: 12, bottom: 58 },
          xAxis: {
            type: "category",
            data: cm.methods.map((m) => `${m.code} ${methodShortName[m.code] || m.name}`),
            axisLabel: { fontSize: 10, rotate: 22 },
            splitArea: { show: true },
          },
          yAxis: {
            type: "category",
            inverse: true,
            data: cm.countries.map((c) => `${c.name_zh} (${c.country})`),
            axisLabel: { fontSize: 10 },
            splitArea: { show: true },
          },
          visualMap: {
            min: 0,
            max: 65,
            orient: "horizontal",
            left: "center",
            bottom: 0,
            itemHeight: 110,
            itemWidth: 10,
            textStyle: { fontSize: 10 },
            inRange: { color: ["#faf9f6", "#e4efe9", "#8ec5b9", "#2d6a6a", "#1b2a4a"] },
          },
          series: [
            {
              type: "heatmap",
              data: cm.cells.map((c) => ({
                value: [c.method_idx, c.country_idx, Number((c.share * 100).toFixed(1))],
                works: c.works,
                share: c.share,
                countryCode: c.country,
                nameZh: c.name_zh,
                methodCode: c.method_code,
                methodName: c.method_name,
              })),
              label: {
                show: true,
                formatter: (p) => (p.data.works > 0 ? `${Math.round(p.data.value[2])}%` : ""),
                fontSize: 10,
                color: "#1c1917",
              },
            },
          ],
        },
        (p) => {
          const d = p.data;
          if (d?.works) {
            openWorksList(`${d.nameZh} × ${d.methodName}`, params({ country: d.countryCode, method_code: d.methodCode, per_page: 100 }).toString());
          }
        }
      );
    }

    // Chart C: 9 Domains x 8 Methods Heatmap
    const dm = data.domain_method_matrix || { domains: [], methods: [], cells: [] };
    if (!dm.cells || !dm.cells.length) {
      emptyChart("frontier-m-domain-chart", "当前切片暂无足够领域 × 研究方法交叉样本。");
    } else {
      mountChart(
        "frontier-m-domain-chart",
        {
          tooltip: {
            formatter: (p) => {
              const d = p.data;
              return `<b>${esc(d.domainCode)} ${esc(d.domainName)} × ${esc(d.methodCode)} ${esc(d.methodName)}</b><br/>论文数：${fmt(d.works)} 篇<br/>占该领域论文比例：<b>${pct(d.share)}</b>`;
            },
          },
          grid: { left: mob ? 98 : 132, right: 16, top: 12, bottom: 58 },
          xAxis: {
            type: "category",
            data: dm.methods.map((m) => `${m.code} ${methodShortName[m.code] || m.name}`),
            axisLabel: { fontSize: 10, rotate: 22 },
            splitArea: { show: true },
          },
          yAxis: {
            type: "category",
            inverse: true,
            data: dm.domains.map((d) => `${d.code} ${d.name.slice(0, mob ? 5 : 8)}`),
            axisLabel: { fontSize: 10 },
            splitArea: { show: true },
          },
          visualMap: {
            min: 0,
            max: 45,
            orient: "horizontal",
            left: "center",
            bottom: 0,
            itemHeight: 110,
            itemWidth: 10,
            textStyle: { fontSize: 10 },
            inRange: { color: ["#f8fafc", "#dbe6f0", "#8fb4d8", "#1f5a8a", "#002147"] },
          },
          series: [
            {
              type: "heatmap",
              data: dm.cells.map((c) => ({
                value: [c.method_idx, c.domain_idx, Number((c.share * 100).toFixed(1))],
                works: c.works,
                share: c.share,
                domainCode: c.domain_code,
                domainName: c.domain_name,
                methodCode: c.method_code,
                methodName: c.method_name,
              })),
              label: {
                show: true,
                formatter: (p) => (p.data.works > 0 ? `${Math.round(p.data.value[2])}%` : ""),
                fontSize: 10,
                color: "#1c1917",
              },
            },
          ],
        },
        (p) => {
          const d = p.data;
          if (d?.works) {
            openWorksList(`${d.domainName} × ${d.methodName}`, params({ domain_code: d.domainCode, method_code: d.methodCode, per_page: 100 }).toString());
          }
        }
      );
    }

    // Chart D: North/South or L1-L5 Layer Comparison
    await renderMethodComparison(data, state.methodCompareMode || "group");
    });
  }

  // ==================== View 9: Publisher Industry Economics ====================
  function publisherEconomicsParams(extra = {}) {
    const p = new URLSearchParams({ scope_mode: "filtered", from_year: "2016", to_year: "2026", types: "article,review" });
    Object.entries(extra).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
    });
    return p;
  }

  async function loadPublisherEconomics(publisherContext = false) {
    return runViewLoad("publisher_economics", async ({ signal, isStale }) => {
      const query = publisherContext ? publisherEconomicsParams() : params();
      const data = await api(`/api/frontier/publisher-economics?${query}`, { signal });
      if (isStale()) return;
      state.vipLocked = !!data.vip_locked;
      if (!publisherContext) syncVipBanner();
      if (!state.vipLocked) await ensureEcharts();
      renderPublisherEconomics(data);
    });
  }

  async function mountPublisherEconomics() {
    if (!$("pub-sub-publisher_capital")) return;
    if (!state.publisherCapitalBound) {
      state.publisherCapitalBound = true;
      $("panel-publisher_hub")?.addEventListener("click", (e) => {
        const pubEl = e.target.closest("[data-drill-publisher]");
        if (!pubEl) return;
        if (state.vipLocked) return notifyVipRequired("出版商论文下钻");
        openWorksList(
          pubEl.dataset.drillTitle || "出版商文献",
          publisherEconomicsParams({ publisher_name: pubEl.dataset.drillPublisher, per_page: 100 }).toString()
        );
      });
    }
    await loadPublisherEconomics(true);
  }

  const capitalEndpoint = "/api/frontier/publisher-capital";
  const capitalAmount = (value) => value.toLocaleString("zh-CN", { maximumFractionDigits: 6 });
  const capitalFilterLabels = {
    consideration_type: { cash: "现金", stock: "股票", mixed: "现金与股票混合", unknown: "未披露/未确认" },
    investment_type: { majority: "多数股权", minority: "少数股权", unknown: "持股比例未确认", not_applicable: "不适用" },
    divestiture_type: { equity: "股权出售", asset: "资产或业务出售", unknown: "出售标的未确认", not_applicable: "不适用" },
    amount_status: { disclosed: "已披露", undisclosed: "未披露", not_applicable: "不适用" },
  };

  function capitalSource(row) {
    return /^https?:\/\//i.test(row.url || "")
      ? `<a href="${esc(row.url)}" target="_blank" rel="noopener noreferrer">${esc(row.source_name)} ↗</a>`
      : esc(row.source_name || "暂无来源");
  }

  function capitalPrice(row) {
    if (row.amount_status === "not_applicable" || row.amount == null && row.basis === "不适用") return "不适用";
    if (row.amount_status === "undisclosed" || row.amount == null) return "未披露";
    return `${esc(row.currency)} ${capitalAmount(row.amount)}`;
  }

  function showCapitalProfile(name, all, financials) {
    const firm = all.enterprises.find(item => item.enterprise === name);
    if (!firm) return;
    const rows = all.flows.filter(row => row.enterprise === name);
    const sectors = [...new Set(rows.map(row => row.sector))];
    const profile = firm.profile;
    const background = profile ? `
      <strong>企业背景与控制关系</strong>
      <p>${esc(profile.listing)}<br>${esc(profile.ownership)}</p>
      <p>${esc(profile.business)}</p>
      <p>${esc(profile.profile_note)}</p>
      <p>资料以各来源披露时点为准。</p>
      <p>${profile.sources.map(source => capitalSource({ url: source.url, source_name: source.label })).join("　")}</p>
    ` : "<p>暂无企业背景档案。交易事实与来源仍完整保留。</p>";
    const totals = firm.amount_totals.map(row =>
      `<div>${esc(row.flow_type)} · ${esc(row.basis)} · ${esc(capitalFilterLabels.consideration_type[row.consideration_type] || row.consideration_type)}　${esc(row.currency)} ${capitalAmount(row.total_amount_m)} 百万（${row.events} 笔）</div>`
    );
    const aliases = {
      "威立 Wiley": ["约翰威立"], "培生 Pearson": ["培生集团"], "威科集团 Wolters Kluwer": ["威科集团"],
      "英富曼 Informa": ["英富曼（泰勒与弗朗西斯）"], "中国科传": ["中国科技出版传媒（科学出版社）"],
      "爱思唯尔 Elsevier": ["励讯集团（爱思唯尔）", "RELX (Elsevier)", "RELX", "Elsevier B.V."], "科睿唯安": ["科睿唯安（科研评价对照）"],
      "Digital Science": ["Digital Science（科研工具对照）"], "SAGE": ["赛吉出版"],
      "阿歇特图书集团 HBG": ["阿歇特出版集团"], "Walter de Gruyter": ["德古意特·博睿（人文社科专著巨头）"],
      "凤凰出版传媒": ["Phoenix Publishing & Media", "凤凰出版传媒集团（中国）", "凤凰传媒"],
      "麦克米伦 Macmillan": ["麦克米伦出版"],
    };
    const normalize = value => String(value || "").casefold().replace(/[\s（）()·.-]+/g, "");
    const names = new Set([name, ...(aliases[name] || [])].map(normalize));
    const segments = financials.filter(f => names.has(normalize(f.publisher_name_zh)) || names.has(normalize(f.publisher_name)));
    const recent = segments.filter(f => f.fiscal_year === segments[0].fiscal_year);
    $("cap-name").textContent = name + " · 资本档案";
    $("cap-history").innerHTML = `
      <p>${esc(firm.market)}　${esc(sectors.join("、"))}　${rows.at(-1).year} 至 ${rows[0].year} 年</p>
      ${background}
      <b>全部记录 ${rows.length} 笔，已完成 ${firm.completed_count} 笔，计入流向图 ${firm.transfer_count} 笔</b>
      <p>按主体列出全部历史，不受当前筛选限制。金额单位为百万原币。</p>
      ${totals.join("") || "暂无可加总金额"}
      ${recent.length ? `<strong>分部收入 · ${esc(recent[0].fiscal_year)}（百万美元）</strong>
        ${recent.map(f => `<div>${esc(f.segment_name)}　${f.revenue_usd_m == null ? "缺失" : fmt(f.revenue_usd_m)} · ${Number(f.is_estimate) ? "估算" : "披露"}</div>`).join("")}` : ""}
      <p>交易记录按日期倒序排列</p>
      ${rows.map(row => `<article>
        <small>${esc(row.day)}　${esc(row.flow_type)} · ${esc(row.status)}　${esc(row.sector)}</small>
        <strong>${esc(row.target)}　${capitalPrice(row)} · ${esc(row.basis)}</strong>
        <p>出资方　${esc(row.source)}　　交易对手方　${esc(row.party)}</p>
        ${capitalDetails(row, all.theme_labels)}${capitalSource(row)}
      </article>`).join("")}`;
    $("cap-profile").showModal();
  }

  function capitalTable(tableId, pagesId, headers, rows, renderRow) {
    const table = $(tableId);
    const controls = $(pagesId);
    const size = 8;
    let page = 0;
    function render() {
      const start = page * size;
      const slice = rows.slice(start, start + size);
      table.innerHTML = tableShell(headers, slice.map(renderRow));
      controls.innerHTML = `<span>${start + 1} 至 ${start + slice.length}，共 ${rows.length} 条</span>
        <button type="button" ${page === 0 ? "disabled" : ""}>上一页</button>
        <button type="button" ${start + size >= rows.length ? "disabled" : ""}>下一页</button>`;
      controls.querySelectorAll("button").forEach((button, index) => {
        button.onclick = () => {
          page += index ? 1 : -1;
          render();
          controls.scrollIntoView({ block: "nearest" });
        };
      });
    }
    render();
  }

  function capitalDetails(row, labels) {
    const topics = row.themes.map(code => labels[code]).filter(Boolean);
    return `<p>${esc(row.detail)}</p>
      <p>对价形式　${esc(row.consideration_label || "未披露/未确认")}　投资类型　${esc(row.investment_label || "不适用")}　剥离类型　${esc(row.divestiture_label || "不适用")}</p>
      ${row.target_market ? `<p>标的所在地区　${esc(row.target_market)}</p>` : ""}
      ${topics.length ? `<p>研究专题　${esc(topics.join("、"))}</p>` : ""}
      ${row.question ? `<p>研究问题　${esc(row.question)}</p>` : ""}
      ${row.steps.map(step => `<p>${capitalSource({ source_name: step.when, url: step.url })}　${esc(step.note)}</p>`).join("")}`;
  }

  function renderCapitalTables(data) {
    $("frontier-pe-enterprise-total").textContent = "点击企业名称查看全部历史。表内数字按当前筛选统计。";
    capitalTable("frontier-pe-enterprise-table", "cap-firms-pages",
      ["企业主体", "所在国家或地区", "最近事件", "已完成 / 全部", "计入流向图", "资本工具", "已知交易对手方"],
      data.enterprises, firm => `<tr>
        <td><button class="cap-link" data-firm="${esc(firm.enterprise)}">${esc(firm.enterprise)}</button></td>
        <td>${esc(firm.market)}</td><td>${esc(firm.latest_day)}</td>
        <td>${firm.completed_count} / ${firm.event_count}</td><td>${firm.transfer_count}</td>
        <td>${esc(firm.instruments.join("、"))}</td><td>${esc(firm.counterparties.join("、") || "未列明")}</td>
      </tr>`);
    capitalTable("frontier-pe-flow-table", "cap-deals-pages",
      ["日期", "标的与交易说明", "出资方", "接受方", "交易对手方", "状态", "对价形式", "金额", "口径", "来源"],
      data.flows, row => `<tr>
        <td>${esc(row.day)}<br><small>${esc(row.flow_type)}</small></td>
        <td><details><summary>${esc(row.target)}</summary>${capitalDetails(row, data.theme_labels)}</details>${esc(row.sector)}</td>
        <td>${esc(row.source)}</td><td>${esc(row.destination)}</td><td>${esc(row.party)}</td>
        <td>${esc(row.status)}${row.basis === "授信额度" ? "（授信）" : ""}</td>
        <td>${esc(row.consideration_label || "未披露/未确认")}</td>
        <td class="cap-number">${capitalPrice(row)}</td><td>${esc(row.basis)}</td>
        <td>${capitalSource(row)}</td>
      </tr>`);
    $("frontier-pe-amount-table").innerHTML = data.amount_totals.length
      ? tableShell(["币种", "资本工具", "金额口径", "对价形式", "已完成事件", "合计（百万原币）"],
        data.amount_totals.map(r => `<tr><td>${esc(r.currency)}</td><td>${esc(r.flow_type)}</td>
          <td>${esc(r.basis)}</td><td>${esc(capitalFilterLabels.consideration_type[r.consideration_type] || r.consideration_type)}</td><td>${r.events}</td><td>${capitalAmount(r.total_amount_m)}</td></tr>`))
      : "<tbody><tr><td>当前筛选下没有可加总的已完成交易。</td></tr></tbody>";
  }

  function capitalSankey(rows) {
    const chartId = "frontier-pe-flow-chart";
    const select = $("cap-weight");
    const completed = rows.filter(row => row.capital_transfer_completed);
    const unit = row => [row.currency, row.flow_type, row.basis, row.consideration_type].join(" · ");
    const units = [...new Set(completed.filter(row => row.amount != null).map(unit))].sort();
    const previous = select.value;
    select.replaceChildren(new Option("按事件数", ""), ...units.map(key => new Option("按金额 · " + key, key)));
    if (units.includes(previous)) select.value = previous;

    function draw() {
      const metric = select.value;
      const shown = metric ? completed.filter(row => row.amount != null && unit(row) === metric) : completed;
      const note = $("frontier-pe-flow-cap-note");
      note.textContent = `计入 ${shown.length} 笔已完成的资本或控制权对价事件，排除授信额度和内部整合；不要求对价全部为现金。` +
        (metric ? "金额以百万原币计，缺失金额已排除。" : "每笔交易等宽，含未披露金额的交易。") +
        "收购连至标的企业，剥离连至卖方。";
      if (!shown.length) {
        emptyChart(chartId, "当前筛选下没有已完成的资本或控制权对价事件。");
        return;
      }
      // Keep all transactions in the totals, including those grouped for legibility.
      function ranking(field, limit) {
        const totals = new Map();
        for (const r of shown) {
          totals.set(r[field], (totals.get(r[field]) || 0) + (metric ? r.amount : 1));
        }
        const ranked = [...totals].sort((a, b) => b[1] - a[1]);
        return new Set(ranked.slice(0, limit).map(([name]) => name));
      }
      const payers = ranking("source", 11);
      const targets = ranking("destination", 12);
      const nodes = new Map();
      const links = new Map();
      function node(depth, label) {
        // The same company can be both buyer and target. Column IDs prevent cycles.
        const name = depth + ":" + label;
        nodes.set(name, { name, depth, label: { position: depth === 2 ? "left" : "right" } });
        return name;
      }
      function connect(source, target, value) {
        const key = JSON.stringify([source, target]);
        if (!links.has(key)) links.set(key, { source, target, value: 0 });
        links.get(key).value += value;
      }
      let grouped = false;
      for (const row of shown) {
        const sector = row.sector || "未分类";
        const source = node(0, payers.has(row.source) ? row.source : "其他出资方");
        const target = node(1, targets.has(row.destination) ? row.destination : "其他 · " + sector);
        grouped ||= !payers.has(row.source) || !targets.has(row.destination);
        const weight = metric ? row.amount : 1;
        connect(source, target, weight);
        connect(target, node(2, sector), weight);
      }
      if (grouped) note.textContent += "按权重显示前 11 个出资方和前 12 个标的或接受方，其余合并显示。";
      const label = name => name.slice(2);
      mountChart(chartId, {
        color: ["#19466a", "#388277", "#bd6043", "#577c99", "#b18b4a", "#44695f"],
        tooltip: { formatter: p => {
          const names = p.dataType === "edge" ? [p.data.source, p.data.target] : [p.name];
          return names.map(n => esc(label(n))).join(" / ") + "<br>" +
            capitalAmount(p.value) + (metric ? " 百万 " + esc(metric.split(" · ")[0]) : " 笔");
        } },
        series: [{
          type: "sankey", left: 5, right: 5, top: 12, bottom: 12, nodeGap: 12, nodeWidth: 12,
          data: [...nodes.values()], links: [...links.values()], draggable: false,
          label: { formatter: p => label(p.name), color: "#18364b", fontSize: 11, width: 184,
            overflow: "truncate", textBorderColor: "#fff", textBorderWidth: 3 },
          lineStyle: { color: "gradient", opacity: 0.29 }, emphasis: { focus: "adjacency" },
        }],
      });
    }
    select.onchange = draw;
    draw();
  }

  function renderCapital(data, locked) {
    const s = data.summary;
    $("cap-results").hidden = !s.event_count;
    $("cap-downloads").hidden = locked || !s.event_count;
    $("cap-status").textContent = s.event_count ? "" : "没有符合条件的记录，请调整筛选或清空条件。";
    if (!s.event_count) {
      ["cap-years", "frontier-pe-flow-chart", "frontier-pe-flow-type-chart"].forEach(disposeChart);
      return;
    }
    const stats = [
      ["资本事件", fmt(s.event_count), "含拟议、已披露及终止事件"],
      ["企业主体", fmt(data.enterprises_total ?? data.enterprises.length), "按出资或融资主体统计"],
      ["已完成对外事件", fmt(s.completed_transfer_count), `状态为已完成 ${s.completed_count} 笔；已确认纯现金对价 ${s.completed_cash_transfer_count} 笔，其余含未确认形式`],
      ["金额披露率", pct(s.disclosure_rate), `${s.undisclosed_amount_count} 笔未披露；${s.not_applicable_amount_count} 笔不适用（不计入分母）`],
    ];
    $("frontier-pe-capital-kpis").innerHTML = stats.map(([title, value, note]) =>
      `<div>${title}<strong>${value}</strong><small>${note}</small></div>`).join("");
    renderCapitalTables(data);
    $("cap-weight").hidden = locked;
    if (locked) {
      ["cap-years", "frontier-pe-flow-chart", "frontier-pe-flow-type-chart"].forEach(id =>
        renderMosaicChart(id, id === "frontier-pe-flow-chart" ? "sankey" : "bar", "出版商产业经济图表"));
      return;
    }
    capitalSankey(data.flows);
    mountChart("cap-years", {
      grid: { top: 24, left: 32, bottom: 32, right: 12 },
      tooltip: { trigger: "axis" },
      xAxis: { type: "category", data: data.by_year.map(item => String(item.year)), axisLabel: { fontSize: 10 } },
      yAxis: { type: "value", minInterval: 1 },
      series: [{ name: "事件数", type: "bar", barMaxWidth: 32, data: data.by_year.map(item => item.events),
        itemStyle: { color: "#2a6f68" }, label: { show: true, position: "top", fontSize: 10 } }],
    });
    const types = data.by_type.slice().reverse();
    mountChart("frontier-pe-flow-type-chart", {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      legend: { top: 5, textStyle: { fontSize: 10 } },
      grid: { left: 110, right: 22, top: 38, bottom: 30 },
      xAxis: { type: "value", minInterval: 1, axisLabel: { fontSize: 10 } },
      yAxis: { type: "category", data: types.map(r => r.flow_type), axisLabel: { fontSize: 11 } },
      series: [
        { name: "状态为已完成", type: "bar", stack: "events", barMaxWidth: 23, itemStyle: { color: PALETTE.accent }, data: types.map(r => r.completed_events) },
        { name: "其他状态", type: "bar", stack: "events", itemStyle: { color: "#d6a889" }, data: types.map(r => r.events - r.completed_events) },
      ],
    });
  }

  function setupCapital(data) {
    const all = data.capital_flows;
    const locked = !!data.vip_locked;
    const form = $("cap-filter");
    const years = all.flows.map(row => row.year).filter(Boolean);
    const period = years.length ? `${Math.min(...years)} 至 ${Math.max(...years)} 年 · ` : "";
    $("cap-coverage").textContent = period + "人工整理的公开交易样本。涉及地区按主体或标的匹配，部分标的地区待核实。专题可多选归类；未披露金额不计入合计，不适用金额不计入披露率。资本页不含授权收入、费用协议和解约费。";
    form.hidden = locked;
    $("frontier-pe-enterprise-table").onclick = event => {
      const button = event.target.closest("[data-firm]");
      if (button && !locked) showCapitalProfile(button.dataset.firm, all, data.financials || []);
    };
    if (locked) {
      renderCapital(all, true);
      return;
    }
    for (const select of form.querySelectorAll("select")) {
      const fields = { instrument: "kind", from_year: "year", to_year: "year" };
      const key = fields[select.name] || select.name;
      let values = all.flows.map(row => row[key]);
      if (key === "theme") values = Object.keys(all.theme_labels);
      if (key === "country") values = all.flows.flatMap(row => [row.market, row.target_market]);
      const options = [...new Set(values.filter(Boolean))];
      if (select.name === "from_year") options.reverse();
      if (key !== "year") options.sort((a, b) => a.localeCompare(b, "zh-CN"));
      const chosen = select.value;
      select.replaceChildren(new Option("全部", "", true), ...options.map(value => new Option(
        key === "theme" ? all.theme_labels[value] : capitalFilterLabels[key]?.[value] || value,
        value
      )));
      if (options.some(value => String(value) === chosen)) select.value = chosen;
    }
    const expand = $("cap-expand");
    expand.onclick = () => {
      expand.setAttribute("aria-expanded", String(expand.getAttribute("aria-expanded") !== "true"));
      updateCaption();
    };
    function updateCaption() {
      const count = [...form.querySelectorAll("select")].filter(el => el.value).length;
      const caption = expand.getAttribute("aria-expanded") === "true" ? "收起筛选" : "更多筛选";
      expand.textContent = count ? caption + "（" + count + "）" : caption;
    }
    const search = form.elements.query;
    let timer;
    function update() {
      clearTimeout(timer);
      updateCaption();
      const params = new URLSearchParams();
      for (const [key, value] of new FormData(form)) {
        if (value.trim()) params.set(key, value.trim());
      }
      $("cap-status").textContent = "正在更新…";
      $("cap-downloads").hidden = true;
      return runViewLoad("capital_filters", async ({ signal, isStale }) => {
        try {
          if (params.get("from_year") && params.get("to_year") && params.get("from_year") > params.get("to_year")) {
            $("cap-status").textContent = "起始年份不能晚于结束年份，请调整年份。";
            $("cap-results").hidden = true;
            return;
          }
          const result = params.size ? await api(capitalEndpoint + "?" + params, { signal }) : all;
          if (isStale()) return;
          for (const [id, format] of [["cap-csv", "csv"], ["cap-excel", "xlsx"]]) {
            params.set("export", format);
            $(id).href = capitalEndpoint + "?" + params;
          }
          renderCapital(result, false);
        } catch (error) {
          if (!isStale()) {
            $("cap-status").textContent = "筛选失败，请重试或清空筛选。";
            $("cap-results").hidden = true;
          }
          throw error;
        }
      });
    }
    form.onchange = e => { if (e.target !== search) update(); };
    search.oninput = () => {
      $("cap-downloads").hidden = true;
      clearTimeout(timer);
      timer = setTimeout(update, 220);
    };
    form.onsubmit = e => { e.preventDefault(); update(); };
    form.onreset = () => {
      $("cap-weight").value = "";
      queueMicrotask(update);
    };
    update();
  }

  function renderPublisherEconomics(data) {
    const summary = data.summary || {};
    const flows = data.capital_flows || {};
    const kpis = [
      ["当前论文切片", fmt(summary.works || 0), "研究语料，不是市场总量"],
      ["已标注出版商", fmt(summary.named_publisher_count || 0), `${fmt(summary.publisher_count || 0)} 个发行/托管名称`],
      ["OA 论文占比", pct(summary.oa_share || 0), `${fmt(summary.oa_works || 0)} 篇 OA`],
      ["APC 元数据覆盖", pct(summary.apc_coverage || 0), `${fmt(summary.apc_n || 0)} 篇有金额`],
    ];
    $("frontier-pe-kpis").innerHTML = kpis.map(([label, value, note]) => `
      <div class="bg-white border border-[#e5e2dc] rounded p-3.5">
        <div class="text-[11px] text-stone-500">${esc(label)}</div>
        <div class="font-editorial text-xl sm:text-2xl font-bold text-[#1c1917] mt-1">${esc(value)}</div>
        <div class="text-[10px] text-stone-400 mt-1">${esc(note)}</div>
      </div>`).join("");

    setupCapital(data);

    const publishers = (data.publishers || []).slice(0, 30);
    $("frontier-pe-publisher-total").textContent = `显示 ${fmt(publishers.length)} / ${fmt(data.publishers_total ?? (data.publishers || []).length)} 家`;
    $("frontier-pe-publisher-table").innerHTML = tableShell(
      ["出版商/发行机构", "阵营", "论文", "语料份额", "OA 占比", "中位 APC", "APC 覆盖", "首要议题"],
      publishers.map((p) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-drill-publisher="${esc(p.publisher_name)}" data-drill-title="出版商：${esc(p.publisher_name)}">
        <td class="px-2.5 py-2 font-medium text-[#1c1917]">${esc(p.publisher_name)}</td>
        <td class="px-2.5 py-2 text-stone-600">${esc(p.publisher_group_label || p.publisher_group)}</td>
        <td class="px-2.5 py-2 font-mono font-semibold text-[#bf462b]">${fmt(p.works)}</td>
        <td class="px-2.5 py-2 font-mono">${pct(p.share)}</td>
        <td class="px-2.5 py-2 font-mono">${pct(p.oa_share)}</td>
        <td class="px-2.5 py-2 font-mono">${p.median_apc_usd != null ? `$${fmt(p.median_apc_usd)}` : "—"}</td>
        <td class="px-2.5 py-2 font-mono">${pct(p.apc_coverage)} <span class="text-stone-400">(${fmt(p.apc_n)})</span></td>
        <td class="px-2.5 py-2 text-stone-600">${esc(p.top_topic_name || "—")}</td>
      </tr>`)
    );

    $("frontier-pe-events").innerHTML = (data.events || []).map((event) => `
      <article class="border-l-2 border-[#d6c7b8] pl-3 py-0.5">
        <div class="flex flex-wrap items-center gap-1.5 text-[10px]">
          <span class="font-mono text-stone-500">${esc(event.day || "")}</span>
          <span class="px-1.5 py-0.5 rounded bg-stone-100 border border-stone-200">${esc(event.kind || "")}</span>
          <span class="px-1.5 py-0.5 rounded bg-[#faf0ec] border border-[#e6c8ba] text-[#bf462b]">${esc(event.topic_label || event.topic || "")}</span>
          <span class="text-stone-500">${esc(event.status || "")}</span>
        </div>
        <div class="text-xs font-semibold text-[#1c1917] mt-1">${esc(event.group || "")} → ${esc(event.target || "")}</div>
        <p class="text-[11px] text-stone-600 leading-relaxed mt-1">${esc(event.detail || "")}</p>
        <div class="text-[10px] text-stone-400 mt-1">${event.amount != null ? `${esc(event.currency)} ${fmt(event.amount)}m · ${esc(event.basis)} · ` : esc(event.amount_status === "not_applicable" ? "金额不适用 · " : "金额未披露 · ")}${event.consideration_type ? `${esc(capitalFilterLabels.consideration_type[event.consideration_type] || event.consideration_type)} · ` : ""}${/^https?:\/\//i.test(event.url || "") ? `<a href="${esc(event.url)}" target="_blank" rel="noopener" class="text-[#002147] hover:underline">${esc(event.source || "来源")} ↗</a>` : esc(event.source || "")}</div>
      </article>`).join("") || `<div class="text-xs text-stone-400 py-6 text-center">暂无经济事件。</div>`;

    $("frontier-pe-financial-note").textContent = ` 显示 ${fmt(Math.min((data.financials || []).length, 40))} / ${fmt(data.financials_total ?? (data.financials || []).length)} 条${data.financials_capped ? "（API 按财年从新到旧截取前 300 条）" : ""}。`;
    $("frontier-pe-financials").innerHTML = tableShell(
      ["企业", "财年", "分部", "收入（百万美元）", "收入占比", "利润率", "性质"],
      (data.financials || []).slice(0, 40).map((f) => `<tr class="border-t border-stone-100">
        <td class="px-2.5 py-2 font-medium text-[#1c1917]">${esc(f.publisher_name_zh || f.publisher_name)}</td>
        <td class="px-2.5 py-2 font-mono">${esc(f.fiscal_year || "—")}</td>
        <td class="px-2.5 py-2 text-stone-600">${esc(f.segment_name || "—")}</td>
        <td class="px-2.5 py-2 font-mono">${f.revenue_usd_m != null ? fmt(f.revenue_usd_m) : "—"}</td>
        <td class="px-2.5 py-2 font-mono">${f.share_pct != null ? `${Number(f.share_pct).toFixed(1)}%` : "—"}</td>
        <td class="px-2.5 py-2 font-mono">${f.margin_pct != null ? `${Number(f.margin_pct).toFixed(1)}%` : "—"}</td>
        <td class="px-2.5 py-2 text-stone-500">${Number(f.is_estimate) === 1 ? "估算" : "披露"}</td>
      </tr>`)
    );

    $("frontier-pe-method").innerHTML = [...(data.methodology || []), ...(flows.methodology || [])].map((line) => `<li>· ${esc(line)}</li>`).join("");

    if (state.vipLocked) {
      ["frontier-pe-group-chart", "frontier-pe-oa-chart"].forEach((id) => renderMosaicChart(id, id.includes("flow") ? "sankey" : "bar", "出版商产业经济图表"));
      return;
    }

    const mob = isMobile();
    const groups = (data.groups || []).filter((g) => g.works > 0).slice().reverse();
    if (!groups.length) {
      emptyChart("frontier-pe-group-chart");
    } else {
      mountChart("frontier-pe-group-chart", {
        tooltip: { formatter: (p) => `<b>${esc(p.data.label)}</b><br/>论文：${fmt(p.data.works)} 篇（语料内 ${pct(p.data.share)}）<br/>OA：${pct(p.data.oaShare)}<br/>中位 APC：${p.data.medianApc != null ? `$${fmt(p.data.medianApc)}` : "—"}<br/>APC 覆盖：${pct(p.data.apcCoverage)} (${fmt(p.data.apcN)})` },
        grid: { left: mob ? 96 : 132, right: 20, top: 14, bottom: 28 },
        xAxis: { type: "value", axisLabel: { fontSize: 10 }, splitLine: { lineStyle: { color: "#f1efe9" } } },
        yAxis: { type: "category", data: groups.map((g) => mob ? g.label.slice(0, 8) : g.label), axisLabel: { fontSize: mob ? 10 : 11 } },
        series: [{ type: "bar", barMaxWidth: 30, itemStyle: { color: PALETTE.navy, borderRadius: [0, 3, 3, 0] }, data: groups.map((g) => ({ value: g.works, label: g.label, works: g.works, share: g.share, oaShare: g.oa_share, medianApc: g.median_apc_usd, apcCoverage: g.apc_coverage, apcN: g.apc_n })) }],
      });
    }

    const annual = data.annual || [];
    if (!annual.length) {
      emptyChart("frontier-pe-oa-chart");
    } else {
      mountChart("frontier-pe-oa-chart", {
        tooltip: {
          trigger: "axis",
          formatter: (items) => {
            const year = annual.find((r) => String(r.year) === String(items[0]?.axisValue));
            if (!year) return "";
            return `<b>${esc(year.year)}</b><br/>论文样本：${fmt(year.total)}<br/>APC 已披露：${fmt(year.apc_n)} / ${fmt(year.total)}<br/>Diamond OA：${pct(year.diamond)}<br/>Gold OA：${pct(year.gold)}<br/>Hybrid OA：${pct(year.hybrid)}<br/>Green OA：${pct(year.green)}<br/>Bronze OA：${pct(year.bronze)}<br/>闭源订阅：${pct(year.closed)}<br/>中位 APC：${year.median_apc_usd != null ? `$${fmt(year.median_apc_usd)}` : "—"}`;
          },
        },
        legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
        grid: { left: mob ? 38 : 44, right: mob ? 44 : 54, top: 36, bottom: 24 },
        xAxis: { type: "category", data: annual.map((r) => r.year), axisLabel: { fontSize: mob ? 10 : 11 } },
        yAxis: [
          { type: "value", name: "占比%", max: 100, nameTextStyle: { fontSize: 10 }, axisLabel: { formatter: "{value}%", fontSize: 10 }, splitLine: { lineStyle: { color: "#f1efe9" } } },
          { type: "value", name: "APC($)", nameTextStyle: { fontSize: 10 }, axisLabel: { formatter: (v) => `$${compactAxis(v)}`, fontSize: 10 }, splitLine: { show: false } },
        ],
        series: [
          ...([
            ["diamond", "Diamond OA", PALETTE.teal],
            ["gold", "Gold OA", "#d97706"],
            ["hybrid", "Hybrid OA", "#65a30d"],
            ["green", "Green OA", "#0d9488"],
            ["bronze", "Bronze OA", "#a16207"],
            ["closed", "闭源订阅", "#78716c"],
          ].map(([key, label, color]) => ({
            name: label,
            type: "bar",
            stack: "oa",
            barMaxWidth: 28,
            itemStyle: { color },
            data: annual.map((r) => Number((r[key] * 100).toFixed(1))),
          }))),
          { name: "中位 APC", type: "line", yAxisIndex: 1, connectNulls: true, lineStyle: { width: 2.5, type: "dashed" }, itemStyle: { color: PALETTE.accent }, data: annual.map((r) => r.median_apc_usd != null ? Math.round(r.median_apc_usd) : null) },
        ],
      });
    }

  }

  // ==================== View Switcher ====================
  function switchView(view) {
    if (state.view && state.view !== view) {
      disposeAllCharts();
    }
    state.view = view;
    document.querySelectorAll(".frontier-view").forEach((el) => el.classList.add("hidden"));
    $(`frontier-view-${view}`)?.classList.remove("hidden");
    document.querySelectorAll(".frontier-sub-btn").forEach((btn) => {
      const active = btn.dataset.frontierView === view;
      btn.classList.toggle("sub-tab-active", active);
      btn.classList.toggle("border-stone-300", !active);
      btn.classList.toggle("bg-white", !active);
      btn.classList.toggle("text-stone-700", !active);
      if (active && isMobile()) {
        try { btn.scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" }); } catch (_) {}
      }
    });
    if (view === "overview") loadOverview();
    if (view === "journals") loadJournals();
    if (view === "countries") loadCountries();
    if (view === "authors") loadAuthors();
    if (view === "cited") loadCited();
    if (view === "flow") loadFlow();
    if (view === "north_south") loadNorthSouth();
    if (view === "methods") loadMethods();
    if (view === "jstage") loadJstage(state.jstagePage || 1);
  }

  // ==================== View 10: Japan J-STAGE Database ====================
  function jstageParams(extra = {}) {
    const p = new URLSearchParams({
      from_year: $("frontier-from")?.value || "2016",
      to_year: $("frontier-to")?.value || "2026",
    });
    const grp = $("jstage-group")?.value || "";
    const code = $("jstage-journal-select")?.value || "";
    const q = ($("jstage-q")?.value || "").trim();
    if (grp) p.set("group_code", grp);
    if (code) p.set("jstage_code", code);
    if ($("jstage-pub-only")?.checked) p.set("pub_only", "true");
    if (q) p.set("q", q);
    Object.entries(extra).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
    });
    return p;
  }

  function jstageUrl(it) {
    const u = it.article_url_en || it.article_url_ja || (it.doi ? `https://doi.org/${it.doi}` : "");
    return /^https?:\/\//i.test(u) ? u : "";
  }

  function jstageCiteText(it) {
    const auth = (it.authors_en || it.authors_ja || "Unknown").split("; ").slice(0, 3).join(", ");
    const title = it.title_en || it.title_ja || "";
    const jname = it.journal_name_en || it.journal_name_ja || "";
    const vol = it.volume ? `, ${it.volume}` : "";
    const num = it.number ? `(${it.number})` : "";
    const pages = it.starting_page ? `:${it.starting_page}${it.ending_page ? `-${it.ending_page}` : ""}` : "";
    const doi = it.doi ? ` DOI:${it.doi}.` : "";
    return `${auth}. ${title}[J]. ${jname}, ${it.pub_year || ""}${vol}${num}${pages}.${doi}`;
  }

  function jstageBibText(it) {
    const title = it.title_en || it.title_ja || "";
    const auth = (it.authors_en || it.authors_ja || "Unknown").replace(/; /g, " and ");
    const jname = it.journal_name_en || it.journal_name_ja || "";
    const pages = it.starting_page && it.ending_page ? `${it.starting_page}--${it.ending_page}` : (it.starting_page || "");
    const lines = [
      `@article{jstage_${it.jstage_code || "jp"}_${(it.doi || it.entry_key || "item").replace(/[^A-Za-z0-9]/g, "").slice(-12)},`,
      `  author = {${auth}},`,
      `  title = {{${title}}},`,
      `  journal = {${jname}},`,
      `  year = {${it.pub_year || ""}},`,
    ];
    if (it.volume) lines.push(`  volume = {${it.volume}},`);
    if (it.number) lines.push(`  number = {${it.number}},`);
    if (pages) lines.push(`  pages = {${pages}},`);
    if (it.doi) lines.push(`  doi = {${it.doi}},`);
    const u = jstageUrl(it);
    if (u) lines.push(`  url = {${u}},`);
    lines.push("}");
    return lines.join("\n");
  }

  function jstageSafeId(key) {
    const clean = String(key || "").replace(/[^A-Za-z0-9._-]/g, "_").replace(/_+/g, "_").slice(0, 64);
    return `jstage_${clean || "item"}`;
  }

  function renderJstageItems(items, isLive = false) {
    const list = $("jstage-results-list");
    if (!list) return;
    if (!items.length) {
      list.innerHTML = `<div class="py-10 text-center text-xs text-stone-400">${isLive ? "J-STAGE 官方库未检索到匹配记录，请尝试换用日文或英文关键词。" : "当前筛选条件下暂无已入库 J-STAGE 记录（可切换至「J-STAGE 全库实时检索」或放宽筛选）。"}</div>`;
      return;
    }
    list.innerHTML = items.map((it) => {
      const key = String(it.entry_key || it.id || "");
      state.jstageCache[key] = it;
      const url = jstageUrl(it);
      const primaryTitle = it.title_ja || it.title_en || "";
      const secondaryTitle = it.title_ja && it.title_en && it.title_ja !== it.title_en ? it.title_en : "";
      const auth = it.authors_ja || it.authors_en || "";
      const jname = it.journal_name_ja && it.journal_name_en && it.journal_name_ja.trim().toLowerCase() !== it.journal_name_en.trim().toLowerCase()
        ? `${it.journal_name_ja}（${it.journal_name_en}）`
        : (it.journal_name_ja || it.journal_name_en || it.jstage_code);
      const saved = typeof window.isPaperSaved === "function" && window.isPaperSaved(jstageSafeId(key));
      return `<article class="py-3 space-y-1.5 text-xs">
        <div class="flex flex-wrap items-center gap-1.5">
          <span class="px-1.5 py-0.5 bg-[#002147] text-white text-[10px] font-semibold">J-STAGE</span>
          ${it.group_label ? `<span class="px-1.5 py-0.5 bg-[#eef3f8] border border-[#cbd5e1] text-[#002147] text-[10px]">${esc(it.group_label)}</span>` : ""}
          ${it.pub_relevant === 1 ? `<span class="px-1.5 py-0.5 bg-emerald-50 border border-emerald-200 text-emerald-800 text-[10px]">出版相关</span>` : ""}
          <span class="font-semibold text-[#111827]">${esc(jname)}</span>
          <span class="font-mono text-stone-500">${esc(it.pub_year || "—")}${it.volume ? ` ${esc(it.volume)}` : ""}${it.number ? `(${esc(it.number)})` : ""}${it.starting_page ? `:${esc(it.starting_page)}${it.ending_page ? `-${esc(it.ending_page)}` : ""}` : ""}</span>
        </div>
        <div class="font-semibold text-sm text-[#111827] leading-snug">
          ${url ? `<a href="${esc(url)}" target="_blank" rel="noopener" class="hover:text-[#002147] hover:underline">${esc(primaryTitle)}</a>` : esc(primaryTitle)}
        </div>
        ${secondaryTitle ? `<div class="text-xs text-stone-600 leading-snug">${esc(secondaryTitle)}</div>` : ""}
        <div class="text-xs text-stone-500">${auth ? esc(auth) : "作者未详"}${it.doi ? ` · DOI: <span class="font-mono">${esc(it.doi)}</span>` : ""}</div>
        <div class="flex flex-wrap items-center gap-1.5 pt-1 text-[10px]">
          ${url ? `<a href="${esc(url)}" target="_blank" rel="noopener" class="px-2 py-0.5 border border-[#cbd5e1] bg-white hover:border-[#002147] text-[#002147] transition">J-STAGE 原文 ↗</a>` : ""}
          <button type="button" data-jstage-act="save" data-jstage-key="${esc(key)}" class="btn-save-star ${saved ? "is-saved" : ""} px-2 py-0.5 border border-[#cbd5e1] bg-white hover:border-[#eab308] text-[#374151] transition"><span class="save-label">${saved ? "已收藏" : "收藏"}</span></button>
          <button type="button" data-jstage-act="copy-cite" data-jstage-key="${esc(key)}" class="px-2 py-0.5 border border-[#cbd5e1] bg-white hover:border-[#002147] text-[#374151] transition">复制引用</button>
          <button type="button" data-jstage-act="dl-bib" data-jstage-key="${esc(key)}" class="px-2 py-0.5 border border-[#cbd5e1] bg-white hover:border-[#002147] text-[#374151] transition">导出 BibTeX</button>
        </div>
      </article>`;
    }).join("");
  }

  function renderJstagePager(curPage, totalPages, onPage) {
    const pager = $("jstage-results-pager");
    if (!pager) return;
    if (totalPages <= 1) {
      pager.innerHTML = "";
      return;
    }
    pager.innerHTML = `
      <button type="button" id="jstage-prev" ${curPage <= 1 ? "disabled" : ""} class="px-3 py-1.5 border border-[#cbd5e1] bg-white disabled:opacity-40 hover:border-[#002147]">← 上一页</button>
      <span class="font-mono text-stone-600">第 ${curPage} / ${totalPages} 页</span>
      <button type="button" id="jstage-next" ${curPage >= totalPages ? "disabled" : ""} class="px-3 py-1.5 border border-[#cbd5e1] bg-white disabled:opacity-40 hover:border-[#002147]">下一页 →</button>
    `;
    $("jstage-prev")?.addEventListener("click", () => onPage(Math.max(1, curPage - 1)));
    $("jstage-next")?.addEventListener("click", () => onPage(Math.min(totalPages, curPage + 1)));
  }

  async function loadJstageLive(page = 1, opts = {}) {
    state.jstagePage = Math.max(1, Number(page) || 1);
    return runViewLoad("jstage", async ({ signal, isStale }) => {
      const sp = new URLSearchParams({
        q: ($("jstage-q")?.value || "").trim(),
        cdjournal: $("jstage-journal-select")?.value || "",
        from_year: $("frontier-from")?.value || "2016",
        to_year: $("frontier-to")?.value || "2026",
        page: String(state.jstagePage),
        per_page: "20",
      });
      const meta = $("jstage-results-meta");
      if (meta) meta.textContent = "正在实时查询 J-STAGE 日本官方库…";
      const data = await api(`/api/frontier/jstage/search?${sp}`, { signal });
      if (isStale()) return;
      const total = Number(data.total || 0);
      const maxPages = Math.max(1, Number(data.max_pages || 1));
      const capNote = data.capped_at_1000 ? "（J-STAGE 单次检索翻页上限前 1,000 条）" : "";
      if (meta) meta.innerHTML = `J-STAGE 官方库实时命中 <b class="text-[#002147]">${fmt(total)}</b> 篇 · 第 ${data.page} / ${maxPages} 页${capNote}`;
      renderJstageItems(data.items || [], true);
      renderJstagePager(Number(data.page || 1), maxPages, (p) => loadJstageLive(p, { scrollTop: true }));
      if (opts.scrollTop && meta) {
        meta.scrollIntoView({ behavior: "smooth", block: "start" });
        meta.focus({ preventScroll: true });
      }
    });
  }

  async function loadJstage(page = 1, opts = {}) {
    state.jstagePage = Math.max(1, Number(page) || 1);
    if (state.jstageMode === "live") {
      return loadJstageLive(state.jstagePage, opts);
    }
    return runViewLoad("jstage", async ({ signal, isStale }) => {
      const data = await api(`/api/frontier/jstage/overview?${jstageParams({ page: state.jstagePage, per_page: 25 })}`, { signal });
      if (isStale()) return;
      const t = data.totals || {};
      const st = data.sync_status || {};
      const kpiCards = [
        ["已入库日本文献", `${fmt(t.works)} 篇`, `全库累计 ${fmt(t.raw_stored)} 篇`],
        ["出版相关文献", `${fmt(t.pub_relevant_works)} 篇`, `含核心与版权刊全量`],
        ["覆盖期刊", `${fmt(t.active_journals)} / ${fmt(t.configured_journals)} 刊`, "日本学会官方 J-STAGE 刊"],
        ["含 DOI / 双语题名", `${fmt(t.doi_works)} / ${fmt(t.bilingual_works)}`, "支持直链原文与导出"],
      ];
      if ($("jstage-kpis")) {
        $("jstage-kpis").innerHTML = kpiCards.map(([lbl, val, note], i) => `
          <button type="button" onclick="const d=document.getElementById('jstage-summary-details');if(d)d.open=!d.open;" title="${esc(note)}" class="text-left bg-white border border-[#cbd5e1] hover:border-[#002147] px-3.5 py-2.5 transition">
            <div class="text-xs text-stone-500">${esc(lbl)}</div>
            <div class="font-editorial text-xl sm:text-2xl font-bold ${i === 0 ? "text-[#002147]" : "text-[#111827]"} mt-0.5 leading-tight">${esc(val)}</div>
          </button>`).join("");
      }
      if ($("jstage-summary-inline")) {
        $("jstage-summary-inline").textContent = st.running
          ? `后台同步中（${st.journals_done || 0}/${st.journals_total || 10} 刊）· 展开 ▾`
          : `已入库 ${fmt(t.raw_stored)} 篇 · 展开 ▾`;
      }
      if ($("jstage-sync-note")) {
        $("jstage-sync-note").textContent = st.running
          ? `同步进度：${st.current_journal || ""}（${st.journals_done || 0}/${st.journals_total || 10} 刊，本次已抓取 ${fmt(st.fetched_total || 0)} 篇）`
          : (st.finished_at ? `最近同步：${st.finished_at}` : (t.raw_stored > 0 ? "数据已就绪（可通过管理后台手动增量刷新）" : "首次同步准备中，可直接使用下方「J-STAGE 全库实时检索」"));
      }
      if ($("jstage-export-csv")) $("jstage-export-csv").textContent = `CSV（${fmt(t.works)}）`;
      if ($("jstage-export-bib")) $("jstage-export-bib").textContent = `BibTeX（${fmt(t.works)}）`;

      // Populate journal dropdown & catalog
      const journals = data.journals || [];
      const jSel = $("jstage-journal-select");
      if (jSel) {
        const cur = jSel.value;
        jSel.innerHTML = `<option value="">全部期刊（${journals.length} 刊）</option>` + journals.map(
          (j) => `<option value="${esc(j.jstage_code)}">${esc(j.name_ja)}（${fmt(j.works)} 篇）</option>`
        ).join("");
        if (cur) jSel.value = cur;
      }
      if ($("jstage-catalog-grid")) {
        $("jstage-catalog-grid").innerHTML = journals.map((j) => `
          <div class="border border-stone-200 bg-[#f8fafc] p-2.5 flex flex-col gap-1">
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <div class="font-semibold text-[#111827]">${esc(j.name_ja)}</div>
                <div class="text-xs text-stone-500">${esc(j.name_en)}</div>
              </div>
              <span class="px-1.5 py-0.5 bg-white border border-[#cbd5e1] text-[10px] text-[#002147] shrink-0">${esc(j.group_label)}</span>
            </div>
            <div class="text-xs text-stone-500">${esc(j.note)}</div>
            <div class="flex flex-wrap items-center justify-between gap-2 text-[11px] text-stone-500 font-mono">
              <span>ISSN ${esc(j.issn || "—")}${j.eissn ? ` / ${esc(j.eissn)}` : ""} · ${j.range_from || ""}–${j.range_to || ""}</span>
              <div class="flex items-center gap-2 font-sans">
                <button type="button" data-jstage-pick="${esc(j.jstage_code)}" class="text-[#002147] hover:underline font-medium">筛选（${fmt(j.works)} 篇）</button>
                <a href="${esc(j.browse_url)}" target="_blank" rel="noopener" class="text-stone-600 hover:underline">官网 ↗</a>
              </div>
            </div>
          </div>`).join("");
      }

      const meta = $("jstage-results-meta");
      const total = Number(data.total || 0);
      const maxPages = Math.max(1, Math.ceil(total / 25));
      if (meta) meta.innerHTML = `共匹配 <b class="text-[#002147]">${fmt(total)}</b> 篇已入库 J-STAGE 文献 · 第 ${data.page} / ${maxPages} 页`;
      renderJstageItems(data.items || [], false);
      renderJstagePager(Number(data.page || 1), maxPages, (p) => loadJstage(p, { scrollTop: true }));

      await ensureEcharts();
      if (isStale()) return;

      const annual = data.annual || [];
      if (!annual.length) {
        emptyChart("jstage-annual-chart", st.running ? "正在同步 J-STAGE 年度数据…" : "暂无已入库 J-STAGE 年度数据（可切至实时检索）。");
      } else {
        mountChart("jstage-annual-chart", {
          tooltip: { trigger: "axis" },
          legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
          grid: { left: 44, right: 16, top: 48, bottom: 26 },
          xAxis: { type: "category", data: annual.map((r) => r.year) },
          yAxis: { type: "value", name: "篇数", nameGap: 10 },
          series: [
            { name: "出版学核心", type: "bar", stack: "g", itemStyle: { color: "#002147" }, data: annual.map((r) => r.publishing_core) },
            { name: "版权与法制", type: "bar", stack: "g", itemStyle: { color: "#5b3e7a" }, data: annual.map((r) => r.copyright_law) },
            { name: "图情与学术信息", type: "bar", stack: "g", itemStyle: { color: "#2a6f68" }, data: annual.map((r) => r.lis_scholarly) },
            { name: "传媒与新闻", type: "bar", stack: "g", itemStyle: { color: "#9a5b13" }, data: annual.map((r) => r.media_comm) },
          ],
        });
      }
      const jRows = journals.filter((j) => j.works > 0).sort((a, b) => b.works - a.works);
      if (!jRows.length) {
        emptyChart("jstage-journal-chart", "等待 J-STAGE 同步完成…");
      } else {
        const isNarrow = (document.getElementById("jstage-journal-chart")?.clientWidth || 500) < 420;
        const maxLabel = isNarrow ? 9 : 16;
        mountChart("jstage-journal-chart", {
          tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
          grid: { left: isNarrow ? 116 : 160, right: 20, top: 12, bottom: 24 },
          xAxis: { type: "value" },
          yAxis: {
            type: "category",
            inverse: true,
            data: jRows.map((j) => j.name_ja.length > maxLabel ? `${j.name_ja.slice(0, maxLabel - 1)}…` : j.name_ja),
            axisLabel: { fontSize: 10 },
          },
          series: [
            {
              type: "bar",
              data: jRows.map((j) => ({ value: j.works, jstage_code: j.jstage_code })),
              itemStyle: { color: "#1f5a8a" },
            },
          ],
        }, (p) => {
          const code = p?.data?.jstage_code;
          if (code && $("jstage-journal-select")) {
            $("jstage-journal-select").value = code;
            loadJstage(1);
          }
        });
      }

      if (opts.scrollTop && meta) {
        meta.scrollIntoView({ behavior: "smooth", block: "start" });
        meta.focus({ preventScroll: true });
      }
    });
  }

  // ==================== Evidence Paper & Author Drawer ====================
  function ensureDrawer() {
    if ($("frontier-drawer")) return;
    const backdrop = document.createElement("div");
    backdrop.id = "frontier-drawer-backdrop";
    backdrop.className = "hidden fixed inset-0 bg-black/35 z-40";
    document.body.appendChild(backdrop);

    const drawer = document.createElement("aside");
    drawer.id = "frontier-drawer";
    drawer.setAttribute("role", "dialog");
    drawer.setAttribute("aria-modal", "true");
    drawer.setAttribute("aria-labelledby", "frontier-drawer-heading");
    drawer.className = "hidden fixed top-0 right-0 h-full w-full sm:w-[540px] bg-white border-l border-[#e5e2dc] z-50 shadow-2xl overflow-y-auto overflow-x-hidden";
    drawer.innerHTML = `
      <div class="sticky top-0 bg-white/95 backdrop-blur border-b border-[#e5e2dc] px-4 sm:px-5 py-3.5 sm:py-4 flex items-center justify-between gap-2 z-10">
        <div class="font-editorial text-sm sm:text-base font-bold text-[#1c1917] truncate" id="frontier-drawer-heading">证据论文</div>
        <button id="frontier-drawer-close" class="px-3 py-1.5 rounded border border-stone-300 text-xs text-stone-600 hover:border-[#bf462b] shrink-0">关闭</button>
      </div>
      <div id="frontier-drawer-body" class="p-4 sm:p-5 pb-24 sm:pb-8 break-words"></div>`;
    document.body.appendChild(drawer);

    const close = () => {
      drawer.classList.add("hidden");
      backdrop.classList.add("hidden");
    };
    $("frontier-drawer-close").addEventListener("click", close);
    backdrop.addEventListener("click", close);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !drawer.classList.contains("hidden")) close();
    });
  }

  function openDrawerContainer(heading) {
    ensureDrawer();
    $("frontier-drawer-heading").textContent = heading || "证据论文";
    $("frontier-drawer").classList.remove("hidden");
    $("frontier-drawer-backdrop").classList.remove("hidden");
  }

  function paperPayload(w) {
    return {
      id: w.openalex_id,
      openalex_url: `https://openalex.org/${w.openalex_id}`,
      title: w.title,
      title_zh: w.title_zh || "",
      abstract: w.abstract || "",
      publication_year: w.publication_year,
      journal_name: w.journal_name || "",
      source_type: "journal",
      authors: (w.authors || []).map((a) => a.display_name).join(", "),
      cited_by_count: w.cited_by_count || 0,
      doi: w.doi || "",
      is_oa: !!w.is_oa,
      oa_status: w.oa_status || "",
      oa_url: w.oa_url || "",
    };
  }

  async function openWork(workId) {
    openDrawerContainer("证据论文与边界审计");
    $("frontier-drawer-body").innerHTML = `<div class="text-sm text-stone-400">正在加载证据…</div>`;
    const w = await api(`/api/frontier/works/${workId}`);
    window.cacheFrontierPaper?.(paperPayload(w));

    const oid = w.openalex_id;
    const domainHtml = (w.domains || [])
      .map((d) => `<span class="px-2 py-0.5 rounded bg-[#faf0ec] border border-[#e6c8ba] text-[#bf462b] text-[11px] font-medium">${esc(d.domain_code)} ${esc(d.domain_name)}</span>`)
      .join(" ");
    const methodHtml = (w.methods || [])
      .map((m) => `<span class="px-2 py-0.5 rounded bg-[#e7f4ee] border border-teal-200 text-[#2d6a6a] text-[11px] font-medium">${esc(m.method_code)} ${esc(m.method_name)}</span>`)
      .join(" ");
    const topicHtml = (w.topics || [])
      .map((t) => `<span class="px-2 py-0.5 rounded bg-stone-100 text-stone-700 text-[11px]">${esc(t.topic_name)}</span>`)
      .join(" ");
    const theoryHtml = (w.theories || [])
      .map((t) => `<span class="px-2 py-0.5 rounded bg-[#faf0ec] text-[#bf462b] text-[11px]">${esc(t.theory_name)}</span>`)
      .join(" ");
    const studyHtml = (w.study_countries || [])
      .map((s) => `<span class="px-2 py-0.5 rounded bg-slate-100 text-[#1b2a4a] text-[11px]">${esc(s.name_zh)}（命中: ${esc(s.evidence_term)}）</span>`)
      .join(" ");
    const authorNames = (w.authors || [])
      .map((a) => `${a.display_name}${a.institution_country_code ? ` [${a.institution_country_code}]` : ""}`)
      .join(", ");
    const doiUrl = w.doi ? `https://doi.org/${encodeURIComponent(w.doi)}` : "";
    const openalexUrl = `https://openalex.org/${encodeURIComponent(oid)}`;

    let ruleA = [];
    let ruleB = [];
    let ruleC = [];
    try { ruleA = JSON.parse(w.rule_a_hits_json || "[]"); } catch (_) {}
    try { ruleB = JSON.parse(w.rule_b_hits_json || "[]"); } catch (_) {}
    try { ruleC = JSON.parse(w.rule_c_hits_json || "[]"); } catch (_) {}

    $("frontier-drawer-body").innerHTML = `
      <div class="text-xs text-stone-400 mb-1.5">${esc(w.journal_name || "")} · ${esc(w.publication_year || "")} · ${esc(w.language || "—")} · ${esc(w.oa_status || "closed")}</div>
      <h3 class="font-editorial text-lg font-bold text-[#1c1917] leading-snug">${esc(w.title || "")}</h3>
      <div class="text-xs text-stone-500 mt-2">${esc(authorNames || "—")}</div>

      <div class="flex flex-wrap gap-2 mt-4">
        <button type="button" class="px-3 py-1.5 rounded bg-[#1c1917] hover:bg-[#bf462b] text-white text-xs transition" data-analyze-oid="${esc(oid)}" data-analyze-mode="translate">中文翻译</button>
        <button type="button" class="px-3 py-1.5 rounded border border-stone-300 hover:border-[#1c1917] text-xs transition" data-analyze-oid="${esc(oid)}" data-analyze-mode="struct">主题 / 内容 / 方法</button>
        <button type="button" class="px-3 py-1.5 rounded border border-stone-300 hover:border-[#bf462b] text-xs transition" data-save-oid="${esc(oid)}">收入收藏夹</button>
        ${doiUrl ? `<a class="px-3 py-1.5 rounded border border-stone-300 hover:border-[#1c1917] text-xs" href="${doiUrl}" target="_blank" rel="noopener">DOI 原文 ↗</a>` : ""}
        <a class="px-3 py-1.5 rounded border border-stone-200 text-stone-500 hover:text-[#1c1917] text-xs" href="${openalexUrl}" target="_blank" rel="noopener">OpenAlex ↗</a>
      </div>

      <!-- Required target containers for window.analyzePaperCard() -->
      <div id="paper-zh-${esc(oid)}" class="hidden mt-3 p-3 rounded bg-[#faf9f6] border border-[#e5e2dc] text-xs leading-relaxed"></div>
      <div id="paper-struct-${esc(oid)}" class="hidden mt-3 p-3 rounded bg-[#faf9f6] border border-[#e5e2dc] text-xs leading-relaxed"></div>

      <div class="grid grid-cols-3 gap-2 mt-4 text-center">
        <div class="bg-stone-50 border border-stone-200 rounded p-2.5"><div class="text-[11px] text-stone-400">LCS 本地被引</div><div class="font-bold text-[#bf462b]">${fmt(w.local_citation_count)}</div></div>
        <div class="bg-stone-50 border border-stone-200 rounded p-2.5"><div class="text-[11px] text-stone-400">GCS 全局被引</div><div class="font-bold text-[#1c1917]">${fmt(w.cited_by_count)}</div></div>
        <div class="bg-stone-50 border border-stone-200 rounded p-2.5"><div class="text-[11px] text-stone-400">边界置信度</div><div class="font-bold text-[#1c1917]">${pct(w.confidence)}</div></div>
      </div>

      <div class="mt-4 space-y-3.5 text-xs">
        <div class="p-3 rounded bg-[#faf9f6] border border-[#e5e2dc]">
          <div class="font-semibold text-[#bf462b] mb-1">学科边界判定（v${esc(w.rules_version || "")}）</div>
          <div class="text-stone-700">${esc(w.practice_problem || "")}</div>
          <div class="text-[11px] text-stone-500 mt-1">有效口径：<b>${esc(w.effective_scope || "")}</b> · 规则建议：${esc(w.rule_suggested_scope || "")} · 人工覆写：${esc(w.human_final_scope || "无")}</div>
          <div class="text-[11px] text-stone-400 mt-1">A 命中：${esc(ruleA.slice(0, 6).join(", ") || "—")} ｜ B 命中：${esc(ruleB.slice(0, 6).join(", ") || "—")} ｜ C 命中：${esc(ruleC.slice(0, 4).join(", ") || "—")}</div>
        </div>
        <div><div class="font-semibold text-stone-700 mb-1">出版学 9 大核心领域</div><div class="flex flex-wrap gap-1">${domainHtml || '<span class="text-stone-400">未归入显式领域词</span>'}</div></div>
        <div><div class="font-semibold text-stone-700 mb-1">研究方法（M01–M08）</div><div class="flex flex-wrap gap-1">${methodHtml || '<span class="text-stone-400">未在标题/摘要显式命中方法词</span>'}</div></div>
        <div><div class="font-semibold text-stone-700 mb-1">出版学主题</div><div class="flex flex-wrap gap-1">${topicHtml || '<span class="text-stone-400">未命中</span>'}</div></div>
        <div><div class="font-semibold text-stone-700 mb-1">理论与分析框架</div><div class="flex flex-wrap gap-1">${theoryHtml || '<span class="text-stone-400">未显式命中</span>'}</div></div>
        <div><div class="font-semibold text-stone-700 mb-1">识别到的研究对象国/区域</div><div class="flex flex-wrap gap-1">${studyHtml || '<span class="text-stone-400">未在标题/摘要显式点名具体国别</span>'}</div></div>
        <div><div class="font-semibold text-stone-700 mb-1">英文摘要</div><div class="text-stone-600 leading-relaxed">${esc(w.abstract || "OpenAlex 未提供该文摘要")}</div></div>
      </div>`;
  }

  async function openAuthor(authorId) {
    openDrawerContainer("作者学术档案与合作网络");
    $("frontier-drawer-body").innerHTML = `<div class="text-sm text-stone-400">正在加载作者档案…</div>`;
    const data = await api(`/api/frontier/authors/${authorId}?${params()}`);
    const a = data.author || {};
    const coauthHtml = (data.coauthors || [])
      .map(
        (c) => `<button type="button" class="px-2 py-1 rounded border border-stone-200 hover:border-[#bf462b] bg-[#faf9f6] text-[11px]" data-open-author="${c.id}">
          ${esc(c.display_name)}${c.country ? ` [${esc(c.country)}]` : ""} · ${fmt(c.shared_works)} 篇
        </button>`
      )
      .join(" ");
    const topicHtml = (data.topics || [])
      .map((t) => `<span class="px-2 py-0.5 rounded bg-stone-100 text-stone-700 text-[11px]">${esc(t.topic_name)} (${t.works})</span>`)
      .join(" ");
    const worksHtml = (data.works || [])
      .map(
        (w) => `<button type="button" class="w-full text-left px-3 py-2.5 rounded border border-stone-200 hover:border-[#bf462b] mb-2" data-open-work="${w.id}">
          <div class="text-xs font-medium text-[#1c1917]">${esc(w.title)}</div>
          <div class="text-[11px] text-stone-400 mt-0.5">${esc(w.journal_name || "")} · ${w.publication_year || ""} · LCS ${fmt(w.local_citation_count)} · GCS ${fmt(w.cited_by_count)}</div>
        </button>`
      )
      .join("");

    $("frontier-drawer-body").innerHTML = `
      <h3 class="font-editorial text-xl font-bold text-[#1c1917]">${esc(a.display_name || "")}</h3>
      <div class="text-xs text-stone-400 mt-1">${a.orcid ? `ORCID: ${esc(a.orcid)}` : "OpenAlex ID: " + esc(a.openalex_author_id || "")}</div>
      <div class="mt-4 space-y-4">
        <div>
          <div class="text-xs font-semibold text-[#bf462b] mb-1.5">主攻议题</div>
          <div class="flex flex-wrap gap-1">${topicHtml || '<span class="text-xs text-stone-400">暂无</span>'}</div>
        </div>
        <div>
          <div class="text-xs font-semibold text-[#bf462b] mb-1.5">高频合作者网络（Top 15 · 点击可跳转）</div>
          <div class="flex flex-wrap gap-1.5">${coauthHtml || '<span class="text-xs text-stone-400">暂无合作记录</span>'}</div>
        </div>
        <div>
          <div class="text-xs font-semibold text-[#bf462b] mb-1.5">当前切片出版学论文（${fmt((data.works || []).length)} 篇）</div>
          <div>${worksHtml || '<div class="text-xs text-stone-400">暂无</div>'}</div>
        </div>
      </div>`;
  }

  async function openWorksList(title, queryString) {
    openDrawerContainer(title);
    $("frontier-drawer-body").innerHTML = `<div class="text-sm text-stone-400">正在加载论文列表…</div>`;
    const data = await api(`/api/frontier/works?${queryString}`);
    const items = data.items || [];
    $("frontier-drawer-body").innerHTML =
      `<div class="text-xs text-stone-500 mb-3">共匹配 <b>${fmt(data.total)}</b> 篇（当前展示前 ${fmt(items.length)} 篇，点击条目展开摘要、边界理由与翻译）</div>` +
      (items
        .map(
          (w) => `<button type="button" class="w-full text-left px-3 py-3 rounded border border-stone-200 hover:border-[#bf462b] mb-2 transition" data-open-work="${w.id}">
          <div class="text-xs font-medium text-[#1c1917] leading-snug">${esc(w.title)}</div>
          <div class="text-[11px] text-stone-400 mt-1">${esc(w.journal_name || "")} · ${w.publication_year || ""} · LCS ${fmt(w.local_citation_count)} · GCS ${fmt(w.cited_by_count)}</div>
        </button>`
        )
        .join("") || `<div class="text-sm text-stone-400 py-6 text-center">暂无匹配文献</div>`);
  }

  // ==================== Event Delegation & Mount ====================
  function notifyVipRequired(feature = "该功能") {
    showToast(`${feature}仅限管理员授予的 Plus 账号使用`, true);
  }

  function bindDelegatedClicks() {
    const panel = $("panel-frontier");
    const handleClick = (e) => {
      const workEl = e.target.closest("[data-open-work]");
      if (workEl) {
        if (state.vipLocked) return notifyVipRequired("证据论文下钻");
        openWork(Number(workEl.dataset.openWork));
        return;
      }
      const authorEl = e.target.closest("[data-open-author]");
      if (authorEl) {
        if (state.vipLocked) return notifyVipRequired("作者合作网络与论文档案");
        openAuthor(Number(authorEl.dataset.openAuthor));
        return;
      }
      const analyzeEl = e.target.closest("[data-analyze-oid]");
      if (analyzeEl) {
        window.analyzePaperCard?.(analyzeEl.dataset.analyzeOid, analyzeEl.dataset.analyzeMode);
        return;
      }
      const saveEl = e.target.closest("[data-save-oid]");
      if (saveEl) {
        window.savePaper?.(saveEl.dataset.saveOid, saveEl);
        return;
      }
      const srcEl = e.target.closest("[data-drill-source]");
      if (srcEl) {
        if (state.vipLocked) return notifyVipRequired("期刊论文下钻");
        openWorksList(srcEl.dataset.drillTitle || "期刊文献", params({ source_id: srcEl.dataset.drillSource, per_page: 100 }).toString());
        return;
      }
      const pubEl = e.target.closest("[data-drill-publisher]");
      if (pubEl) {
        if (state.vipLocked) return notifyVipRequired("出版商论文下钻");
        openWorksList(pubEl.dataset.drillTitle || "出版商文献", params({ publisher_name: pubEl.dataset.drillPublisher, per_page: 100 }).toString());
        return;
      }
      const topEl = e.target.closest("[data-drill-topic]");
      if (topEl) {
        if (state.vipLocked) return notifyVipRequired("主题论文下钻");
        openWorksList(topEl.dataset.drillTitle || "主题文献", params({ topic_code: topEl.dataset.drillTopic, per_page: 100 }).toString());
        return;
      }
      const domEl = e.target.closest("[data-drill-domain]");
      if (domEl) {
        if (state.vipLocked) return notifyVipRequired("领域论文下钻");
        openWorksList(domEl.dataset.drillTitle || "核心领域文献", params({ domain_code: domEl.dataset.drillDomain, per_page: 100 }).toString());
        return;
      }
      const methodEl = e.target.closest("[data-drill-method]");
      if (methodEl) {
        if (state.vipLocked) return notifyVipRequired("研究方法论文下钻");
        openWorksList(methodEl.dataset.drillTitle || "研究方法文献", params({ method_code: methodEl.dataset.drillMethod, per_page: 100 }).toString());
        return;
      }
      const thEl = e.target.closest("[data-drill-theory]");
      if (thEl) {
        if (state.vipLocked) return notifyVipRequired("理论论文下钻");
        openWorksList(thEl.dataset.drillTitle || "理论框架文献", params({ theory_code: thEl.dataset.drillTheory, per_page: 100 }).toString());
        return;
      }
      const oriEl = e.target.closest("[data-drill-orientation]");
      if (oriEl) {
        if (state.vipLocked) return notifyVipRequired("研究取向论文下钻");
        openWorksList(oriEl.dataset.drillTitle || "研究取向文献", params({ orientation: oriEl.dataset.drillOrientation, per_page: 100 }).toString());
        return;
      }
      const cEl = e.target.closest("[data-drill-country]");
      if (cEl) {
        if (state.vipLocked) return notifyVipRequired("国家论文下钻");
        openWorksList(cEl.dataset.drillTitle || "国家文献", params({ country: cEl.dataset.drillCountry, per_page: 100 }).toString());
        return;
      }
      const scEl = e.target.closest("[data-drill-study-country]");
      if (scEl) {
        if (state.vipLocked) return notifyVipRequired("研究对象国论文下钻");
        openWorksList(scEl.dataset.drillTitle || "研究对象国文献", params({ study_country: scEl.dataset.drillStudyCountry, per_page: 100 }).toString());
        return;
      }
      const grpEl = e.target.closest("[data-drill-group]");
      if (grpEl) {
        if (state.vipLocked) return notifyVipRequired("南北阵营论文下钻");
        openWorksList(
          grpEl.dataset.drillTitle || "阵营文献",
          params({ analytical_group: grpEl.dataset.drillGroup, geography_scheme: grpEl.dataset.drillScheme || "china_separate", per_page: 100 }).toString()
        );
        return;
      }
      const regEl = e.target.closest("[data-drill-region]");
      if (regEl) {
        if (state.vipLocked) return notifyVipRequired("区域论文下钻");
        openWorksList(regEl.dataset.drillTitle || "区域文献", params({ m49_region: regEl.dataset.drillRegion, per_page: 100 }).toString());
        return;
      }
      const toggleNoteBtn = e.target.closest("[data-card-toggle]");
      if (toggleNoteBtn) {
        const cid = toggleNoteBtn.dataset.cardToggle;
        const noteEl = $(`frontier-card-note-${cid}`);
        if (noteEl) {
          const opening = noteEl.classList.contains("hidden");
          noteEl.classList.toggle("hidden", !opening);
          toggleNoteBtn.setAttribute("aria-expanded", opening ? "true" : "false");
          toggleNoteBtn.textContent = opening ? "收起口径 ▴" : "口径与解读 ▾";
        }
        return;
      }
      const deepReadBtn = e.target.closest("[data-ai-deepread]");
      if (deepReadBtn) {
        const cid = deepReadBtn.dataset.aiDeepread;
        if (cid) openChartAiDrawer(cid);
        return;
      }
    };
    panel?.addEventListener("click", handleClick);
    document.body.addEventListener("click", (e) => {
      if (e.target.closest("#frontier-drawer")) handleClick(e);
    });
  }

  // ==================== 8 Primary Chart Research Cards & Slide-Over AI Deep-Read Drawer ====================
  const METHOD_ZH_NAMES = {
    M01: "文献计量与引文分析",
    M02: "数据库审计与平台抓取",
    M03: "问卷调查与访谈研究",
    M04: "案例研究与民族志",
    M05: "内容、话语与政策文本分析",
    M06: "量化统计、回归与实验审计",
    M07: "系统综述与元分析",
    M08: "史料档案与理论概念建构",
  };

  const PRIMARY_CHART_SPECS = {
    overview_annual: {
      view: "overview",
      viewLabel: "总览与界定",
      title: "年度发文量与全局被引演进",
      howToRead: "柱状系列为各年入选核心语料的论文数（左轴），折线为对应发表年份论文截至当前的累计全局被引（右轴）。对比两条曲线时，应注意早年论文累积被引时间更长。",
      limitation: "最新一至两年受出版排期、索引延迟及引文窗口偏短影响存在天然截断；另据 240 篇分层双盲人工核查（双人 κ=0.842），全库规则加权精确率 79.3%、召回率 69.6%，商业订阅交叉刊因 OpenAlex 缺摘要存在一定局部低估。",
      defaultQuestion: "请解读「年度发文量与全局被引演进」这张主图呈现的阶段变化、体量与被引节奏。",
      followUps: [
        "近五年发文量与早年相比呈现什么变化，可能有哪些非因果背景？",
        "高被引发表年份与高发文年份为何出现错位？",
      ],
      summarize(data) {
        const annual = data?.annual || [];
        const t = data?.totals || {};
        if (!annual.length) return { conclusion: "当前切片暂无年度序列数据。", keyNumbers: [] };
        const peakW = annual.reduce((a, b) => (b.works > a.works ? b : a), annual[0]);
        const peakC = annual.reduce((a, b) => (b.citations > a.citations ? b : a), annual[0]);
        const firstY = annual[0];
        const lastY = annual[annual.length - 1];
        return {
          conclusion: `${firstY.year}–${lastY.year} 年间核心产出在 ${peakW.year} 年达到峰值（${fmt(peakW.works)} 篇），累计全局被引高峰则落在 ${peakC.year} 年发表批次（${fmt(peakC.citations)} 次）。`,
          keyNumbers: [
            `窗口累计核心论文 ${fmt(t.works)} 篇，篇均被引 ${Number(t.mean_citations || 0).toFixed(1)} 次`,
            `年度发文峰值：${peakW.year} 年 ${fmt(peakW.works)} 篇（起点 ${firstY.year} 年为 ${fmt(firstY.works)} 篇）`,
            `年度累计被引峰值：${peakC.year} 年批次 ${fmt(peakC.citations)} 次`,
          ],
        };
      },
    },
    journals_quadrant: {
      view: "journals",
      viewLabel: "期刊与前沿",
      title: "前沿议题动量四象限（占比 × 年均增速）",
      howToRead: "横轴表示各二级议题在当前切片中的文献占比（支持对数/线性切换），纵轴为近 2 年年均发文相对前 3 年年均的增速，气泡大小反映绝对篇数。右上方为主流热点，左上方为高增速新兴议题。",
      limitation: "体量很小的议题在分母偏小时容易出现极高百分比增速；多标签归类允许单篇论文同时归入多个议题，占比总和可超过 100%。",
      defaultQuestion: "请解读「前沿议题动量四象限」中各象限议题的分布格局与体量增速分化。",
      followUps: [
        "主流热点与高增速新兴议题之间存在什么结构差异？",
        "哪些高体量议题增速已明显放缓，进入成熟阶段？",
      ],
      summarize(payload) {
        const items = payload?.items || [];
        if (!items.length) return { conclusion: "当前切片暂无议题动量序列数据。", keyNumbers: [] };
        const topVol = items.reduce((a, b) => (b.works > a.works ? b : a), items[0]);
        const sized = items.filter((x) => (x.works || 0) >= 15);
        const pool = sized.length ? sized : items;
        const topFast = pool.reduce((a, b) => ((b.growth_rate ?? -999) > (a.growth_rate ?? -999) ? b : a), pool[0]);
        const hotCnt = items.filter((x) => x.quadrant === "主流热点" || x.quadrant === "新兴前沿").length;
        return {
          conclusion: `当前议题格局以「${topVol.topic_name}」体量最大（占比 ${pct(topVol.share)}），具规模议题中近两年升温最快的是「${topFast.topic_name}」（增速 ${signedPct(topFast.growth_rate)}）。`,
          keyNumbers: [
            `体量居首：${topVol.topic_name} ${fmt(topVol.works)} 篇（占比 ${pct(topVol.share)}，${topVol.quadrant || ""}）`,
            `高增速代表：${topFast.topic_name} 增速 ${signedPct(topFast.growth_rate)}（${fmt(topFast.works)} 篇）`,
            `高动量象限（主流热点/新兴前沿）共包含 ${hotCnt}/${items.length} 个议题`,
          ],
        };
      },
    },
    countries_rca: {
      view: "countries",
      viewLabel: "国家与议题",
      title: "国家 × 出版议题 RCA 比较优势热力图",
      howToRead: "RCA（显性比较优势）等于某国在某议题的占比除以全球该议题占比。RCA 大于 1 说明该国在该议题上的相对投入高于全球均值，颜色越深相对专长越突出。",
      limitation: "RCA 属于相对比值指标，单国或单格篇数偏少时波动较大；跨国影响力比较应结合同年标准化被引（MNCS）并留意单篇极端高引文（如 2019 年 SANRA 量表论文）的拉动效应。",
      defaultQuestion: "请解读「国家 × 出版议题 RCA 比较优势热力图」中主要国家在议题专长上的分化。",
      followUps: [
        "中美英三个发文大国在 RCA 专长议题上有哪些错位？",
        "哪些高 RCA 单元格属于小样本放大，判读时需要注意？",
      ],
      summarize(payload) {
        const data = payload?.data || {};
        const pLbl = payload?.perspective === "subject" ? "研究对象国（在写谁）" : "作者所在国（谁在写）";
        const cells = (data?.rca_heatmap?.cells || []).filter((x) => (x.works || 0) >= 3);
        if (!cells.length) return { conclusion: "当前筛选条件下尚无满足样本门槛（≥3 篇）的 RCA 热力格。", keyNumbers: [] };
        const sorted = [...cells].sort((a, b) => (b.rca || 0) - (a.rca || 0));
        const top1 = sorted[0];
        const top2 = sorted[1] || top1;
        const above1 = sorted.filter((x) => (x.rca || 0) > 1).length;
        return {
          conclusion: `在「${pLbl}」口径下，主要国家在议题专长上明显分化，其中${top1.country_name_zh || top1.country}在「${top1.topic_name}」上的相对比较优势最高（RCA=${top1.rca}）。`,
          keyNumbers: [
            `最高相对专长（≥3篇）：${top1.country_name_zh || top1.country} × ${top1.topic_name}，RCA=${top1.rca}（${fmt(top1.works)} 篇）`,
            `次高相对专长：${top2.country_name_zh || top2.country} × ${top2.topic_name}，RCA=${top2.rca}（${fmt(top2.works)} 篇）`,
            `国家标注覆盖率 ${pct(data.coverage_rate)}，共 ${above1} 个单元格高于全球均值（RCA > 1）`,
          ],
        };
      },
    },
    authors_graph: {
      view: "authors",
      viewLabel: "作者共同体",
      title: "核心学者合著网络图谱",
      howToRead: "节点代表当前排序下的头部学者，节点大小对应发文量或影响力，颜色区分全球北方、中国、全球南方等阵营，连线粗细表示两人共同署名的核心论文数。",
      limitation: "图谱仅抽取当前排序前 45 位学者中存在合作连线的子集，未进入头部阈值的中小团队不会显现；同名消歧与机构归属依赖 OpenAlex 作者档案。",
      defaultQuestion: "请解读「核心学者合著网络图谱」反映的合作团簇、阵营分布与桥梁学者结构。",
      followUps: [
        "网内合作连线主要集中在同一阵营内部还是跨阵营合作？",
        "哪些学者在当前合著子网中承担着最多的连接节点角色？",
      ],
      summarize(payload) {
        const nodes = payload?.graph?.nodes || [];
        const links = payload?.graph?.links || [];
        if (!nodes.length) return { conclusion: "当前切片下头部学者之间暂无足够合著连线构成网络。", keyNumbers: [] };
        const deg = {};
        const nameById = {};
        nodes.forEach((n) => { nameById[String(n.id)] = n.name; });
        links.forEach((l) => {
          const s = String(l.source), t = String(l.target);
          deg[s] = (deg[s] || 0) + 1;
          deg[t] = (deg[t] || 0) + 1;
        });
        const hub = nodes.reduce((a, b) => ((deg[String(b.id)] || 0) > (deg[String(a.id)] || 0) ? b : a), nodes[0]);
        const topPair = [...links].sort((a, b) => (b.works || 0) - (a.works || 0))[0];
        return {
          conclusion: `当前合著子网包含 ${nodes.length} 位核心学者与 ${links.length} 条连线，其中 ${hub.name} 在网内连接最密集（直接合著伙伴 ${deg[String(hub.id)] || 0} 人）。`,
          keyNumbers: [
            `网络规模：${nodes.length} 位入网学者，${links.length} 条合著连线`,
            `最高连接节点：${hub.name}（核心论文 ${fmt(hub.works)} 篇，网内伙伴 ${deg[String(hub.id)] || 0} 人）`,
            topPair
              ? `最强合著对：${nameById[String(topPair.source)] || topPair.source} 与 ${nameById[String(topPair.target)] || topPair.target}（合作 ${fmt(topPair.works)} 篇）`
              : "当前子网暂无跨节点高频合著对",
          ],
        };
      },
    },
    cited_scatter: {
      view: "cited",
      viewLabel: "双口径高被引",
      title: "GCS vs LCS 定位散点图",
      howToRead: "横轴为全库总被引（GCS，反映跨学科传播度），纵轴为语料内互引（LCS，反映出版学同行内部的直接引用共识）。越靠右上方越具双口径影响力，右下偏外溢，左上偏学科内核心。",
      limitation: "LCS 仅统计本观测库 L1+L2 入选论文内部的互相引用，受语料边界与参考文献解析完整度约束；发表越早的论文在两个轴向上通常都拥有更长的累计窗口。",
      defaultQuestion: "请解读「GCS vs LCS 定位散点图」中学科内奠基文献与跨学科出圈文献的分布差异。",
      followUps: [
        "哪些论文同时处于高 GCS 与高 LCS 的双高位置？",
        "高 GCS 但低 LCS 的文献主要呈现出什么共同特征？",
      ],
      summarize(payload) {
        const pts = payload?.scatter || [];
        if (!pts.length) return { conclusion: "当前口径或切片下未生成散点数据（例如外部共引基石模式仅展示列表）。", keyNumbers: [] };
        const bestLcs = pts.reduce((a, b) => ((b.lcs || 0) > (a.lcs || 0) ? b : a), pts[0]);
        const bestGcs = pts.reduce((a, b) => ((b.gcs || 0) > (a.gcs || 0) ? b : a), pts[0]);
        const dualCnt = pts.filter((x) => (x.lcs || 0) >= 10 && (x.gcs || 0) >= 50).length;
        return {
          conclusion: `散点分布显示学科内共识（LCS）与跨学科传播（GCS）并不完全重合，最高 LCS 达 ${fmt(bestLcs.lcs)} 次，最高 GCS 达 ${fmt(bestGcs.gcs)} 次。`,
          keyNumbers: [
            `学科内互引（LCS）居首：${(bestLcs.title || "").slice(0, 32)}…（LCS=${fmt(bestLcs.lcs)}，GCS=${fmt(bestLcs.gcs)}）`,
            `全局被引（GCS）居首：${(bestGcs.title || "").slice(0, 32)}…（GCS=${fmt(bestGcs.gcs)}，LCS=${fmt(bestGcs.lcs)}）`,
            `双高区间（LCS≥10 且 GCS≥50）文献共 ${dualCnt}/${pts.length} 篇`,
          ],
        };
      },
    },
    flow_sankey: {
      view: "flow",
      viewLabel: "理论与知识流动",
      title: "学科知识流入 / 外溢桑基图（含社会科学细化）",
      howToRead: "左侧连线展示出版学核心论文引用外部学科参考文献的规模（知识输入），右侧连线展示外部学科论文引用出版学核心文献的规模（知识外溢）；青绿色节点代表由 Social Sciences 细分出的社科二级学科，可切换是否隐藏图书情报学。",
      limitation: "知识流向依据 OpenAlex 的文献引文边与学科/二级学科标签聚合，属于宏观引用关联而非内容级理论吸收检验；未提供结构化参考文献的期刊会导致输入侧偏低估。",
      defaultQuestion: "请解读「学科知识流入 / 外溢桑基图」中出版学与社会科学各二级学科及其他外部学科的双向知识往来格局。",
      followUps: [
        "去掉图书情报学后，出版学最依赖哪些社会科学二级学科？",
        "前三大输入学科和前三大外溢学科的重合度如何？",
      ],
      summarize(data) {
        const sankey = data?.sankey || { nodes: [], links: [] };
        const ssb = data?.social_sciences_breakdown || {};
        const center = sankey.nodes?.[0]?.name || "出版学核心语料";
        const inflows = (sankey.links || []).filter((l) => l.target === center).sort((a, b) => (b.value || 0) - (a.value || 0));
        const outflows = (sankey.links || []).filter((l) => l.source === center).sort((a, b) => (b.value || 0) - (a.value || 0));
        if (!inflows.length && !outflows.length) return { conclusion: "当前切片暂无足够跨学科引文边绘制知识流向。", keyNumbers: [] };
        const inTot = inflows.reduce((s, x) => s + (x.value || 0), 0);
        const outTot = outflows.reduce((s, x) => s + (x.value || 0), 0);
        const topIn = inflows[0];
        const topOut = outflows[0];
        const nonLisTop = (ssb.subfields || []).find((x) => !x.is_lis);
        return {
          conclusion: `出版学与外部学科之间呈现明显的双向引文往来：输入侧以「${topIn?.source || "—"}」规模最大，外溢侧则以流向「${topOut?.target || "—"}」最多${nonLisTop ? `；在剔除图情后的社科二级学科中，以「${nonLisTop.label_zh}」最为活跃` : ""}。`,
          keyNumbers: [
            topIn ? `最大知识输入来源：${topIn.source}（${fmt(topIn.value)} 次，占输入侧 ${pct(topIn.value / Math.max(inTot, 1))}）` : "输入侧暂无连线",
            topOut ? `最大知识外溢去向：${topOut.target}（${fmt(topOut.value)} 次，占外溢侧 ${pct(topOut.value / Math.max(outTot, 1))}）` : "外溢侧暂无连线",
            ssb.subfields_total ? `社会科学内部细分出 ${fmt(ssb.subfields_total)} 个二级学科，其中图书情报学占社科输入的 ${pct(ssb.lis_inflow_share)}` : `桑基图汇总引文规模：输入侧 ${fmt(inTot)} 次，外溢侧 ${fmt(outTot)} 次`,
          ],
        };
      },
    },
    ns_divergence: {
      view: "north_south",
      viewLabel: "全球南方 vs 北方",
      title: "议题偏好镜像差（南方占比 − 北方占比）",
      howToRead: "横轴为全球南方议题占比减去全球北方议题占比的百分点差值。条形向右延伸表示南方研究在该议题的相对比重更高，向左延伸表示北方研究相对更集中。",
      limitation: "结果高度依赖当前所选地理分组口径（例如中国是否单列）以及 L1+L2 英文主流出版期刊的覆盖范围；占比差反映相对侧重，不直接等同于绝对发文篇数高低。",
      defaultQuestion: "请解读「议题偏好镜像差」中全球南方与全球北方在研究关注点上的结构性差异。",
      followUps: [
        "南方和北方各自相对最突出的两三个议题，反映出哪些实践关切差异？",
        "中国单列与否，对这条镜像差榜单的解读有何提醒？",
      ],
      summarize(payload) {
        const data = payload?.data || {};
        const td = data?.topic_divergence || [];
        if (!td.length) return { conclusion: "当前分组与筛选条件下暂无南北议题差值数据。", keyNumbers: [] };
        const sTop = td.reduce((a, b) => ((b.diff_south_minus_north || 0) > (a.diff_south_minus_north || 0) ? b : a), td[0]);
        const nTop = td.reduce((a, b) => ((b.diff_south_minus_north || 0) < (a.diff_south_minus_north || 0) ? b : a), td[0]);
        const sPp = ((sTop.diff_south_minus_north || 0) * 100).toFixed(1);
        const nPp = ((nTop.diff_south_minus_north || 0) * 100).toFixed(1);
        return {
          conclusion: `南北阵营在议题侧重上明显分流：全球南方在「${sTop.topic_name}」相对比重更高（+${sPp} pp），全球北方则在「${nTop.topic_name}」更集中（${nPp} pp）。`,
          keyNumbers: [
            `南方最突出：${sTop.topic_name}（南方 ${pct(sTop.south_share)} vs 北方 ${pct(sTop.north_share)}，差值 +${sPp} pp）`,
            `北方最突出：${nTop.topic_name}（北方 ${pct(nTop.north_share)} vs 南方 ${pct(nTop.south_share)}，差值 ${nPp} pp）`,
            `当前口径 ${payload?.scheme || "china_separate"}，共纳入 ${fmt(data.total_works || 0)} 篇文献`,
          ],
        };
      },
    },
    methods_country: {
      view: "methods",
      viewLabel: "研究方法",
      title: "国家 × 研究方法分布（Top 15 发文国）",
      howToRead: "热力格数值表示某国在已识别研究方法的论文中采用该类方法（M01–M08）的占比。因混合方法论文会同时计入多类方法，同一国家各列占比之和可以超过 100%。",
      limitation: "方法识别基于标题与摘要规则匹配。240 篇双盲审计中的 110 篇人工共识核心论文同步核查显示，自动方法标签仅覆盖 40.9%（45/110），且与单人人工编码重合率仅 57.8%–62.2%，当前结果仅作探索性分布参考，不宜直接支撑细粒度研究方法演变推断。",
      defaultQuestion: "请解读「国家 × 研究方法分布」中主要发文国的研究方法偏好与结构差异。",
      followUps: [
        "中美英德巴五国在研究方法组合上各有什么鲜明特征？",
        "识别率高低对跨国研究方法比较会产生哪些干扰？",
      ],
      summarize(data) {
        const t = data?.totals || {};
        const cm = (data?.country_methods || []).slice(0, 15);
        if (!cm.length) return { conclusion: "当前切片暂无足够国家 × 研究方法分布数据。", keyNumbers: [] };
        const lead = cm[0];
        const domCode = lead.dominant_method_code || "";
        const domShare = lead.shares?.[domCode] || 0;
        const distinctDoms = new Set(cm.map((c) => c.dominant_method_code).filter(Boolean)).size;
        const highCov = cm.reduce((a, b) => ((b.coverage_rate || 0) > (a.coverage_rate || 0) ? b : a), cm[0]);
        const lowCov = cm.reduce((a, b) => ((b.coverage_rate || 1) < (a.coverage_rate || 1) ? b : a), cm[0]);
        return {
          conclusion: `前 15 大发文国共分化出 ${distinctDoms} 类主导研究方法，发文居首的${lead.name_zh}以${METHOD_ZH_NAMES[domCode] || domCode}（${domCode}）占比最高（${pct(domShare)}）。`,
          keyNumbers: [
            `整体方法识别率 ${pct(t.coverage_rate)}（${fmt(t.tagged_works)}/${fmt(t.works)} 篇），混合方法占识别论文 ${pct(t.mixed_rate)}`,
            `发文居首国：${lead.name_zh} 识别 ${fmt(lead.tagged_works)}/${fmt(lead.total_works)} 篇，主导 ${domCode}（${pct(domShare)}）`,
            `各国识别率区间：${lowCov.name_zh} ${pct(lowCov.coverage_rate)} 至 ${highCov.name_zh} ${pct(highCov.coverage_rate)}`,
          ],
        };
      },
    },
  };

  state.primaryCardSnapshots = state.primaryCardSnapshots || {};
  state.chartAiCache = state.chartAiCache || {};
  state.activeAiChartId = "";
  state.activeAiAnswerRaw = "";

  function getActiveSliceLabel() {
    const scopeMap = { filtered: "L1+L2 过滤核心", strict: "严格 L1", reference: "全量 L1+L2 参照" };
    const scope = scopeMap[$("frontier-scope")?.value || "filtered"] || "L1+L2 过滤核心";
    const fy = $("frontier-from")?.value || "2016";
    const ty = $("frontier-to")?.value || "2026";
    const parts = [`${fy}–${ty}`, scope];
    const dom = $("frontier-domain")?.value || "";
    const mth = $("frontier-method")?.value || "";
    if (dom) parts.push(`领域=${dom}`);
    if (mth) parts.push(`方法=${mth}`);
    return parts.join(" · ");
  }

  function renderResearchCardHtml(chartId, snap, showDrawerLink = true) {
    const spec = PRIMARY_CHART_SPECS[chartId];
    if (!spec) return "";
    const locked = !!state.vipLocked;
    const conclusionHtml = locked
      ? `<span class="text-[#4b5563]">当前为试看模式，完整实时序列结论仅对 Plus 账号开放；下方阅读口径与统计局限可直接查阅。</span>`
      : esc(snap?.conclusion || "正在读取当前切片序列数据…");
    const nums = !locked && Array.isArray(snap?.keyNumbers) ? snap.keyNumbers : [];
    const numsHtml = nums.length
      ? `<ul class="list-disc pl-4 space-y-0.5 text-[#1f2937]">${nums.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>`
      : "";
    return `
      <div><span class="font-bold text-[#002147]">一句结论：</span>${conclusionHtml}</div>
      ${numsHtml ? `<div><div class="font-bold text-[#002147] mb-0.5">关键数字：</div>${numsHtml}</div>` : ""}
      <div><span class="font-bold text-[#002147]">如何读：</span><span class="text-[#374151]">${esc(spec.howToRead)}</span></div>
      <div><span class="font-bold text-[#002147]">口径与局限：</span><span class="text-[#4b5563]">${esc(spec.limitation)}</span></div>
      ${
        showDrawerLink
          ? `<div class="pt-1 flex justify-end"><button type="button" data-ai-deepread="${esc(chartId)}" aria-haspopup="dialog" aria-controls="frontier-ai-drawer" class="px-2.5 py-1 bg-[#002147] hover:bg-[#111827] text-white text-[11px] font-medium transition">打开 AI 深读抽屉 →</button></div>`
          : ""
      }
    `;
  }

  function updatePrimaryChartCard(chartId, rawPayload) {
    const spec = PRIMARY_CHART_SPECS[chartId];
    if (!spec) return;
    let snap = { conclusion: "", keyNumbers: [] };
    if (!state.vipLocked) {
      try {
        snap = spec.summarize(rawPayload) || snap;
      } catch (_) {}
    }
    state.primaryCardSnapshots[chartId] = snap;
    const noteEl = $(`frontier-card-note-${chartId}`);
    if (noteEl) noteEl.innerHTML = renderResearchCardHtml(chartId, snap, true);
    if (state.activeAiChartId === chartId && !$("frontier-ai-drawer")?.classList.contains("hidden")) {
      const staticBox = $("frontier-aid-static-card");
      if (staticBox) staticBox.innerHTML = renderResearchCardHtml(chartId, snap, false);
      const sliceEl = $("frontier-aid-slice");
      if (sliceEl) sliceEl.textContent = `当前切片：${getActiveSliceLabel()}`;
    }
  }

  function collectAiSlicePayload(chartId, question) {
    const spec = PRIMARY_CHART_SPECS[chartId];
    return {
      chart_id: chartId,
      view: spec ? spec.view : "",
      question: (question || "").trim(),
      target_chart: spec ? spec.title : "",
      scope_mode: $("frontier-scope")?.value || "filtered",
      from_year: Number($("frontier-from")?.value || 2016),
      to_year: Number($("frontier-to")?.value || 2026),
      types: $("frontier-types")?.value || "article,review",
      orientation: $("frontier-orientation")?.value || "",
      domain_code: $("frontier-domain")?.value || "",
      method_code: $("frontier-method")?.value || "",
      perspective: $("frontier-country-perspective")?.value || "producer",
      counting: $("frontier-country-counting")?.value || "full",
      geography_scheme: $("frontier-ns-scheme")?.value || "china_separate",
      metric: $("frontier-cited-metric")?.value || "lcs",
      sort_by: $("frontier-author-sort")?.value || "prolific",
      social_mode: state.flowSocialMode || "refined",
      exclude_publications: !!$("frontier-exclude-pub")?.checked,
      exclude_book_history: !!$("frontier-exclude-bh")?.checked,
      exclude_l3_comm: !!$("frontier-exclude-l3")?.checked,
      exclude_latam: !!$("frontier-exclude-l4")?.checked,
      exclude_africa: !!$("frontier-exclude-l5")?.checked,
    };
  }

  function renderSafeMd(md) {
    if (typeof window.renderSimpleMarkdown === "function") return window.renderSimpleMarkdown(md || "");
    return esc(md || "").replace(/\n/g, "<br/>");
  }

  function setAiDrawerScrollLock(locked) {
    if (state.aiDrawerScrollLocked === locked) return;
    state.aiDrawerScrollLocked = locked;
    document.body.style.overflow = locked ? "hidden" : "";
  }

  function renderAiIdleState() {
    const metaEl = $("frontier-aid-meta");
    const bodyEl = $("frontier-aid-body");
    const copyBtn = $("frontier-aid-copy");
    const generateBtn = $("frontier-aid-generate");
    if (copyBtn) copyBtn.classList.add("hidden");
    if (generateBtn) {
      generateBtn.classList.remove("hidden");
      generateBtn.disabled = false;
      generateBtn.textContent = "生成 AI 深读";
    }
    if (metaEl) metaEl.textContent = "尚未生成 · 打开抽屉不会自动调用模型";
    if (bodyEl) {
      bodyEl.innerHTML = `
        <div class="space-y-2.5 text-xs text-[#374151]">
          <p>上方是本图的静态研究卡片，包含一句结论、关键数字、阅读口径与统计局限。</p>
          <p class="text-[#4b5563]">只有点击「生成 AI 深读」后，才会读取当前图表序列并调用本站后台大模型；同一筛选切片会优先命中缓存。</p>
        </div>`;
    }
  }

  function closeChartAiDrawer() {
    const drawer = $("frontier-ai-drawer");
    if (!drawer || drawer.classList.contains("hidden")) return;
    drawer.classList.add("hidden");
    setAiDrawerScrollLock(false);
    const returnFocus = state.aiDrawerReturnFocus;
    state.aiDrawerReturnFocus = null;
    if (returnFocus && typeof returnFocus.focus === "function") {
      try { returnFocus.focus(); } catch (_) {}
    }
  }

  function openChartAiDrawer(chartId) {
    const spec = PRIMARY_CHART_SPECS[chartId];
    const drawer = $("frontier-ai-drawer");
    const panel = $("frontier-ai-drawer-panel");
    if (!spec || !drawer || !panel) return;
    state.activeAiChartId = chartId;
    state.aiDrawerReturnFocus = document.activeElement;
    drawer.classList.remove("hidden");
    setAiDrawerScrollLock(true);

    const secEl = $("frontier-aid-section");
    const titleEl = $("frontier-aid-title");
    const sliceEl = $("frontier-aid-slice");
    const staticBox = $("frontier-aid-static-card");
    const chipsBox = $("frontier-aid-chips");
    const input = $("frontier-aid-input");
    const cacheBadge = $("frontier-aid-cache-badge");

    if (secEl) secEl.textContent = `${spec.viewLabel} · 主图深读`;
    if (titleEl) titleEl.textContent = spec.title;
    if (sliceEl) sliceEl.textContent = `当前切片：${getActiveSliceLabel()}`;
    if (cacheBadge) cacheBadge.classList.add("hidden");
    if (staticBox) staticBox.innerHTML = renderResearchCardHtml(chartId, state.primaryCardSnapshots[chartId], false);
    if (input) input.value = "";
    if (chipsBox) {
      chipsBox.innerHTML = (spec.followUps || [])
        .map(
          (q) =>
            `<button type="button" data-aid-chip="${esc(q)}" class="px-2.5 py-1 border border-[#cbd5e1] bg-white hover:border-[#002147] hover:text-[#002147] text-[#111827] text-[11px] text-left transition">${esc(q)}</button>`
        )
        .join("");
    }

    if (state.vipLocked) {
      const metaEl = $("frontier-aid-meta");
      const bodyEl = $("frontier-aid-body");
      const copyBtn = $("frontier-aid-copy");
      const generateBtn = $("frontier-aid-generate");
      if (copyBtn) copyBtn.classList.add("hidden");
      if (generateBtn) generateBtn.classList.add("hidden");
      if (metaEl) metaEl.textContent = "Plus 专属能力";
      if (bodyEl) {
        bodyEl.innerHTML = `
          <div class="space-y-2.5 text-xs text-[#374151]">
            <p>「AI 深读」会读取本图在当前筛选条件下的完整真实序列，由本站后台大模型生成受约束的数据解读；该能力仅对管理员授予的 Plus 账号开放。</p>
            <p class="text-[#4b5563]">上方「研究卡片」中的阅读口径与统计局限已开放免费查阅。</p>
            <button type="button" id="frontier-aid-login-cta" class="px-3.5 py-1.5 bg-[#002147] hover:bg-[#111827] text-white text-xs font-semibold transition">登录 Plus 账号</button>
          </div>
        `;
        $("frontier-aid-login-cta")?.addEventListener("click", () => {
          closeChartAiDrawer();
          if (typeof window.openAuthModal === "function") window.openAuthModal();
        });
      }
    } else {
      renderAiIdleState();
    }

    try { panel.focus(); } catch (_) {}
  }

  async function runChartDeepRead(chartId, customQuestion = "") {
    const spec = PRIMARY_CHART_SPECS[chartId];
    if (!spec) return;
    if (state.vipLocked) return notifyVipRequired("主图 AI 深读");

    const q = (customQuestion || "").trim() || spec.defaultQuestion;
    const payload = collectAiSlicePayload(chartId, q);
    const cacheKey = JSON.stringify(payload);
    const metaEl = $("frontier-aid-meta");
    const bodyEl = $("frontier-aid-body");
    const copyBtn = $("frontier-aid-copy");
    const cacheBadge = $("frontier-aid-cache-badge");
    const submitBtn = $("frontier-aid-submit");
    const generateBtn = $("frontier-aid-generate");

    const renderSuccess = (data, isClientCached) => {
      state.activeAiAnswerRaw = data.answer_markdown || "";
      if (data.card) {
        const snap = { conclusion: data.card.one_line_conclusion, keyNumbers: data.card.key_numbers || [] };
        state.primaryCardSnapshots[chartId] = snap;
        const staticBox = $("frontier-aid-static-card");
        if (staticBox) staticBox.innerHTML = renderResearchCardHtml(chartId, snap, false);
        const noteEl = $(`frontier-card-note-${chartId}`);
        if (noteEl) noteEl.innerHTML = renderResearchCardHtml(chartId, snap, true);
      }
      const isHit = !!(isClientCached || data.cached);
      if (cacheBadge) cacheBadge.classList.toggle("hidden", !isHit);
      if (metaEl) metaEl.textContent = `引擎：${data.model || ""}${isHit ? " · 已命中切片缓存" : ""}`;
      if (bodyEl) bodyEl.innerHTML = renderSafeMd(data.answer_markdown || "");
      if (copyBtn) copyBtn.classList.toggle("hidden", !state.activeAiAnswerRaw);
      if (generateBtn) generateBtn.classList.add("hidden");
    };

    if (state.chartAiCache[cacheKey]) {
      renderSuccess(state.chartAiCache[cacheKey], true);
      return;
    }

    if (cacheBadge) cacheBadge.classList.add("hidden");
    if (copyBtn) copyBtn.classList.add("hidden");
    if (metaEl) metaEl.textContent = "正在读取本图序列并请求本站后台 API…";
    if (bodyEl) bodyEl.innerHTML = `<div class="text-xs text-[#4b5563] py-3">正在依据当前筛选切片的本图序列生成深读，请稍候…</div>`;
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = "深读中…";
    }
    if (generateBtn) {
      generateBtn.disabled = true;
      generateBtn.textContent = "生成中…";
    }
    if (bodyEl) bodyEl.setAttribute("aria-busy", "true");
    try {
      const res = await fetch("/api/frontier/ai-ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        if (res.status === 401 || res.status === 403) {
          return notifyVipRequired("主图 AI 深读");
        }
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      if (data.mode === "llm") {
        state.chartAiCache[cacheKey] = data;
      }
      renderSuccess(data, false);
    } catch (err) {
      if (metaEl) metaEl.textContent = "深读请求失败";
      if (bodyEl) bodyEl.innerHTML = `<div class="text-xs text-[#991b1b]">${esc(err?.message || "请求异常，请稍后重试")}</div>`;
      if (generateBtn) {
        generateBtn.classList.remove("hidden");
        generateBtn.disabled = false;
        generateBtn.textContent = "重试 AI 深读";
      }
    } finally {
      if (bodyEl) bodyEl.removeAttribute("aria-busy");
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = "深读提问";
      }
      if (generateBtn) generateBtn.disabled = false;
    }
  }

  function mountPrimaryChartCards() {
    // Only bind explicitly annotated primary chart cards via data-chart-id (never guess DOM structure)
    document.querySelectorAll("#panel-frontier [data-chart-id]").forEach((card) => {
      const cid = card.dataset.chartId;
      const spec = PRIMARY_CHART_SPECS[cid];
      if (!spec || card.dataset.cardMounted === "1") return;
      card.dataset.cardMounted = "1";

      const heading = card.querySelector("h3, h4");
      if (heading) {
        const actions = document.createElement("span");
        actions.className = "ml-2 inline-flex flex-wrap items-center gap-1.5 align-middle";
        actions.innerHTML = `
          <button type="button" data-card-toggle="${esc(cid)}" aria-expanded="false" class="px-2 py-0.5 border border-[#cbd5e1] bg-white hover:border-[#002147] text-[#374151] hover:text-[#002147] text-[11px] font-normal transition shrink-0">口径与解读 ▾</button>
          <button type="button" data-ai-deepread="${esc(cid)}" aria-haspopup="dialog" aria-controls="frontier-ai-drawer" class="px-2 py-0.5 border border-[#002147]/40 bg-[#eef3f8] hover:bg-[#002147] text-[#002147] hover:text-white text-[11px] font-medium transition shrink-0">AI 深读</button>
        `;
        heading.appendChild(actions);
      }

      const noteEl = document.createElement("div");
      noteEl.id = `frontier-card-note-${cid}`;
      noteEl.className = "hidden mt-2.5 bg-[#eef3f8] border border-[#cbd5e1] border-l-[3px] border-l-[#002147] px-3.5 py-3 text-xs text-[#111827] space-y-1.5";
      noteEl.innerHTML = renderResearchCardHtml(cid, state.primaryCardSnapshots[cid], true);

      const chartEl = card.querySelector('[id$="-chart"], #frontier-cited-scatter');
      const insertBeforeEl = chartEl?.parentElement?.classList.contains("overflow-x-auto") ? chartEl.parentElement : chartEl;
      if (insertBeforeEl && insertBeforeEl.parentElement === card) {
        card.insertBefore(noteEl, insertBeforeEl);
      } else {
        card.appendChild(noteEl);
      }
    });

    const drawer = $("frontier-ai-drawer");
    if (drawer && drawer.dataset.bound !== "1") {
      drawer.dataset.bound = "1";
      $("frontier-aid-close")?.addEventListener("click", closeChartAiDrawer);
      drawer.addEventListener("click", (e) => {
        if (e.target === drawer) closeChartAiDrawer();
        const chip = e.target.closest("[data-aid-chip]");
        if (chip && state.activeAiChartId) {
          const q = chip.dataset.aidChip || "";
          if ($("frontier-aid-input")) $("frontier-aid-input").value = q;
          runChartDeepRead(state.activeAiChartId, q);
        }
      });
      $("frontier-aid-form")?.addEventListener("submit", (e) => {
        e.preventDefault();
        if (!state.activeAiChartId) return;
        const q = ($("frontier-aid-input")?.value || "").trim();
        runChartDeepRead(state.activeAiChartId, q);
      });
      $("frontier-aid-generate")?.addEventListener("click", () => {
        if (state.activeAiChartId) runChartDeepRead(state.activeAiChartId, "");
      });
      $("frontier-aid-copy")?.addEventListener("click", () => {
        if (state.activeAiAnswerRaw && navigator.clipboard) {
          navigator.clipboard.writeText(state.activeAiAnswerRaw).then(() => window.showToast?.("已复制 AI 深读内容")).catch(() => {});
        }
      });
      drawer.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && !drawer.classList.contains("hidden")) {
          e.preventDefault();
          closeChartAiDrawer();
          return;
        }
        if (e.key !== "Tab") return;
        const panel = $("frontier-ai-drawer-panel");
        const focusable = panel
          ? Array.from(panel.querySelectorAll('button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])')).filter((el) => !el.classList.contains("hidden"))
          : [];
        if (!focusable.length) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (e.shiftKey && (document.activeElement === first || document.activeElement === panel)) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      });
    }
  }

  async function mount() {
    if (!state.mounted || !state.meta) {
      state.meta = await api("/api/frontier/meta");
      state.vipLocked = !!state.meta.vip_locked;
      syncVipBanner();
      setSnapshot();
    }
    if (!state.mounted) {
      mountPrimaryChartCards();
      bindDelegatedClicks();
      const mobFilterBtn = $("frontier-mobile-filter-toggle");
      const mobFilterDrawer = $("frontier-filter-drawer");
      const setMobileFiltersOpen = (open) => {
        if (!mobFilterDrawer || !mobFilterBtn) return;
        mobFilterDrawer.classList.toggle("hidden", !open);
        mobFilterBtn.setAttribute("aria-expanded", open ? "true" : "false");
        mobFilterBtn.textContent = open ? "收起筛选 ▴" : "更多筛选 ▾";
      };
      mobFilterBtn?.addEventListener("click", () => {
        const isOpen = !mobFilterDrawer?.classList.contains("hidden");
        setMobileFiltersOpen(!isOpen);
      });
      $("frontier-apply")?.addEventListener("click", () => {
        setMobileFiltersOpen(false);
        switchView(state.view);
      });
      $("frontier-exclude-pub")?.addEventListener("change", () => switchView(state.view));
      $("frontier-exclude-bh")?.addEventListener("change", () => switchView(state.view));
      $("frontier-exclude-l3")?.addEventListener("change", () => switchView(state.view));
      $("frontier-exclude-l4")?.addEventListener("change", () => switchView(state.view));
      $("frontier-exclude-l5")?.addEventListener("change", () => switchView(state.view));
      $("frontier-domain")?.addEventListener("change", () => switchView(state.view));
      $("frontier-method")?.addEventListener("change", () => switchView(state.view));
      document.querySelectorAll(".frontier-year-preset").forEach((btn) => {
        btn.addEventListener("click", () => {
          const preset = btn.dataset.yearPreset || "2016-2026";
          const [fy, ty] = preset.split("-");
          if ($("frontier-from")) $("frontier-from").value = fy;
          if ($("frontier-to")) $("frontier-to").value = ty;
          document.querySelectorAll(".frontier-year-preset").forEach((b) => {
            const on = b.dataset.yearPreset === preset;
            b.classList.toggle("border-[#002147]", on);
            b.classList.toggle("bg-[#002147]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("font-medium", on);
            b.classList.toggle("border-[#cbd5e1]", !on);
            b.classList.toggle("bg-white", !on);
            b.classList.toggle("text-[#374151]", !on);
          });
          switchView(state.view);
        });
      });
      $("frontier-export-csv")?.addEventListener("click", () => {
        if (state.vipLocked) return notifyVipRequired("CSV 数据导出");
        window.location.href = `/api/frontier/export/works.csv?${params({ limit: 25000 })}`;
      });
      $("frontier-export-bib")?.addEventListener("click", () => {
        if (state.vipLocked) return notifyVipRequired("BibTeX 导出");
        window.location.href = `/api/frontier/export/bibtex?${params({ sort: "recent", limit: 25000 })}`;
      });
      $("frontier-export-prisma")?.addEventListener("click", () => {
        if (state.vipLocked) return notifyVipRequired("PRISMA 审计表导出");
        window.location.href = "/api/frontier/export/prisma.csv";
      });
      document.querySelectorAll(".jstage-mode-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.jstageMode = btn.dataset.jstageMode === "live" ? "live" : "corpus";
          state.jstagePage = 1;
          document.querySelectorAll(".jstage-mode-btn").forEach((b) => {
            const on = b.dataset.jstageMode === state.jstageMode;
            b.classList.toggle("bg-[#002147]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-[#374151]", !on);
            b.classList.toggle("hover:bg-white", !on);
          });
          $("jstage-pub-only-wrap")?.classList.toggle("hidden", state.jstageMode === "live");
          $("jstage-group")?.classList.toggle("hidden", state.jstageMode === "live");
          loadJstage(1);
        });
      });
      $("jstage-search-btn")?.addEventListener("click", () => loadJstage(1));
      $("jstage-q")?.addEventListener("keydown", (e) => { if (e.key === "Enter") loadJstage(1); });
      ["jstage-group", "jstage-journal-select", "jstage-pub-only"].forEach((id) => {
        $(id)?.addEventListener("change", () => loadJstage(1));
      });
      $("jstage-reset-btn")?.addEventListener("click", () => {
        if ($("jstage-q")) $("jstage-q").value = "";
        if ($("jstage-group")) $("jstage-group").value = "";
        if ($("jstage-journal-select")) $("jstage-journal-select").value = "";
        if ($("jstage-pub-only")) $("jstage-pub-only").checked = false;
        loadJstage(1);
      });
      $("jstage-export-csv")?.addEventListener("click", () => {
        window.location.href = `/api/frontier/jstage/export/works.csv?${jstageParams()}`;
      });
      $("jstage-export-bib")?.addEventListener("click", () => {
        window.location.href = `/api/frontier/jstage/export/bibtex?${jstageParams()}`;
      });
      $("frontier-view-jstage")?.addEventListener("click", (e) => {
        const pick = e.target.closest("[data-jstage-pick]");
        if (pick) {
          if ($("jstage-journal-select")) $("jstage-journal-select").value = pick.dataset.jstagePick;
          loadJstage(1, { scrollTop: true });
          return;
        }
        const actBtn = e.target.closest("[data-jstage-act]");
        if (!actBtn) return;
        const it = state.jstageCache[String(actBtn.dataset.jstageKey || "")];
        if (!it) return;
        const act = actBtn.dataset.jstageAct;
        if (act === "copy-cite") {
          const text = jstageCiteText(it);
          const done = () => typeof showToast === "function" && showToast("已复制 J-STAGE 引用");
          if (navigator.clipboard?.writeText) {
            navigator.clipboard.writeText(text).then(done).catch(() => {});
          }
        } else if (act === "dl-bib") {
          const blob = new Blob([jstageBibText(it)], { type: "application/x-bibtex;charset=utf-8" });
          const u = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = u;
          a.download = `jstage_${it.jstage_code || "jp"}.bib`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(u), 1000);
        } else if (act === "save" && typeof window.saveExternalPaper === "function") {
          const url = jstageUrl(it);
          window.saveExternalPaper({
            id: jstageSafeId(it.entry_key || it.id || ""),
            doi: it.doi || "",
            title: it.title_en || it.title_ja || "",
            publication_year: it.pub_year ? Number(it.pub_year) : null,
            publication_date: it.pub_year ? `${it.pub_year}` : "",
            journal_name: it.journal_name_en || it.journal_name_ja || "",
            publisher_name: "J-STAGE",
            authors: (it.authors_en || it.authors_ja || "").replace(/; /g, ", "),
            cited_by_count: 0,
            is_oa: !!url,
            oa_status: "jstage",
            oa_url: url,
            abstract: it.title_ja && it.title_en ? `${it.title_ja} / ${it.title_en}` : "",
            user_tags: "J-STAGE日本",
          }, actBtn);
        }
      });
      document.querySelectorAll(".frontier-sub-btn").forEach((btn) => {
        btn.addEventListener("click", () => switchView(btn.dataset.frontierView));
      });
      $("frontier-country-perspective")?.addEventListener("change", loadCountries);
      $("frontier-country-counting")?.addEventListener("change", loadCountries);
      $("frontier-author-sort")?.addEventListener("change", loadAuthors);
      $("frontier-cited-metric")?.addEventListener("change", loadCited);
      $("frontier-diffusion-concept")?.addEventListener("change", (e) => renderDiffusionChart(e.target.value));
      document.querySelectorAll(".frontier-flow-social-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.flowSocialMode = btn.dataset.flowSocialMode || "refined";
          document.querySelectorAll(".frontier-flow-social-btn").forEach((b) => {
            const on = b === btn;
            b.classList.toggle("bg-[#1c1917]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-stone-600", !on);
          });
          // Sync hide-LIS checkbox when switching to refined_no_lis
          const chk = $("frontier-ss-hide-lis");
          if (chk) {
            state.ssHideLis = state.flowSocialMode === "refined_no_lis";
            chk.checked = state.ssHideLis;
          }
          loadFlow();
        });
      });
      $("frontier-ss-hide-lis")?.addEventListener("change", (e) => {
        state.ssHideLis = !!e.target.checked;
        if (state.flowData) renderSocialSciencesBreakdown(state.flowData);
      });
      document.querySelectorAll(".frontier-quad-scale").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.quadScale = btn.dataset.quadScale || "log";
          document.querySelectorAll(".frontier-quad-scale").forEach((b) => {
            const on = b === btn;
            b.classList.toggle("bg-[#1c1917]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-stone-600", !on);
          });
          if (state.lastTopicsRes) renderTopicQuadrant(state.lastTopicsRes.items || []);
        });
      });
      document.querySelectorAll(".frontier-evo-mode").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.evoMode = btn.dataset.evoMode || "share";
          document.querySelectorAll(".frontier-evo-mode").forEach((b) => {
            const on = b === btn;
            b.classList.toggle("bg-[#1c1917]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-stone-600", !on);
          });
          if (state.lastTopicsRes) renderTopicEvolution(state.lastTopicsRes.evolution);
        });
      });
      $("frontier-ns-scheme")?.addEventListener("change", loadNorthSouth);
      document.querySelectorAll(".frontier-ns-focus").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.nsFocus = btn.dataset.nsFocus || "mirror";
          document.querySelectorAll(".frontier-ns-focus").forEach((b) => {
            const on = b === btn;
            b.classList.toggle("bg-[#1c1917]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-stone-600", !on);
          });
          if (state.nsData) renderNorthSouth(state.nsData, $("frontier-ns-scheme")?.value || "china_separate");
        });
      });
      document.querySelectorAll(".frontier-m-compare-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.methodCompareMode = btn.dataset.mCompare || "group";
          document.querySelectorAll(".frontier-m-compare-btn").forEach((b) => {
            const on = b === btn;
            b.classList.toggle("bg-[#1c1917]", on);
            b.classList.toggle("text-white", on);
            b.classList.toggle("text-stone-600", !on);
          });
          if (state.methodsData) renderMethodComparison(state.methodsData, state.methodCompareMode);
        });
      });
      let lastWasMobile = isMobile();
      let resizeTimer = null;
      window.addEventListener("resize", () => {
        if (resizeTimer) clearTimeout(resizeTimer);
        resizeTimer = setTimeout(() => {
          const nowMobile = isMobile();
          if (nowMobile !== lastWasMobile) {
            lastWasMobile = nowMobile;
            switchView(state.view);
            return;
          }
          Object.entries(state.charts).forEach(([domId, ch]) => {
            const el = $(domId);
            if (!el || el.clientWidth <= 0) return;
            try { ch.resize(); } catch (_) {}
          });
        }, 120);
      });
      state.mounted = true;
    }
    if (window.__pendingFrontierView) {
      state.view = window.__pendingFrontierView;
      window.__pendingFrontierView = "";
    }
    switchView(state.view);
  }

  function closeDrawers() {
    let closed = false;
    const aiDrawer = $("frontier-ai-drawer");
    if (aiDrawer && !aiDrawer.classList.contains("hidden")) {
      closeChartAiDrawer();
      closed = true;
    }
    const evDrawer = $("frontier-drawer");
    if (evDrawer && !evDrawer.classList.contains("hidden")) {
      evDrawer.classList.add("hidden");
      $("frontier-drawer-backdrop")?.classList.add("hidden");
      closed = true;
    }
    return closed;
  }

  async function refreshAuth() {
    if (!state.mounted) return;
    state.meta = await api("/api/frontier/meta");
    state.vipLocked = !!state.meta.vip_locked;
    syncVipBanner();
    setSnapshot();
    if (window.__pendingFrontierView) {
      state.view = window.__pendingFrontierView;
      window.__pendingFrontierView = "";
    }
    switchView(state.view);
  }

  window.FrontierWorkspace = { mount, switchView, mountPublisherEconomics, openWork, openAuthor, refreshAuth, closeDrawers, disposeCharts: disposeAllCharts };
})();
