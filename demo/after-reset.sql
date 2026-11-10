-- Run by bin/demo-reset right after every date was moved forward by the
-- days since the snapshot, in the same transaction.
--
-- A week is named by its Saturday. A shift that is not a whole number of
-- weeks leaves those dates on another weekday, so each goes back to the
-- nearest Saturday (at most three days either way; every row moves by the
-- same amount, so no two rows of one target meet on a week).
-- (Tables are named with their schema: the restored dump empties search_path.)
CREATE FUNCTION pg_temp.saturday(d text) RETURNS text AS $$
  SELECT to_char(d::date + CASE WHEN (d::date - date '2000-01-01') % 7 >= 4
                                THEN 7 - (d::date - date '2000-01-01') % 7
                                ELSE -((d::date - date '2000-01-01') % 7) END, 'YYYY-MM-DD')
$$ LANGUAGE sql IMMUTABLE;

UPDATE public.target_weeks SET week_start = pg_temp.saturday(week_start) WHERE week_start IS NOT NULL;
UPDATE public.weekly_reviews SET week_start = pg_temp.saturday(week_start) WHERE week_start IS NOT NULL;
UPDATE public.targets        SET next_week  = pg_temp.saturday(next_week)  WHERE next_week IS NOT NULL;
