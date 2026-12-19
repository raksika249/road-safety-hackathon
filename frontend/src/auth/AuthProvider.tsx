import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import type { Session, SupabaseClient } from "@supabase/supabase-js";
import { getSupabaseClient } from "./supabase";

interface AuthContextValue {
  session: Session | null;
  loading: boolean;
  configurationError: string | null;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string) => Promise<boolean>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

interface AuthProviderProps {
  children: ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);
  const [configurationError, setConfigurationError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    let supabase: SupabaseClient;
    try {
      supabase = getSupabaseClient();
    } catch (error) {
      setConfigurationError(
        error instanceof Error ? error.message : "Supabase configuration is invalid.",
      );
      setLoading(false);
      return () => {
        active = false;
      };
    }

    const { data } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      if (active) {
        setSession(nextSession);
        setLoading(false);
      }
    });

    void supabase.auth
      .getSession()
      .then(({ data: result, error }) => {
        if (!active) return;
        if (error) {
          setConfigurationError("Unable to restore the current sign-in session.");
        } else {
          setSession(result.session);
        }
        setLoading(false);
      })
      .catch(() => {
        if (active) {
          setConfigurationError("Unable to restore the current sign-in session.");
          setLoading(false);
        }
      });

    return () => {
      active = false;
      data.subscription.unsubscribe();
    };
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      loading,
      configurationError,
      async signIn(email, password) {
        const { error } = await getSupabaseClient().auth.signInWithPassword({
          email,
          password,
        });
        if (error) throw error;
      },
      async signUp(email, password) {
        const { data, error } = await getSupabaseClient().auth.signUp({ email, password });
        if (error) throw error;
        return data.session === null;
      },
      async signOut() {
        const { error } = await getSupabaseClient().auth.signOut();
        if (error) throw error;
      },
    }),
    [session, loading, configurationError],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within AuthProvider.");
  }
  return context;
}
