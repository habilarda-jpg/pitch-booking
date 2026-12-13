import { useAuth } from "../../controllers/useAuth";
import { MIN_PASSWORD_LENGTH, useLoginForm } from "../../controllers/useLoginForm";
import { Alert, Spinner } from "../components/Feedback";

interface LoginPageProps {
  expired: boolean;
  next: string;
  onSignedIn: () => void;
}

const DEMO_OWNERS = ["kadikoy.owner@example.com", "besiktas.owner@example.com"];

export function LoginPage({ expired, next, onSignedIn }: LoginPageProps) {
  const auth = useAuth();
  const form = useLoginForm(onSignedIn);
  const dev = auth.mode === "dev";
  const signingUp = form.mode === "signUp";
  const title = signingUp ? "Create your account" : "Sign in";

  return (
    <div className="auth">
      <section className="auth__intro" aria-labelledby="auth-intro-title">
        <p className="eyebrow">Your account</p>
        <h1 id="auth-intro-title" className="auth__title">
          {next === "#/my-pitches" ? "Run your pitch." : "Hold the hour."}
          <br />
          Pay in minutes.
        </h1>
        <ul className="auth__points">
          <li>Your reservations follow you to any device.</li>
          <li>Pitch owners register pitches and set their prices.</li>
          <li>Only you can see, pay or cancel your bookings.</li>
        </ul>
      </section>

      <section className="panel auth__card" aria-labelledby="auth-title">
        <h2 className="panel__title" id="auth-title">
          {title}
        </h2>

        {expired && (
          <Alert kind="warning" title="Please sign in again">
            Your session ended, so we couldn't finish that request. Nothing was lost.
          </Alert>
        )}

        {form.confirmationSentTo && (
          <Alert kind="success" title="Check your inbox">
            We sent a confirmation link to <strong>{form.confirmationSentTo}</strong>. Open it, then sign in here.
          </Alert>
        )}

        {dev && (
          <Alert kind="info" title="Development login">
            <p>
              Supabase is not configured, so no password is needed: enter any e-mail address and you are signed in as
              that user. This mode is refused when the server runs with <span className="mono">APP_ENV=production</span>.
            </p>
            <p>
              Demo pitch owners: {DEMO_OWNERS.map((email, i) => (
                <span key={email}>
                  {i > 0 && " and "}
                  <button type="button" className="link-btn" onClick={() => form.setEmail(email)}>
                    {email}
                  </button>
                </span>
              ))}
              .
            </p>
          </Alert>
        )}

        <form className="stack" onSubmit={form.submit}>
          <div className="field">
            <label htmlFor="auth-email">E-mail</label>
            <input
              id="auth-email"
              type="email"
              required
              autoComplete="email"
              placeholder="you@example.com"
              value={form.email}
              onChange={(e) => form.setEmail(e.target.value)}
            />
          </div>

          {!dev && (
            <div className="field">
              <label htmlFor="auth-password">Password</label>
              <input
                id="auth-password"
                type="password"
                required
                minLength={signingUp ? MIN_PASSWORD_LENGTH : undefined}
                autoComplete={signingUp ? "new-password" : "current-password"}
                value={form.password}
                onChange={(e) => form.setPassword(e.target.value)}
                aria-describedby={signingUp ? "auth-password-hint" : undefined}
              />
              {signingUp && (
                <p className="hint" id="auth-password-hint">
                  At least {MIN_PASSWORD_LENGTH} characters.
                </p>
              )}
            </div>
          )}

          {form.error && (
            <Alert kind="error" title={signingUp ? "Sign-up failed" : "Sign-in failed"}>
              {form.error}
            </Alert>
          )}

          <button type="submit" className="btn btn--primary btn--block btn--large" disabled={form.submitting}>
            {form.submitting ? (
              <>
                <Spinner /> {signingUp ? "Creating account…" : "Signing in…"}
              </>
            ) : signingUp ? (
              "Create account"
            ) : (
              "Sign in"
            )}
          </button>
        </form>

        {!dev && (
          <p className="auth__switch">
            {signingUp ? "Already have an account?" : "New to PitchBooking?"}{" "}
            <button type="button" className="link-btn" onClick={() => form.switchMode(signingUp ? "signIn" : "signUp")}>
              {signingUp ? "Sign in" : "Create an account"}
            </button>
          </p>
        )}
      </section>
    </div>
  );
}
