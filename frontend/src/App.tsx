import { AuthProvider, useAuth } from "./auth/AuthProvider";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { AssessmentPage } from "./pages/AssessmentPage";

function AuthenticatedShell() {
  const { session, signOut } = useAuth();
  if (!session) return null;
  return <AssessmentPage accessToken={session.access_token} onSignOut={signOut} />;
}

export function App() {
  return (
    <AuthProvider>
      <ProtectedRoute>
        <AuthenticatedShell />
      </ProtectedRoute>
    </AuthProvider>
  );
}
