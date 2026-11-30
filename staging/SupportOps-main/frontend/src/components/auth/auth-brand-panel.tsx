import {
  ArrowRight,
  Bot,
  Headphones,
  ShieldCheck,
} from "lucide-react";

import { SupGentLogo } from "@/components/brand/supgent-logo";

const FEATURES = [
  {
    icon: Bot,
    label: "AI agents",
    description: "Handle repetitive support work automatically.",
  },
  {
    icon: Headphones,
    label: "Human handoffs",
    description: "Escalate conversations when judgment is needed.",
  },
  {
    icon: ShieldCheck,
    label: "Operational control",
    description: "Keep actions, approvals, and decisions traceable.",
  },
];

export function AuthBrandPanel() {
  return (
    <section className="auth-brand-panel">
      {/* Decorative background */}

      <div
        aria-hidden
        className="auth-brand-orb auth-brand-orb-one"
      />

      <div
        aria-hidden
        className="auth-brand-orb auth-brand-orb-two"
      />

      <div
        aria-hidden
        className="auth-brand-glow"
      />

      {/* Brand */}

      <div className="relative z-10 flex items-center gap-3">
        <SupGentLogo
          className="text-white"
          markClassName="h-9 w-9 rounded-xl bg-white/10 p-1"
        />

        <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-white/35">
          Support operations
        </div>
      </div>

      {/* Main message */}

      <div className="relative z-10 max-w-[570px]">
        <p className="auth-brand-eyebrow">
          AI customer support
        </p>

        <h1 className="auth-brand-heading">
          Customer support,
          <br />
          operated as one team.
        </h1>

        <p className="auth-brand-description">
          Let AI handle repetitive work, bring humans in when judgment
          matters, and keep every action visible across your support
          operation.
        </p>

        {/* Features */}

        <div className="mt-10 space-y-2">
          {FEATURES.map((feature) => {
            const Icon = feature.icon;

            return (
              <div
                key={feature.label}
                className="auth-brand-feature group"
              >
                <div className="auth-brand-feature-icon">
                  <Icon size={17} />
                </div>

                <div className="min-w-0 flex-1">
                  <div className="text-[13px] font-bold text-white">
                    {feature.label}
                  </div>

                  <div className="mt-0.5 text-[12px] leading-5 text-white/45">
                    {feature.description}
                  </div>
                </div>

                <ArrowRight
                  size={14}
                  className="text-white/20 transition group-hover:translate-x-0.5 group-hover:text-white/55"
                />
              </div>
            );
          })}
        </div>
      </div>

      {/* Footer */}

      <div className="relative z-10 flex items-center gap-2 text-[11px] font-medium text-white/30">
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />

        AI automation with human oversight
      </div>
    </section>
  );
}
