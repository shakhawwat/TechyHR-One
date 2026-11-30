"use client";

import { useMutation } from "@tanstack/react-query";
import { PackageSearch, Send, ShieldCheck, User as UserIcon, Bot, RotateCcw } from "lucide-react";
import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { evaluateSupportIntake, exchangeCustomerPortalClaim, submitSupportRequest } from "@/lib/api/client";
import { customerTokenStore } from "@/lib/api/auth";
import { isApiError } from "@/lib/api/errors";
import { humanize } from "@/lib/utils";
import type {
  SupportRequestCreate,
  SupportIntakeEvaluateRead,
  SupportRequestRead,
  TicketCategory,
} from "@/types/domain";

interface ChatMessage {
  id: string;
  sender: "assistant" | "customer" | "system";
  text: string;
  quickReplies?: string[];
  customElement?: React.ReactNode;
  timestamp: string;
}

type ChatState =
  | "greeting"
  | "order_number"
  | "order_context"
  | "email"
  | "purchase_date"
  | "verifying"
  | "verified"
  | "submitting"
  | "handoff"
  | "securing"
  | "error";

export default function SupportPage() {
  return (
    <Suspense fallback={<SupportPageFallback />}>
      <SupportPageContent />
    </Suspense>
  );
}

function SupportPageFallback() {
  return (
    <main className="min-h-screen bg-[var(--bg)] text-[var(--fg-primary)]">
      <div className="mx-auto flex min-h-screen max-w-5xl items-center justify-center px-6">
        <div className="rounded-3xl border border-[var(--border)] bg-[var(--surface)] px-6 py-5 text-sm font-medium text-[var(--fg-muted)] shadow-sm">
          Loading support…
        </div>
      </div>
    </main>
  );
}

function SupportPageContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const workspaceSlug = searchParams.get("workspace");
  const [result, setResult] = useState<SupportRequestRead | null>(null);
  const attemptKeyRef = useRef<string | null>(null);
  const claimExchangeStartedRef = useRef(false);

  // Chatbot State Machine
  const [chatState, setChatState] = useState<ChatState>("greeting");
  const [chatInput, setChatInput] = useState("");
  const [activityLabel, setActivityLabel] = useState<string | null>(null);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([
    {
      id: "msg-init",
      sender: "assistant",
      text: "Hi, I’m SupGent. Tell me what happened and I’ll help from here.",
      quickReplies: [
        "My SupportOps Demo Headset has not arrived yet. I would like a full replacement.",
        "I want to request a refund for my order.",
        "I received the wrong item in my package.",
      ],
      timestamp: "Just now",
    },
  ]);
  const chatMessagesRef = useRef(chatMessages);
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const initialCollectedData = {
    customer_name: "",
    customer_email: "",
    order_number: "",
    order_id_unavailable: false,
    product_name: "",
    approximate_purchase_date: "",
    requested_resolution: "",
    verification_attempts: 0,
    subject: "",
    category: "general" as TicketCategory,
    message: "",
  };

  // Gathered values ref-synchronized
  const collectedDataRef = useRef(initialCollectedData);

  const [, setCollectedData] = useState(initialCollectedData);

  const updateCollectedData = (updates: Partial<typeof collectedDataRef.current>) => {
    collectedDataRef.current = { ...collectedDataRef.current, ...updates };
    setCollectedData({ ...collectedDataRef.current });
  };

  const mutation = useMutation({
    mutationFn: async (payload: SupportRequestCreate) => {
      const idempotencyKey = attemptKeyRef.current ?? crypto.randomUUID();
      attemptKeyRef.current = idempotencyKey;
      return submitSupportRequest(payload, idempotencyKey, workspaceSlug);
    },
    onError: (error) => {
      const msg = isApiError(error) ? error.message : "Submission failed.";
      setChatState("error");
      setActivityLabel(null);
      addAssistantMessage(`Something went wrong: ${msg}. Would you like to edit your details or try again?`, [
        "Edit details",
        "Try again",
      ]);
    },
  });

  // Scroll to bottom
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatMessages]);

  const addAssistantMessage = (text: string, quickReplies?: string[], customElement?: React.ReactNode) => {
    setChatMessages((prev) => {
      const next = [
        ...prev,
        {
          id: `ast-${Date.now()}-${Math.random()}`,
          sender: "assistant" as const,
          text,
          quickReplies,
          customElement,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        },
      ];
      chatMessagesRef.current = next;
      return next;
    });
  };

  const addSystemMessage = (text: string, customElement?: React.ReactNode) => {
    setChatMessages((prev) => {
      const next = [
        ...prev,
        {
          id: `sys-${Date.now()}-${Math.random()}`,
          sender: "system" as const,
          text,
          customElement,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        },
      ];
      chatMessagesRef.current = next;
      return next;
    });
  };

  const addCustomerMessage = (text: string) => {
    setChatMessages((prev) => {
      const next = [
        ...prev,
        {
          id: `cust-${Date.now()}-${Math.random()}`,
          sender: "customer" as const,
          text,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        },
      ];
      chatMessagesRef.current = next;
      return next;
    });
  };

  const inferCategory = (text: string): TicketCategory => {
    const clean = text.toLowerCase();
    if (clean.includes("refund")) return "refund";
    if (clean.includes("late") || clean.includes("arrive") || clean.includes("deliver") || clean.includes("shipping")) {
      return "shipping";
    }
    if (clean.includes("damage") || clean.includes("broken") || clean.includes("wrong") || clean.includes("replacement")) {
      return "product";
    }
    if (clean.includes("cancel")) return "cancellation";
    if (clean.includes("payment") || clean.includes("charge") || clean.includes("card") || clean.includes("billing")) {
      return "payment";
    }
    return "general";
  };

  const extractEmail = (text: string) =>
    text.match(/[^\s@.,;:!?]+@[^\s@.,;:!?]+\.[^\s@.,;:!?]+/)?.[0] ?? "";

  const extractOrderNumber = (text: string) => {
    const match = text.match(/\b(?:order\s*(?:number|#|id)?\s*)?([A-Z]{2,}-?\d{3,}[A-Z0-9-]*)\b/i);
    return match?.[1]?.toUpperCase() ?? "";
  };

  const extractRequestedResolution = (text: string) => {
    const lower = text.toLowerCase();
    if (lower.includes("refund")) return "refund";
    if (lower.includes("replacement") || lower.includes("replace")) return "replacement";
    if (lower.includes("cancel")) return "cancellation";
    if (lower.includes("update") || lower.includes("status")) return "status update";
    return "";
  };

  const requestsHuman = (text: string) =>
    /\b(human|person|agent|representative|teammate|support team|talk to support)\b/i.test(text);

  const extractProductContext = (text: string) => {
    const withoutEmail = text.replace(/[^\s@]+@[^\s@]+\.[^\s@]+/g, " ");
    const withoutOrder = withoutEmail.replace(/\b(?:order\s*(?:number|#|id)?\s*)?[A-Z]{2,}-?\d{3,}[A-Z0-9-]*\b/gi, " ");
    return withoutOrder
      .replace(/\b(i|it|was|is|for|the|a|an|and|product|item|bought|purchased|using|with|last|week|month)\b/gi, " ")
      .replace(/\s+/g, " ")
      .trim();
  };

  const quickRepliesForDecision = (decision: SupportIntakeEvaluateRead): string[] | undefined => {
    if (decision.next_required_action === "REQUEST_ORDER_ID") {
      return ["I don’t know the order number", "I need a human"];
    }
    if (
      decision.next_required_action === "REQUEST_EMAIL_AND_PRODUCT" &&
      decision.missing_fields.includes("product_name")
    ) {
      return ["It was a headset", "It was a keyboard", "I’m not sure"];
    }
    if (decision.next_required_action === "REQUEST_APPROXIMATE_PURCHASE_DATE") {
      return ["Last week", "Earlier this month", "I’m not sure"];
    }
    if (decision.next_required_action === "HUMAN_HANDOFF") {
      return ["Continue with support"];
    }
    return undefined;
  };

  const askForMissingVerifiedContext = async (
    nextData: Partial<typeof collectedDataRef.current>,
  ) => {
    const data = { ...collectedDataRef.current, ...nextData };

    if (!data.message.trim()) {
      setChatState("greeting");
      addAssistantMessage("Can you tell me what happened and what you’d like help with?");
      return;
    }

    if (!data.order_number && !data.order_id_unavailable) {
      setChatState("order_number");
      addAssistantMessage("Thanks — I have the issue. What is your order number?");
      return;
    }

    if (!data.customer_email) {
      setChatState("email");
      addAssistantMessage("Thanks — I have the order number. What email address was used for that order?");
      return;
    }

    setChatState("verifying");
    setActivityLabel("SupGent is checking your order…");
    try {
      const decision = await evaluateCurrentIntake(nextData);
      handleIntakeDecision(decision);
    } finally {
      setActivityLabel(null);
    }
  };

  const handleChatSubmit = async (valueText: string) => {
    const text = valueText.trim();
    if (!text) return;

    addCustomerMessage(text);
    setChatInput("");

    if (chatState === "greeting") {
      const inferred = inferCategory(text);
      const email = extractEmail(text);
      const orderNumber = extractOrderNumber(text);
      const requestedResolution = extractRequestedResolution(text);
      const nextData = {
        message: text,
        category: inferred,
        subject: text.slice(0, 50) || "Support request",
        customer_email: email,
        order_number: orderNumber,
        requested_resolution: requestedResolution,
      };
      updateCollectedData(nextData);
      if (requestsHuman(text)) {
        const handoffData = {
          ...nextData,
          order_id_unavailable: !orderNumber,
          verification_attempts: collectedDataRef.current.verification_attempts + 1,
        };
        updateCollectedData(handoffData);
        setActivityLabel("SupGent is preparing the right support path…");
        try {
          const decision = await evaluateCurrentIntake(handoffData);
          handleIntakeDecision(decision);
        } finally {
          setActivityLabel(null);
        }
        return;
      }
      await askForMissingVerifiedContext(nextData);
      if (requestedResolution) {
        updateCollectedData({
          subject: `${humanize(requestedResolution)} request: ${text}`.slice(0, 50),
        });
      }
    } else if (chatState === "order_number") {
      const doesNotKnowOrder = /\b(no|not sure|don't know|dont know|can't find|cannot find|lost|unknown)\b/i.test(text);
      if (doesNotKnowOrder) {
        const nextUpdates = {
          order_id_unavailable: true,
          verification_attempts: collectedDataRef.current.verification_attempts + 1,
        };
        updateCollectedData(nextUpdates);
        setChatState("order_context");
        setActivityLabel("SupGent is checking other ways to find the order…");
        try {
          const decision = await evaluateCurrentIntake({
            order_id_unavailable: true,
            verification_attempts: nextUpdates.verification_attempts,
          });
          handleIntakeDecision(decision);
        } finally {
          setActivityLabel(null);
        }
        return;
      }
      const email = extractEmail(text);
      const orderNumber = extractOrderNumber(text) || text;
      const nextUpdates = {
        order_number: orderNumber,
        order_id_unavailable: false,
        customer_email: email || collectedDataRef.current.customer_email,
        verification_attempts: collectedDataRef.current.verification_attempts + 1,
      };
      updateCollectedData(nextUpdates);
      setChatState("verifying");
      setActivityLabel("SupGent is checking that order…");
      try {
        const decision = await evaluateCurrentIntake(nextUpdates);
        handleIntakeDecision(decision);
      } finally {
        setActivityLabel(null);
      }
    } else if (chatState === "order_context") {
      const email = extractEmail(text);
      const productName = extractProductContext(text);
      const nextUpdates = {
        order_id_unavailable: true,
        customer_email: email || collectedDataRef.current.customer_email,
        product_name: productName || collectedDataRef.current.product_name,
        verification_attempts: collectedDataRef.current.verification_attempts + 1,
      };
      updateCollectedData(nextUpdates);
      if (!nextUpdates.customer_email) {
        setChatState("email");
        addAssistantMessage("Thanks — that helps. What email address was used for the purchase?");
        return;
      }
      setChatState("verifying");
      setActivityLabel("SupGent is checking your order…");
      try {
        const decision = await evaluateCurrentIntake(nextUpdates);
        handleIntakeDecision(decision);
      } finally {
        setActivityLabel(null);
      }
    } else if (chatState === "email") {
      const emailMatch = text.match(/[^\s@]+@[^\s@]+\.[^\s@]+/);
      const finalEmail = emailMatch?.[0] ?? text;
      const productText = emailMatch
        ? text.replace(emailMatch[0], "").replace(/\b(and|product|model|is|for)\b/gi, " ").trim()
        : "";
      const nextUpdates = {
        customer_email: finalEmail,
        product_name: collectedDataRef.current.order_id_unavailable
          ? productText || collectedDataRef.current.product_name
          : collectedDataRef.current.product_name,
      };
      updateCollectedData(nextUpdates);
      setChatState("verifying");
      setActivityLabel("SupGent is checking your order…");

      setTimeout(async () => {
        try {
          const decision = await evaluateCurrentIntake(nextUpdates);
          handleIntakeDecision(decision);
        } finally {
          setActivityLabel(null);
        }
      }, 500);
    } else if (chatState === "purchase_date" || chatState === "verifying") {
      const nextUpdates = {
        approximate_purchase_date: text,
        verification_attempts: collectedDataRef.current.verification_attempts + 1,
      };
      updateCollectedData(nextUpdates);
      setActivityLabel("SupGent is checking your order…");
      try {
        const decision = await evaluateCurrentIntake(nextUpdates);
        handleIntakeDecision(decision);
      } finally {
        setActivityLabel(null);
      }
    } else if (chatState === "error") {
      if (text.toLowerCase().includes("edit")) {
        setChatState("order_number");
        setTimeout(() => {
          addAssistantMessage("Let's start verification again. What is your order number?");
        }, 700);
      } else {
        triggerBackendSubmit();
      }
    }
  };

  const evaluateCurrentIntake = async (
    overrides: Partial<typeof collectedDataRef.current> = {},
  ) => {
    const data = { ...collectedDataRef.current, ...overrides };
    return evaluateSupportIntake(
      {
        issue_description: data.message,
        order_number: data.order_number || null,
        order_id_unavailable: data.order_id_unavailable,
        email: data.customer_email || null,
        product_name: data.product_name || null,
        approximate_purchase_date: data.approximate_purchase_date || null,
        requested_resolution: data.requested_resolution || null,
        verification_attempts: data.verification_attempts,
        asked_fields: ["issue_description", "order_number", "email", "product_name"],
      },
      workspaceSlug,
    );
  };

  const handleIntakeDecision = (decision: SupportIntakeEvaluateRead) => {
    if (decision.customer_identity.customer_name && typeof decision.customer_identity.customer_name === "string") {
      updateCollectedData({ customer_name: decision.customer_identity.customer_name });
    }
    if (decision.order?.order_number) {
      updateCollectedData({ order_number: decision.order.order_number });
    }

    if (decision.order_verification_status === "order_not_found") {
      updateCollectedData({
        order_id_unavailable: true,
        order_number: "",
        verification_attempts: decision.verification_attempts,
      });
      setChatState("order_context");
      addAssistantMessage(decision.customer_safe_message, quickRepliesForDecision(decision));
      return;
    }

    if (decision.next_required_action === "CONFIRM_VERIFIED_ORDER" && decision.order) {
      renderVerifiedOrder(decision);
      return;
    }

    if (decision.next_required_action === "HUMAN_HANDOFF") {
      if (!collectedDataRef.current.customer_email) {
        setChatState("email");
        addAssistantMessage("I can bring in a support teammate. What email address should we use for this conversation?");
        return;
      }
      addSystemMessage("SupGent is bringing in a support teammate.");
      void triggerBackendSubmit();
      return;
    }

    if (decision.next_required_action === "REQUEST_ORDER_ID") {
      setChatState("order_number");
    } else if (decision.next_required_action === "REQUEST_EMAIL_AND_PRODUCT") {
      setChatState(decision.missing_fields.includes("product_name") ? "order_context" : "email");
    } else if (decision.next_required_action === "REQUEST_EMAIL_CORRECTION") {
      setChatState("email");
    } else if (decision.next_required_action === "REQUEST_APPROXIMATE_PURCHASE_DATE") {
      setChatState("purchase_date");
    } else {
      setChatState("verifying");
    }
    addAssistantMessage(decision.customer_safe_message, quickRepliesForDecision(decision));
  };

  const renderVerifiedOrder = (res: SupportIntakeEvaluateRead) => {
    if (!res.order) return;
    const order = res.order;
    updateCollectedData({
      customer_name: typeof res.customer_identity.customer_name === "string"
        ? res.customer_identity.customer_name
        : collectedDataRef.current.customer_name,
      order_number: order.order_number,
    });
    setChatState("verified");
    const orderCard = (
      <div className="mt-2 rounded-2xl border border-emerald-500/20 bg-emerald-500/10 px-4 py-3 text-sm">
        <p className="text-xs font-extrabold uppercase tracking-[0.12em] text-emerald-700 dark:text-emerald-300">✓ Order verified</p>
        <div className="mt-2 font-semibold text-[var(--fg-primary)]">
          {order.order_number} · {order.items[0]?.product_name || "Order item"} · {humanize(order.status)}
        </div>
        <details className="mt-2">
          <summary className="cursor-pointer text-xs font-semibold text-emerald-700 underline-offset-2 hover:underline dark:text-emerald-300">
            View details
          </summary>
          <div className="mt-2 flex flex-wrap gap-2 text-xs text-[var(--fg-muted)]">
            <span>{humanize(order.payment_status)}</span>
            <span>·</span>
            <span>{humanize(order.fulfillment_status)}</span>
            {order.items[0]?.sku ? (
              <>
                <span>·</span>
                <span>SKU {order.items[0].sku}</span>
              </>
            ) : null}
          </div>
        </details>
      </div>
    );

    addAssistantMessage(
      `Thanks — I found and verified ${order.order_number}. I’ll keep helping from here.`,
      [],
      orderCard,
    );
    window.setTimeout(() => {
      void triggerBackendSubmit();
    }, 350);
  };

  const triggerBackendSubmit = async (nameOverride?: string) => {
    if (mutation.isPending || chatState === "submitting" || chatState === "handoff" || chatState === "securing" || result) return;
    setChatState("submitting");
    setActivityLabel("SupGent is preparing your secure conversation…");
    const data = collectedDataRef.current;
    const payload: SupportRequestCreate = {
      customer_email: data.customer_email,
      customer_name: nameOverride || data.customer_name || "Portal Customer",
      order_number: data.order_number || undefined,
      subject: data.subject,
      category: data.category,
      message: data.message,
      channel: "web",
      intake_messages: chatMessagesRef.current
        .filter((msg) => msg.sender === "assistant" || msg.sender === "customer")
        .map((msg) => ({
          sender: msg.sender,
          text: msg.text,
          timestamp: msg.timestamp,
        })),
    };
    try {
      const response = await mutation.mutateAsync(payload);
      setResult(response);
      await continueInSecureConversation(response);
    } catch {
      setActivityLabel(null);
    }
  };

  const continueInSecureConversation = async (resp: SupportRequestRead) => {
    if (claimExchangeStartedRef.current) return;
    claimExchangeStartedRef.current = true;
    setChatState("securing");
    setActivityLabel("SupGent is opening your secure conversation…");
    try {
      const claim = await exchangeCustomerPortalClaim(resp.portal_claim_token);
      customerTokenStore.set(claim.access_token);
      setActivityLabel(null);
      addSystemMessage("Secure conversation opened. Your history is staying with this ticket.");
      window.setTimeout(() => {
        router.replace(claim.redirect_url);
      }, 250);
    } catch (error) {
      claimExchangeStartedRef.current = false;
      const msg = isApiError(error)
        ? error.message
        : "We could not open your secure conversation automatically.";
      setChatState("error");
      setActivityLabel(null);
      addAssistantMessage(`${msg} Please use the secure link to continue.`, undefined, (
        <a className="button-primary mt-3 inline-flex text-xs" href={resp.portal_url}>
          Open secure conversation
        </a>
      ));
    }
  };

  const resetChat = () => {
    if (result) {
      if (!window.confirm("Start a new conversation? Your current support conversation will remain available from its secure ticket link.")) {
        return;
      }
    }
    attemptKeyRef.current = null;
    claimExchangeStartedRef.current = false;
    setResult(null);
    setActivityLabel(null);
    const resetData = {
      customer_name: "",
      customer_email: "",
      order_number: "",
      order_id_unavailable: false,
      product_name: "",
      approximate_purchase_date: "",
      requested_resolution: "",
      verification_attempts: 0,
      subject: "",
      category: "general" as TicketCategory,
      message: "",
    };
    collectedDataRef.current = resetData;
    setCollectedData(resetData);
    setChatState("greeting");
    setChatMessages([
      {
        id: "msg-init-reset",
        sender: "assistant",
        text: "Hi, I’m SupGent. Tell me what happened and I’ll help from here.",
        quickReplies: [
          "My SupportOps Demo Headset has not arrived yet. I would like a full replacement.",
          "I want to request a refund for my order.",
          "I received the wrong item in my package.",
        ],
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      },
    ]);
  };

  return (
    <main className="min-h-screen bg-[var(--surface-2)] text-[var(--fg-primary)]">
      <div className="mx-auto max-w-7xl px-4 py-8 lg:px-8">
        <div className="grid gap-8 lg:grid-cols-[30%_1fr]">
          
          {/* Left panel: Info */}
          <aside className="rounded-3xl border border-[var(--border)] bg-[var(--surface)] p-6 lg:p-8 flex flex-col justify-between shadow-sm">
            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--accent)]">Support Portal</span>
              <h1 className="mt-3 text-3xl font-extrabold tracking-tight">SupGent Support</h1>
              <p className="mt-4 text-sm leading-6 text-[var(--fg-muted)]">
                SupGent AI starts helping immediately, verifies order context when needed, and brings in a teammate only when the support workflow requires it.
              </p>

              <div className="mt-8 space-y-6">
                {[
                  {
                    title: "Order-aware verification",
                    desc: "We verify order numbers dynamically to connect you to the right queue.",
                    icon: <PackageSearch size={18} />,
                  },
                  {
                    title: "Direct human handoff",
                    desc: "If your request needs a person, we keep the same conversation and route the context through the support workflow.",
                    icon: <UserIcon size={18} />,
                  },
                  {
                    title: "Fully secure interaction",
                    desc: "We prioritize your privacy and match transactions directly to secure emails.",
                    icon: <ShieldCheck size={18} />,
                  },
                ].map((item) => (
                  <div key={item.title} className="flex gap-4">
                    <div className="flex-shrink-0 grid h-9 w-9 place-items-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent)]">
                      {item.icon}
                    </div>
                    <div>
                      <h3 className="text-sm font-bold">{item.title}</h3>
                      <p className="mt-1 text-xs text-[var(--fg-muted)] leading-relaxed">{item.desc}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="mt-8 pt-6 border-t border-[var(--border)] flex items-center justify-between text-xs text-[var(--fg-muted)]">
              <span>Local development</span>
              <span>v1.0.0</span>
            </div>
          </aside>

          {/* Right panel: Chat Area */}
          <section className="flex flex-col rounded-3xl border border-[var(--border)] bg-[var(--surface)] shadow-md overflow-hidden min-h-[640px] h-[640px]">
            {/* Header */}
            <div className="flex items-center justify-between border-b border-[var(--border)] bg-[var(--surface)] px-6 py-4">
              <div className="flex items-center gap-3">
                <div className="grid h-10 w-10 place-items-center rounded-2xl bg-[var(--accent-soft)] text-[var(--accent)]">
                  <Bot size={22} />
                </div>
                <div>
                  <h2 className="font-extrabold text-sm tracking-tight text-[var(--fg-primary)]">SupGent</h2>
                  <span className="flex items-center gap-1.5 text-xs text-[var(--fg-muted)] font-semibold mt-0.5">
                    <span className="h-2 w-2 rounded-full bg-[var(--accent)]" />
                    AI support
                  </span>
                </div>
              </div>

              {chatState !== "greeting" && (
                <button
                  onClick={resetChat}
                  className="flex items-center gap-1.5 text-xs font-bold text-[var(--fg-muted)] hover:text-[var(--accent)] transition"
                  aria-label="Restart chat"
                >
                  <RotateCcw size={13} /> Restart chat
                </button>
              )}
            </div>

            {/* Message window */}
            <div className="flex-1 overflow-y-auto px-6 py-6 space-y-4 bg-[var(--surface-2)]" role="log" aria-live="polite">
              {chatMessages.map((msg) => (
                <div key={msg.id} className={`flex gap-3 ${msg.sender === "customer" ? "flex-row-reverse" : ""}`}>
                  <div className={`grid h-8 w-8 place-items-center rounded-full ${
                    msg.sender === "customer"
                      ? "bg-[var(--accent)] text-white"
                      : msg.sender === "system"
                        ? "bg-emerald-500/10 text-emerald-600"
                        : "bg-surface-hover text-text-secondary"
                  }`}>
                    {msg.sender === "customer" ? <UserIcon size={14} /> : <Bot size={14} />}
                  </div>
                  <div className="flex flex-col max-w-[78%]">
                    <div className={`rounded-2xl px-4 py-2.5 text-sm leading-relaxed shadow-sm whitespace-pre-line ${
                      msg.sender === "customer"
                        ? "bg-[var(--accent)] text-white font-medium"
                        : msg.sender === "system"
                          ? "border border-emerald-500/20 bg-emerald-500/10 text-emerald-800 shadow-none dark:text-emerald-200"
                          : "bg-[var(--surface)] border border-[var(--border)] text-[var(--fg-primary)]"
                    }`}>
                      {msg.text}
                    </div>
                    {msg.customElement && <div className="mt-2">{msg.customElement}</div>}
                    <span className={`text-[10px] text-[var(--fg-muted)] mt-1 ${msg.sender === "customer" ? "text-right" : "text-left"}`}>
                      {msg.timestamp}
                    </span>
                  </div>
                </div>
              ))}
              {activityLabel ? (
                <div className="flex gap-3">
                  <div className="grid h-8 w-8 place-items-center rounded-full bg-surface-hover text-text-secondary">
                    <Bot size={14} />
                  </div>
                  <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] px-4 py-2.5 text-sm text-[var(--fg-muted)] shadow-sm">
                    <span className="mr-2 inline-block h-2 w-2 animate-pulse rounded-full bg-[var(--accent)]" />
                    {activityLabel}
                  </div>
                </div>
              ) : null}
              <div ref={chatEndRef} />
            </div>

            {/* Quick replies & Input */}
            <div className="border-t border-[var(--border)] bg-[var(--surface)] px-6 py-4 space-y-3">
              {/* Render quick reply buttons */}
              {chatMessages.length > 0 &&
                chatMessages[chatMessages.length - 1].sender === "assistant" &&
                chatMessages[chatMessages.length - 1].quickReplies && (
                  <div className="flex flex-wrap gap-2 py-1">
                    {chatMessages[chatMessages.length - 1].quickReplies?.map((reply) => (
                      <button
                        key={reply}
                        type="button"
                        className="rounded-full border border-[var(--accent)] bg-[var(--surface)] px-3.5 py-1.5 text-xs font-bold text-[var(--accent)] hover:bg-[var(--accent-soft)] transition"
                        onClick={() => handleChatSubmit(reply)}
                      >
                        {reply}
                      </button>
                    ))}
                  </div>
                )}

              {/* Status Indicator */}
              {chatState !== "handoff" && (
                <form
                  className="flex gap-3"
                  onSubmit={(e) => {
                    e.preventDefault();
                    handleChatSubmit(chatInput);
                  }}
                >
                  <input
                    className="field flex-1 h-11 rounded-full px-5 focus:ring-2 focus:ring-[var(--accent)] border-[var(--border)] bg-[var(--surface-2)] text-sm"
                    placeholder="Type a message..."
                    value={chatInput}
                    onChange={(e) => setChatInput(e.target.value)}
                    disabled={chatState === "submitting" || chatState === "securing"}
                    aria-label="Chat message input"
                  />
                  <button
                    type="submit"
                    className="h-11 w-11 inline-grid place-items-center rounded-full bg-[var(--accent)] text-white hover:bg-[color-mix(in_srgb,var(--accent)_90%,black)] disabled:opacity-50 transition shadow-sm"
                    disabled={chatState === "submitting" || chatState === "securing" || !chatInput.trim()}
                    aria-label="Send message"
                  >
                    <Send size={16} />
                  </button>
                </form>
              )}
            </div>
          </section>

        </div>
      </div>
    </main>
  );
}
