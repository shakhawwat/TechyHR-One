export interface ConversationAttachment {
  storage_key: string;
  file_name: string;
  content_type?: string;
  file_size_bytes?: number;
}

export type ConversationEvent =
  | {
      kind: "message";
      id: string;
      authorType: "customer" | "support_ai" | "human_agent";
      authorName: string;
      authorRole?: string;
      body: string;
      createdAt: string;
      deliveryState?: "sent" | "delivered" | "seen";
      attachments?: ConversationAttachment[];
    }
  | {
      kind: "system";
      id: string;
      eventType:
        | "agent_joined"
        | "routed"
        | "resolved"
        | "reopened"
        | "waiting_for_customer";
      text: string;
      createdAt: string;
    };
