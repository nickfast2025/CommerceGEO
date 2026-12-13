-- 1. 补充一条商品事实之后，适配入选和冲突误推分别变了多少？
-- 在回答表聚合，避免一条回答因推荐多件商品而重复计数。
SELECT run_id, variant, kind, COUNT(*) AS observations,
       SUM(hit) AS target_hits, ROUND(100.0 * AVG(hit), 1) AS hit_pct
FROM observations
WHERE paired = 1 AND kind IN ('fit', 'conflict')
GROUP BY run_id, variant, kind
ORDER BY run_id, kind, CASE variant WHEN 'original' THEN 1 WHEN 'repeat' THEN 2 ELSE 3 END;

-- 2. 已报参数全对的回答里，有多少份决策仍然不合规？
SELECT run_id, kind, COUNT(*) AS answers_with_correct_facts,
       SUM(action_ok = 0) AS wrong_decisions
FROM observations
WHERE paired = 1 AND variant = 'revised' AND claimed > 0 AND claimed = correct
GROUP BY run_id, kind
ORDER BY run_id, kind;

-- 3. 推荐了哪些不符合需求的商品？规格来自题库真值，issues 是整份回答的核验记录。
SELECT o.run_id, o.group_id, o.kind, o.display_order, o.query,
       r.position, r.sku, r.price, r.ram_gb, r.stock, o.issues
FROM observations AS o
JOIN recommendations AS r USING (observation_id)
WHERE o.paired = 1 AND o.variant = 'revised'
  AND (r.eligible = 0 OR r.in_catalog = 0)
ORDER BY o.run_id, o.group_id, o.kind, o.display_order, r.position;

-- 4. 同一问题两次只换候选排列，目标商品是否仍然入选？
SELECT run_id, group_id, variant, SUM(hit) AS hits_in_two_orders
FROM observations
WHERE paired = 1 AND kind = 'fit'
GROUP BY run_id, group_id, variant
HAVING COUNT(*) = 2 AND SUM(hit) = 1
ORDER BY run_id, group_id, variant;
