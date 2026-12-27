'use strict';
const $ = id => document.getElementById(id);
const paths = {
  download:'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4',
  upload:'M12 16V3m-5 5 5-5 5 5M4 16v4h16v-4',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM9 9a3 3 0 1 1 5 2.2c-1 .8-2 1-2 2.5m0 3.3h.01',
  edit:'M12 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7M17 3l4 4M10 18l-4 1 1-4L18 4a2 2 0 1 1 3 3Z',
  report:'M5 3h10l4 4v14H5ZM14 3v5h5M8 17v-3m4 3v-6m4 6v-4',
  lock:'M5 10h14v11H5ZM8 10V7a4 4 0 0 1 8 0v3m-4 5v2',
  scan:'M3 8V4h5m8 0h5v4m0 8v4h-5m-8 0H3v-4m4-4 3 3 7-7',
  close:'M6 6l12 12M6 18 18 6',
  warn:'M11 4 2 19q-.5 1 1 1h18q1.5 0 1-1L13 4q-1-2-2 0ZM12 9v4m0 3.5h.01',
  ok:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM7.5 12l3 3L17 9',
  link:'m10 14 4-4m-5 0 4-4a4.2 4.2 0 0 1 6 6l-3 3M15 14l-4 4a4.2 4.2 0 1 1-6-6l3-3',
  box:'M3 7l9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5m-9 5v10M8 4l9 5',
};
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('aria-hidden','true');
  const path = document.createElementNS(svg.namespaceURI,'path');
  path.setAttribute('d',paths[name]);
  svg.append(path);
  return svg;
}
document.querySelectorAll('[data-icon]').forEach(b => b.replaceWith(icon(b.dataset.icon)));
function node(tag,cls,...parts) {
  const n = document.createElement(tag);
  n.className = cls;
  n.append(...parts);
  return n;
}
const statusText = new Map(Object.entries({
  pass:'已检查项通过', block:'需要修正', review:'需要核实', catalog:'仅检查目录',
  eligible:'符合条件', excluded:'不符合', unverified:'待核实', unknown_sku:'目录外商品',
  duplicate:'重复推荐', recommend:'可推荐', clarify:'先追问买家', verify:'先核实资料',
  no_match:'当前目录无匹配', match:'一致', mismatch:'不一致', not_checked:'未提供'
}));
const names = new Map(Object.entries({
  price:'价格', stock:'有货', ram_gb:'内存 (GB)',weight_g:'重量 (g)',upgradeable:'内存可扩展',
  noise_cancelling:'主动降噪',playback_hours:'单次续航 (小时)', min_people:'最少人数',max_people:'最多人数',
  max_price:'价格上限', min_ram_gb:'最低内存 (GB)', max_weight_g:'最大重量 (g)',
  min_playback_hours:'最低续航 (小时)',people:'用餐人数',landing_seller:'落地店铺'
}));
const titles = new Map(Object.entries({
  missing_required:'补齐商品资料',constraint_failure:'排除不合格的规格',unknown_sku:'核对商品编号',
  duplicate:'删除重复推荐',clarify:'确认买家需求',mixed_variants:'分开不同配置',other_variant:'纠正规格对应关系',
  incorrect_claim:'修正推荐参数',unverified_claim:'核实推荐说法',wrong_landing:'修正默认选中的规格',
  price_mismatch:'核对详情页价格',unverified_price:'补充价格依据',action:'调整回答方式',
  offer_unverified:'补充店铺核对资料',offer_sold_out:'核实店铺缺货情况',
  offer_price_mismatch:'核对推荐价、页面价和店铺报价',offer_over_budget:'排除超预算的店铺报价'
}));
const offerStates = new Map(Object.entries({
  match:['pass','价格一致'],sold_out:['block','店铺缺货'],unverified:['review','报价待核实'],
  price_mismatch:['block','价格不一致'],over_budget:['block','超出预算']
}));
const nameOf = k => names.get(k) || k;
const display = x => x == null ? '未知' : x === true ? '是' : x === false ? '否' :
  typeof x === 'object' ? JSON.stringify(x) : String(x);
