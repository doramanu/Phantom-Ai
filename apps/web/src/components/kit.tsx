"use client";

import { ChevronRight, Upload } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import Orb from "@/components/Orb";
import { cn } from "@/lib/utils";

/* The parts every page is made of. */

const round =
  "inline-flex h-10 shrink-0 items-center justify-center gap-2 rounded-full px-5 text-sm font-medium transition-[opacity,background-color] disabled:cursor-default disabled:opacity-40";
export const button = {
  main: `${round} bg-primary text-primary-foreground not-disabled:hover:opacity-85`,
  soft: `${round} border border-input bg-secondary/40 not-disabled:hover:bg-secondary`,
  danger: `${round} bg-wrong text-background not-disabled:hover:opacity-85`,
  text: "text-sm text-muted-foreground underline decoration-input underline-offset-4 not-disabled:hover:text-foreground not-disabled:hover:decoration-current disabled:opacity-40",
};
/** 16px on phones: with smaller text, iPhones zoom in when it is touched. */
export const input =
  "h-11 w-full min-w-0 rounded-xl border border-input bg-background/60 px-3.5 text-base font-normal placeholder:text-muted-foreground/80 disabled:opacity-40 sm:text-sm";
export const subtitle = "text-xl font-semibold tracking-tight";
export const many = (n: number, one: string, more = `${one}s`) =>
  `${n.toLocaleString("en")} ${n === 1 ? one : more}`;

const DAY = { day: "numeric", month: "short", year: "numeric" } as const;
const TIME = { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" } as const;
export const day = (time: string) => new Date(time).toLocaleDateString("en", DAY);
export const moment = (time: string) => new Date(time).toLocaleString("en", TIME);

/** The title says what was found, not only where you are. */
export function Page({
  title,
  intro,
  back,
  action,
  children,
}: {
  title: string;
  intro?: React.ReactNode;
  back?: { href: string; label: string };
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div className="mx-auto max-w-6xl px-5 pt-8 pb-24 sm:px-8 md:pt-14">
      <header className="mb-10 flex flex-wrap items-end justify-between gap-x-10 gap-y-6 md:mb-14">
        <div className="min-w-0 max-w-3xl space-y-3">
          {back && (
            <p className="pb-2">
              <Link href={back.href} className={button.text}>
                {back.label}
              </Link>
            </p>
          )}
          <h1 className="text-[32px] leading-[1.1] font-semibold tracking-[-0.035em] text-balance break-words sm:text-[44px]">
            {title}
          </h1>
          {intro && (
            <div className="max-w-2xl text-[17px] leading-relaxed text-muted-foreground">{intro}</div>
          )}
        </div>
        {action}
      </header>
      {children}
    </div>
  );
}

export function Loading({ children = "One moment..." }: { children?: string }) {
  return (
    <p className="flex items-center gap-3 text-muted-foreground">
      <Orb className="breathing size-4" /> {children}
    </p>
  );
}

/** Details that most people can skip. */
export function Fold({
  title,
  open,
  className,
  children,
}: {
  title: string;
  open?: boolean;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <details open={open} className={cn("group/fold", className)}>
      <summary className="flex w-fit items-center gap-1.5 rounded-md text-sm text-muted-foreground hover:text-foreground">
        <ChevronRight
          className="size-4 transition-transform group-open/fold:rotate-90"
          strokeWidth={1.75}
          aria-hidden
        />
        {title}
      </summary>
      <div className="mt-3">{children}</div>
    </details>
  );
}

/** Something went wrong (red), or something to know first (amber). */
export function Notice({
  children,
  kind = "wrong",
}: {
  children: React.ReactNode;
  kind?: "wrong" | "unsure";
}) {
  if (!children) return null;
  const wrong = kind === "wrong";
  return (
    <p
      role={wrong ? "alert" : undefined}
      className={cn(
        "rounded-2xl px-4 py-3 text-sm break-words",
        wrong ? "bg-wrong-soft text-wrong" : "bg-unsure-soft text-unsure"
      )}
    >
      {children}
    </p>
  );
}

export function Field({
  label,
  className,
  children,
}: {
  label: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <label className={cn("block min-w-0 space-y-1.5 text-sm font-medium", className)}>
      <span className="block">{label}</span>
      {children}
    </label>
  );
}

/** One of a few views. */
export function Tabs<T extends string>({
  label,
  options,
  value,
  choose,
}: {
  label: string;
  options: { value: T; label: string; count?: number }[];
  value: T;
  choose: (value: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="-mx-1 flex gap-1 overflow-x-auto px-1 py-1">
      {options.map((o) => (
        <button
          key={o.value}
          onClick={() => choose(o.value)}
          aria-pressed={value === o.value}
          className={cn(
            "h-9 shrink-0 rounded-full px-4 text-sm",
            value === o.value
              ? "bg-secondary font-medium"
              : "text-muted-foreground hover:text-foreground"
          )}
        >
          {o.label}
          {!!o.count && <span className="ml-1.5 text-muted-foreground">{o.count}</span>}
        </button>
      ))}
    </div>
  );
}

/** A place to drop a guide, or to choose one. */
export function DropFile({
  title,
  busy,
  choose,
}: {
  title: string;
  busy: boolean;
  choose: (file: File) => void;
}) {
  const [over, setOver] = useState(false);
  const take = (files: FileList | null) => {
    setOver(false);
    if (files?.[0] && !busy) choose(files[0]);
  };
  return (
    <label
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        take(e.dataTransfer.files);
      }}
      className={cn(
        "flex cursor-pointer flex-col items-center gap-1 rounded-2xl border border-dashed border-input px-5 py-8 text-center text-sm hover:bg-secondary/40 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring",
        over && "border-foreground bg-secondary/60"
      )}
    >
      <input
        type="file"
        accept=".pdf,.docx,.txt,.md,.mdx,.rst"
        disabled={busy}
        onChange={(e) => {
          take(e.target.files);
          e.target.value = ""; // the same file can be chosen again
        }}
        className="sr-only"
      />
      {busy ? (
        <Orb className="breathing mb-2 size-6" />
      ) : (
        <Upload className="mb-2 size-6 text-muted-foreground" strokeWidth={1.5} aria-hidden />
      )}
      <span className="font-medium">{busy ? "Uploading..." : title}</span>
      <span className="text-muted-foreground">PDF, DOCX, TXT, MD or RST, up to 10 MB</span>
    </label>
  );
}

