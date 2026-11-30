import { AuthenticatedImageAttachment } from "@/components/workspace/authenticated-image";
import type { ConversationAttachment } from "./chat-types";

interface AttachmentMessageProps {
  attachments: ConversationAttachment[];
  authScope: "staff" | "customer";
}

export function AttachmentMessage({ attachments, authScope }: AttachmentMessageProps) {
  if (!attachments || attachments.length === 0) return null;

  return (
    <div className="flex flex-wrap gap-2 mt-2">
      {attachments.map((att) => (
        <AuthenticatedImageAttachment
          key={att.storage_key}
          storageKey={att.storage_key}
          fileName={att.file_name}
          authScope={authScope}
        />
      ))}
    </div>
  );
}
