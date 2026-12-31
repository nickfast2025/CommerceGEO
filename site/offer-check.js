'use strict';
const columns = ['sku','seller','price','pageSku','pageSeller','pagePrice','stock'];

// Compare integer minor units. Blank and invalid values can never establish agreement.
function money(raw,currency) {
  if (!raw) return null;
  if (!/^\d{1,11}([.,]\d{1,2})?$/.test(raw) || (currency === 'JPY' && /[.,]/.test(raw))) return -1;
  const [whole, cents=''] = raw.split(/[.,]/);
  return Number(whole)*100 + Number(cents.padEnd(2,'0')) || -1;
}

function inspect(input, currency, budget) {
  const seen = new Set();
  const limit = money(budget,currency);
  const cards = input.map((row,index) => {
    const data = Object.fromEntries(columns.map((key,i)=>[key,row[i].trim()]));
    const failures = [], needs = [], missing = [];
    const quoted = money(data.price,currency), observed = money(data.pagePrice,currency);
    for (const [key,dest,error] of [['sku','pageSku','skuDiff'],['seller','pageSeller','sellerDiff']]) {
      if (data[key] && data[dest] && data[key] !== data[dest]) failures.push(error);
      if (!data[key] || !data[dest]) missing.push(key);
    }
    if ([limit,quoted,observed].includes(-1)) needs.push('badMoney');
    if (quoted === null || observed === null) missing.push('price');
    if (quoted > 0 && observed > 0 && quoted !== observed) failures.push('priceDiff');
    if (limit > 0 && (quoted > limit || observed > limit)) failures.push('over');
    if (data.stock === '0') failures.push('soldOut');
    if (data.stock !== '1' && data.stock !== '0') missing.push('stock');
    const pair = JSON.stringify([data.sku,data.seller]);
    if (data.sku && data.seller && seen.has(pair)) needs.push('repeat');
    seen.add(pair);
    const verdict = failures.length ? 'block' : needs.length || missing.length ? 'review' : 'pass';
    return {position:index+1,data,verdict,failures,needs,missing};
  });
  const counts = {pass:0,review:0,block:0};
  for (const c of cards) counts[c.verdict]++;
  return {type:'offer-check/1',currency,budget:budget||null,counts,
          verdict:counts.block ? 'block' : counts.review ? 'review' : 'pass',cards};
}

if (typeof module !== 'undefined' && module.exports) module.exports = {inspect, money};
