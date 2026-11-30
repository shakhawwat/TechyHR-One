"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight } from "lucide-react";
import { z } from "zod";

type IdLookupProps = {
  label: string;
  placeholder: string;
  routeBase: string;
  validationMessage?: string;
};

const uuidSchema = z.string().uuid();

export function IdLookup({ label, placeholder, routeBase, validationMessage = "Enter a valid UUID." }: IdLookupProps) {
  const router = useRouter();
  const [id, setId] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <form
      className="panel flex flex-col gap-3 p-5 sm:flex-row sm:items-end"
      onSubmit={(event) => {
        event.preventDefault();
        const trimmedId = id.trim();
        const result = uuidSchema.safeParse(trimmedId);
        if (!result.success) {
          setError(validationMessage);
          return;
        }
        setError(null);
        router.push(`${routeBase}/${result.data}`);
      }}
    >
      <label className="flex-1 text-sm font-semibold">
        {label}
        <input className="field mt-2 font-mono text-sm" value={id} onChange={(event) => { setId(event.target.value); setError(null); }} placeholder={placeholder} required aria-invalid={Boolean(error)} />
        {error && <span className="mt-2 block text-sm text-[var(--danger)]">{error}</span>}
      </label>
      <button className="button-primary" type="submit">Open record <ArrowRight size={15} /></button>
    </form>
  );
}
