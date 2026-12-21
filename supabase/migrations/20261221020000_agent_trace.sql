-- Phase 6: the agent's step-by-step trace is stored with the assistant message
-- so history can show how an answer was produced.
alter table public.messages add column if not exists trace jsonb;
