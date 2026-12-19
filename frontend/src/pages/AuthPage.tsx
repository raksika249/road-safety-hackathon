import { useState, type FormEvent } from "react";
import { useAuth } from "../auth/AuthProvider";

export function AuthPage() {
  const { signIn, signUp } = useAuth();
  const [mode, setMode] = useState<"signIn" | "signUp">("signIn");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    setSubmitting(true);
    try {
      if (mode === "signIn") {
        await signIn(email, password);
      } else {
        const confirmationRequired = await signUp(email, password);
        if (confirmationRequired) {
          setMessage("Account created. Check your email to confirm before signing in.");
        }
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="shell">
      <section className="card" aria-labelledby="auth-title">
        <p className="eyebrow">Road safety, evidence first</p>
        <h1 id="auth-title">HelmetCheck</h1>
        <p>Sign in or create an account to continue.</p>
        <form onSubmit={handleSubmit}>
          <label htmlFor="email">Email</label>
          <input
            autoComplete="email"
            id="email"
            onChange={(event) => setEmail(event.target.value)}
            required
            type="email"
            value={email}
          />
          <label htmlFor="password">Password</label>
          <input
            autoComplete={mode === "signIn" ? "current-password" : "new-password"}
            id="password"
            minLength={6}
            onChange={(event) => setPassword(event.target.value)}
            required
            type="password"
            value={password}
          />
          <button disabled={submitting} type="submit">
            {submitting ? "Please wait..." : mode === "signIn" ? "Sign in" : "Create account"}
          </button>
        </form>
        {error && <p role="alert">{error}</p>}
        {message && <p role="status">{message}</p>}
        <button
          className="text-button"
          onClick={() => {
            setMode(mode === "signIn" ? "signUp" : "signIn");
            setError(null);
            setMessage(null);
          }}
          type="button"
        >
          {mode === "signIn" ? "Need an account? Sign up" : "Already registered? Sign in"}
        </button>
      </section>
    </main>
  );
}
