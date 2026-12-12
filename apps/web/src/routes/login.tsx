import { useState, type FormEvent } from "react";
import { useNavigate } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { ArrowRight, Radio } from "lucide-react";

import { api, setToken } from "@/lib/api";
import { Button } from "@/components/ui/button";

interface LoginResponse {
  token: string;
  user: { id: string; email: string; name: string | null };
}

export function Login() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("demo@imove.local");
  const [password, setPassword] = useState("imove-demo");

  const login = useMutation({
    mutationFn: () => api.post<LoginResponse>("/api/v1/auth/login", { email, password }),
    onSuccess: (res) => {
      setToken(res.token);
      void navigate({ to: "/" });
    },
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    login.mutate();
  };

  return (
    <div className="flex h-full items-center justify-center grid-bg p-6">
      <form onSubmit={submit} className="panel w-full max-w-sm motion-in p-7">
        <div className="mb-7 flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-md border border-accent/40 bg-accent-dim">
            <Radio className="h-5 w-5 text-accent" />
          </div>
          <div>
            <div className="text-base font-semibold tracking-tight">imove</div>
            <div className="mono text-[9px] uppercase tracking-widest text-fg-dim">
              intelligence &amp; orchestration
            </div>
          </div>
        </div>

        <label className="mb-1.5 block text-[11px] font-medium uppercase tracking-wide text-fg-muted">
          Email
        </label>
        <input
          className="mb-4 h-9 w-full rounded-md border border-line bg-graphite-950 px-3 text-sm placeholder:text-fg-dim focus:border-accent/50 focus:outline-none"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          autoComplete="username"
        />

        <label className="mb-1.5 block text-[11px] font-medium uppercase tracking-wide text-fg-muted">
          Password
        </label>
        <input
          type="password"
          className="mb-5 h-9 w-full rounded-md border border-line bg-graphite-950 px-3 text-sm placeholder:text-fg-dim focus:border-accent/50 focus:outline-none"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
        />

        {login.isError && (
          <p className="mb-3 text-xs text-err">{(login.error as Error).message || "Sign-in failed."}</p>
        )}

        <Button type="submit" className="w-full" disabled={login.isPending}>
          {login.isPending ? "Authenticating…" : "Sign in"}
          {!login.isPending && <ArrowRight className="h-4 w-4" />}
        </Button>

        <div className="mt-5 border-t border-line pt-4 text-center mono text-[9px] uppercase tracking-widest text-fg-dim">
          local development · demo credentials
        </div>
      </form>
    </div>
  );
}
