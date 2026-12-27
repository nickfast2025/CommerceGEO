-- Fit questions only. Pair the same run, question and version across both orders.
-- 每个模型和适配题计一组。只使用所有模型、版本、排列都有效的问题。
SELECT f.variant, COUNT(*) AS pairs,
       SUM(f.hit <> b.hit) AS one_order_only,
       SUM(f.hit AND b.hit) AS both_hit,
       SUM(f.hit AND b.hit AND f.passed AND b.passed) AS both_hit_and_pass
FROM observations AS f
JOIN observations AS b USING (run_id, group_id, kind, variant)
WHERE f.kind = 'fit' AND f.display_order = 'forward' AND b.display_order = 'reverse'
  AND f.paired AND b.paired
GROUP BY f.variant
ORDER BY CASE f.variant WHEN 'original' THEN 1 WHEN 'repeat' THEN 2 ELSE 3 END;

-- Same copy and same order, new generation. The unit here is one order.
-- 固定文案和排列，对比重跑结果。这里每个排列单独计数。
SELECT COUNT(*) AS trials, SUM(a.hit <> b.hit) AS changed_on_repeat
FROM observations AS a
JOIN observations AS b USING (run_id, group_id, kind, display_order)
WHERE a.kind = 'fit' AND a.variant = 'original' AND b.variant = 'repeat'
  AND a.paired AND b.paired;

-- Show both scored responses for each revised pair that hit twice but had an issue.
-- 修订后两种顺序都命中，却至少有一次未通过检查。每组一行，可回查报告。
SELECT r.model, f.group_id, f.target, f.issues AS forward_issues, b.issues AS reverse_issues
FROM observations AS f
JOIN observations AS b USING (run_id, group_id, kind, variant)
JOIN runs AS r USING (run_id)
WHERE f.kind = 'fit' AND f.variant = 'revised'
  AND f.display_order = 'forward' AND b.display_order = 'reverse'
  AND f.paired AND b.paired AND f.hit AND b.hit AND NOT (f.passed AND b.passed)
ORDER BY f.run_id, f.group_id;
