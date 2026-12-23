import { createClient } from "@supabase/supabase-js";

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
if (!supabaseUrl || !supabaseAnonKey) {
  throw new Error("Settings are missing. In apps/api, run: uv run python -m app.setup");
}

export const supabase = createClient(supabaseUrl, supabaseAnonKey);
