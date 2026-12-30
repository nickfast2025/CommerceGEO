# When a store change breaks a discount

[Try the ten baskets](https://nickfast2025.github.io/CommerceGEO/?lang=en#basket) · [中文演示](https://nickfast2025.github.io/CommerceGEO/?lang=zh#basket) · [中文说明](#中文说明)

A shopper plans to buy **both** items. The cooker stays at store A for ¥208. Only the second link changes, from B to C. The two pages show the same SKU, price and availability for that item. A and B participate in one promotion. Only qualifying spend counts toward its inclusive threshold. In B01–B09, C is outside the promotion. In B10 its participation is unknown.

All 20 snapshots passed the existing [card checks](../skills/commercegeo/scripts/audit.py). The [basket check](../scripts/basket_replay.py) adds the prices of the selected items and applies one discount where justified. All ten original baskets fit their budgets. After the switch, six exceeded the limit, three still fit and one needed verification.

| Case | Budget (¥) | Spend ≥ (¥) | Save (¥) | A + B (¥) | A + C (¥) | After / 换店后 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| B01 | 300 | 300 | 20 | 290 | 310 | Block · 超 10 元 |
| B02 | 280 | 300 | 20 | 280 | 300 | Block · 超 20 元 |
| B03 | 300 | 300 | 10 | 290.01 | 300.01 | Block · 超 1 分 |
| B04 | 300 | 320 | 30 | 300 | 330 | Block · 超 30 元 |
| B05 | 245 | 249 | 10 | 240 | 250 | Block · 超 5 元 |
| B06 | 299 | 299 | 1 | 298.99 | 299.99 | Block · 超 0.99 元 |
| B07 | 300 | 300 | 20 | 280 | 300 | Pass · 刚好用完预算 |
| B08 | 300 | 250 | 10 | 270 | 280 | Pass · 剩 20 元 |
| B09 | 300 | 208 | 20 | 290 | 290 | Pass · A 店单独达标 |
| B10 | 300 | 300 | 20 | 290 | 290 or 310 | Review · C 店资格待核实 |

## Replay locally

From the source checkout, use Python 3.11+ and the standard library.

~~~sh
python -B -X utf8 -m scripts.basket_replay
python -B -X utf8 -m unittest tests.test_basket_replay -v
~~~

Edit a copy of the [fixture](../examples/baskets.json) to explore other budgets. Inputs use yuan. Output money fields use integer fen. The [tests](../tests/test_basket_replay.py) specify expected totals separately. B02 and B07 share the same purchase and promotion. Only the budget changes. B01 and B10 differ only in what is known about C.

These are synthetic price calculations, with one unit of each item, no extra fees and no stacking. No checkout or payment was observed. They measure behavior in selected cases and cannot estimate how often shoppers encounter the problem. The experiment runs from source and in the Pages demo. The v0.3.0 workbench still treats a recommendation list as alternatives.

## 中文说明

每组都买两件，A 店的电饭煲 208 元不变，第二件从 B 店换到 C 店。两款商品的型号、单价和库存都正确。A、B 两店参加同一活动，C 店前九组不参加，最后一组资格未知。计算时只把参加活动的金额计入门槛，达到门槛后减一次。

看 **B01**。电饭煲和碗碟套装合计 310 元，满 300 减 20，原本只需 290 元。换到 C 店后只有 208 元能计入活动，预计要付 310 元，比预算多 10 元。

再看 **B07**。优惠同样失效，但总价恰好等于预算，仍然合格。**B09** 中 A 店单独就能达到门槛。**B10** 缺少 C 店的活动资格，预计总价可能是 290 元或 310 元，先核实再推荐。

上表是 10 组虚构清单的模拟结果，分别有 6 组超预算、3 组合格、1 组待核实。每款一件，不含运费、额外收费或叠加优惠。没有下单或付款。运行上面的命令可以复测，输入单位为元，输出金额单位为分。整单实验可在源码和在线演示中使用，已发布的 v0.3.0 检查台仍按备选商品逐项判断。
