-- New Supabase projects (since May 2026) give the API's role no access to new tables.
-- Only the API's own key gets it; browsers never use these tables directly.
-- Older projects already have it, so running this there changes nothing.

grant usage on schema public to service_role;
grant select, insert, update, delete on all tables in schema public to service_role;

-- The same for tables that later migrations add.
alter default privileges in schema public
  grant select, insert, update, delete on tables to service_role;
