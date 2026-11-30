"use client";

import { useMemo, useState } from "react";
import { Check, Copy, LockKeyhole } from "lucide-react";

const secretPattern = /(token|password|secret|credential|authorization|card|cvv|api.?key|private.?key)/i;

export function maskSecrets(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(maskSecrets);
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value).map(([key, item]) => [key, secretPattern.test(key) ? "[MASKED]" : maskSecrets(item)]),
    );
  }
  return value;
}

export function JsonViewer({ value, label = "Structured data" }: { value: unknown; label?: string }) {
  const [copied, setCopied] = useState(false);
  const safe = useMemo(() => maskSecrets(value ?? null), [value]);
  const text = JSON.stringify(safe, null, 2);
  async function copy() {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  }
  return (
    <div className="overflow-hidden rounded-xl border bg-[#101814] text-[#dce9e3]">
      <div className="flex items-center justify-between border-b border-white/10 px-4 py-2">
        <span className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-white/60"><LockKeyhole size={13} /> {label}</span>
        <button onClick={copy} className="icon-button text-white/60 hover:bg-white/10 hover:text-white" aria-label={`Copy safe ${label}`}>
          {copied ? <Check size={15} /> : <Copy size={15} />}
        </button>
      </div>
      <pre className="max-h-[32rem] overflow-auto p-4 font-mono text-xs leading-6">{text}</pre>
    </div>
  );
}
