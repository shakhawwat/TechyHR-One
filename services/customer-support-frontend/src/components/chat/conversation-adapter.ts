import type { CustomerMessage } from "@/types/domain";
import type { ConversationEvent } from "./chat-types";

export function splitDraftResponse(draft: string | null | undefined): {
  internalRecommendation: string;
  customerSafeReply: string;
} {
  if (!draft) {
    return { internalRecommendation: "", customerSafeReply: "" };
  }

  const lines = draft.split("\n");
  const internalLines: string[] = [];
  const safeLines: string[] = [];

  for (const line of lines) {
    const l = line.toLowerCase();
    const isInternal =
      line.includes("TKT-") ||
      l.includes("policy reference:") ||
      l.includes("guidance") ||
      l.includes("version 1") ||
      l.includes("version 2") ||
      l.includes("version 3") ||
      l.includes("trace id") ||
      l.includes("agent run") ||
      l.includes("routing confidence") ||
      l.includes("internal recommendation");

    if (isInternal) {
      internalLines.push(line);
    } else {
      safeLines.push(line);
    }
  }

  return {
    internalRecommendation: internalLines.join("\n").trim(),
    customerSafeReply: safeLines.join("\n").trim(),
  };
}

// Explicit compatibility adapter to hide the internal metadata portion
export function cleanMessageBody(body: string): string {
  if (!body) return "";
  const lines = body.split("\n");
  const filtered = lines.filter((line) => {
    const l = line.toLowerCase();
    // Exclude metadata lines (but NOT order numbers like ORD-1001)
    if (line.includes("TKT-")) return false;
    if (l.includes("policy reference:")) return false;
    if (l.includes("guidance")) return false;
    if (l.includes("version 1") || l.includes("version 2") || l.includes("version 3")) return false;
    if (l.includes("trace id") || l.includes("agent run")) return false;
    if (l.includes("routing confidence")) return false;
    if (l.includes("internal recommendation")) return false;
    return true;
  });
  return filtered.join("\n").trim();
}

export function adaptCustomerMessages(
  rawMessages: CustomerMessage[],
): ConversationEvent[] {
  return rawMessages.map((m) => {
    const isCustomer = m.sender_type === "customer";
    
    // Delivery state mapping
    let deliveryState: "sent" | "delivered" | "seen" | undefined = undefined;
    if (isCustomer) {
      if (m.read_at) deliveryState = "seen";
      else if (m.delivered_at) deliveryState = "delivered";
      else deliveryState = "sent";
    }

    return {
      kind: "message",
      id: m.message_id,
      authorType: m.sender_type === "support_agent" ? "human_agent" : (m.sender_type === "ai_agent" ? "support_ai" : "customer"),
      authorName: m.sender_name || "Customer",
      body: cleanMessageBody(m.content),
      createdAt: m.created_at,
      deliveryState,
      attachments: m.attachments?.map((att) => ({
        storage_key: att.storage_key,
        file_name: att.file_name,
      })),
    };
  });
}

export function adaptStaffMessages(
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  rawMessages: Record<string, any>[],
  agentNameMap?: Record<string, { name: string; role: string }>
): ConversationEvent[] {
  return rawMessages.map((m) => {
    const senderType = m.sender_type;

    if (senderType === "system") {
      // Determine system eventType
      let eventType: "agent_joined" | "routed" | "resolved" | "reopened" | "waiting_for_customer" = "routed";
      const content = m.content || "";
      if (content.includes("joined")) eventType = "agent_joined";
      else if (content.includes("resolved")) eventType = "resolved";
      else if (content.includes("reopened")) eventType = "reopened";
      else if (content.includes("waiting")) eventType = "waiting_for_customer";

      return {
        kind: "system",
        id: m.id,
        eventType,
        text: content,
        createdAt: m.created_at,
      };
    }

    const isCustomer = senderType === "customer";
    const isAI = senderType === "ai_agent";
    const isHuman = senderType === "support_agent";

    let authorType: "customer" | "support_ai" | "human_agent" = "customer";
    let authorName = m.sender_name || "Customer";
    let authorRole: string | undefined = undefined;

    if (isAI) {
      authorType = "support_ai";
      authorName = "SupGent AI";
    } else if (isHuman) {
      authorType = "human_agent";
      const senderUserId = m.sender_user_id ?? m.sender_id;
      const agentInfo = agentNameMap && senderUserId ? agentNameMap[senderUserId] : null;
      authorName = m.sender_name || agentInfo?.name || "Support Agent";
      authorRole = agentInfo?.role || "Support Specialist";
    }

    let deliveryState: "sent" | "delivered" | "seen" | undefined = undefined;
    if (!isCustomer && !isAI) {
      if (m.read_at) deliveryState = "seen";
      else if (m.delivered_at) deliveryState = "delivered";
      else deliveryState = "sent";
    }

    return {
      kind: "message",
      id: m.id,
      authorType,
      authorName,
      authorRole,
      body: cleanMessageBody(m.content),
      createdAt: m.created_at,
      deliveryState,
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      attachments: m.attachments?.map((att: any) => ({
        storage_key: att.storage_key,
        file_name: att.file_name,
      })),
    };
  });
}
