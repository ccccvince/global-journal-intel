/* Chinese Domestic Publishing Studies Frontier Workspace (CN-L1 to CN-L4) — lazy-loaded. */
(function () {
  "use strict";

  const state = {
    mounted: false,
    view: "overview",
    meta: null,
    charts: {},
    chartObservers: {},
    echartsLoading: null,
    viewReqSeq: {},
    viewControllers: {},
  };

  const $ = (id) => document.getElementById(id);
  const fmt = (n) => Number(n || 0).toLocaleString("zh-CN");
  const pct = (n) => `${(Number(n || 0) * 100).toFixed(1)}%`;
  const signedPct = (n) => {
    const v = Number(n || 0) * 100;
    return `${v > 0 ? "+" : ""}${v.toFixed(1)}%`;
  };

  const LAYER_STYLES = {
    cn_l1_core: { code: "CN-L1", label: "L1 出版核心", bg: "bg-[#002147]", text: "text-white", color: "#002147" },
    cn_l2_general: { code: "CN-L2", label: "L2 出版普刊", bg: "bg-[#1b2a4a]", text: "text-white", color: "#1f5a8a" },
    cn_l3_lis: { code: "CN-L3", label: "L3 图情交叉", bg: "bg-[#2d6a6a]", text: "text-white", color: "#2a6f68" },
    cn_l4_comm: { code: "CN-L4", label: "L4 新传交叉", bg: "bg-[#b87a24]", text: "text-white", color: "#9a5b13" },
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
  };

  function params(extra = {}) {
    const p = new URLSearchParams({
      scope_mode: $("cn-frontier-scope")?.value || "filtered",
      from_year: $("cn-frontier-from")?.value || "2016",
      to_year: $("cn-frontier-to")?.value || "2026",
    });
    const dom = $("cn-frontier-domain")?.value || "";
    if (dom) p.set("domain_code", dom);
    const fund = $("cn-frontier-fund")?.value || "";
    if (fund) p.set("fund_level", fund);
    if ($("cn-frontier-exclude-general")?.checked) p.set("exclude_general", "true");
    if ($("cn-frontier-exclude-lis")?.checked) p.set("exclude_lis", "true");
    if ($("cn-frontier-exclude-comm")?.checked) p.set("exclude_comm", "true");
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

  function emptyChart(domId, text = "暂无国内文献样本，请先在管理后台上传知网/CSSCI 导出数据。") {
    const el = $(domId);
    if (!el) return;
    disposeChart(domId);
    el.innerHTML = `<div class="h-full flex items-center justify-center text-xs text-stone-400 border border-dashed border-stone-200 bg-[#f8fafc] px-4 text-center">${esc(text)}</div>`;
  }

  function tableShell(headers, rows, emptyText = "暂无数据，请在管理后台上传 CNKI / CSSCI / Excel 文献文件。") {
    if (!rows.length) {
      return `<tbody><tr><td colspan="${headers.length}" class="py-10 text-center text-stone-400">${esc(emptyText)}</td></tr></tbody>`;
    }
    return `<thead><tr class="bg-stone-50 text-stone-500 border-b border-[#cbd5e1]">${headers
      .map((h) => `<th class="px-3 py-2 text-left font-medium whitespace-nowrap">${esc(h)}</th>`)
      .join("")}</tr></thead><tbody>${rows.join("")}</tbody>`;
  }

  function layerBadge(layer) {
    const st = LAYER_STYLES[layer] || { code: layer, bg: "bg-stone-600", text: "text-white" };
    return `<span class="px-1.5 py-0.5 ${st.bg} ${st.text} text-[10px] font-semibold whitespace-nowrap">${esc(st.code)}</span>`;
  }

  async function runViewLoad(viewName, loader) {
    if (state.viewControllers[viewName]) {
      try { state.viewControllers[viewName].abort(); } catch (_) {}
    }
    const ctrl = typeof AbortController === "function" ? new AbortController() : null;
    state.viewControllers[viewName] = ctrl;
    const seq = (state.viewReqSeq[viewName] || 0) + 1;
    state.viewReqSeq[viewName] = seq;
    const viewEl = $(`cn-frontier-view-${viewName}`);
    const badge = $("cn-frontier-loading-indicator");
    viewEl?.classList.add("frontier-view-loading");
    badge?.classList.remove("hidden");
    const isStale = () => state.viewReqSeq[viewName] !== seq;
    try {
      await loader({ signal: ctrl?.signal, isStale });
    } catch (err) {
      if (err?.name === "AbortError" || isStale()) return;
      if (typeof showToast === "function") showToast(err?.message || "国内工作区数据加载失败", true);
    } finally {
      if (!isStale()) {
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
      } else if (total > 0) {
        lbl.textContent = `国内库入库 ${fmt(total)} 篇（核心分析集 ${fmt(core)} 篇 · 启用 ${fmt(c.enabled_journals)} 刊 · 开放期刊 + OpenAlex / CNKI）`;
      } else {
        lbl.textContent = `已预置四层 ${fmt(c.enabled_journals || 47)} 种国内期刊目录 · 准备自动同步`;
      }
    }
    const guide = $("cn-empty-guide");
    if (guide) {
      guide.classList.toggle("hidden", total > 0);
      if (total === 0 && syncSt.running) {
        const gt = $("cn-empty-guide-title");
        const gd = $("cn-empty-guide-desc");
        if (gt) gt.textContent = `正在后台自动抓取国内四层期刊文献（进度 ${syncSt.journals_done || 0}/${syncSt.journals_total || 0} 刊）…`;
        if (gd) gd.textContent = "系统正在从官方开放获取期刊网（2020–2026 实时）与 OpenAlex 公开索引同步数据，请 20–40 秒后刷新本页即可查看完整图表。";
      }
    }
    renderFourLayerCatalog();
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
        .map(
          (j) => `<button type="button" class="w-full text-left bg-white border border-stone-200 hover:border-[#002147] px-3 py-2 transition group" data-cn-drill-journal="${esc(j.id)}" data-cn-drill-title="国内期刊：《${esc(j.name)}》">
            <div class="flex items-baseline justify-between gap-2">
              <span class="font-semibold text-[#111827] group-hover:text-[#002147]">《${esc(j.name)}》</span>
              <span class="text-[10px] font-mono text-stone-500 shrink-0">${esc(j.core_tier || "普刊")}</span>
            </div>
            <div class="text-[11px] text-stone-500 mt-0.5 leading-snug">${esc(j.publisher || "")}${j.note ? ` · ${esc(j.note)}` : ""}</div>
          </button>`
        )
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

  // ==================== View 1: Overview & 4-Layer Standards ====================
  async function loadOverview() {
    return runViewLoad("overview", async ({ signal, isStale }) => {
      const data = await api(`/api/cn-frontier/overview?${params()}`, { signal });
      if (isStale()) return;
      const t = data.totals || {};
      const cards = [
        ["当前切片中文论文", fmt(t.works), `基金资助率 ${pct(t.funded_share)}`],
        ["累计被引频次", fmt(t.citations), `篇均 ${Number(t.mean_citations || 0).toFixed(1)} 次`],
        ["累计下载频次", fmt(t.downloads), `篇均 ${Number(t.mean_downloads || 0).toFixed(0)} 次`],
        ["覆盖期刊 / 机构", `${fmt(t.active_journals)} 刊`, `${fmt(t.institutions)} 家机构`],
        ["活跃学者 / 省市", `${fmt(t.authors)} 人`, `覆盖 ${fmt(t.provinces)} 个省市`],
      ];
      $("cn-frontier-kpis").innerHTML = cards
        .map(
          ([label, val, note], idx) => `<div class="bg-white border border-[#cbd5e1] p-3.5 sm:p-4">
            <div class="text-[11px] text-stone-500">${esc(label)}</div>
            <div class="font-editorial text-xl sm:text-2xl font-bold ${idx === 0 ? "text-[#002147]" : "text-[#111827]"} mt-1">${val}</div>
            <div class="text-[11px] text-stone-400 mt-1">${esc(note)}</div>
          </div>`
        )
        .join("");

      const prisma = data.prisma || [];
      const maxP = Math.max(1, ...prisma.map((x) => x.input_count || 0));
      $("cn-frontier-prisma").innerHTML = prisma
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
          (p) => `<button type="button" class="text-left bg-[#f8fafc] border border-[#cbd5e1] hover:border-[#002147] p-2.5 transition" data-cn-drill-layer="${esc(p.layer)}" data-cn-drill-title="层级：${esc(p.code)} ${esc(p.label)}">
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
          legend: { top: 0, textStyle: { fontSize: 11 } },
          grid: { left: 48, right: 48, top: 34, bottom: 26 },
          xAxis: { type: "category", data: annual.map((r) => r.year) },
          yAxis: [
            { type: "value", name: "论文数" },
            { type: "value", name: "累计被引" },
          ],
          series: [
            { name: "CN-L1 出版核心", type: "bar", stack: "layers", itemStyle: { color: "#002147" }, data: annual.map((r) => r.cn_l1_core) },
            { name: "CN-L2 出版普刊", type: "bar", stack: "layers", itemStyle: { color: "#1f5a8a" }, data: annual.map((r) => r.cn_l2_general) },
            { name: "CN-L3 图情交叉", type: "bar", stack: "layers", itemStyle: { color: "#2a6f68" }, data: annual.map((r) => r.cn_l3_lis) },
            { name: "CN-L4 新传交叉", type: "bar", stack: "layers", itemStyle: { color: "#9a5b13" }, data: annual.map((r) => r.cn_l4_comm) },
            { name: "年度总被引", type: "line", yAxisIndex: 1, smooth: true, itemStyle: { color: "#bf462b" }, data: annual.map((r) => r.citations) },
          ],
        });
      }

      const domains = data.domains || [];
      const maxD = Math.max(1, ...domains.map((d) => d.works || 0));
      $("cn-frontier-domains").innerHTML = domains
        .map(
          (d) => `<button type="button" class="text-left border border-[#cbd5e1] hover:border-[#002147] bg-[#f8fafc] p-3 transition" data-cn-drill-domain="${esc(d.code)}" data-cn-drill-title="国内领域：${esc(d.name)}">
            <div class="flex items-center justify-between gap-2 text-xs">
              <span class="font-semibold text-[#111827]">${esc(d.code)} ${esc(d.name)}</span>
              <span class="font-mono text-[#002147] font-semibold">${fmt(d.works)} <span class="text-[10px] text-stone-400 font-normal">(${pct(d.share)})</span></span>
            </div>
            <div class="h-1.5 bg-stone-200 overflow-hidden mt-2"><div class="h-full bg-[#002147]" style="width:${Math.max(3, ((d.works || 0) / maxD) * 100)}%"></div></div>
            <div class="text-[10px] text-stone-500 mt-1.5 line-clamp-1">${esc(d.desc || "")}</div>
          </button>`
        )
        .join("");

      const methods = data.methods || [];
      const maxM = Math.max(1, ...methods.map((m) => m.works || 0));
      $("cn-frontier-methods").innerHTML = methods
        .map(
          (m) => `<button type="button" class="w-full text-left group" data-cn-drill-method="${esc(m.code)}" data-cn-drill-title="研究方法：${esc(m.name)}">
            <div class="flex justify-between text-xs mb-0.5"><span class="text-stone-700 group-hover:text-[#002147]">${esc(m.code)} ${esc(m.name)}</span><span class="font-mono text-stone-500">${fmt(m.works)} 篇 (${pct(m.share)})</span></div>
            <div class="h-2 bg-stone-100 overflow-hidden"><div class="h-full bg-[#2d6a6a]" style="width:${Math.max(3, ((m.works || 0) / maxM) * 100)}%"></div></div>
          </button>`
        )
        .join("");
    });
  }

  // ==================== View 2: Journals, Topics & Co-word Network ====================
  async function loadJournalsTopics() {
    return runViewLoad("journals_topics", async ({ signal, isStale }) => {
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
          (p) => {
            if (p.data?.topic_code) openWorksDrawer(`国内议题：${p.data.topic_name}`, { topic_code: p.data.topic_code });
          }
        );

        const evo = data.topic_evolution || { topics: [], rows: [] };
        if (!evo.rows.length) {
          emptyChart("cn-topic-evo-chart");
        } else {
          mountChart("cn-topic-evo-chart", {
            tooltip: { trigger: "axis" },
            legend: { top: 0, type: "scroll", textStyle: { fontSize: 10 } },
            grid: { left: 46, right: 18, top: 34, bottom: 26 },
            xAxis: { type: "category", data: evo.rows.map((r) => r.year) },
            yAxis: { type: "value", name: "篇数" },
            series: evo.topics.map((t) => ({
              name: t.name,
              type: "line",
              smooth: true,
              data: evo.rows.map((r) => r[t.code] || 0),
            })),
          });
        }
      }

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
                  itemStyle: { color: DOMAIN_COLORS[n.domain] || "#002147" },
                })),
                links: cw.links.map((l) => ({
                  ...l,
                  lineStyle: { width: Math.min(5, 1 + Math.log2(1 + l.weight)), color: "#94a3b8", opacity: 0.65, curveness: 0.14 },
                })),
              },
            ],
          },
          (p) => {
            if (p.dataType === "node" && p.data?.name) openWorksDrawer(`关键词：${p.data.name}`, { keyword: p.data.name });
          }
        );
      }

      $("cn-journals-table").innerHTML = tableShell(
        ["期刊名称", "分层分类", "收录级别", "入库总量", "核心纳入", "纳入率", "篇均被引", "篇均下载", "基金率"],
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
            <td class="px-3 py-2 font-mono">${pct(j.funded_rate)}</td>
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

  // ==================== View 3: Provinces & Institutions ====================
  async function loadRegionsInsts() {
    return runViewLoad("regions_insts", async ({ signal, isStale }) => {
      const instType = $("cn-inst-type-filter")?.value || "";
      const data = await api(`/api/cn-frontier/regions-insts?${params({ inst_type: instType })}`, { signal });
      if (isStale()) return;

      const provs = (data.provinces || []).slice(0, 20);
      if (!provs.length) {
        emptyChart("cn-province-chart");
      } else {
        await ensureEcharts();
        if (isStale()) return;
        mountChart(
          "cn-province-chart",
          {
            tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
            grid: { left: 68, right: 26, top: 14, bottom: 26 },
            xAxis: { type: "value", name: "论文数" },
            yAxis: { type: "category", inverse: true, data: provs.map((p) => p.province) },
            series: [{ type: "bar", itemStyle: { color: "#002147" }, data: provs.map((p) => p.works) }],
          },
          (p) => {
            if (p.name) openWorksDrawer(`省份：${p.name}`, { province: p.name });
          }
        );
      }

      const itypes = (data.inst_types || []).filter((x) => x.works > 0);
      if (!itypes.length) {
        emptyChart("cn-inst-type-chart");
      } else {
        await ensureEcharts();
        if (isStale()) return;
        mountChart("cn-inst-type-chart", {
          tooltip: { trigger: "item", formatter: "{b}：{c} 篇 ({d}%)" },
          legend: { bottom: 0, textStyle: { fontSize: 11 } },
          series: [
            {
              type: "pie",
              radius: ["42%", "70%"],
              center: ["50%", "44%"],
              data: itypes.map((x) => ({ name: x.label, value: x.works })),
            },
          ],
        });
      }

      const g = data.inst_coauth_graph || { nodes: [], links: [] };
      if (!g.nodes.length) {
        emptyChart("cn-inst-graph-chart", "暂无机构跨单位合著样本。");
      } else {
        await ensureEcharts();
        if (isStale()) return;
        const maxW = Math.max(1, ...g.nodes.map((n) => n.works || 1));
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
                data: g.nodes.map((n) => ({
                  ...n,
                  symbolSize: 12 + (n.works / maxW) * 26,
                  itemStyle: { color: typeColor[n.inst_type] || "#475569" },
                })),
                links: g.links.map((l) => ({
                  ...l,
                  lineStyle: { width: Math.min(5, 1 + Math.log2(1 + l.works)), color: "#94a3b8", opacity: 0.65 },
                })),
              },
            ],
          },
          (p) => {
            if (p.dataType === "node" && p.data?.name) openWorksDrawer(`机构：${p.data.name}`, { institution: p.data.name });
          }
        );
      }

      $("cn-insts-table").innerHTML = tableShell(
        ["机构名称", "省市", "机构类型", "发文量", "篇均被引", "基金率", "L1 核心占比"],
        (data.institutions || []).map(
          (x) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-cn-drill-inst="${esc(x.name)}" data-cn-drill-title="机构：${esc(x.name)}">
            <td class="px-3 py-2 font-medium text-[#111827]">${esc(x.name)}</td>
            <td class="px-3 py-2 text-stone-500">${esc(x.province)}</td>
            <td class="px-3 py-2 text-stone-500">${esc(x.inst_type_label)}</td>
            <td class="px-3 py-2 font-mono font-semibold text-[#002147]">${fmt(x.works)}</td>
            <td class="px-3 py-2 font-mono">${Number(x.mean_citations || 0).toFixed(1)}</td>
            <td class="px-3 py-2 font-mono">${pct(x.funded_rate)}</td>
            <td class="px-3 py-2 font-mono">${pct(x.l1_share)}</td>
          </tr>`
        )
      );
    });
  }

  // ==================== View 4: Authors & Co-authorship ====================
  async function loadAuthors() {
    return runViewLoad("authors", async ({ signal, isStale }) => {
      const sortBy = $("cn-author-sort")?.value || "works";
      const data = await api(`/api/cn-frontier/authors?${params({ sort_by: sortBy })}`, { signal });
      if (isStale()) return;

      const g = data.coauth_graph || { nodes: [], links: [] };
      if (!g.nodes.length) {
        emptyChart("cn-author-graph-chart", "暂无足够学者合著连线样本。");
      } else {
        await ensureEcharts();
        if (isStale()) return;
        const maxW = Math.max(1, ...g.nodes.map((n) => n.works || 1));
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
                data: g.nodes.map((n) => ({
                  ...n,
                  symbolSize: 12 + (n.works / maxW) * 24,
                  itemStyle: { color: "#002147" },
                })),
                links: g.links.map((l) => ({
                  ...l,
                  lineStyle: { width: Math.min(5, 1 + l.works), color: "#94a3b8", opacity: 0.65 },
                })),
              },
            ],
          },
          (p) => {
            if (p.dataType === "node" && p.data?.name) openWorksDrawer(`学者：${p.data.name}`, { author_name: p.data.name });
          }
        );
      }

      $("cn-authors-table").innerHTML = tableShell(
        ["学者", "代表机构", "省市", "发文量", "累计被引", "累计下载", "基金论文"],
        (data.items || []).map(
          (a) => `<tr class="border-t border-stone-100 hover:bg-stone-50 cursor-pointer" data-cn-drill-author="${esc(a.name)}" data-cn-drill-title="学者：${esc(a.name)}">
            <td class="px-3 py-2 font-medium text-[#111827]">${esc(a.name)}</td>
            <td class="px-3 py-2 text-stone-600">${esc(a.primary_institution || "—")}</td>
            <td class="px-3 py-2 text-stone-500">${esc(a.province || "—")}</td>
            <td class="px-3 py-2 font-mono font-semibold text-[#002147]">${fmt(a.works)}</td>
            <td class="px-3 py-2 font-mono">${fmt(a.citations)}</td>
            <td class="px-3 py-2 font-mono">${fmt(a.downloads)}</td>
            <td class="px-3 py-2 font-mono">${fmt(a.funded_works)}</td>
          </tr>`
        )
      );
    });
  }

  // ==================== View 5: Funds & Dual-Metric Cited/Downloaded ====================
  async function loadFundsCited() {
    return runViewLoad("funds_cited", async ({ signal, isStale }) => {
      const metric = $("cn-cited-metric")?.value || "citations";
      const data = await api(`/api/cn-frontier/funds-cited?${params({ metric })}`, { signal });
      if (isStale()) return;

      const fb = data.fund_breakdown || [];
      if (!data.total_works) {
        emptyChart("cn-fund-chart");
        emptyChart("cn-cited-scatter");
      } else {
        await ensureEcharts();
        if (isStale()) return;
        mountChart(
          "cn-fund-chart",
          {
            tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
            grid: { left: 108, right: 24, top: 14, bottom: 24 },
            xAxis: { type: "value", name: "论文数" },
            yAxis: { type: "category", inverse: true, data: fb.map((x) => x.label) },
            series: [{ type: "bar", itemStyle: { color: "#1f5a8a" }, data: fb.map((x) => ({ value: x.works, code: x.code, label: x.label })) }],
          },
          (p) => {
            if (p.data?.code) openWorksDrawer(`基金类别：${p.data.label}`, { fund_level: p.data.code });
          }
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
            series: [
              {
                type: "scatter",
                symbolSize: 10,
                data: pts.map((w) => ({
                  ...w,
                  value: [w.downloads || 0, w.citations || 0],
                  itemStyle: { color: LAYER_STYLES[w.layer]?.color || "#002147", opacity: 0.8 },
                })),
              },
            ],
          });
        }
      }

      $("cn-cited-table").innerHTML = tableShell(
        ["篇名与作者", "来源期刊", "分层", "年份", "基金类别", "被引", "下载"],
        (data.items || []).map(
          (w) => `<tr class="border-t border-stone-100 hover:bg-stone-50">
            <td class="px-3 py-2.5 max-w-md">
              <div class="font-medium text-[#111827] leading-snug">${w.cnki_url ? `<a href="${esc(safeHttpUrl(w.cnki_url) || "#")}" target="_blank" rel="noopener" class="hover:text-[#002147] underline-offset-2 hover:underline">${esc(w.title)}</a>` : esc(w.title)}</div>
              <div class="text-[11px] text-stone-500 mt-0.5">${esc((w.authors || []).slice(0, 4).join("、"))}${w.first_institution ? ` · ${esc(w.first_institution)}` : ""}</div>
            </td>
            <td class="px-3 py-2 text-stone-600 whitespace-nowrap">《${esc(w.journal_name)}》</td>
            <td class="px-3 py-2">${layerBadge(w.layer)}</td>
            <td class="px-3 py-2 font-mono text-stone-500">${esc(w.pub_year || "—")}</td>
            <td class="px-3 py-2 text-stone-600 whitespace-nowrap">${esc(w.fund_label)}</td>
            <td class="px-3 py-2 font-mono font-semibold text-[#002147]">${fmt(w.citations)}</td>
            <td class="px-3 py-2 font-mono text-stone-600">${fmt(w.downloads)}</td>
          </tr>`
        )
      );
    });
  }

  // ==================== View 6: Sino-Foreign Publishing Frontier Comparison ====================
  async function loadCompareIntl() {
    return runViewLoad("compare_intl", async ({ signal, isStale }) => {
      const data = await api(`/api/cn-frontier/compare-intl?${params()}`, { signal });
      if (isStale()) return;

      const metaEl = $("cn-compare-meta");
      if (metaEl) {
        metaEl.textContent = `${data.from_year}–${data.to_year} 窗口：国内 CN-L1～L4 共 ${fmt(data.cn_total_works)} 篇 vs 国际 L1+L2 共 ${fmt(data.intl_total_works)} 篇`;
      }
      const items = data.items || [];
      if (!items.length || (!data.cn_total_works && !data.intl_total_works)) {
        emptyChart("cn-compare-chart", "导入国内文献后即可与国际 L1+L2 工作区自动生成中外议题占比镜像对照。");
      } else {
        await ensureEcharts();
        if (isStale()) return;
        mountChart("cn-compare-chart", {
          tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
            formatter: (arr) => {
              const row = items[arr[0].dataIndex];
              return `<b>${esc(row.label)}</b><br/>中国国内占比：${pct(row.cn_share)}（${fmt(row.cn_works)} 篇）<br/>国际 L1+L2 占比：${pct(row.intl_share)}（${fmt(row.intl_works)} 篇）<br/>差值（国内 − 国际）：${signedPct(row.diff_cn_minus_intl)}`;
            },
          },
          legend: { top: 0, textStyle: { fontSize: 11 } },
          grid: { left: 170, right: 28, top: 34, bottom: 26 },
          xAxis: { type: "value", name: "文献占比 (%)" },
          yAxis: { type: "category", inverse: true, data: items.map((x) => x.label), axisLabel: { fontSize: 11 } },
          series: [
            { name: "中国国内（CN-L1～L4）", type: "bar", itemStyle: { color: "#002147" }, data: items.map((x) => Number((x.cn_share * 100).toFixed(2))) },
            { name: "国际核心（L1+L2）", type: "bar", itemStyle: { color: "#2a6f68" }, data: items.map((x) => Number((x.intl_share * 100).toFixed(2))) },
          ],
        });
      }

      $("cn-compare-table").innerHTML = tableShell(
        ["对照议题维度", "国内篇数", "国内占比", "国际 L1+L2 篇数", "国际占比", "占比差（国内 − 国际）"],
        items.map(
          (r) => `<tr class="border-t border-stone-100 hover:bg-stone-50">
            <td class="px-3 py-2 font-medium text-[#111827]">${esc(r.label)}</td>
            <td class="px-3 py-2 font-mono text-[#002147] font-semibold">${fmt(r.cn_works)}</td>
            <td class="px-3 py-2 font-mono">${pct(r.cn_share)}</td>
            <td class="px-3 py-2 font-mono text-[#2d6a6a]">${fmt(r.intl_works)}</td>
            <td class="px-3 py-2 font-mono">${pct(r.intl_share)}</td>
            <td class="px-3 py-2 font-mono ${r.diff_cn_minus_intl >= 0 ? "text-[#002147] font-semibold" : "text-[#2d6a6a]"}">${signedPct(r.diff_cn_minus_intl)}</td>
          </tr>`
        )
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

  async function openWorksDrawer(title, extraParams = {}) {
    ensureDrawer();
    $("cn-drawer-heading").textContent = title;
    $("cn-drawer-body").innerHTML = `<div class="py-10 text-center text-xs text-stone-400">正在加载中文论文列表…</div>`;
    $("cn-frontier-drawer").classList.remove("hidden");
    $("cn-frontier-drawer-backdrop").classList.remove("hidden");
    try {
      const data = await api(`/api/cn-frontier/works?${params({ ...extraParams, per_page: 60 })}`);
      const items = data.items || [];
      $("cn-drawer-body").innerHTML =
        `<div class="text-xs text-stone-500">共匹配 <b>${fmt(data.total)}</b> 篇中文文献（展示前 ${items.length} 篇）</div>` +
        (items
          .map(
            (w) => `<article class="border border-[#cbd5e1] bg-[#f8fafc] p-3 space-y-1.5 text-xs">
              <div class="flex flex-wrap items-center gap-1.5">
                ${layerBadge(w.layer)}
                <span class="font-semibold text-[#002147]">《${esc(w.journal_name)}》</span>
                <span class="font-mono text-stone-400">${esc(w.pub_year || "—")}</span>
                <span class="text-stone-400">· 被引 ${fmt(w.citations)} / 下载 ${fmt(w.downloads)}</span>
              </div>
              <div class="font-semibold text-sm text-[#111827] leading-snug">${esc(w.title)}</div>
              <div class="text-[11px] text-stone-600">${esc((w.authors || []).join("、"))}${w.first_institution ? ` · ${esc(w.first_institution)}` : ""}${w.province ? `（${esc(w.province)}）` : ""}</div>
              ${w.keywords?.length ? `<div class="flex flex-wrap gap-1">${w.keywords.map((k) => `<span class="px-1.5 py-0.5 bg-white border border-stone-200 text-[10px] text-stone-600">${esc(k)}</span>`).join("")}</div>` : ""}
              ${w.abstract ? `<p class="text-[11px] text-stone-600 leading-relaxed line-clamp-3">${esc(w.abstract)}</p>` : ""}
              ${w.fund_raw ? `<div class="text-[10px] text-[#2d6a6a]">基金：${esc(w.fund_raw)}</div>` : ""}
            </article>`
          )
          .join("") || `<div class="py-10 text-center text-xs text-stone-400">当前筛选条件下暂无已导入论文。</div>`);
    } catch (err) {
      $("cn-drawer-body").innerHTML = `<div class="py-10 text-center text-xs text-red-600">${esc(err?.message || "加载失败")}</div>`;
    }
  }

  function switchView(view) {
    state.view = view || "overview";
    document.querySelectorAll(".cn-frontier-view").forEach((el) => el.classList.add("hidden"));
    $(`cn-frontier-view-${state.view}`)?.classList.remove("hidden");
    document.querySelectorAll(".cn-frontier-sub-btn").forEach((btn) => {
      const active = btn.dataset.cnView === state.view;
      btn.classList.toggle("sub-tab-active", active);
      btn.classList.toggle("border-[#cbd5e1]", !active);
      btn.classList.toggle("bg-white", !active);
      btn.classList.toggle("text-[#374151]", !active);
    });
    if (state.view === "overview") loadOverview();
    if (state.view === "journals_topics") loadJournalsTopics();
    if (state.view === "regions_insts") loadRegionsInsts();
    if (state.view === "authors") loadAuthors();
    if (state.view === "funds_cited") loadFundsCited();
    if (state.view === "compare_intl") loadCompareIntl();
  }

  function closeDrawers() {
    const el = $("cn-frontier-drawer");
    if (el && !el.classList.contains("hidden")) {
      el.classList.add("hidden");
      $("cn-frontier-drawer-backdrop")?.classList.add("hidden");
      return true;
    }
    return false;
  }

  async function mount(initialView) {
    if (!state.mounted) {
      state.meta = await api("/api/cn-frontier/meta");
      renderMetaBanner();

      document.querySelectorAll(".cn-frontier-sub-btn").forEach((btn) => {
        btn.addEventListener("click", () => switchView(btn.dataset.cnView));
      });
      $("cn-frontier-apply")?.addEventListener("click", () => switchView(state.view));
      ["cn-frontier-scope", "cn-frontier-domain", "cn-frontier-fund", "cn-frontier-exclude-general", "cn-frontier-exclude-lis", "cn-frontier-exclude-comm"].forEach((id) => {
        $(id)?.addEventListener("change", () => switchView(state.view));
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
          switchView(state.view);
        });
      });
      $("cn-inst-type-filter")?.addEventListener("change", loadRegionsInsts);
      $("cn-author-sort")?.addEventListener("change", loadAuthors);
      $("cn-cited-metric")?.addEventListener("change", loadFundsCited);
      $("cn-export-csv")?.addEventListener("click", () => {
        window.location.href = `/api/cn-frontier/export/works.csv?${params()}`;
      });
      $("cn-export-bib")?.addEventListener("click", () => {
        window.location.href = `/api/cn-frontier/export/bibtex?${params()}`;
      });

      $("frontier-workspace-cn")?.addEventListener("click", (e) => {
        const el = e.target.closest("[data-cn-drill-journal],[data-cn-drill-layer],[data-cn-drill-domain],[data-cn-drill-topic],[data-cn-drill-method],[data-cn-drill-inst],[data-cn-drill-author]");
        if (!el) return;
        const title = el.dataset.cnDrillTitle || "中文论文下钻";
        if (el.dataset.cnDrillJournal) return openWorksDrawer(title, { journal_id: el.dataset.cnDrillJournal });
        if (el.dataset.cnDrillLayer) return openWorksDrawer(title, { layer: el.dataset.cnDrillLayer });
        if (el.dataset.cnDrillDomain) return openWorksDrawer(title, { domain_code: el.dataset.cnDrillDomain });
        if (el.dataset.cnDrillTopic) return openWorksDrawer(title, { topic_code: el.dataset.cnDrillTopic });
        if (el.dataset.cnDrillMethod) return openWorksDrawer(title, { method_code: el.dataset.cnDrillMethod });
        if (el.dataset.cnDrillInst) return openWorksDrawer(title, { institution: el.dataset.cnDrillInst });
        if (el.dataset.cnDrillAuthor) return openWorksDrawer(title, { author_name: el.dataset.cnDrillAuthor });
      });

      let rTimer = null;
      window.addEventListener("resize", () => {
        if (rTimer) clearTimeout(rTimer);
        rTimer = setTimeout(() => {
          Object.entries(state.charts).forEach(([id, ch]) => {
            const node = $(id);
            if (!node || node.clientWidth <= 0) return;
            try { ch.resize(); } catch (_) {}
          });
        }, 120);
      });
      state.mounted = true;
    }
    switchView(initialView || state.view);
  }

  window.CnFrontierWorkspace = { mount, switchView, closeDrawers };
})();