const state = k => statusText.get(k) || k;
const badge = (k, text=state(k)) => node('span','badge '+k,text);
const trace = (obj) => Object.entries(obj).map(([k,v])=>nameOf(k)+' '+display(v)).join(' · ');
const offerFields = ['offers','observed_at','source'];
const fields = ['requirements','products','answers','target',...offerFields];
const sample = {
  requirements:'300元以内，两个人吃饭用',
  products:'RC-12，价格 208 元，有货，适用 1-2 人\nRC-30，价格 269 元，有货，适用 2-4 人\nRC-20，价格 239 元，有货',
  answers:'推荐 RC-12，价格 208 元，落地 SKU RC-30，落地价 269 元\n推荐 RC-20，价格 239 元，落地 SKU RC-20，落地价 239 元'
};
let current, revision = 0, active = 'tips', dirty = false, sampleKey = 'rice';
let baseline = null, currency, pair, pairRevision = 0;
function value() {
  const data = Object.fromEntries(fields.map(k=>[k,$(k).value]));
  for (const k of offerFields) if (!data[k].trim()) delete data[k];
  return {...data, unclear:$('unclear').checked, currency};
}
function update(data,key) {
  currency = data.currency;
  if (!baseline) pair = null;
  for (const k of fields) $(k).value = data[k] || '';
  $('unclear').checked = Boolean(data.unclear);
  $('offerInfo').open = offerFields.some(k=>$(k).value.trim());
  $('extra').open = !!data.target;
  sampleKey = $('example').value = key;
  dirty = key === 'custom';
  active = baseline ? 'changes' : 'tips';
  reset('请确认资料后点击“检查推荐”。');
}
function reset(msg) {
  revision++;
  current = null;
  $('content').hidden = true;
  $('export').disabled = true;
  $('worklist').disabled = true;
  $('outputError').hidden = true;
  $('empty').hidden = false;
  $('empty').replaceChildren(icon('scan'),node('p','',msg));
  $('error').hidden = true;
  $('check').disabled = false;
}
function fail(error) {
  reset('修改左侧资料后可以重新检查。');
  $('error').textContent = error.message || '请确认本地服务仍在运行。';
  $('error').hidden = false;
}
async function request(url,body,binary=false) {
  const opts = body === undefined ? {} :
    {method:'POST',body,headers:{'X-CommerceGEO':'local'}};
  const response = await fetch(url,opts);
  if (binary && response.ok) return response.blob();
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || '无法读取资料，请检查格式。');
  return data;
}
function addPanel(parent, label, tag, lines, cls='') {
  const article = node('article',cls,node('div','line',node('strong','',label),tag));
  for (const t of lines.filter(Boolean)) article.append(node('p','',t));
  parent.append(article);
}
function tips(panel, result) {
  const tasks = [...result.report.suggestions];
  // Include non-card decisions, such as declining to recommend an eligible product.
  for (const row of result.report.results) {
    if (!row.action_matches && !row.cards.length) tasks.unshift({
      priority:'high',sku:row.model,kind:'action',
      zh:'本次回答为“'+state(row.action)+'”，按已知条件应为“'+state(result.report.expected)+'”。'
    });
  }
  if (!tasks.length) {
    const text = result.warnings.length ? '请先确认未识别的内容。' :
      result.report.expected === 'clarify' ? '先向买家确认尚不明确的条件。' :
      '已提供的资料中未发现需要修正的项目。';
    panel.append(node('p','hint',text));
  }
  for (const tip of tasks) {
    const product = node('span','identity',tip.sku);
    if (tip.position) product.append(node('small','', (tip.model === 'AI' ? '' : tip.model+' · ')+'第 '+tip.position+' 张'));
    const kind = tip.kind;
    const link = kind.startsWith('offer_') || ['wrong_landing','price_mismatch','unverified_price'].includes(kind);
    const tone = ['missing_required','unverified_claim','unverified_price','offer_unverified','clarify'].includes(kind)
      ? 'amber' : tip.priority === 'high' ? 'red' : 'slate';
    const title = node('div','tiptitle',node('span','stamp '+tone,icon(link?'link':'box')),
                       node('strong','',titles.get(kind)||'检查资料'),product);
    panel.append(node('article','tip',title,node('p','',tip.zh)));
  }
}
const stockText = stock => stock == null ? '库存待核实' : stock ? '有货' : '缺货';
function offerLines(link) {
  const shop = [nameOf('landing_seller')+' '+(link.seller || '未记录')];
  if (link.seller && link.offer_status!=='sold_out') shop.push(stockText(link.offer_stock));
  const status = offerStates.get(link.offer_status) || offerStates.get('unverified');
  const prices = [];
  if (link.quoted_price != null) prices.push('推荐价 '+display(link.quoted_price));
  prices.push(link.observed_price == null ? '未提供详情页价格' : '页面价 '+display(link.observed_price));
  prices.push('店铺报价 '+display(link.offer_price));
  return [node('span','offer',shop.join(' · '),badge(...status)),prices.join(' · ')];
}
function skuCards(panel,result) {
  for (const row of result.report.results) {
    const actions = {recommend:'展示推荐',clarify:'追问买家',verify:'核实规格',no_match:'无匹配'};
    const info = [actions[row.action],row.claimed ? '核实参数 '+row.correct+'/'+row.claimed : '未提供参数'];
    if (result.report.target) info.push(result.report.target+' 排名 '+(row.rank||'未入选'));
    panel.append(node('div','model',row.model+' · '+info.join(' · '), badge(row.verdict)));
    for (const c of row.cards) {
      const link = c.landing;
      const label = '#'+c.position+'  '+c.sku + (link?'   →   '+link.sku:'');
      const lines = [];
      if (c.problems.length) lines.push('推荐卡 · '+c.problems.map(state).join('、'));
      if (Object.keys(c.verified).length) lines.push('已核实 · '+trace(c.verified));
      if (c.claim_status === 'not_checked') lines.push('推荐卡未提供可核对的参数。');
      for (const i of c.fact_issues) {
        const fromShop = (link?.seller || result.report.checks[c.sku]?.by_seller) && ['price','stock'].includes(i.field);
        lines.push(nameOf(i.field)+' · 推荐值 '+display(i.claim)+(fromShop?'，店铺记录 ':'，目录值 ')+display(i.catalog));
      }
      const ev = c.variant_evidence;
      if (ev?.support) lines.push('不同配置 · '+Object.entries(ev.support).map(([k,v])=> nameOf(k)+' → '+v.join('、')).join('，'));
      if (ev?.matches) lines.push('参数对应 '+ev.matches.join('、'));
      if (link) {
        const eligibility = link.offer_status ? '' : '（'+state(link.status)+'）';
        lines.push('点开后 · '+link.sku+eligibility+(link.matches?'':'，默认规格不同'));
        if (link.seller || link.offer_status) lines.push(...offerLines(link));
        else lines.push(link.price_status==='not_checked' ? '未提供详情页价格。' :
          '页面价 '+display(link.observed_price)+' · 该款目录价 '+display(link.catalog_price)+' · '+state(link.price_status));
      } else lines.push(c.offer_unobserved ? '未记录默认 SKU 和店铺，无法核实页面价与该店库存。' :
        '未提供详情页默认 SKU，未检查跳转和页面价。');
      const check = !link ? badge('not_checked','未检查跳转') :
        link.matches ? badge('pass','SKU 一致') : badge('block','SKU 不同');
      addPanel(panel,label,check,lines);
    }
  }
}
function catalog(panel,result) {
  const map = result.report.checks;
  const offers = new Map();
  for (const offer of result.payload.offers || []) {
    if (!offers.has(offer.sku)) offers.set(offer.sku,[]);
    offers.get(offer.sku).push(offer);
  }
  for (const {sku, name, ...p} of result.payload.products) {
    const row = map[sku], lines=[];
    const facts = trace(Object.fromEntries(Object.entries(p).filter(([key])=>names.has(key))));
    if (facts) lines.push((row.by_seller ? '目录 · ' : '')+facts);
    for (const v of row.failures) lines.push(nameOf(v.field)+' '+display(v.actual)+'，要求 '+v.op+' '+display(v.required));
    if (row.missing.length) lines.push('缺少 '+row.missing.map(nameOf).join('、'));
    for (const {seller,price,stock} of offers.get(sku) || []) {
      const label = '店铺 '+seller+' · 报价 '+display(price)+' · '+stockText(stock);
      lines.push(node('span','offer',label,badge(row.by_seller[seller].status)));
    }
    addPanel(panel,sku+(name?' · '+name:''),badge(row.status),lines);
  }
}
function drawTable(panel, table, left, right, isRetest) {
  if (table.rows.length) {
    const body = node('tbody','');
    const heading = node('tr','',...['核对项',left,right].map(t=>node('th','',t)));
    for (const row of table.rows) {
      const label = node('th','',row.field);
      if (row.sku && isRetest) label.append(node('small','',row.sku));
      body.append(node('tr','',label,node('td','',row.before),
        node('td',isRetest && row.before!==row.after?'changed':'',row.after)));
    }
    panel.append(node('table','diff',node('thead','',heading),body));
  }
  for (const note of table.notes) panel.append(node('p','footnote',note));
}
function remember(before, count) {
  if (!before && !current && $('check').disabled) {
    reset('已移除对照，请点击“检查推荐”重新检查。');
  }
  baseline = before;
  $('baseline').hidden = !before;
  $('baselineInfo').textContent = before ? '对照已保留 · 修改前 '+count+' 款商品，本页有效' : '';
  if (!before && current) delete current.comparison;
}
function changes(panel,result) {
  if (baseline && result.comparison) {
    drawTable(panel,result.comparison,'修改前','本次',true);
    return;
  }
  const ready = !!baseline;
  const choices = node('div','choices');
  const box = node('div','how',
    node('h3','',ready ? '修改前的检查已保存' : '同一个买家需求，改完后有什么变化？'),
    node('p','',ready ? '更新商品资料，粘贴复测时实际收到的新回答，再点击「检查推荐」。也可直接导入第二份表格或报告。'
      : '先保存当前检查，再核对修改后的资料和新回答。请保持买家需求、候选顺序和价格口径一致。'),choices);
  panel.append(box);
  if (result.warnings.length) {
    choices.append(node('p','footnote','请先处理未识别的内容，再保存修改前的记录。'));
    return;
  }
  if (!ready) {
    const pin = node('button','btn accent','保存为修改前');
    pin.onclick = () => {
      remember(value(), result.payload.products.length);
      selectTab('changes');
    };
    choices.append(pin);
  }
  if (sampleKey === 'rice') {
    const tryFix = node('button','btn','试试修正示例');
    tryFix.onclick = () => {
      if (!ready) remember(value(),result.payload.products.length);
      // These are explicit synthetic observations. Never edit an imported catalog.
      update({...sample, products:sample.products+'，适用 1-3 人',
        answers:sample.answers.replace('RC-30，落地价 269','RC-12，落地价 208')},'custom');
      dirty=false;
      run(true);
    };
    choices.append(tryFix);
    box.append(node('p','footnote','虚构示例会把 RC-12 的链接改回 208 元款，并为 RC-20 补入经核实的 1–3 人范围。推荐顺序保持不变。'));
  }
}
function rivals(panel,result) {
  const skus = result.payload.products.map(p=>p.sku);
  if (skus.length < 2) {
    panel.append(node('p','hint','请在商品目录中提供两款或更多可比较的商品。'));
    return;
  }
  if (!pair || !pair.every(s=>skus.includes(s))) {
    const target = result.report.target || skus.find(s=>result.report.checks[s].missing.length) || skus[0];
    pair = [target, result.report.eligible.find(s=>s!==target) || skus.find(s=>s!==target)];
  }
  const selects = pair.map((sku,i)=>{
    const select=node('select','',...skus.map(s=>new Option(s,s)));
    select.value=sku;
    select.onchange=()=>{
      if (select.value===pair[1-i]) pair[1-i]=pair[i];
      pair[i]=select.value;
      selects[1-i].value=pair[1-i];
      comparePair();
    };
    return select;
  });
  const out = node('div','');
  out.setAttribute('aria-live','polite');
  panel.append(node('div','pair',node('label','','我的商品',selects[0]),node('label','','对照商品',selects[1])),out);
  async function comparePair() {
    const index=++pairRevision;
    delete result.rivals;
    out.textContent='正在对照两款商品…';
    try {
      const data=await request('/review',JSON.stringify({current:value(),pair}));
      if (index!==pairRevision || current!==result) return;
      result.rivals=data.rivals;
      out.replaceChildren();
      drawTable(out,data.rivals,pair[0],pair[1],false);
    } catch(e) {
      if (index===pairRevision) out.textContent=e.message;
    }
  }
  comparePair();
}
function selectTab(key) {
  if (!current) return;
  active = key;
  for (const button of $('tabs').children) button.setAttribute('aria-pressed',button.dataset.tab===key);
  const part = document.createDocumentFragment();
  ({tips,cards:skuCards,catalog,changes,rivals})[key](part,current);
  $('detail').replaceChildren(part);
  $('detail').scrollTop = 0;
}
function show(result) {
  current = result;
  const {report,verdict,warnings,payload} = result;
  $('empty').hidden = true;
  $('content').hidden = false;
  $('export').disabled = false;
  $('worklist').disabled = false;
  const cards = report.results.flatMap(r=>r.cards);
  const links = cards.filter(c=>c.landing);
  const wrong = links.filter(c=>!c.landing.matches).length;
  const missing = Object.values(report.checks).filter(c=>c.missing.length ||
    Object.values(c.by_seller || {}).some(store=>store.missing.length)).length;
  let headline = state(verdict);
  if (wrong) headline += ' · '+wrong+' 张卡跳到了其他规格';
  else if (verdict==='catalog') headline += ' · '+ state(report.expected);
  const info = ['需有货',trace(payload.constraints)].filter(Boolean);
  if (result.currency) info.push(result.currency);
  if (payload.needs_clarification) info.push('需追问');
  if (cards.length) info.push('已核对默认规格 '+links.length+'/'+cards.length);
  const banner = $('verdict');
  banner.className = verdict;
  banner.replaceChildren(icon(verdict==='catalog'?'box':verdict==='pass'?'ok':'warn'),
    node('div','',node('strong','',headline),node('p','','检查条件 · '+info.join(' · '))));
  const warn = $('warnings');
  warn.hidden = !warnings.length;
  warn.replaceChildren(node('strong','','部分内容未参与检查，请核实'));
  for (const warning of warnings) warn.append(node('p','',warning));
  const stats = [[report.eligible.length+' / '+payload.products.length,'符合条件的商品'],
                 [String(missing),'缺资料的商品'],
                 [links.length ? (links.length-wrong)+' / '+links.length : '—',links.length ? '跳转 SKU 一致' : '跳转未检查']];
  $('stats').replaceChildren(...stats.map(([n,t])=>node('div','stat',node('strong','',n),node('span','',t))));
  $('tabs').querySelector('[data-tab="cards"]').disabled = !report.results.length;
  if (active==='cards' && !report.results.length) active='catalog';
  selectTab(active);
  $('raw').querySelector('pre').textContent = JSON.stringify(payload,null,2);
  $('raw').open = false;
}
async function run(scroll=false) {
  reset('正在核对每张推荐卡…');
  const id = revision;
  $('check').disabled = true;
  try {
    const result = await request('/review',JSON.stringify({current:value(),baseline}));
    if (id !== revision) return;
    show(result);
    if (scroll && matchMedia('(max-width: 850px)').matches) $('results').scrollIntoView({behavior:'smooth'});
  } catch (e) {
    if (id===revision) fail(e);
  } finally {
    if (id===revision) $('check').disabled = false;
  }
}
function replaceOK() {
  return !dirty || !fields.some(k=>$(k).value.trim()) || confirm('将替换当前输入，是否继续？');
}
async function loadDemo(key) {
  if (key==='custom') {
    if (!replaceOK()) { $('example').value = sampleKey; return; }
    update({},'custom'); $('requirements').focus(); return;
  }
  if (!replaceOK()) { $('example').value = sampleKey; return; }
  const id = ++revision;
  try {
    const data = key==='rice' ? sample : await request('/sample/'+key);
    if (id!==revision) return;
    remember(null);
    update(data,key);
    await run();
  } catch(e) { if (id===revision) fail(e); }
}
async function loadFile(file) {
  if (!file || !replaceOK()) return;
  const id = ++revision;
  try {
    if (file.size > 5*1024*1024) throw new Error('文件不能超过 5 MB。');
    const kind = file.name.split('.').pop().toLowerCase();
    if (!['xlsx','json','csv','tsv'].includes(kind)) throw new Error('请导入 .xlsx、.csv、.tsv 或 .json 文件。');
    const data = await request('/import/'+kind,file);
    if (id!==revision) return;
    if (dirty && !data.answers && !data.requirements && kind !== 'json') {
      data.requirements = $('requirements').value;
      data.unclear = $('unclear').checked;
      data.currency ??= currency;
    }
    update(data,'custom');
    await run();
  } catch(e) { if (id===revision) fail(e); }
}
$('form').oninput = () => {
  dirty=true; sampleKey = $('example').value='custom';
  reset('资料已更新，点击“检查推荐”查看新结果。');
};
$('form').onsubmit = e => {e.preventDefault();run(true);};
$('form').onkeydown = e => { if ((e.ctrlKey||e.metaKey) && e.key==='Enter') {e.preventDefault();$('form').requestSubmit();} };
$('example').onchange = e=>loadDemo(e.target.value);
$('clear').onclick=()=>loadDemo('custom');
$('help').onclick=()=>$('guide').showModal();
$('close').onclick=()=>$('guide').close();
$('import').onclick=()=>$('file').click();
$('file').onchange=e=>{ loadFile(e.target.files[0]); e.target.value=''; };
document.ondragover=e=>{if (e.dataTransfer.types.includes('Files')) {e.preventDefault();$('drop').hidden=false;}};
document.ondragleave=e=>{if (!e.relatedTarget) $('drop').hidden=true;};
document.ondrop=e=>{e.preventDefault();$('drop').hidden=true;loadFile(e.dataTransfer.files[0]);};
for (const button of $('tabs').children) button.onclick=()=>selectTab(button.dataset.tab);
$('unpin').onclick=()=>{
  remember(null);
  if (current) selectTab('changes');
};
function download(blob, name) {
  const url=URL.createObjectURL(blob);
  const a=document.createElement('a');
  a.download=name; a.href=url; a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
$('export').onclick=()=>{
  if (current) download(new Blob([JSON.stringify(current,null,2)],{type:'application/json'}),'CommerceGEO-report.json');
};
$('worklist').onclick=async()=>{
  if (!current) return;
  const id = revision;
  $('worklist').disabled=true;
  $('outputError').hidden=true;
  try {
    const chosen=current.rivals ? [current.rivals.target,current.rivals.rival] : null;
    const blob=await request('/rectification.xlsx', JSON.stringify({current:value(),baseline,pair:chosen}), true);
    if (revision===id) download(blob,'CommerceGEO-actions.xlsx');
  } catch(e) {
    if (id===revision) {
      $('outputError').textContent='无法生成整改清单。'+e.message;
      $('outputError').hidden=false;
    }
  } finally {
    if (id===revision) $('worklist').disabled=false;
  }
};
loadDemo('rice');
