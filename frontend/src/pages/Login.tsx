import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, ensureCsrf } from "../api";
import { Button, Field, Input } from "../components/ui";

export default function Login() {
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    try {
      await ensureCsrf();
      await api("/auth/login/", { method: "POST", body: { email, password } });
      await queryClient.invalidateQueries({ queryKey: ["me"] });
    } catch (err) {
      setError((err as Error).message);
    }
  };
  return (
    <div className="flex min-h-full items-center justify-center p-4">
      <form onSubmit={submit} className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-2"><span className="h-6 w-6 rounded bg-acc" /><h1 className="text-xl font-semibold">Concierge</h1></div>
        <Field label="Email"><Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoFocus autoComplete="username" /></Field>
        <Field label="Password"><Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" /></Field>
        {error && <p role="alert" className="mb-3 text-[13px] text-bad">{error}</p>}
        <Button variant="primary" type="submit" className="w-full">Sign in</Button>
        <a href="/sim" className="mt-4 block text-center text-[13px] text-ink3 hover:text-acc hover:underline">Open the WhatsApp simulator</a>
      </form>
    </div>
  );
}
