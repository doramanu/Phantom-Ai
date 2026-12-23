import { supabase } from "@/lib/supabase";

/** Asks Phantom's API as the signed-in user. The error message can be shown. */
export async function api(path: string, method = "GET", body?: object) {
  const { data } = await supabase.auth.getSession();
  const send = {
    method,
    headers: {
      Authorization: `Bearer ${data.session?.access_token}`,
      ...(body && { "Content-Type": "application/json" }),
    },
    body: body && JSON.stringify(body),
  };
  let res: Response;
  try {
    res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}${path}`, send);
  } catch {
    throw new Error("Phantom's server can't be reached. Check that the API is running.");
  }
  const reply = await res.json().catch(() => null);
  if (res.ok) return reply;
  const detail = reply?.detail;
  throw new Error(typeof detail === "string" ? detail : "Something went wrong. Try again.");
}
