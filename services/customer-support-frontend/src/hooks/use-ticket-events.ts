"use client";

import { useEffect, useRef, useState } from "react";
import { env } from "@/config/env";
import { customerTokenStore, tokenStore } from "@/lib/api/auth";
import {
  updateCustomerPresence,
  updateStaffPresence,
} from "@/lib/api/client";

type TicketEventScope = "customer" | "staff";

type MessageCommittedEvent = {
  event_id: string;
  event_type: "message.committed";
  ticket_id: string;
  conversation_id: string;
  message_id: string;
  occurred_at: string;
};

type PresenceChangedEvent = {
  event_id: string;
  event_type: "presence.changed";
  ticket_id: string;
  actor_role: "customer" | "support";
  presence: "online" | "offline";
  occurred_at: string;
};

type TypingEvent = {
  event_id: string;
  event_type: "typing.started" | "typing.stopped";
  ticket_id: string;
  actor_role: "customer" | "support";
  is_typing: boolean;
  expires_at: string;
  occurred_at: string;
};

type ReceiptEvent = {
  event_id: string;
  event_type: "message.delivered" | "message.read";
  ticket_id: string;
  conversation_id: string;
  message_id: string;
  receipt: "delivered" | "read";
  occurred_at: string;
};

type TicketRealtimeEvent =
  | MessageCommittedEvent
  | PresenceChangedEvent
  | TypingEvent
  | ReceiptEvent;

type UseTicketEventsOptions = {
  ticketId: string | undefined;
  scope: TicketEventScope;
  enabled?: boolean;
  onOpen?: () => void;
  onMessageCommitted?: (event: MessageCommittedEvent) => void;
  onPresenceChanged?: (event: PresenceChangedEvent) => void;
  onTyping?: (event: TypingEvent) => void;
  onReceipt?: (event: ReceiptEvent) => void;
};

function eventPath(scope: TicketEventScope, ticketId: string) {
  if (scope === "customer") {
    return `/customer/tickets/${ticketId}/events`;
  }
  return `/staff/tickets/${ticketId}/events`;
}

function tokenForScope(scope: TicketEventScope) {
  return scope === "customer" ? customerTokenStore.get() : tokenStore.get();
}

function parseSseMessages(buffer: string) {
  const chunks = buffer.split("\n\n");
  return {
    complete: chunks.slice(0, -1),
    remainder: chunks.at(-1) ?? "",
  };
}

function parseSseData(chunk: string) {
  const eventLine = chunk
    .split("\n")
    .find((line) => line.startsWith("event:"));
  const dataLines = chunk
    .split("\n")
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice("data:".length).trimStart());

  return {
    eventType: eventLine?.slice("event:".length).trim(),
    data: dataLines.join("\n"),
  };
}

function sleep(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve) => {
    const timeout = window.setTimeout(resolve, ms);
    signal.addEventListener(
      "abort",
      () => {
        window.clearTimeout(timeout);
        resolve();
      },
      { once: true },
    );
  });
}

function deferStateUpdate(update: () => void) {
  window.setTimeout(update, 0);
}

