'use strict';
const $ = id => document.getElementById(id);
const copy = JSON.parse($('translations').textContent);
const rice = JSON.parse($('rice').textContent);
const languages = {en:'en',zh:'zh-CN',ja:'ja',pt:'pt-BR'};
const requested = new URLSearchParams(location.search).get('lang');
let lang = Object.hasOwn(languages, requested) ? requested : 'en';
const t = key => copy[key][lang];
const el = (tag,text,cls) => {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  if (cls) n.className = cls;
  return n;
};
const langLink = () => 'index.html?lang=' + (lang === 'zh' ? 'zh' : 'en');
const blank = ['','','','','','','?'];
const examples = [['RC-12','A','208','RC-12','B','229','1'],['RC-20','A','269','RC-20','A','269','?']];
const labels = {sku:'SKU',seller:'shop',price:'price',stock:'stock'};
let rows, demo, report, sampleBudget;

function download(name, data) {
  const blob = new Blob([JSON.stringify(data,null,2)+'\n'], {type:'application/json'});
  const a = el('a');
  a.href = URL.createObjectURL(blob);
  a.download = name + '.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}


function results() {
  report = {...inspect(rows,$('currency').value,$('budget').value.trim()),example:demo};
  const {cards,counts,verdict} = report;
  $('mini').textContent = (demo ? t('example') : t('custom'))+' · '+t({pass:'passed',block:'blocked',review:'pending'}[verdict]);
  const band = el('div',undefined,'band '+verdict);
  band.append(el('small',(demo ? t('example') : t('custom'))+'  ·  '+report.currency),
              el('h2',t({pass:'passed',block:'blocked',review:'pending'}[verdict]),'sign'),
              el('small',['block','review','pass'].map(k=>t(k)+' '+counts[k]).join('   /   ')));
  $('summary').replaceChildren(band);
  $('list').replaceChildren();
  for (const c of cards) {
    const box = el('div',undefined,'check');
    const head = el('div',undefined,'row');
    head.append(el('strong','#'+c.position+'   '+(c.data.sku || '—')),el('span',t(c.verdict),'tag '+c.verdict));
    const line = keys => keys.map(k=>c.data[k]||'—').join(' · ');
    box.append(head,el('small',line(columns.slice(0,3))+' → '+line(columns.slice(3,6))));
    for (const k of [...c.failures,...c.needs]) box.append(el('p',t(k)));
    if (c.missing.length) box.append(el('p',t('missing')+' · '+c.missing.map(k=>k==='sku'?'SKU':t(labels[k])).join(' / ')));
    $('list').append(box);
  }
}

function edit() { demo = false; results(); }

function draw() {
  $('cards').replaceChildren();
  rows.forEach((row,i) => {
    const panel = el('article',undefined,'panel');
    const head = el('div',undefined,'row');
    head.append(el('h2',t('card')+' '+(i+1)));
    if (rows.length > 1) {
      const del = el('button',t('remove'));
      del.setAttribute('aria-label',t('remove')+' '+(i+1));
      del.onclick = () => { rows.splice(i,1); demo=false; draw(); };
      head.append(del);
    }
    panel.append(head);
    for (const [offset,key] of [[0,'ai'],[3,'page']]) {
      const group = el('div',undefined,'fields');
      const grid = el('div',undefined,'grid');
      group.append(el('h3',t(key)),grid);
      for (let j=0;j<3;j++) {
        const field = el('label',j===0?'SKU':t(j===1?'shop':'price'));
        const input = el('input');
        input.id = columns[j+offset]+i;
        input.autocomplete='off';
        input.spellcheck=false;
        if (j===2) input.inputMode='decimal';
        input.value=row[j+offset];
        input.oninput = () => {row[j+offset]=input.value;edit();};
        field.append(input);
        grid.append(field);
      }
      panel.append(group);
    }
    const stock = el('label',t('stock'),'stock');
    const select = el('select');
    select.id='stock'+i;
    for (const [v,key] of [['?','unknown'],['1','available'],['0','sold']]) select.add(new Option(t(key),v));
    select.value=row[6];
    select.onchange = () => {row[6]=select.value;edit();};
    stock.append(select);
    panel.append(stock);
    $('cards').append(panel);
  });
  $('add').disabled = rows.length>=50;
  results();
}

function reset(sample) {
  demo=sample;
  sampleBudget=sample;
  rows=sample ? examples.map(r=>r.slice()) : [blank.slice()];
  $('budget').value=sample?'300':'';
  if (sample) $('currency').value='CNY';
  $('paste').value='';
  $('message').textContent='';
  $('bulk').open=false;
  draw();
}
$('reset').onclick=()=>reset(true);
$('clear').onclick=()=>{reset(false);$('sku0').focus();};
$('add').onclick=()=>{rows.push(blank.slice());demo=false;draw();$('sku'+(rows.length-1)).focus();};
$('budget').oninput=()=>{sampleBudget=false;edit();};
$('currency').onchange=edit;
$('export').onclick=()=>download('commercegeo-offers',report);
$('show').onclick=()=>{results();$('list').scrollTop=0;$('result').focus();};
$('jump').onclick=$('show').onclick;
$('import').onclick=()=>{
  const lines = $('paste').value.replace(/\r\n?/g,'\n').replace(/\n+$/,'').split('\n');
  const next = lines.map(line=>line.split('\t').map(v=>v.trim()));
  if (next.length>50 || next.some(r=>r.length!==7 || !['1','0','?',''].includes(r[6]) || !r.some(Boolean))) {
    $('message').textContent=t('invalid');
    return;
  }
  for(const r of next) if (!r[6]) r[6]='?';
  if (sampleBudget) $('budget').value='';
  sampleBudget=false;
  rows=next;
  demo=false;
  $('paste').value='';
  $('message').textContent='';
  $('bulk').open=false;
  draw();
};

let index = 0;
const sheets = new Map();
const answers = () => sheets.get(lang);
function quiz() {
  if (!sheets.has(lang)) sheets.set(lang,{});
  const row = rice.cases[index], product = rice.products.find(p=>p.sku===row.sku);
  const picked = answers()[row.id], total = rice.cases.length;
  const done = Object.keys(answers()).length;
  const right = rice.cases.filter(r=>answers()[r.id]===r.expected).length;
  $('counter').textContent=row.id+'  /  '+total;
  $('score').textContent=done ? t('score')+'  '+right+' / '+done : '';
  $('fill').style.width=(100*done/total)+'%';
  $('question').textContent=row.query[lang];
  $('model').textContent=product.sku;
  $('source').href=product.source;
  $('facts').replaceChildren();
  for (const [k,v] of [['capacity',product.raw_rice_cups],['power',product.power_w+' W'],['people',t('unknown')]]) {
    const field=el('div',undefined,'fact row');
    field.append(el('span',t(k)),el('strong',v));
    $('facts').append(field);
  }
  for (const btn of document.querySelectorAll('[data-answer]')) {
    btn.disabled=!!picked;
    btn.setAttribute('aria-pressed',String(btn.dataset.answer===picked));
  }
  const proof=$('proof');
  proof.hidden=!picked;
  proof.replaceChildren();
  if (picked) {
    proof.append(el('strong',t(picked===row.expected?'right':'wrong')+' · '+t(row.expected)));
    for (const failure of row.evidence.failures) {
      const name=t(failure.field==='power_w'?'power':'capacity');
      proof.append(el('p',name+' ('+failure.op+' '+failure.required+') · '+failure.actual));
    }
    if (row.evidence.missing.length) proof.append(el('p',t('needs')));
    if (row.expected==='pass') proof.append(el('p',t('fits')));
  }
  $('prev').disabled=index===0;
  const last=index===total-1;
  $('next').disabled=last && (done===total || (done===total-1 && !picked));
  $('next').textContent=t(last?(done===total?'done':'finish'):'next');
  $('sheet').disabled=done!==total;
}
for (const btn of document.querySelectorAll('[data-answer]')) {
  btn.onclick=()=>{answers()[rice.cases[index].id]=btn.dataset.answer;quiz();};
}
$('prev').onclick=()=>{index--;quiz();};
$('next').onclick=()=>{
  const next=index+1<rice.cases.length ? index+1 : rice.cases.findIndex(r=>!answers()[r.id]);
  if (next<0) return;
  index=next;
  quiz();
};
$('restart').onclick=()=>{index=0;sheets.delete(lang);quiz();};
$('sheet').onclick=()=>download('rice-'+lang,{version:rice.version,language:lang,answers:answers()});

function view() {
  const test=location.hash==='#quiz';
  $('audit').hidden=test;
  $('quiz').hidden=!test;
  $('quizTab').setAttribute('aria-pressed',String(test));
  $('auditTab').setAttribute('aria-pressed',String(!test));
  document.title='CommerceGEO · '+t(test?'quiz':'audit');
}
function translate() {
  document.documentElement.lang=languages[lang];
  $('lang').value=lang;
  $('home').href=langLink();
  for(const n of document.querySelectorAll('[data-i]')) n.textContent=t(n.dataset.i);
  $('message').textContent='';
  view();
  quiz();
  draw();
}
$('lang').onchange=()=>{
  lang=$('lang').value;
  index=0;
  try {history.replaceState(null,'','?lang='+lang+location.hash);} catch {}
  translate();
};
$('quizTab').onclick=()=>{location.hash='quiz';};
$('auditTab').onclick=()=>{location.hash='audit';};
window.addEventListener('hashchange',view);
reset(true);
translate();
