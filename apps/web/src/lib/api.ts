import { isAuthRetryableFetchError } from "@supabase/supabase-js";
import { supabase } from "@/lib/supabase";

/** Sends a request as the signed-in user. Every error message can be shown. */
export async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const { data, error } = await supabase.auth.getSession();
  // The login has to be renewed every hour. If that fails without internet, it is still good.
  if (error && isAuthRetryableFetchError(error)) {
    throw new Error("Your login could not be renewed. Check the internet connection and try again.");
  }
  let res: Response;
  try {
    res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}${path}`, {
      ...init,
      headers: { ...init.headers, Authorization: `Bearer ${data.session?.access_token}` },
    });
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new Error("Phantom's server did not answer. Check that the API is running.");
  }
  if (res.ok) return res;
  if (res.status === 401) throw new Error("You were signed out. Sign in again.");
  const detail = (await res.json().catch(() => null))?.detail;
  throw new Error(typeof detail === "string" ? detail : "Something went wrong. Try again.");
}

/** Asks Phantom's API and returns its answer (null if there is none). */
export async function api(path: string, method = "GET", body?: object | FormData) {
  const form = body instanceof FormData;
  const res = await send(path, {
    method,
    headers: body && !form ? { "Content-Type": "application/json" } : undefined,
    body: form ? body : body && JSON.stringify(body),
  });
  return res.json().catch(() => null);
}
