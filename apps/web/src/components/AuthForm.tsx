import Link from "next/link";
import LivingOrb from "@/components/LivingOrb";
import Orb from "@/components/Orb";

/** The frame that all pages around signing in share. */
export function AuthPage({
  title,
  intro,
  children,
}: {
  title: string;
  intro?: string;
  children: React.ReactNode;
}) {
  return (
    <main className="afterglow flex min-h-dvh flex-col px-5 py-6 sm:px-8">
      <Link href="/" className="flex items-center gap-2.5 self-start text-[17px] font-semibold tracking-tight">
        <Orb className="size-5" /> Phantom
      </Link>
      <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center gap-7 pb-16">
        <header className="space-y-2">
          <LivingOrb className="-ml-6 w-32" />
          <h1 className="text-4xl font-semibold tracking-[-0.035em]">{title}</h1>
          {intro && <p className="text-muted-foreground">{intro}</p>}
        </header>
        {children}
      </div>
    </main>
  );
}

export function Field({
  label,
  ...input
}: { label: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="block text-sm font-medium">
      <span>{label}</span>
      <input
        {...input}
        required
        className="mt-2 block w-full rounded-2xl border border-input bg-card px-4 py-3 text-base font-normal"
      />
    </label>
  );
}

export function Submit({ busy, children }: { busy: boolean; children: string }) {
  return (
    <button
      disabled={busy}
      className="w-full rounded-full bg-primary px-5 py-3 font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50"
    >
      {busy ? "One moment..." : children}
    </button>
  );
}

export function Problem({ children }: { children: string | null }) {
  if (!children) return null;
  return (
    <p role="alert" className="rounded-xl bg-wrong-soft px-4 py-3 text-sm text-wrong">
      {children}
    </p>
  );
}

export const authLink = "font-medium underline decoration-input underline-offset-4 hover:decoration-current";
