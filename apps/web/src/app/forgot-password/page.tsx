"use client";

import Link from "next/link";
import { useState } from "react";
import { AuthPage, Field, Problem, Submit, authLink } from "@/components/AuthForm";
import { supabase } from "@/lib/supabase";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    const { error } = await supabase.auth.resetPasswordForEmail(email, {
      redirectTo: `${window.location.origin}/new-password`,
    });
    setBusy(false);
    if (error) setError(error.message);
    else setSent(true);
  };

  if (sent) {
    return (
      <AuthPage
        title="Look in your inbox"
        // It must not tell strangers who has an account.
        intro={`If there is an account for ${email}, an email with a link is on its way. Open the link in this browser. It can take a few minutes, and it may be in the spam folder.`}
      >
        <button onClick={() => setSent(false)} className={`self-start text-sm ${authLink}`}>
          Try another address
        </button>
      </AuthPage>
    );
  }
  return (
    <AuthPage
      title="Forgot your password?"
      intro="Type the email address of your account. You get a link to choose a new password."
    >
      <form onSubmit={send} className="space-y-4">
        <Problem>{error}</Problem>
        <Field
          label="Email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <Submit busy={busy}>Send the link</Submit>
      </form>
      <Link href="/login" className={`self-start text-sm ${authLink}`}>
        Back to sign in
      </Link>
    </AuthPage>
  );
}
