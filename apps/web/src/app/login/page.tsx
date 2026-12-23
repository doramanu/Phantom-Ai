"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AuthPage, Field, Problem, Submit, authLink } from "@/components/AuthForm";
import { supabase } from "@/lib/supabase";

function LoginForm() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();
  const registered = useSearchParams().has("registered");

  const signIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    setBusy(false);
    if (error) setError(error.message);
    else router.push("/");
  };

  return (
    <AuthPage
      title="Sign in"
      intro={
        registered
          ? "Your account is created. If you got an email with a link, open it first."
          : undefined
      }
    >
      <form onSubmit={signIn} className="space-y-4">
        <Problem>{error}</Problem>
        <Field
          label="Email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <Field
          label="Password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <Submit busy={busy}>Sign in</Submit>
      </form>
      <div className="space-y-2 text-sm">
        <p>
          <Link href="/forgot-password" className={authLink}>
            Forgot password?
          </Link>
        </p>
        <p className="text-muted-foreground">
          No account yet?{" "}
          <Link href="/register" className={authLink}>
            Create one
          </Link>
        </p>
      </div>
    </AuthPage>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
