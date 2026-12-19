import type { ReactNode } from "react";
import { useAuth } from "../auth/AuthProvider";
import { AuthPage } from "../pages/AuthPage";

interface ProtectedRouteProps {
  children: ReactNode;
}

export function ProtectedRoute({ children }: ProtectedRouteProps) {
  const { session, loading, configurationError } = useAuth();

  if (loading) {
    return <main className="shell"><p role="status">Checking your sign-in...</p></main>;
  }

  if (configurationError) {
    return (
      <main className="shell">
        <h1>HelmetCheck setup needed</h1>
        <p role="alert">{configurationError}</p>
      </main>
    );
  }

  return session ? <>{children}</> : <AuthPage />;
}