export function useTicketEvents({
  ticketId,
  scope,
  enabled = true,
  onOpen,
  onMessageCommitted,
  onPresenceChanged,
  onTyping,
  onReceipt,
}: UseTicketEventsOptions) {
  const [isConnected, setIsConnected] = useState(false);
  const [isFailed, setIsFailed] = useState(false);
  const [hasConnected, setHasConnected] = useState(false);
  const token = tokenForScope(scope);
  const handlers = useRef({
    onOpen,
    onMessageCommitted,
    onPresenceChanged,
    onTyping,
    onReceipt,
  });

  useEffect(() => {
    deferStateUpdate(() => {
      setIsFailed(false);
      setIsConnected(false);
      setHasConnected(false);
    });
  }, [scope, ticketId, token]);

  useEffect(() => {
    handlers.current = {
      onOpen,
      onMessageCommitted,
      onPresenceChanged,
      onTyping,
      onReceipt,
    };
  }, [onOpen, onMessageCommitted, onPresenceChanged, onTyping, onReceipt]);

  useEffect(() => {
    if (!enabled || !ticketId || isFailed) return;
    if (!token) return;
    const presence = scope === "customer" ? updateCustomerPresence : updateStaffPresence;
    let stopped = false;

    const heartbeat = () => {
      presence(ticketId, "online").catch((error) => {
        if (error?.status === 401 || error?.status === 403 || error?.status === 404) {
          if (error.status === 401 && scope === "customer") customerTokenStore.clear();
          stopped = true;
          setIsFailed(true);
          setIsConnected(false);
          window.clearInterval(interval);
        }
      });
    };
    heartbeat();
    const interval = window.setInterval(() => {
      if (!stopped) heartbeat();
    }, 20_000);

    return () => {
      stopped = true;
      window.clearInterval(interval);
    };
  }, [enabled, scope, ticketId, isFailed, token]);

  useEffect(() => {
    if (!enabled || !ticketId) {
      deferStateUpdate(() => setIsConnected(false));
      return;
    }

    if (!token) {
      deferStateUpdate(() => setIsConnected(false));
      return;
    }

    const controller = new AbortController();
    let isActive = true;

    async function connect() {
      while (isActive && !controller.signal.aborted) {
        try {
          const response = await fetch(
            new URL(
              eventPath(scope, ticketId!).replace(/^\/+/, ""),
              `${env.apiBaseUrl}/`,
            ),
            {
              headers: {
                Accept: "text/event-stream",
                Authorization: `Bearer ${token}`,
              },
              signal: controller.signal,
            },
          );

          if (!response.ok || !response.body) {
            if (response.status === 401 || response.status === 403 || response.status === 404) {
              if (scope === "customer") customerTokenStore.clear();
              setIsConnected(false);
              isActive = false;
              break;
            }
            setIsConnected(false);
            await sleep(3000, controller.signal);
            continue;
          }

          setIsConnected(true);
          setHasConnected(true);
          handlers.current.onOpen?.();

          const reader = response.body
            .pipeThrough(new TextDecoderStream())
            .getReader();
          let buffer = "";

          try {
            while (isActive && !controller.signal.aborted) {
              const { value, done } = await reader.read();
              if (done) break;
              buffer += value;
              const parsed = parseSseMessages(buffer);
              buffer = parsed.remainder;

              for (const chunk of parsed.complete) {
                const { eventType, data } = parseSseData(chunk);
                if (!eventType || !data) continue;
                const event = JSON.parse(data) as TicketRealtimeEvent;
                if (eventType === "message.committed") {
                  handlers.current.onMessageCommitted?.(
                    event as MessageCommittedEvent,
                  );
                } else if (eventType === "presence.changed") {
                  handlers.current.onPresenceChanged?.(
                    event as PresenceChangedEvent,
                  );
                } else if (
                  eventType === "typing.started"
                  || eventType === "typing.stopped"
                ) {
                  handlers.current.onTyping?.(event as TypingEvent);
                } else if (
                  eventType === "message.delivered"
                  || eventType === "message.read"
                ) {
                  handlers.current.onReceipt?.(event as ReceiptEvent);
                }
              }
            }
          } finally {
            reader.releaseLock();
          }
        } catch (error) {
          if (!controller.signal.aborted) {
            console.warn("Realtime ticket event stream disconnected.", error);
          }
        }

        setIsConnected(false);
        await sleep(3000, controller.signal);
      }
    }

    void connect();

    return () => {
      isActive = false;
      controller.abort();
      setIsConnected(false);
    };
  }, [enabled, scope, ticketId, token]);

  return {
    isConnected,
    hasConnected,
    isReconnecting: hasConnected && !isConnected && !isFailed,
  };
}
