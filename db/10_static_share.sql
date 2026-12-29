-- =====================================================================
-- Kinetune — static share of the main part (migration 0009; decided 29 Dec 2026)
-- BR5: at most 65 % instead of 40 % (expert decision of the author, a
-- practising coach, after the trial class). Only the rule texts change.
-- =====================================================================

SET search_path TO kinetune;

UPDATE rule SET description = replace(description, 'no more than 40%', 'no more than 65%'),
                explanation = replace(explanation, '(limit 40%)', '(limit 65%)')
 WHERE id = 5;
