// Independent of the main-page globals, so a point-in-time snapshot can also run offline.
const money = {USD:"美元", EUR:"欧元", GBP:"英镑", CNY:"人民币", HKD:"港元", JPY:"日元"};
const screens = {capital:"资本流向", apc:"中国作者发表支出", topics:"研究前沿", leads:"最新线索"};
const data = {tab:"capital", cur:"USD", selected:"wiley-emerald", topic:"price", metric:"fee",
  publisher:"Wiley", sector:"", year:"", kind:"", consideration:"", amountStatus:"", search:"", change:0, discount:10};
let root, db, sample, signals, pending, offline;
const esc = v => String(v ?? "").replace(/[&<>"']/g, s=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[s]));
const f = (x,d=2) => Number(x).toLocaleString("zh-CN",{maximumFractionDigits:d});
const sign = x => (x>0?"+":"")+f(x);
const n = (x,d=1) => Number(x).toFixed(d);
const total = (a, key) => a.reduce((v,e)=>v+e[key],0);
const url = v => /^https?:\/\/[^\s]+$/i.test(v||"") ? esc(v) : "";
const link = (href,label) => url(href) ? '<a rel="noopener noreferrer" target="_blank" href="'+url(href)+'">'+esc(label)+' <span aria-hidden="true">↗</span></a>' : esc(label);
const btn = (key,id,label,active=false,cls="") => '<button type="button" class="'+cls+'" data-key="'+key+'" data-value="'+esc(id)+'" aria-pressed="'+active+'">'+label+'</button>';
const stat = (label,value,unit,detail) => '<div><small>'+esc(label)+'</small><b>'+esc(value)+' <i>'+esc(unit)+'</i></b><small>'+esc(detail)+'</small></div>';
function select(key,label,opts,labels={}){
  return '<select aria-label="'+label+'" data-filter="'+key+'"><option value="">'+label+'</option>'+
    opts.map(v=>'<option '+(data[key]===v?'selected':'')+' value="'+esc(v)+'">'+esc(labels[v]||v)+'</option>').join("")+'</select>';
}
const considerationLabels={cash:"现金",stock:"股票",mixed:"现金与股票混合",unknown:"未披露/未确认"};
const investmentLabels={majority:"多数股权",minority:"少数股权",unknown:"持股比例未确认",not_applicable:"不适用"};
const divestitureLabels={equity:"股权出售",asset:"资产或业务出售",unknown:"出售标的不确认",not_applicable:"不适用"};
const amountStatusLabels={disclosed:"已披露",undisclosed:"未披露",not_applicable:"不适用"};
const label=(map,key)=>map[key]||key||"";
function amount(e){
  const state=e.amount_status||(e.basis==="不适用"?"not_applicable":e.amount==null?"undisclosed":"disclosed");
  return state==="not_applicable"?"不适用":state==="undisclosed"||e.amount==null?"未披露":f(e.amount,5)+" 百万"+money[e.currency];
}
function download(rows,name){
  const cell=v=>{
    let s=String(v??"");
    if(typeof v==="string" && /^[\s\u0000-\u001f]*[=+@-]/.test(s)) s="'"+s;
    return '"'+s.replace(/"/g,'""')+'"';
  };
  const blob=new Blob(["\ufeff",rows.map(r=>r.map(cell).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"});
  const a=document.createElement("a");
  a.href=URL.createObjectURL(blob);a.download=name+".csv";a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),3000);
}
function filterRows(){
  const q=data.search.trim().toLowerCase();
  return db.events.filter(e=>(!data.sector||data.sector===e.sector)&&(!data.year||e.day.startsWith(data.year))&&
    (!data.kind||data.kind===e.kind)&&(!data.consideration||e.consideration_type===data.consideration)&&(!data.amountStatus||e.amount_status===data.amountStatus)&&(!q||[e.group,e.target,e.party,e.detail].join(" ").toLowerCase().includes(q)));
}
function eligible(e){return e.kind==="收购"&&e.status==="已完成"&&e.basis==="交易对价"&&e.amount>0}
function cashView(items) {
  const acquisitions=items.filter(e=>e.kind==="收购"&&e.status==="已完成");
  const valid=acquisitions.filter(eligible);
  const currencies=Array.from(new Set(valid.map(e=>e.currency))).sort((a,b)=>valid.filter(x=>x.currency===b).length-valid.filter(x=>x.currency===a).length);
  if(!currencies.includes(data.cur)&&currencies.length) data.cur=currencies[0];
  const subset=valid.filter(e=>e.currency===data.cur).sort((a,b)=>b.amount-a.amount);
  const groups=new Map();
  subset.forEach(e=>{const key=e.basis+" · "+label(considerationLabels,e.consideration_type);if(!groups.has(key))groups.set(key,[]);groups.get(key).push(e)});
  const title='<div class="ec-row"><h2>已完成收购对价（按币种、口径与对价形式分组）</h2><div class="ec-switch">'+currencies.map(c=>btn("currency",c,money[c],c===data.cur)).join("")+'</div></div>';
  if(!subset.length)return title+'<div class="ec-muted">筛选范围内没有可按交易对价汇总的收购。其他事件和未披露金额仍显示在下方。</div>';
  const summary='<div class="ec-stats">'+stat("当前币种",data.cur,"","不同金额口径与对价形式不跨组合计")+
    stat("计入本图",subset.length,"笔","筛选结果中共 "+acquisitions.length+" 笔已完成收购")+
    stat("分组数",groups.size,"组","按金额口径和对价形式拆分")+'</div>';
  const sections=Array.from(groups,([key,rows])=>{
    const sum=total(rows,"amount");
    return '<section class="ec-box"><h3>'+esc(key)+' · '+f(sum,4)+' 百万'+money[data.cur]+'</h3>'+
      '<div class="ec-flowhead"><span>出资集团</span><span>组内占比</span><span>取得的资产</span><span>百万'+money[data.cur]+'</span></div>'+
      rows.map(e=>btn("asset",e.id,'<span>'+esc(e.group)+'</span><span class="ec-track"><i style="width:'+e.amount/sum*100+'%"></i></span><span>'+esc(e.target)+'</span><b>'+f(e.amount,5)+'</b>',e.id===data.selected,"ec-flowrow")).join("")+'</section>';
  }).join("");
  return title+summary+sections+'<p class="ec-muted">条长表示单笔对价在本组（同币种、同口径、同对价形式）内的占比。点选交易可查看卖方与原始披露。跨年名义金额未作通胀调整。</p>';
}
function record(e){
  if(!e)return '<p class="ec-muted">没有符合条件的事件，请调整筛选。</p>';
  const related=db.events.filter(x=>x.id!==e.id&&x.group===e.group);
  const history=e.steps.map(s=>'<li><small>'+link(s.url,s.when)+'</small><p>'+esc(s.note)+'</p></li>').join("");
  return '<div class="ec-kicker">'+esc(e.day)+'　/　'+esc(e.status)+'　/　'+esc(e.kind)+'</div><h2>'+esc(e.target)+'</h2>'+
    '<strong class="ec-amount">'+esc(amount(e))+'</strong><small>'+esc(e.basis)+' · '+esc(e.sector)+'</small>'+
    '<dl><dt>主体</dt><dd>'+esc(e.group)+'</dd><dt>'+(e.kind==="收购"?"卖方":e.kind==="剥离"?"买方":"关联方")+'</dt><dd>'+esc(e.party)+'</dd></dl>'+
    '<p>对价形式　'+esc(label(considerationLabels,e.consideration_type))+'<br>投资类型　'+esc(label(investmentLabels,e.investment_type))+'<br>剥离类型　'+esc(label(divestitureLabels,e.divestiture_type))+'<br>金额状态　'+esc(label(amountStatusLabels,e.amount_status))+'</p>'+
    '<p>'+esc(e.detail)+'</p><div class="ec-source">'+link(e.url,e.source)+'</div>'+
    (history?'<h3>相关披露</h3><ol class="ec-history">'+history+'</ol>':"")+
    '<div class="ec-ask"><small>可检验的问题</small><p>'+esc(e.question)+'</p>'+btn("go",e.topic,"查看"+esc(db.topics[e.topic].label)+"研究",false,"ec-text")+'</div>'+
    (related.length?'<section class="ec-related"><h3>'+esc(e.group)+' 的其他事件</h3>'+
      related.map(x=>btn("case",x.id,'<small>'+esc(x.day)+'</small><span>'+esc(x.target)+'</span>',false,"ec-case")).join("")+
      '<small>按主体名称匹配，点选可查看跨年记录并清除筛选。</small></section>':"")+
    btn("back","","返回事件明细",false,"ec-text");
}
function capitalParts(){
  const rows=filterRows();
  if(!rows.some(r=>r.id===data.selected)) data.selected=(rows.find(eligible)||rows[0])?.id;
  const selected=rows.find(r=>r.id===data.selected);
  if(selected&&eligible(selected))data.cur=selected.currency;
  const list=rows.map(e=>btn("event",e.id,
    '<small>'+esc(e.day)+'</small><span>'+esc(e.group)+'<strong>'+esc(e.target)+'</strong></span><span>'+esc(e.kind)+'<small>'+esc(e.status)+'</small></span>'+
    '<span>'+esc(amount(e))+'<small>'+esc(e.amount==null?"":e.basis)+'</small></span>',e.id===data.selected,"ec-ledgerrow")).join("");
  return '<div class="ec-grid"><div><section class="ec-box">'+cashView(rows)+'</section>'+
    '<section id="ec-list" class="ec-box"><div class="ec-row"><h2>事件明细 <em>'+rows.length+'</em></h2>'+btn("csv","events","导出筛选结果",false,"ec-outline")+'</div>'+
    '<p class="ec-muted">明细包含所有币种。按事件日期排列，同一交易修订后仍只计一次。</p>'+ (list||'<p>暂无结果。</p>')+'</section></div>'+
    '<aside class="ec-box ec-info" id="ec-info" aria-live="polite">'+record(selected)+'</aside></div>';
}
function capital(){
  const opt=k=>Array.from(new Set(db.events.map(e=>e[k])));
  return '<div class="ec-tools"><input type="search" aria-label="查找集团、标的或交易方" placeholder="查找集团、标的或交易方" maxlength="90" value="'+esc(data.search)+'" data-filter="search">'+
    select("year","所有年份",Array.from(new Set(db.events.map(e=>e.day.slice(0,4)))))+select("sector","全部领域",opt("sector"))+
    select("kind","全部事件类型",opt("kind"))+
    select("consideration","全部对价形式",Object.keys(considerationLabels),considerationLabels)+
    select("amountStatus","全部金额状态",Object.keys(amountStatusLabels),amountStatusLabels)+btn("clear","","清除筛选",false,"ec-text")+'</div>'+
    '<div id="ec-results">'+capitalParts()+'</div>';
}
function decompose(r){
  const oldFee=r.fee/(1+r.feeGrowth/100);
  const volume=oldFee*r.countGrowth/100;
  const mix=r.fee-oldFee-volume;
  return {volume,mix,unit:r.fee/r.count,unitGrowth:100*((1+r.feeGrowth/100)/(1+r.countGrowth/100)-1)};
}
function scenario(r) {
  const cost=r.fee*(1-data.discount/100)*(1+data.change/100);
  return '<strong>'+f(cost/1e4)+' 万美元</strong><small>相对基期 '+sign((cost/r.fee-1)*100)+'%　·　维持原支出所需的发文增幅 '+f(100*data.discount/(100-data.discount))+'%</small>';
}
function prices(){
  const m=db.market, rows=m.rows, fee=total(rows,"fee"), cr4=total([...rows].sort((a,b)=>b.fee-a.fee).slice(0,4),"fee")/m.totalUSD;
  const selected=rows.find(r=>r.name===data.publisher)||rows[0], d=decompose(selected);
  const measures={fee:"估算支出",count:"发文量",unit:"篇均支出"};
  const metric=r=>data.metric==="unit"?r.fee/r.count:r[data.metric];
  const sorted=[...rows].sort((a,b)=>metric(b)-metric(a));
  const chart=sorted.map(r=>btn("publisher",r.name,
    '<span>'+esc(r.name)+'</span><span class="ec-track"><i style="width:'+100*metric(r)/metric(sorted[0])+'%"></i></span><b>'+
    f(metric(r)/(data.metric==="fee"?1e4:1),data.metric==="fee"?2:0)+'</b>',r===selected,"ec-bar")).join("");
  return '<div class="ec-grid"><div><section class="ec-box"><div class="ec-row"><h2>'+m.year+' 年论文处理费流向</h2>'+btn("csv","prices","导出费用与分解",false,"ec-outline")+'</div>'+
    '<div class="ec-stats ec-three">'+stat("中国作者估算支出","约 "+f(m.totalUSD/1e8),"亿美元","含完全开放与混合期刊")+
    stat("前四家占比 CR4",n(cr4*100)+"%","","分母为报告估算总支出")+
    stat("九家机构合计",n(fee/1e8,2),"亿美元","约占总额 "+n(fee/m.totalUSD*100)+"%")+'</div>'+
    '<div class="ec-row"><div class="ec-switch">'+Object.entries(measures).map(([k,v])=>btn("metric",k,v,data.metric===k)).join("")+
    '</div><small>'+({fee:"万美元",count:"篇",unit:"美元 / 篇"})[data.metric]+'</small></div><div class="ec-bars">'+chart+'</div>'+
    '<p class="ec-muted">表中为估算支出超过 1,500 万美元的九家出版机构。点选任一机构，可对照发文量与支出的变化。其余机构合计约 '+f((m.totalUSD-fee)/1e4,0)+' 万美元。</p>'+
    '<div class="ec-source">'+esc(m.report)+'　'+link(m.url,"表 3-23")+'　'+link(m.totalUrl,"总支出")+'　'+link(m.methodUrl,"估算方法")+'</div></section>'+
    '<details class="ec-box"><summary>统计方法与局限</summary><p>金额按报告估算，不能据此推断跨境实付、机构实际负担或出版商净利润。CR4 用支出最大的四家之和占报告估算总支出的比例衡量集中度，不代表整个出版市场。报告总额经取整。</p>'+
    '<p>上年支出用当年金额除以一加支出增速反推。保持上年篇均支出不变时，发文量贡献为上年支出乘发文增速。总增量扣除这部分即为篇均变化贡献。结果受原始增速四舍五入影响。</p></details></div>'+
    '<aside class="ec-box ec-info" id="ec-info"><div class="ec-kicker">支出变化分解　/　2025 对比 2024</div><h2>'+esc(selected.name)+'</h2>'+
    '<strong class="ec-amount">'+sign(selected.feeGrowth)+'%</strong><small>估算支出同比变化</small>'+
    '<dl><dt>发文量</dt><dd>'+f(selected.count)+' 篇　'+sign(selected.countGrowth)+'%</dd><dt>篇均支出</dt><dd>'+f(d.unit,0)+' 美元　'+sign(d.unitGrowth)+'%</dd>'+
    '<dt>发文量贡献</dt><dd>'+sign(d.volume/1e4)+' 万美元</dd><dt>篇均变化贡献</dt><dd>'+sign(d.mix/1e4)+' 万美元</dd></dl>'+
    '<p>篇均支出同时受收费、期刊组合和资助安排影响，无法单独识别涨价效应。</p>'+
    '<div class="ec-ask"><h3>支出情景测算</h3><p>假设期刊组合不变，以下数值可调整，不代表预测。</p>'+
    slider("discount","篇均费用降幅",0,50)+slider("change","发文量增幅",-30,100)+
    '<div class="ec-est" aria-live="polite">'+scenario(selected)+'</div></div>'+btn("go","price","查看定价与需求研究",false,"ec-text")+'</aside></div>';
}
function slider(k,label,min,max){
  return '<label>'+label+' <output>'+data[k]+'%</output><input type="range" data-slider="'+k+'" min="'+min+'" max="'+max+'" value="'+data[k]+'"></label>';
}

function readings(side,title){
  const s=sample?.[side], t=data.topic;
  if(!s)return '<section class="ec-box"><h3>'+title+'</h3><p>样本暂不可用。</p></section>';
  const papers=s.papers[t];
  const chart=sample.years.map((y,i)=>{
    const cnt=s.counts[t][i], all=s.totals[i];
    const max=Math.max(...["cn","intl"].flatMap(k=>sample[k]?.counts[t].map((c,j)=>c/(sample[k].totals[j]||1))||[]),0.000001);
    return '<div><b>'+(all?f(100*cnt/all,2)+"%":"暂无")+'</b><div class="ec-vtrack"><i style="height:'+(100*cnt/(all||1)/max)+'%"></i></div><span>'+y+'</span><small>'+cnt+" / "+all+'</small></div>';
  }).join("");
  return '<section class="ec-box"><h3>'+title+'</h3><div class="ec-vchart">'+chart+'</div>'+
    '<small>命中篇数 / 当年样本量 · 两图采用相同的占比刻度</small>'+
    '<div class="ec-papers">'+(papers.map(p=>{
      const doi=(p.doi||"").replace(/^https?:\/\/(dx\.)?doi.org\//i,"");
      return '<article><small>'+esc(p.yr)+' · '+esc(p.journal_name)+'</small>'+
       (doi?link("https://doi.org/"+doi,p.title):esc(p.title))+'</article>';
    }).join("")||"<p>没有匹配题名，样本未同步或未覆盖该议题。</p>")+'</div></section>';
}
function topics(){
  const t=db.topics[data.topic];
  const cases=db.events.filter(e=>e.topic===data.topic);
  const openAlex=offline?link("https://openalex.org/works?search="+encodeURIComponent(t.q),"在 OpenAlex 继续检索"):btn("papers",t.q,"检索更多相关论文",false,"ec-outline");
  return '<div class="ec-switch ec-topics">'+Object.entries(db.topics).map(([k,r])=>btn("topic",k,esc(r.label),k===data.topic)).join("")+'</div>'+
    '<div class="ec-grid"><div><section class="ec-box"><div class="ec-kicker">'+esc(t.concept)+'</div><h2>'+esc(t.question)+'</h2>'+
    '<p>'+esc(t.method)+'</p><p class="ec-muted">'+esc(t.caution)+'</p>'+
    '<div class="ec-row"><div>'+link("https://doi.org/"+t.doi,t.citation)+'</div>'+openAlex+'</div></section>'+
    '<section class="ec-box"><h3>相关事件</h3>'+cases.map(e=>btn("case",e.id,'<small>'+esc(e.day)+'</small><span>'+esc(e.group)+'　'+esc(e.target)+'</span>',false,"ec-case")).join("")+'</section></div>'+
    '<aside class="ec-box ec-info"><h3>题名检索范围</h3><p>'+esc(t.rule)+'</p><p>沿用两个工作区各自的推荐筛选条件，统一检索题名，减少摘要缺失的影响。同一篇在同一议题内只计一次，允许跨议题出现。</p>'+
    '<small>不同刊群的规模和学科构成不同。年内数据仍会补录，零命中不代表没有研究。</small></aside></div>'+
    (offline&&!sample?'<div class="ec-muted">离线版提供固定研究案例。中外题名趋势可在'+link("https://qikanpublishing.bond/?tab=economics&view=topics","网站研究前沿")+'查看。</div>':
      sample?'<div class="ec-row ec-label"><h2>近五年题名占比与近期论文</h2>'+btn("csv","research","导出逐年数据",false,"ec-outline")+'</div>'+
        '<small>每组最多列出 8 篇 · 统计时间 '+esc(sample.asof.replace("T"," ").replace("+00:00"," UTC"))+'</small>'+
        '<div class="ec-samples">'+readings("cn","中国出版学工作区")+readings("intl","国际出版学工作区")+'</div>':loading());
}
function loading(){return pending?'<div class="ec-muted" role="status">正在查询本地数据库…</div>':btn("retry","","暂时无法读取，点击重试",false,"ec-outline")}
function leads(){
  if(!signals)return loading();
  const reports=signals;
  return '<section class="ec-box"><div class="ec-row"><h2>行业动态中的经济线索</h2>'+btn("retry","","刷新线索",false,"ec-outline")+'</div>'+
    '<p>从站内最近 600 条 RSS 中按标题筛选并去重，最多列出 30 条。报道不进入交易合计。核对原始财报或公告后，管理员可在后台新增事件。</p>'+
    reports.map(e=>'<article class="ec-lead"><small>'+esc(e.event_date)+' · '+esc(e.source_title)+' · '+(e.verified?"报道已核验":"待核验")+'</small><div>'+link(e.source_url,e.title)+'</div></article>').join("")+
    (!reports.length?'<p>暂未找到匹配的报道。</p>':"")+'</section>';
}
function csv(which){
  if(which==="prices"){
    download([["机构","年份","估算支出（美元）","论文（篇）","支出同比（%）","发文量同比（%）","篇均支出（美元）","发文量贡献（美元）","篇均变化贡献（美元）","来源"],
      ...db.market.rows.map(r=>{const d=decompose(r);return [r.name,db.market.year,r.fee,r.count,r.feeGrowth,r.countGrowth,+n(d.unit,2),+n(d.volume,2),+n(d.mix,2),db.market.url]})],"中国作者论文处理费-"+db.market.year);
  }else if(which==="research"){
    download([["题名议题","工作区","年份","命中数","总篇数","占比（%）","统计时间"],...["cn","intl"].flatMap(k=>{
       const s=sample[k];return s?sample.years.map((yr,i)=>[db.topics[data.topic].label,k==="cn"?"中国":"国际",yr,s.counts[data.topic][i],s.totals[i],s.totals[i]?100*s.counts[data.topic][i]/s.totals[i]:"",sample.asof]):[];
    })],"出版经济-"+db.topics[data.topic].label);
  }else{
    download([["编号","事件日期","主体","交易标的或事项","对方","领域","类型","状态","对价形式","投资类型","剥离类型","金额（百万原币）","币种","金额状态","口径","计入同币种收购对价","说明","研究问题","来源","网址","版本","关联披露"],
      ...filterRows().map(e=>[e.id,e.day,e.group,e.target,e.party,e.sector,e.kind,e.status,label(considerationLabels,e.consideration_type),label(investmentLabels,e.investment_type),label(divestitureLabels,e.divestiture_type),e.amount,e.currency,label(amountStatusLabels,e.amount_status),e.basis,eligible(e)?"是":"否",e.detail,e.question,e.source,e.url,e.version,e.steps.map(h=>[h.when,h.note,h.url].join(" ")).join("\n")])],"全球出版经济事件");
  }
}
function render(){
  const tabs=Object.entries(screens).filter(([k])=>!offline||k!=="leads").map(([k,v])=>btn("tab",k,v,k===data.tab)).join("");
  root.innerHTML='<div class="ec-page"><header class="ec-header"><div><div class="ec-kicker">PUBLISHING ECONOMICS</div><h1>全球出版经济观察</h1></div>'+
    '<small>'+(offline?"离线资料":"案例库")+' · 初版 '+esc(db.edition)+' · '+db.events.length+' 条事件</small></header>'+
    '<nav class="ec-tabs" aria-label="出版经济专题">'+tabs+'</nav><div class="ec-body">'+
    ({capital,apc:prices,topics,leads})[data.tab]()+'</div>'+
    '<footer>研究样本采用企业公告、财务报告和机构公开资料，覆盖范围有限。事件按发生日排列，金额采用各项所列版本。'+
    (offline?'　'+link("https://qikanpublishing.bond/?tab=economics","在线查看最新资料"):"")+'</footer></div>';
}
async function get(path){
  const r=await fetch("/api/economics"+path,{cache:"no-store"});
  if(!r.ok)throw new Error("HTTP "+r.status);
  return r.json();
}
function saveLocation(){
  if(offline)return;
  const u=new URL(location.href);
  u.hash="";u.searchParams.set("tab","economics");u.searchParams.set("view",data.tab);
  u.searchParams.delete("event");u.searchParams.delete("topic");
  if(data.tab==="topics")u.searchParams.set("topic",data.topic);
  if(data.tab==="capital"&&data.selected)u.searchParams.set("event",data.selected);
  history.replaceState(null,"",u);
}
async function openTab(){
  const k=data.tab;
  const needs=!offline&&((k==="topics"&&!sample)||(k==="leads"&&!signals));
  pending=needs;render();saveLocation();
  if(needs){
    try{
      if(k==="topics")sample=await get("/research");
      else signals=await get("/leads");
    }catch{ /* Failure is distinct from an empty sample. */ }
    if(k===data.tab){pending=false;render()}
  }
}
function scrollTo(target){
  const el=root.querySelector(target);
  if(el)el.scrollIntoView({block:"start"});
}
function clear(){Object.assign(data,{search:"",kind:"",year:"",sector:"",consideration:"",amountStatus:""})}
function act(evt){
  const b=evt.target.closest("button[data-key]");
  if(!b)return;
  const k=b.dataset.key,v=b.dataset.value;
  if(k==="back")return scrollTo("#ec-list");
  if(k==="csv")return csv(v);
  if(k==="papers"){
    window.switchMainTab("papers",{researchQuery:v});return;
  }
  if(k==="retry"){signals=null;sample=null;openTab();return}
  if(k==="tab"||k==="go"||k==="topic"){
    if(k==="tab")data.tab=v;
    else {data.tab="topics";data.topic=v}

    openTab();if(k==="go")scrollTo(".ec-tabs");return;
  }
  if(k==="clear")clear();
  if(k==="currency"){
    data.cur=v;
    data.selected=filterRows().find(e=>eligible(e)&&e.currency===v)?.id;
  }
  if(["asset","event","case"].includes(k)){
    if(k==="case"){clear();data.tab="capital"}
    data.selected=v;
    const r=db.events.find(e=>e.id===v);
    if(r&&eligible(r))data.cur=r.currency;
  }
  if(k==="metric"||k==="publisher")data[k]=v;
  render();saveLocation();
  if(["publisher","event","case","asset"].includes(k)){
    const node=root.querySelector("#ec-info");
    if(node&&(node.getBoundingClientRect().top<60||window.innerWidth<940||k==="case"))scrollTo("#ec-info");
  }
}
function controls(evt){
  const key=evt.target.dataset.filter;
  if(key){
    data[key]=evt.target.value;
    root.querySelector("#ec-results").innerHTML=capitalParts();saveLocation();
  }
  const s=evt.target.dataset.slider;
  if(s){
    data[s]=Number(evt.target.value);
    evt.target.parentElement.querySelector("output").textContent=data[s]+"%";
    root.querySelector(".ec-est").innerHTML=scenario(db.market.rows.find(r=>r.name===data.publisher));
  }
}
export async function mount(el,snapshot=null){
  root=el;offline=!!snapshot;
  if(!root.dataset.bound){
    root.dataset.bound="1";root.addEventListener("click",act);root.addEventListener("input",controls);
    const params=new URLSearchParams(location.search);
    if(Object.hasOwn(screens,params.get("view"))&&(!offline||params.get("view")!=="leads"))data.tab=params.get("view");
    if(params.has("event"))data.selected=params.get("event");
    const t=params.get("topic");
    if(t)data.topic=t;
  }
  try{
    db=snapshot||await get("");
    if(offline)sample=snapshot.research;
    if(!Object.hasOwn(db.topics,data.topic))data.topic="price";
    const e=db.events.find(x=>x.id===data.selected);
    if(e&&eligible(e))data.cur=e.currency;
    if(!offline&&root.closest(".main-panel")?.classList.contains("hidden"))return;
    openTab();
  }catch{
    const b=document.createElement("button");b.type="button";b.textContent="案例库加载失败，点击重试";
    b.onclick=()=>mount(el,snapshot);root.replaceChildren(b);
  }
}
