"use client";

import {
  Activity,
  BookOpen,
  Brain,
  ClipboardList,
  Gauge,
  House,
  LogOut,
  Menu,
  MessageSquare,
  Mic,
  Plus,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import Orb from "@/components/Orb";

type Conversation = { id: string; title: string };

const GROUPS = [
  [
    { href: "/", label: "Home", icon: House },
    { href: "/documents", label: "Guides", icon: BookOpen },
    { href: "/report", label: "Report", icon: ClipboardList },
    { href: "/voice", label: "Ask Phantom", icon: Mic },
  ],
  [
    { href: "/chat", label: "Chat", icon: MessageSquare },
    { href: "/memory", label: "Memory", icon: Brain },
    { href: "/usage", label: "Usage", icon: Gauge },
    { href: "/traces", label: "Traces", icon: Activity },
  ],
];
const row = "flex w-full items-center gap-3 rounded-xl px-3 py-2 text-sm";

function Conversations({ activeId }: { activeId?: string }) {
  const [list, setList] = useState<Conversation[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();

  const load = useCallback(
    () =>
      api("/api/conversations")
        .then(setList)
        .catch((e) => setError(e.message)),
    []
  );
  useEffect(() => {
    // Deferred so state is never set synchronously inside the effect body.
    const timer = setTimeout(load, 0);
    return () => clearTimeout(timer);
  }, [load]);

  const start = async () => {
    try {
      const conversation = await api("/api/conversations", "POST");
      await load();
      router.push(`/chat/${conversation.id}`);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="flex min-h-0 flex-col gap-1 border-t pt-3">
      <button onClick={start} className={cn(row, "font-medium")}>
        <Plus className="size-4" aria-hidden /> New chat
      </button>
      {error && <p className="px-3 text-xs text-wrong">{error}</p>}
      <ul className="min-h-0 overflow-y-auto">
        {list?.map((c) => (
          <li key={c.id}>
            <Link
              href={`/chat/${c.id}`}
              aria-current={activeId === c.id ? "page" : undefined}
              className={cn(
                "block truncate rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:text-foreground",
                activeId === c.id && "bg-sidebar-accent text-foreground"
              )}
            >
              {c.title}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The menu: a column on wide screens, a bar with a button on phones. */
export default function Sidebar() {
  const path = usePathname();
  const params = useParams();
  const { user, signOut } = useAuth();
  // The menu belongs to the page it was opened on, so a new page closes it.
  const [openOn, setOpenOn] = useState<string | null>(null);
  const open = openOn === path;
  const isHere = (href: string) =>
    href === "/" ? path === "/" : path === href || path.startsWith(`${href}/`);

  return (
    <aside className="flex shrink-0 flex-col border-b bg-sidebar md:h-dvh md:w-64 md:border-r md:border-b-0">
      <div className="flex items-center justify-between px-4 py-3 md:px-5 md:pt-6 md:pb-4">
        <Link href="/" className="flex items-center gap-2.5 text-[17px] font-semibold tracking-tight">
          <Orb className="size-5" /> Phantom
        </Link>
        <button
          onClick={() => setOpenOn(open ? null : path)}
          aria-expanded={open}
          aria-controls="menu"
          className="flex items-center gap-2 rounded-md px-2 py-1 text-sm md:hidden"
        >
          {open ? <X className="size-4" aria-hidden /> : <Menu className="size-4" aria-hidden />}
          Menu
        </button>
      </div>
      <div
        id="menu"
        className={cn(
          "min-h-0 flex-1 flex-col gap-3 px-2 pb-3 md:flex",
          open ? "flex max-h-[80dvh]" : "hidden"
        )}
      >
        <nav aria-label="Pages" className="space-y-3">
          {GROUPS.map((links, i) => (
            <ul key={i} className={cn("space-y-0.5", i > 0 && "border-t pt-3")}>
              {links.map(({ href, label, icon: Icon }) => (
                <li key={href}>
                  <Link
                    href={href}
                    aria-current={isHere(href) ? "page" : undefined}
                    className={cn(
                      row,
                      "hover:bg-sidebar-accent/60",
                      isHere(href) && "bg-sidebar-accent font-medium hover:bg-sidebar-accent"
                    )}
                  >
                    <Icon className="size-[18px] text-muted-foreground" strokeWidth={1.75} aria-hidden />
                    {label}
                  </Link>
                </li>
              ))}
            </ul>
          ))}
        </nav>
        {isHere("/chat") && (
          <Conversations activeId={params?.conversationId as string | undefined} />
        )}
        <div className="mt-auto flex items-center gap-2 border-t pt-3 pl-3">
          <span className="min-w-0 flex-1 truncate text-sm text-muted-foreground">
            {user?.email}
          </span>
          <button
            onClick={signOut}
            aria-label="Sign out"
            title="Sign out"
            className="rounded-lg p-2 text-muted-foreground hover:bg-sidebar-accent hover:text-foreground"
          >
            <LogOut className="size-4" aria-hidden />
          </button>
        </div>
      </div>
    </aside>
  );
}
