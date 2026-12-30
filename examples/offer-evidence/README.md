# Can a shopper buy the offer they saw?

[日本語](#日本語) · [中文](#中文) · [Try six stock cases](https://nickfast2025.github.io/CommerceGEO/evidence/stock.html#en) · [Try eleven seller cases](https://nickfast2025.github.io/CommerceGEO/evidence/seller.html#en)

Two synthetic experiments hold the apparent price constant while changing what a buyer can actually select. Neither experiment places an order, tests a live merchant, or measures AI traffic.

## Which variant has stock?

A rice cooker comes in two visible variants. RC-A costs JPY 2,200 including tax. RC-B costs JPY 1,100. Change only the stock and compare the full [recorded Product JSON-LD](stock.json).

| In stock | Product-level minimum | Availability | Cheapest visible option in stock |
| --- | ---: | --- | ---: |
| RC-A | 1,100 | InStock | 2,200 |
| RC-B | 1,100 | InStock | 1,100 |
| Both | 1,100 | InStock | 1,100 |
| Neither | 1,100 | OutOfStock | None |

The entire JSON-LD is identical in the first three cases. A shopping assistant needs a price and stock observation for the **same variant** before it can promise the lower price. Two further controls cover equal prices and a hidden variant. A product-level price range can be valid even when it cannot answer this question.

### Reproduce the six PHP cases

The [harness](stock.php) calls EC-CUBE 4.4's [ProductStructuredDataService](https://github.com/EC-CUBE/ec-cube/blob/4e32201fa8c762369d45a967f4c55f7f21c2f67a/src/Eccube/Service/ProductStructuredDataService.php#L165-L221) and [product aggregation code](https://github.com/EC-CUBE/ec-cube/blob/4e32201fa8c762369d45a967f4c55f7f21c2f67a/src/Eccube/Entity/Product.php#L83-L153) on in-memory product classes. The entities, tax-inclusive price getters, visibility checks, stock calculation and JSON-LD generator run from the six original files in the [pinned manifest](source.json). The harness supplies the tax-inclusive inputs and substitutes collection, image URL and event wiring. It calculates the minimum available price separately from the visible rows. No database, store theme, plugins or checkout are involved.

With PHP 8.3 (tested on 8.3.6), run from the CommerceGEO repository root. Use an EC-CUBE source checkout with LF line endings. No Composer install is needed. The harness checks file digests before loading the six files.

```sh
git clone --filter=blob:none --no-checkout https://github.com/EC-CUBE/ec-cube.git runs/ec-cube
git -C runs/ec-cube -c core.autocrlf=false checkout --detach 4e32201fa8c762369d45a967f4c55f7f21c2f67a
php -n examples/offer-evidence/stock.php runs/ec-cube > runs/stock.json
diff -u examples/offer-evidence/stock.json runs/stock.json
```

## Did the selected seller survive the click?

[Eleven cases](sellers.json) use the [existing checker](../../skills/commercegeo/scripts/audit.py) for SKU, stock and price, then apply an **experimental** seller preference in [a separate script](../../scripts/seller_replay.py). The released checker does not receive the original seller selection. These fixtures are independent of UCP conformance. They explore [the catalog attribution question](https://github.com/Universal-Commerce-Protocol/ucp/issues/1011#issuecomment-8220306965).

| Local keys | Independent mapping in the fixture | Buyer chose A | Any seller allowed |
| --- | --- | --- | --- |
| s1 → s1 | A → B | Block | Pass |
| s1 → s9 | A → A | Pass | Pass |
| s1 → s1 | A → unknown | Review | Pass |

These three examples keep RC-12 in stock at CNY 208. Local keys are scoped to individual snapshots for this experiment. A fixture maps them to independent merchant identities. We do not assume an actual marketplace reuses keys. An explicit variant reference takes precedence over the default. An unresolved override cannot inherit that default. Each snapshot can supply a verifiable local offer without establishing continuity across snapshots.

Each expected array records the baseline, A-only and any-seller verdicts in that order. A separate in-stock offer keeps the SKU itself eligible in the unknown-stock control. Of seven baseline passes, requiring A preserves two, flags three seller changes and leaves two unresolved. The other four examples cover a price change, a sold-out offer, a different SKU and unknown stock. The sample is deliberately constructed and cannot estimate error prevalence.

```sh
python -B -X utf8 -m scripts.seller_replay
python -B -X utf8 -m unittest discover -s tests -p test_offer_evidence.py
```

## 日本語

[在庫を入れ替えて試す](https://nickfast2025.github.io/CommerceGEO/evidence/stock.html#ja) · [販売店を照合する](https://nickfast2025.github.io/CommerceGEO/evidence/seller.html#ja)

税込1,100円の RC-B と税込2,200円の RC-A で、片方だけに在庫がある状態を入れ替えました。EC-CUBE 4.4 が生成する商品全体の JSON-LD は同じでも、購入できる最低価格は1,100円と2,200円に分かれました。価格と在庫は同じ規格の行で照合する必要があります。

上の PHP 再現手順では、架空の規格を使って商品データの生成処理を実行します。実店舗の表示や決済は検証していません。別の販売店の実験では、同じ商品・価格でも、購入者が販売店を指定したかどうかで判定が変わります。

## 中文

[切换库存](https://nickfast2025.github.io/CommerceGEO/evidence/stock.html#zh) · [切换指定店铺](https://nickfast2025.github.io/CommerceGEO/evidence/seller.html#zh)

同一商品的两个规格互换库存，EC-CUBE 输出的整段商品结构化数据相同，最低有货价却相差 1,100 日元。要判断某个报价能否买到，需在同一规格上核对价格和库存。第二个实验保持同款同价，增加买家指定的店铺，检验跨页面的商家身份。两组均为模拟场景，未测试真实订单。指定店铺规则独立于正式评分。
