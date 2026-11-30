"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { humanize, formatDate } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import type {
  SupportChannel,
  SupportChannelConnectResponse,
  SupportChannelCreate,
  SupportChannelUpdate,
} from "@/types/domain";

const CHANNEL_TYPES = ["web_chat", "email"] as const;

function channelState(channel: SupportChannel) {
  if (!channel.is_enabled) return "Disabled";
  if (channel.status === "connected") return "Connected";
  if (channel.status === "pending") return "Pending setup";
  if (channel.status === "error") return "Error";
  return "Disconnected";
}

function channelDetail(channel: SupportChannel) {
  if (channel.type === "email" && channel.status !== "connected") {
    return "Provider setup required. Email is not connected until the backend confirms it.";
  }
  if (channel.ai_eligible) return "SupGent can receive eligible conversations from this channel when workspace AI is available.";
  return channel.ai_block_reason ?? "AI eligibility is not available for this channel.";
}

export default function ChannelsPage() {
  const queryClient = useQueryClient();
  const { user, role } = useAuth();
  const effectiveRole = role ?? user?.role;
  const canManage = effectiveRole === "administrator" || effectiveRole === "supervisor";
  const [newType, setNewType] = useState<(typeof CHANNEL_TYPES)[number]>("web_chat");
  const [newName, setNewName] = useState("");
  const [error, setError] = useState<string | null>(null);

  const channels = useQuery({
    queryKey: ["channels"],
    queryFn: () => apiRequest<SupportChannel[]>("/channels"),
    enabled: canManage,
    staleTime: 20_000,
  });
  const forbidden = channels.error && isApiError(channels.error) && channels.error.status === 403;

  const invalidate = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["channels"] }),
      queryClient.invalidateQueries({ queryKey: ["onboarding"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard", "command-center"] }),
    ]);
  };

  const createChannel = useMutation({
    mutationFn: () =>
      apiRequest<SupportChannel>("/channels", {
        method: "POST",
        body: {
          name: newName.trim() || (newType === "web_chat" ? "Web chat" : "Email"),
          type: newType,
          is_enabled: true,
          is_primary: newType === "web_chat",
          configuration: {},
        } satisfies SupportChannelCreate,
      }),
    onSuccess: async () => {
      setError(null);
      setNewName("");
      await invalidate();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Channel could not be created."),
  });

  const connectChannel = useMutation({
    mutationFn: (channelId: string) =>
      apiRequest<SupportChannelConnectResponse>(`/channels/${channelId}/connect`, { method: "POST" }),
    onSuccess: async () => {
      setError(null);
      await invalidate();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Channel could not be connected."),
  });

  const disconnectChannel = useMutation({
    mutationFn: (channelId: string) =>
      apiRequest<SupportChannelConnectResponse>(`/channels/${channelId}/disconnect`, { method: "POST" }),
    onSuccess: async () => {
      setError(null);
      await invalidate();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Channel could not be disconnected."),
  });

  const toggleEnabled = useMutation({
    mutationFn: ({ channel, enabled }: { channel: SupportChannel; enabled: boolean }) =>
      apiRequest<SupportChannel>(`/channels/${channel.id}`, {
        method: "PATCH",
        body: { is_enabled: enabled } satisfies SupportChannelUpdate,
      }),
    onSuccess: async () => {
      setError(null);
      await invalidate();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Channel could not be updated."),
  });

  return (
    <>
      <PageHeader
        eyebrow="Workspace settings"
        title="Channels"
        description="Manage where customer conversations enter SupGent. Connection and AI eligibility are shown exactly as the backend reports them."
        onRefresh={() => channels.refetch()}
      />

      {!canManage ? (
        <ErrorState title="Forbidden" detail="Workspace channel settings require a Supervisor or Administrator role." />
      ) : channels.isLoading ? (
        <LoadingSkeleton rows={6} />
      ) : forbidden ? (
        <ErrorState title="Forbidden" detail="This account cannot access channel settings." />
      ) : channels.isError ? (
        <ErrorState title="Unable to load channels" detail="Channel settings could not be loaded." retry={() => channels.refetch()} />
      ) : (
        <div className="space-y-5">
          {error && <div role="alert" className="rounded-xl bg-red-50 p-4 text-sm text-red-800">{error}</div>}
          <section className="panel p-5">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <h2 className="text-lg font-extrabold">Add channel</h2>
                <p className="mt-1 text-sm text-muted">Start with supported channel types. Provider flows are not invented in the dashboard.</p>
              </div>
              <div className="grid gap-3 sm:grid-cols-[10rem_16rem_auto]">
                <label className="text-xs font-bold uppercase text-muted">
                  Type
                  <select className="field mt-1 h-10 min-h-0 text-sm normal-case" value={newType} onChange={(event) => setNewType(event.target.value as (typeof CHANNEL_TYPES)[number])}>
                    {CHANNEL_TYPES.map((type) => <option key={type} value={type}>{humanize(type)}</option>)}
                  </select>
                </label>
                <label className="text-xs font-bold uppercase text-muted">
                  Display name
                  <input className="field mt-1 h-10 min-h-0 text-sm normal-case" value={newName} onChange={(event) => setNewName(event.target.value)} placeholder={newType === "web_chat" ? "Web chat" : "Support email"} />
                </label>
                <button className="button-primary self-end" disabled={createChannel.isPending} onClick={() => createChannel.mutate()}>
                  {createChannel.isPending ? "Adding..." : "Add channel"}
                </button>
              </div>
            </div>
          </section>

          {channels.data?.length === 0 ? (
            <EmptyState title="No support channels connected yet" detail="Add a channel to begin receiving customer conversations." />
          ) : (
            <div className="grid gap-4">
              {channels.data?.map((channel) => (
                <article key={channel.id} className="panel p-5">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusBadge value={channelState(channel)} />
                        <span className="rounded-full bg-[var(--surface-2)] px-3 py-1 text-xs font-bold">{humanize(channel.type)}</span>
                        {!channel.entitlement_available && <span className="rounded-full border border-amber-300 px-3 py-1 text-xs font-bold text-amber-700">Plan limited</span>}
                      </div>
                      <h2 className="mt-3 text-xl font-extrabold">{channel.display_name || channel.name}</h2>
                      <p className="mt-2 max-w-3xl text-sm leading-6 text-muted">{channelDetail(channel)}</p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {channel.type === "web_chat" && channel.status !== "connected" && (
                        <button className="button-primary" disabled={connectChannel.isPending} onClick={() => connectChannel.mutate(channel.id)}>Connect</button>
                      )}
                      {channel.status === "connected" && (
                        <button className="button-secondary" disabled={disconnectChannel.isPending} onClick={() => disconnectChannel.mutate(channel.id)}>Disconnect</button>
                      )}
                      <button className="button-secondary" disabled={toggleEnabled.isPending} onClick={() => toggleEnabled.mutate({ channel, enabled: !channel.is_enabled })}>
                        {channel.is_enabled ? "Disable" : "Enable"}
                      </button>
                    </div>
                  </div>
                  <dl className="mt-5 grid gap-3 md:grid-cols-4">
                    <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Connection</dt><dd className="mt-1 font-bold">{channelState(channel)}</dd></div>
                    <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Enabled</dt><dd className="mt-1 font-bold">{channel.is_enabled ? "Enabled" : "Disabled"}</dd></div>
                    <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Health</dt><dd className="mt-1 font-bold">{humanize(channel.health)}</dd></div>
                    <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Updated</dt><dd className="mt-1 font-bold">{formatDate(channel.updated_at)}</dd></div>
                  </dl>
                  {channel.last_error && <p className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-800">Last error: {channel.last_error}</p>}
                  {channel.entitlement_available === false && <p className="mt-3 text-sm text-muted">{channel.entitlement_block_reason ?? "This channel is unavailable under the current entitlement state."}</p>}
                </article>
              ))}
            </div>
          )}
        </div>
      )}
    </>
  );
}
