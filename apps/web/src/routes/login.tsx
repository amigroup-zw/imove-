import { useState } from "react";
import { useNavigate } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";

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

  return (
    <div className="flex h-full items-center justify-center">
      <form
        className="w-80 rounded-lg border border-line bg-graphite-900 p-6"
        onSubmit={(e) => {
          e.preventDefault();
          login.mutate();
        }}
      >
        <h1 className="mb-1 text-lg font-semibold tracking-tight">imove</h1>
        <p className="mb-6 text-sm text-fg-muted">Intelligence &amp; orchestration.</p>

        <label className="mb-1 block text-xs text-fg-muted">Email</label>
        <input
          className="mb-3 w-full rounded-md border border-line bg-graphite-950 px-3 py-2 text-sm"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          autoComplete="username"
        />

        <label className="mb-1 block text-xs text-fg-muted">Password</label>
        <input
          type="password"
          className="mb-4 w-full rounded-md border border-line bg-graphite-950 px-3 py-2 text-sm"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
        />

        {login.isError && (
          <p className="mb-3 text-xs text-err">
            {(login.error as Error).message || "Sign-in failed."}
          </p>
        )}

        <Button type="submit" className="w-full" disabled={login.isPending}>
          {login.isPending ? "Signing in…" : "Sign in"}
        </Button>
      </form>
    </div>
  );
}
