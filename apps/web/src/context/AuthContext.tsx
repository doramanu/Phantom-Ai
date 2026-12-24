"use client";

import { useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import type { User } from "@supabase/supabase-js";
import { supabase } from "@/lib/supabase";

type AuthContextType = {
  user: User | null;
  loading: boolean;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextType>({
  user: null,
  loading: true,
  signOut: async () => {},
});

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  useEffect(() => {
    // Supabase reports the same user again each time the tab is opened. Pages load their
    // data when `user` changes, so the same person must stay the same object.
    const update = (next: User | null) =>
      setUser((now) => (now?.id === next?.id ? now : next));

    supabase.auth
      .getSession()
      .then(({ data }) => update(data.session?.user ?? null))
      .catch(() => update(null))
      .finally(() => setLoading(false));

    const { data: listener } = supabase.auth.onAuthStateChange(
      (event, session) => {
        update(session?.user ?? null);
        // Supabase may send people to another page if this one is not on its list.
        if (event === "PASSWORD_RECOVERY") router.replace("/new-password");
      }
    );

    return () => listener.subscription.unsubscribe();
  }, [router]);

  const signOut = async () => {
    await supabase.auth.signOut();
  };

  return (
    <AuthContext.Provider value={{ user, loading, signOut }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
