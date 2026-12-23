import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { Button, ErrorNote, Field, Input } from "@/components/ui";
import { useAuth } from "@/lib/auth";

export default function LoginPage() {
  const { signIn, staff, mode } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [email, setEmail] = useState(mode === "dev" ? "coach@gymgate.dev" : "");
  const [password, setPassword] = useState(mode === "dev" ? "gymgate123" : "");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  if (staff) return <Navigate to="/" replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn(email.trim(), password);
      nav((loc.state as { from?: string } | null)?.from ?? "/", { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-dvh place-items-center px-5">
      <div className="w-full max-w-sm">
        <div className="mb-10">
          <div className="flex gap-1.5" aria-hidden>
            {["bg-plate-red", "bg-plate-blue", "bg-plate-yellow", "bg-plate-green"].map((c, i) => (
              <span key={c} className={`${c} rounded-full`} style={{ width: 14 + i * 4, height: 44 - i * 6, alignSelf: "center" }} />
            ))}
          </div>
          <h1 className="mt-5 text-6xl font-bold">GymGate</h1>
          <p className="mt-2 text-lg text-steel">See who's training, who's paid, and who needs a reminder.</p>
        </div>
        <form onSubmit={submit} className="space-y-4">
          <Field label="Email">
            <Input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </Field>
          <Field label="Password">
            <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </Field>
          <ErrorNote error={error} />
          <Button type="submit" size="lg" className="w-full" busy={busy}>
            Sign in
          </Button>
          {mode === "dev" && (
            <p className="text-center text-sm text-steel">Development mode: the demo coach account is filled in.</p>
          )}
        </form>
      </div>
    </div>
  );
}
