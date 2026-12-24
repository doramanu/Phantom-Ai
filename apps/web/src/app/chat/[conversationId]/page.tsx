"use client";

import { useParams } from "next/navigation";
import Chat from "../Chat";

export default function ChatPage() {
  const { conversationId } = useParams<{ conversationId: string }>();
  return <Chat conversationId={conversationId} />;
}
