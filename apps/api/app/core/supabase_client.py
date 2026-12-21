from supabase import Client, create_client

from app.core.config import settings

# Uses the service_role key -- this bypasses RLS entirely, which is safe
# ONLY because every route using this client already verified the user's
# identity via our own JWT check (get_current_user) before calling any
# of these functions. Never expose this key to the frontend.
supabase_admin: Client = create_client(
    settings.SUPABASE_URL,
    settings.SUPABASE_SERVICE_ROLE_KEY,
)
