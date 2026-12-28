-- =====================================================================
-- Kinetune — undo of 10_static_share.sql (downgrade of migration 0009)
-- BR5: at most 40 % again.
-- =====================================================================

SET search_path TO kinetune;

UPDATE rule SET description = replace(description, 'no more than 65%', 'no more than 40%'),
                explanation = replace(explanation, '(limit 65%)', '(limit 40%)')
 WHERE id = 5;
