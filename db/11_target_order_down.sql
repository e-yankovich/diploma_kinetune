-- =====================================================================
-- Kinetune — undo of 11_target_order.sql (downgrade of migration 0010)
-- The order of the target muscles is lost; BR11 has the text of 0007 and 0008 again.
-- =====================================================================

SET search_path TO kinetune;

ALTER TABLE exercise_muscle DROP COLUMN target_order;  -- with its constraints

UPDATE rule SET description =
    'Candidate. A candidate shares at least one main (target) muscle with the original and is its direct neighbour in the graphs: '
    'a member of one of its families or a direct regression (a progression edge from the candidate to the original); no chains. '
    'A progression of the original (a harder version) is never offered, even if it is also a variation. '
    'It is not an exercise already in the plan (the other side of its own left/right pair excepted) and not the candidate of a place above; '
    'for an item with one side, or a left/right pair, it is asymmetric. '
    'It takes the same place in the same phase and keeps BR1–BR8 for any set of the coach''s decisions on it and on the places above; '
    'it satisfies every factor of the place and adds no factor that the original does not trigger. '
    'Search is a cascade; on each step first a same-level variation (a family member with no progression edge in either direction), then a regression. '
    'Discomfort in a body part: (1) no load on its joints, (2) a lower load on its joints, (3) any regression. '
    'Low energy or poor sleep: balance exercise: (1) a variation without balance, (2) a regression without balance, (3) any regression; '
    'high-difficulty exercise: (1) a regression. With several factors, step N meets step N of every factor. '
    'Inside a step: a lower load on the reported body parts, the original''s own family before other families, the same starting pose, '
    'the same mode, more shared main muscles, fewer repetition changes, then the name. '
    'The candidate keeps the repetitions of the original (an odd number becomes the next even one if the candidate alternates sides); if the plan then leaves the target by more than 5 minutes, only the candidate''s '
    'repetitions change, one at a time (two at a time if the candidate alternates sides) toward the target, at least 1 per side (both sides of a pair together). '
    'If no step finds a candidate, a warning with general advice is shown (fewer repetitions, smaller amplitude, slower pace).'
 WHERE id = 11;
