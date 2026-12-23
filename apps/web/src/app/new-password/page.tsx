"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AuthPage, Field, Problem, Submit, authLink } from "@/components/AuthForm";
import { useAuth } from "@/context/AuthContext";
import { supabase } from "@/lib/supabase";

/** Where the link in the email leads. The link itself signs the user in. */
export default function NewPasswordPage() {
  const { user, loading } = useAuth();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    const { error } = await supabase.auth.updateUser({ password });
    setBusy(false);
    if (error) setError(error.message);
    else router.push("/");
  };

  if (loading) return <main className="p-8 text-muted-foreground">Loading...</main>;
  if (!user) {
    return (
      <AuthPage
        title="This link does not work any more"
        intro="A link works once, and only for a short time."
      >
        <Link href="/forgot-password" className={`self-start text-sm ${authLink}`}>
          Get a new link
        </Link>
      </AuthPage>
    );
  }
  return (
    <AuthPage title="Choose a new password" intro={`For ${user.email}.`}>
      <form onSubmit={save} className="space-y-4">
        <Problem>{error}</Problem>
        <Field
          label="New password (at least 6 characters)"
          type="password"
          autoComplete="new-password"
          minLength={6}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <Submit busy={busy}>Save password</Submit>
      </form>
    </AuthPage>
  );
}