type Question = { title: string; text?: React.ReactNode; yes: string; danger?: boolean };

function ConfirmDialog({ title, text, yes, danger, answer }: Question & { answer: (yes: boolean) => void }) {
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (!box.current?.open) box.current?.showModal();
  }, []);
  return (
    <dialog
      ref={box}
      aria-labelledby="question"
      onCancel={(e) => {
        e.preventDefault();
        answer(false);
      }}
      onClick={(e) => e.target === box.current && answer(false)}
      className="pane m-auto w-[min(92vw,28rem)] p-0 text-foreground shadow-2xl backdrop:bg-black/60 backdrop:backdrop-blur-sm"
    >
      <div className="space-y-4 p-6 sm:p-7">
        <h2 id="question" className={cn(subtitle, "break-words")}>
          {title}
        </h2>
        {text && <div className="space-y-2 text-sm leading-relaxed break-words text-muted-foreground">{text}</div>}
        <div className="flex flex-wrap justify-end gap-2 pt-2">
          <button onClick={() => answer(false)} className={button.soft}>
            Cancel
          </button>
          <button onClick={() => answer(true)} className={danger ? button.danger : button.main}>
            {yes}
          </button>
        </div>
      </div>
    </dialog>
  );
}

/** Asks before something that cannot be taken back: `if (await ask({...})) ...`. */
export function useConfirm() {
  const [asked, setAsked] = useState<(Question & { answer: (yes: boolean) => void }) | null>(null);
  const ask = useCallback(
    (question: Question) =>
      new Promise<boolean>((resolve) =>
        setAsked({
          ...question,
          answer: (yes) => {
            setAsked(null);
            resolve(yes);
          },
        })
      ),
    []
  );
  return { ask, dialog: asked && <ConfirmDialog {...asked} /> };
}
