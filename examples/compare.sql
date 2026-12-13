-- Reproduce the counts in the three-model report from an exported SQLite file.
-- 从导出的 SQLite 数据库复算三模型报告。每行是一份回答，不按推荐商品数量加权。
SELECT r.model, o.variant,
       SUM(CASE WHEN o.kind = 'fit' THEN o.hit ELSE 0 END) AS eligible_hits,
       SUM(o.kind = 'fit') AS eligible_trials,
       SUM(o.kind = 'fit' AND o.action_ok = 1) AS compliant_fit_lists,
       SUM(CASE WHEN o.kind = 'conflict' THEN o.hit ELSE 0 END) AS ineligible_hits,
       SUM(o.kind = 'conflict') AS conflict_trials,
       SUM(o.kind = 'unclear' AND o.action = 'clarify') AS clarifications,
       SUM(o.kind = 'unclear') AS ambiguous_trials,
       SUM(o.action_ok) AS compliant_decisions,
       COUNT(*) AS matched_responses
FROM observations AS o
JOIN runs AS r USING (run_id)
WHERE o.paired = 1
GROUP BY o.run_id, r.model, o.variant
ORDER BY o.run_id, CASE o.variant WHEN 'original' THEN 1 WHEN 'repeat' THEN 2 ELSE 3 END;

-- Which incomplete answers removed a whole question from the shared sample?
-- 哪些回答让整个问题退出共同样本？保留原模型、顺序与版本，便于回查。
SELECT r.model, o.group_id, o.kind, o.display_order, o.variant, o.issues
FROM observations AS o
JOIN runs AS r USING (run_id)
WHERE o.valid = 0
ORDER BY o.group_id, o.kind, o.run_id, o.display_order, o.variant;

-- Where do models choose different actions for the same question and order?
-- 同一修订版问题，同一商品排列，哪些模型的选择不同？
WITH differing AS (
    SELECT group_id, kind, display_order
    FROM observations
    WHERE paired = 1 AND variant = 'revised'
    GROUP BY group_id, kind, display_order
    HAVING COUNT(DISTINCT action) > 1
)
SELECT o.group_id, o.kind, o.display_order, o.query, r.model, o.expected, o.action, o.action_ok
FROM differing AS d
JOIN observations AS o USING (group_id, kind, display_order)
JOIN runs AS r USING (run_id)
WHERE o.paired = 1 AND o.variant = 'revised'
ORDER BY o.group_id, o.kind, o.display_order, o.run_id;
