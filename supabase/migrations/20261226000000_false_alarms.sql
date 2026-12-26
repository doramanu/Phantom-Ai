-- The user can say that an alarm was false. It is kept, so this can be undone, and so it
-- can be counted later how often Phantom was wrong.
-- Run in the Supabase SQL editor (or `supabase db push`). Changes no data.

alter table public.guide_check_results
  add column if not exists dismissed_at timestamptz;
