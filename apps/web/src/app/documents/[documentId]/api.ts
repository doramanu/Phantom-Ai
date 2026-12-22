import { supabase } from "@/lib/supabase";

const API = process.env.NEXT_PUBLIC_API_URL;

/** Calls the documents API as the signed-in user. Throws with a readable message. */
export async function call(path: string, init: RequestInit = {}) {
  const { data } = await supabase.auth.getSession();
  const res = await fetch(`${API}/api/documents/${path}`, {
    ...init,
    headers: {
      ...init.headers,
      Authorization: `Bearer ${data.session?.access_token}`,
    },
  });
  const body = await res.json().catch(() => null);
  if (res.ok) return body;
  const detail = body?.detail;
  throw new Error(typeof detail === "string" ? detail : "Something went wrong.");
}
