import { send } from "@/lib/api";

/** Calls the documents API as the signed-in user. Throws with a readable message. */
export async function call(path: string, init: RequestInit = {}) {
  const res = await send(`/api/documents/${path}`, init);
  return res.json().catch(() => null);
}
