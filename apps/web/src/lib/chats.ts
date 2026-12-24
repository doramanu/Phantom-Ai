import { api } from "@/lib/api";

export type Mode = "chat" | "documents" | "agent" | "research";
export type FirstQuestion = { text: string; mode: Mode };

const CHANGED = "phantom:chats";
const first = new Map<string, FirstQuestion>();

/** The list of chats in the menu loads again. */
export const chatsChanged = () => window.dispatchEvent(new Event(CHANGED));

export function onChatsChanged(load: () => void) {
  window.addEventListener(CHANGED, load);
  return () => window.removeEventListener(CHANGED, load);
}

/** Creates a chat for its first question, which the chat's own page then asks. So a
 *  chat that was only opened leaves nothing behind. Returns its id. */
export async function startChat(question: FirstQuestion): Promise<string> {
  const { id } = await api("/api/conversations", "POST");
  first.set(id, question);
  chatsChanged();
  return id;
}

/** The question a new chat was started with, once. */
export function takeFirstQuestion(id: string): FirstQuestion | undefined {
  const question = first.get(id);
  first.delete(id);
  return question;
}
