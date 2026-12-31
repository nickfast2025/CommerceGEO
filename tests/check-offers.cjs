'use strict';
const assert = require('node:assert/strict');
const {inspect, money} = require('../site/offer-check.js');

const ok = ['X-02','A','208','X-02','A','208.00','1'];
function row(patch) {
  return Object.assign(ok.slice(),patch);
}
function test(patch,expected,budget='208') {
  const result=inspect([row(patch)],'CNY',budget);
  assert.equal(result.verdict,expected);
  assert.equal(result.counts[expected],1);
  return result.cards[0];
}
test({},'pass');
test({2:'208,00'},'pass');
test({2:'208.005'},'review');
test({2:'0'},'review');
test({2:'2e2'},'review');
test({},'pass','');
test({},'review','NaN');
test({3:'x-02'},'block');
test({4:'B'},'block');
test({5:'207.99'},'block');
test({6:'0'},'block');
test({6:'?'},'review');
for(let i=0;i<7;i++) test({[i]:''},'review');
assert.deepEqual(test({4:'B',5:'229',6:'?'},'block','300').failures,['sellerDiff','priceDiff']);
assert.deepEqual(test({},'block','207.99').failures,['over']);
assert.equal(money('1.01','JPY'),-1);
assert.equal(money('1,000','USD'),-1);
assert.equal(money('1.05','USD'),105);
assert.equal(money('000.01','USD'),1);
assert.equal(money('100000000000','USD'),-1);
assert.equal(inspect([ok,ok],'CNY','').verdict,'review');
const list=inspect([ok,row({0:'Y',3:'Y',6:'?'}),row({0:'Z',3:'Z',6:'0'})],'CNY','');
assert.equal(list.verdict,'block');
assert.deepEqual(list.counts,{pass:1,review:1,block:1});
