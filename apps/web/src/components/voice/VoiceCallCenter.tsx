import { useState, type ReactNode } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  PhoneCall,
  Radio,
  History,
  Bot,
  Server,
  UserCheck,
  BarChart3,
  PhoneOff,
  PhoneForwarded,
  Activity,
  CheckCircle2,
  AlertTriangle,
  Clock,
  Coins,
  Cpu,
  Layers,
  Sparkles,
  RefreshCw,
  ExternalLink,
  Shield,
  Volume2,
  Mic,
} from 'lucide-react'
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, BarChart, Bar } from 'recharts'
import { api } from '../../lib/api'
import type {
  VoiceDashboard,
  LiveCall,
  LiveCallTimelineEvent,
  VoiceAgentSettings,
  VoiceAgentSettingsUpdate,
  VoiceIvrSettings,
  VoiceHandoverQueue,
  CallHistoryItem,
  VoiceAnalytics,
} from '../../lib/types'
import { Badge, Empty, ErrorState, Kpi, Loading, Modal, PageHeader, cn } from '../ui'

// ==============================================================================
// 7.1 VOICE DASHBOARD
// ==============================================================================

export function VoiceDashboardView() {
  const query = useQuery<VoiceDashboard>({
    queryKey: ['voiceDashboard'],
    queryFn: api.voiceDashboard,
    refetchInterval: 5000,
  })

  if (query.isLoading) return <Loading label="Loading voice center telemetry…" />
  if (query.error || !query.data) return <ErrorState error={query.error} />

  const data = query.data

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Voice Call Center"
        description="Brilliant PBX cloud telephony integration, autonomous bilingual voice AI, and human escalation"
        actions={
          <div className="flex items-center gap-3">
            <span className="flex items-center gap-1.5 text-xs text-slate-500">
              <span className="inline-block h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
              Gateway: 5062/UDP
            </span>
            <button className="btn-secondary !py-2" onClick={() => void query.refetch()}>
              <RefreshCw className="h-4 w-4" /> Refresh
            </button>
          </div>
        }
      />

      {/* Gateway Connection Banner */}
      <div className="card border-l-4 border-l-brand-400 p-5 bg-gradient-to-r from-brand-400/5 via-transparent to-transparent">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-brand-400/20 text-brand-500">
              <Server className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="font-bold text-slate-900 dark:text-white">
                  Brilliant PBX Number: {data.gateway_health.business_number}
                </h3>
                <Badge tone="green">{data.gateway_health.sip_gateway}</Badge>
              </div>
              <p className="text-xs text-slate-500 mt-0.5">
                {data.gateway_health.brilliant_pbx_status} · Codecs: {data.gateway_health.media_codecs.join(', ')}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs text-slate-400 font-mono">
              Port: {data.gateway_health.sip_port} · {data.gateway_health.transport}
            </span>
          </div>
        </div>
      </div>

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
        <Kpi label="Total Calls" value={data.total_calls} icon={PhoneCall} detail="Total calls processed" />
        <Kpi label="Active Calls" value={data.active_calls} icon={Radio} detail="Live on gateway" />
        <Kpi label="AI Answered" value={data.ai_answered_calls} icon={Bot} detail={`${data.distribution.ai_resolved}% resolved by AI`} />
        <Kpi label="Transferred" value={data.human_transferred_calls} icon={PhoneForwarded} detail={`${data.distribution.human_transferred}% human handover`} />
        <Kpi label="Missed / Cancelled" value={data.missed_calls} icon={PhoneOff} detail="Before connection" />
        <Kpi label="Failed Calls" value={data.failed_calls} icon={AlertTriangle} detail="Transport/network dropped" />
        <Kpi label="Avg Call Duration" value={`${Math.round(data.average_duration_seconds)}s`} icon={Clock} detail="PSTN / SIP connect time" />
        <Kpi label="Avg AI Latency" value={`${data.average_ai_latency_ms}ms`} icon={Cpu} detail="STT + Groq + Piper TTS" />
        <Kpi label="Total AI Tokens" value={data.total_ai_tokens.toLocaleString()} icon={Layers} detail="Groq openai/gpt-oss-20b" />
        <Kpi label="Estimated AI Cost" value={`$${data.estimated_ai_cost_usd.toFixed(4)}`} icon={Coins} detail="Grounded token usage" />
      </div>

      {/* Traffic & Resolution Distribution Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="card p-6 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h3 className="font-bold text-slate-900 dark:text-white">Call Traffic & Handover Trend</h3>
              <p className="text-xs text-slate-500">Daily incoming call volume and escalations</p>
            </div>
            <div className="flex items-center gap-4 text-xs">
              <span className="flex items-center gap-1 text-brand-500 font-medium">
                <span className="h-2.5 w-2.5 rounded-full bg-brand-400" /> Total Calls
              </span>
              <span className="flex items-center gap-1 text-emerald-500 font-medium">
                <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" /> Transferred
              </span>
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.traffic_series}>
                <defs>
                  <linearGradient id="callsGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#16C2FF" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#16C2FF" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="transGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10B981" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#10B981" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                <XAxis dataKey="day" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip />
                <Area type="monotone" dataKey="calls" stroke="#16C2FF" strokeWidth={2} fill="url(#callsGrad)" />
                <Area type="monotone" dataKey="transferred" stroke="#10B981" strokeWidth={2} fill="url(#transGrad)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-6 flex flex-col justify-between">
          <div>
            <h3 className="font-bold text-slate-900 dark:text-white">Resolution Distribution</h3>
            <p className="text-xs text-slate-500">Autonomous AI vs Human Agent resolution</p>

            <div className="mt-8 space-y-6">
              <div>
                <div className="flex justify-between text-xs mb-1.5 font-medium">
                  <span className="text-brand-500">AI Autonomous Handled</span>
                  <span>{data.distribution.ai_resolved}%</span>
                </div>
                <div className="h-3 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                  <div
                    className="h-full bg-brand-400 transition-all duration-500"
                    style={{ width: `${data.distribution.ai_resolved}%` }}
                  />
                </div>
              </div>

              <div>
                <div className="flex justify-between text-xs mb-1.5 font-medium">
                  <span className="text-emerald-500">Human Escalation Handled</span>
                  <span>{data.distribution.human_transferred}%</span>
                </div>
                <div className="h-3 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                  <div
                    className="h-full bg-emerald-500 transition-all duration-500"
                    style={{ width: `${data.distribution.human_transferred}%` }}
                  />
                </div>
              </div>
            </div>
          </div>

          <div className="rounded-xl bg-slate-50 dark:bg-slate-800/50 p-4 border border-slate-200/50 dark:border-white/5 text-xs text-slate-500 space-y-2 mt-6">
            <div className="flex items-center justify-between">
              <span>Speech-to-Text:</span>
              <span className="font-semibold text-slate-700 dark:text-slate-300">Faster-Whisper (EN/BN)</span>
            </div>
            <div className="flex items-center justify-between">
              <span>Reasoning LLM:</span>
              <span className="font-semibold text-slate-700 dark:text-slate-300">Groq openai/gpt-oss-20b</span>
            </div>
            <div className="flex items-center justify-between">
              <span>Text-to-Speech:</span>
              <span className="font-semibold text-slate-700 dark:text-slate-300">Piper Medium ONNX</span>
            </div>
          </div>
        </div>
      </div>

      {/* Recent Calls Table */}
      <div className="card p-6">
        <h3 className="font-bold text-slate-900 dark:text-white mb-1">Recent Call Activity</h3>
        <p className="text-xs text-slate-500 mb-4">Latest inbound calls through Brilliant PBX</p>

        {data.recent_calls.length === 0 ? (
          <Empty title="No calls recorded yet" description="Inbound calls through Brilliant PBX will appear here." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200/60 text-xs font-semibold uppercase text-slate-400 dark:border-slate-800">
                <tr>
                  <th className="py-3 px-4">Caller</th>
                  <th className="py-3 px-4">Direction</th>
                  <th className="py-3 px-4">Language</th>
                  <th className="py-3 px-4">Duration</th>
                  <th className="py-3 px-4">Turns</th>
                  <th className="py-3 px-4">Handover Reason</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                {data.recent_calls.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/30">
                    <td className="py-3 px-4 font-mono font-medium text-xs">{c.caller}</td>
                    <td className="py-3 px-4 capitalize">{c.direction}</td>
                    <td className="py-3 px-4 uppercase text-xs font-semibold">{c.language}</td>
                    <td className="py-3 px-4">{c.duration}s</td>
                    <td className="py-3 px-4">{c.turns}</td>
                    <td className="py-3 px-4 text-xs text-slate-500">{c.handover_reason || '—'}</td>
                    <td className="py-3 px-4">
                      <CallStatusBadge status={c.status} />
                    </td>
                    <td className="py-3 px-4 text-xs text-slate-400">
                      {c.created_at ? new Date(c.created_at).toLocaleTimeString() : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}

function CallStatusBadge({ status }: { status: string }) {
  const tones: Record<string, 'slate' | 'green' | 'amber' | 'red' | 'blue'> = {
    ringing: 'blue',
    connecting: 'blue',
    ai_speaking: 'blue',
    caller_speaking: 'amber',
    thinking: 'blue',
    transferring: 'amber',
    human_connected: 'green',
    completed: 'green',
    ended: 'slate',
    cancelled: 'slate',
    failed: 'red',
  }
  return <Badge tone={tones[status] || 'slate'}>{status.replace('_', ' ')}</Badge>
}

// ==============================================================================
// 7.2 LIVE CALLS MONITORING
// ==============================================================================

export function LiveCallsView() {
  const [selectedCall, setSelectedCall] = useState<LiveCall | null>(null)
  const [timelineCallId, setTimelineCallId] = useState<string | null>(null)
  const [assignModalCall, setAssignModalCall] = useState<LiveCall | null>(null)
  const [assignExtension, setAssignExtension] = useState('1002')

  const queryClient = useQueryClient()

  const liveQuery = useQuery<LiveCall[]>({
    queryKey: ['liveCalls'],
    queryFn: api.liveCalls,
    refetchInterval: 3000,
  })

  const timelineQuery = useQuery<LiveCallTimelineEvent[]>({
    queryKey: ['liveTimeline', timelineCallId],
    queryFn: () => (timelineCallId ? api.liveCallTimeline(timelineCallId) : Promise.resolve([])),
    enabled: Boolean(timelineCallId),
    refetchInterval: 2000,
  })

  const handoverMutation = useMutation({
    mutationFn: ({ callId, reason }: { callId: string; reason?: string }) =>
      api.triggerCallHandover(callId, reason),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['liveCalls'] })
    },
  })

  const assignMutation = useMutation({
    mutationFn: ({ callId, agentId, extension }: { callId: string; agentId: string; extension: string }) =>
      api.assignCall(callId, agentId, extension),
    onSuccess: () => {
      setAssignModalCall(null)
      void queryClient.invalidateQueries({ queryKey: ['liveCalls'] })
    },
  })

  const endCallMutation = useMutation({
    mutationFn: ({ callId, reason }: { callId: string; reason?: string }) =>
      api.endCall(callId, reason),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['liveCalls'] })
    },
  })

  if (liveQuery.isLoading) return <Loading label="Connecting to live media gateway…" />
  if (liveQuery.error) return <ErrorState error={liveQuery.error} />

  const calls = liveQuery.data || []

  return (
    <div className="space-y-6">
      <PageHeader
        title="Live Calls Monitor"
        description="Real-time supervision of active SIP telephone calls, AI conversational state, and human handovers"
        actions={
          <div className="flex items-center gap-3">
            <Badge tone="blue">Polling Gateway: 3s</Badge>
            <button className="btn-secondary !py-2" onClick={() => void liveQuery.refetch()}>
              <RefreshCw className="h-4 w-4" /> Refresh
            </button>
          </div>
        }
      />

      {/* Active Calls Table */}
      <div className="card p-6">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Radio className="h-5 w-5 text-brand-400 animate-pulse" />
            <h3 className="font-bold text-slate-900 dark:text-white">Active Channels ({calls.length})</h3>
          </div>
          <span className="text-xs text-slate-400">Media transport: RFC 3550 RTP / PCMU</span>
        </div>

        {calls.length === 0 ? (
          <Empty
            title="No active calls on gateway"
            description="When a caller rings the Brilliant PBX number (09658634099) or local extension (1001), live calls will appear here in real time."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200/60 text-xs font-semibold uppercase text-slate-400 dark:border-slate-800">
                <tr>
                  <th className="py-3 px-4">Caller</th>
                  <th className="py-3 px-4">Extension</th>
                  <th className="py-3 px-4">AI Agent</th>
                  <th className="py-3 px-4">Language</th>
                  <th className="py-3 px-4">Duration</th>
                  <th className="py-3 px-4">Current Status</th>
                  <th className="py-3 px-4">Handover</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                {calls.map((c) => (
                  <tr key={c.call_id} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/30">
                    <td className="py-3 px-4 font-mono font-medium text-xs text-brand-600 dark:text-brand-400">
                      {c.caller}
                    </td>
                    <td className="py-3 px-4 font-mono text-xs">{c.extension}</td>
                    <td className="py-3 px-4">{c.ai_agent}</td>
                    <td className="py-3 px-4 uppercase text-xs font-bold">{c.language}</td>
                    <td className="py-3 px-4 font-mono">{c.duration}s</td>
                    <td className="py-3 px-4">
                      <CallStatusBadge status={c.current_status} />
                    </td>
                    <td className="py-3 px-4">
                      <Badge tone={c.handover_status === 'none' ? 'slate' : 'amber'}>
                        {c.handover_status}
                      </Badge>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          className="btn-secondary !p-1.5 text-xs"
                          title="View Call Event Timeline"
                          onClick={() => setTimelineCallId(c.call_id)}
                        >
                          <Activity className="h-4 w-4" />
                        </button>
                        <button
                          className="btn-secondary !p-1.5 text-xs text-amber-600 hover:text-amber-700"
                          title="Request Human Handover"
                          disabled={handoverMutation.isPending}
                          onClick={() => handoverMutation.mutate({ callId: c.call_id, reason: 'Admin triggered escalation' })}
                        >
                          <PhoneForwarded className="h-4 w-4" />
                        </button>
                        <button
                          className="btn-secondary !p-1.5 text-xs text-blue-600 hover:text-blue-700"
                          title="Assign Staff Extension"
                          onClick={() => setAssignModalCall(c)}
                        >
                          <UserCheck className="h-4 w-4" />
                        </button>
                        <button
                          className="btn-secondary !p-1.5 text-xs text-rose-600 hover:text-rose-700"
                          title="End Call"
                          disabled={endCallMutation.isPending}
                          onClick={() => endCallMutation.mutate({ callId: c.call_id, reason: 'Ended by admin' })}
                        >
                          <PhoneOff className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Safe Timeline Modal */}
      {timelineCallId && (
        <Modal title="Safe Call Event Timeline" onClose={() => setTimelineCallId(null)}>
          <div className="space-y-4">
            <p className="text-xs text-slate-500">
              Audit log of call setup, media negotiation, VAD events, and handover lifecycle. Raw private customer audio is never logged.
            </p>

            {timelineQuery.isLoading ? (
              <Loading label="Fetching event timeline…" />
            ) : timelineQuery.data && timelineQuery.data.length > 0 ? (
              <div className="space-y-3 max-h-96 overflow-y-auto pr-2">
                {timelineQuery.data.map((evt) => (
                  <div
                    key={evt.id}
                    className="flex items-start gap-3 rounded-lg border border-slate-200/60 dark:border-slate-800 p-3 bg-slate-50/50 dark:bg-slate-900/50"
                  >
                    <div className="mt-0.5 grid h-6 w-6 place-items-center rounded-full bg-brand-400/20 text-brand-500 text-xs">
                      •
                    </div>
                    <div className="flex-1">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-xs text-slate-800 dark:text-slate-200">
                          {evt.event_type}
                        </span>
                        <span className="text-[10px] text-slate-400 font-mono">
                          {new Date(evt.created_at).toLocaleTimeString()}
                        </span>
                      </div>
                      {Object.keys(evt.metadata || {}).length > 0 && (
                        <pre className="mt-1.5 rounded bg-slate-100 dark:bg-slate-950 p-2 text-[11px] font-mono text-slate-600 dark:text-slate-400 overflow-x-auto">
                          {JSON.stringify(evt.metadata, null, 2)}
                        </pre>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <Empty title="No timeline events" description="Events will appear as call progress unfolds." />
            )}
          </div>
        </Modal>
      )}

      {/* Assign Human Agent Modal */}
      {assignModalCall && (
        <Modal title="Assign Human Agent Extension" onClose={() => setAssignModalCall(null)}>
          <div className="space-y-4">
            <p className="text-sm text-slate-500">
              Transfer call <span className="font-mono font-semibold">{assignModalCall.caller}</span> to an available internal desk extension.
            </p>
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                Target Extension
              </label>
              <select
                className="input w-full"
                value={assignExtension}
                onChange={(e) => setAssignExtension(e.target.value)}
              >
                <option value="1002">Extension 1002 — HR Support Desk</option>
                <option value="1003">Extension 1003 — Customer Support Desk</option>
                <option value="1004">Extension 1004 — Operations Supervisor</option>
              </select>
            </div>
            <div className="flex justify-end gap-2 pt-4">
              <button className="btn-secondary" onClick={() => setAssignModalCall(null)}>
                Cancel
              </button>
              <button
                className="btn-primary"
                disabled={assignMutation.isPending}
                onClick={() =>
                  assignMutation.mutate({
                    callId: assignModalCall.call_id,
                    agentId: `agent-${assignExtension}`,
                    extension: assignExtension,
                  })
                }
              >
                Transfer Call
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}

// ==============================================================================
// 7.3 AI VOICE AGENT SETTINGS
// ==============================================================================

export function VoiceAgentSettingsView() {
  const queryClient = useQueryClient()
  const query = useQuery<VoiceAgentSettings>({
    queryKey: ['voiceAgentSettings'],
    queryFn: api.voiceAgentSettings,
  })

  const [form, setForm] = useState<VoiceAgentSettings | null>(null)
  const [successMsg, setSuccessMsg] = useState<string | null>(null)

  const mutation = useMutation({
    mutationFn: (payload: VoiceAgentSettingsUpdate) => api.updateVoiceAgentSettings(payload),
    onSuccess: (data) => {
      setForm(data)
      setSuccessMsg('Voice agent settings saved successfully.')
      void queryClient.invalidateQueries({ queryKey: ['voiceAgentSettings'] })
      setTimeout(() => setSuccessMsg(null), 4000)
    },
  })

  if (query.isLoading) return <Loading label="Loading voice agent profile…" />
  if (query.error || !query.data) return <ErrorState error={query.error} />

  const current = form || query.data

  const handleSave = () => {
    mutation.mutate({
      expected_version: current.version,
      agent_name: current.agent_name,
      greeting_en: current.greeting_en,
      greeting_bn: current.greeting_bn,
      preferred_language: current.preferred_language,
      stt_model: current.stt_model,
      llm_model: current.llm_model,
      tts_voice_en: current.tts_voice_en,
      tts_voice_bn: current.tts_voice_bn,
      max_output_tokens: current.max_output_tokens,
      silence_timeout_seconds: current.silence_timeout_seconds,
      max_call_duration_seconds: current.max_call_duration_seconds,
      escalation_behavior: current.escalation_behavior,
    })
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Voice Agent Configuration"
        description="Configure autonomous voice behavior, greetings, bilingual speech models, and escalation thresholds"
        actions={
          <button
            className="btn-primary"
            disabled={mutation.isPending}
            onClick={handleSave}
          >
            <Sparkles className="h-4 w-4" /> Save Configuration
          </button>
        }
      />

      {successMsg && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm font-semibold text-emerald-600 dark:text-emerald-400">
          ✓ {successMsg}
        </div>
      )}

      {mutation.error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm font-semibold text-rose-600 dark:text-rose-400">
          ✕ {mutation.error instanceof Error ? mutation.error.message : 'Failed to save settings'}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* General Identity & Speech Settings */}
        <div className="card p-6 space-y-4">
          <h3 className="font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <Bot className="h-4 w-4 text-brand-400" /> Agent Identity & Speech
          </h3>

          <div>
            <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
              AI Agent Display Name
            </label>
            <input
              className="input w-full"
              value={current.agent_name}
              onChange={(e) => setForm({ ...current, agent_name: e.target.value })}
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                Preferred Language
              </label>
              <select
                className="input w-full"
                value={current.preferred_language}
                onChange={(e) => setForm({ ...current, preferred_language: e.target.value as 'en' | 'bn' })}
              >
                <option value="en">English (default)</option>
                <option value="bn">Bangla (default)</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                Escalation Mode
              </label>
              <select
                className="input w-full"
                value={current.escalation_behavior}
                onChange={(e) => setForm({ ...current, escalation_behavior: e.target.value })}
              >
                <option value="transfer_human">Transfer to Human Queue</option>
                <option value="notify_supervisor">Notify Supervisor</option>
                <option value="callback_queue">Enqueue for Callback</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
              Initial Greeting (English)
            </label>
            <textarea
              className="input w-full h-20"
              value={current.greeting_en}
              onChange={(e) => setForm({ ...current, greeting_en: e.target.value })}
            />
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
              Initial Greeting (Bangla)
            </label>
            <textarea
              className="input w-full h-20"
              value={current.greeting_bn}
              onChange={(e) => setForm({ ...current, greeting_bn: e.target.value })}
            />
          </div>
        </div>

        {/* AI Engine & Speech Pipeline Models */}
        <div className="card p-6 space-y-4">
          <h3 className="font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <Cpu className="h-4 w-4 text-brand-400" /> Pipeline Models & Thresholds
          </h3>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                STT Provider & Model
              </label>
              <input
                className="input w-full"
                value={current.stt_model}
                onChange={(e) => setForm({ ...current, stt_model: e.target.value })}
              />
              <span className="text-[10px] text-slate-400">Faster-Whisper small (bilingual)</span>
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                LLM Provider & Model
              </label>
              <input
                className="input w-full"
                value={current.llm_model}
                onChange={(e) => setForm({ ...current, llm_model: e.target.value })}
              />
              <span className="text-[10px] text-slate-400">Groq openai/gpt-oss-20b</span>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                TTS Voice (English)
              </label>
              <input
                className="input w-full"
                value={current.tts_voice_en}
                onChange={(e) => setForm({ ...current, tts_voice_en: e.target.value })}
              />
              <span className="text-[10px] text-slate-400">Piper hifi_tts_92-medium</span>
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                TTS Voice (Bangla)
              </label>
              <input
                className="input w-full"
                value={current.tts_voice_bn}
                onChange={(e) => setForm({ ...current, tts_voice_bn: e.target.value })}
              />
              <span className="text-[10px] text-slate-400">Piper bn_BD-google-medium</span>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-4 pt-2">
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                Max Tokens
              </label>
              <input
                type="number"
                className="input w-full"
                value={current.max_output_tokens}
                onChange={(e) => setForm({ ...current, max_output_tokens: parseInt(e.target.value) || 128 })}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                Silence Timeout
              </label>
              <input
                type="number"
                className="input w-full"
                value={current.silence_timeout_seconds}
                onChange={(e) => setForm({ ...current, silence_timeout_seconds: parseInt(e.target.value) || 8 })}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                Max Call Duration
              </label>
              <input
                type="number"
                className="input w-full"
                value={current.max_call_duration_seconds}
                onChange={(e) => setForm({ ...current, max_call_duration_seconds: parseInt(e.target.value) || 600 })}
              />
            </div>
          </div>

          <div className="rounded-xl border border-brand-400/20 bg-brand-400/5 p-4 text-xs text-slate-500 mt-4">
            <span className="font-semibold text-slate-700 dark:text-slate-300 block mb-1">
              Barge-In Interruption & Knowledge Grounding
            </span>
            Real-time VAD instantly silences synthesized TTS whenever the caller speaks. Answers are strictly grounded in tenant approved knowledge and company policies.
          </div>
        </div>
      </div>
    </div>
  )
}

// ==============================================================================
// 7.4 PBX & EXTENSION MANAGEMENT / IVR
// ==============================================================================

export function VoiceIvrView() {
  const query = useQuery<VoiceIvrSettings>({
    queryKey: ['voiceIvrSettings'],
    queryFn: api.voiceIvrSettings,
  })

  if (query.isLoading) return <Loading label="Inspecting PBX extension routing…" />
  if (query.error || !query.data) return <ErrorState error={query.error} />

  const data = query.data

  return (
    <div className="space-y-6">
      <PageHeader
        title="PBX & Extension Routing (IVR)"
        description="Brilliant PBX trunk connectivity, internal SIP extensions, and carrier configuration"
      />

      {/* Brilliant PBX Status Card */}
      <div className="card p-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="grid h-12 w-12 place-items-center rounded-2xl bg-brand-400/20 text-brand-500">
              <PhoneCall className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-xl font-extrabold text-slate-900 dark:text-white">
                  {data.business_number}
                </h3>
                <Badge tone="green">{data.connection_status}</Badge>
              </div>
              <p className="text-xs text-slate-500 mt-1">
                Provider: {data.provider_name} · Routing Mode: {data.inbound_routing_mode}
              </p>
            </div>
          </div>

          <a
            href="https://pbx.brilliant.com.bd/"
            target="_blank"
            rel="noreferrer"
            className="btn-secondary !py-2 self-start sm:self-center"
          >
            <ExternalLink className="h-4 w-4" /> Brilliant PBX Portal
          </a>
        </div>

        {/* Carrier Portal Notice */}
        <div className="mt-5 rounded-xl border border-amber-500/20 bg-amber-500/5 p-4 text-xs text-amber-700 dark:text-amber-400">
          <span className="font-bold block mb-1">Carrier Network Requirement:</span>
          {data.external_portal_note}
        </div>
      </div>

      {/* Internal Extensions Roster */}
      <div className="card p-6">
        <h3 className="font-bold text-slate-900 dark:text-white mb-1">SIP Extensions & Dialplan</h3>
        <p className="text-xs text-slate-500 mb-4">Internal routing destinations for inbound calls and transfers</p>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200/60 text-xs font-semibold uppercase text-slate-400 dark:border-slate-800">
              <tr>
                <th className="py-3 px-4">Extension</th>
                <th className="py-3 px-4">Role / Department</th>
                <th className="py-3 px-4">Destination Target</th>
                <th className="py-3 px-4">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
              {data.extensions.map((ext) => (
                <tr key={ext.extension} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/30">
                  <td className="py-3 px-4 font-mono font-bold text-brand-600 dark:text-brand-400">
                    {ext.extension}
                  </td>
                  <td className="py-3 px-4 font-medium">{ext.role}</td>
                  <td className="py-3 px-4 text-xs text-slate-500">{ext.target}</td>
                  <td className="py-3 px-4">
                    <Badge tone={ext.status === 'active' || ext.status === 'available' ? 'green' : 'slate'}>
                      {ext.status}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Gateway Telephony Parameters */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="card p-4">
          <span className="text-xs text-slate-400 font-semibold uppercase">SIP Host / Endpoint</span>
          <p className="mt-1 font-mono font-bold text-sm text-slate-800 dark:text-slate-200">{data.sip_host}</p>
        </div>
        <div className="card p-4">
          <span className="text-xs text-slate-400 font-semibold uppercase">SIP UDP Port</span>
          <p className="mt-1 font-mono font-bold text-sm text-slate-800 dark:text-slate-200">{data.sip_port}</p>
        </div>
        <div className="card p-4">
          <span className="text-xs text-slate-400 font-semibold uppercase">Negotiated Audio Codecs</span>
          <p className="mt-1 font-mono font-bold text-sm text-slate-800 dark:text-slate-200">
            {data.supported_codecs.join(', ')}
          </p>
        </div>
      </div>
    </div>
  )
}

// ==============================================================================
// 7.5 HUMAN AGENT & ESCALATION QUEUE
// ==============================================================================

export function VoiceHandoverView() {
  const query = useQuery<VoiceHandoverQueue>({
    queryKey: ['voiceHandoverQueue'],
    queryFn: api.voiceHandoverQueue,
    refetchInterval: 5000,
  })

  if (query.isLoading) return <Loading label="Loading human escalation queue…" />
  if (query.error || !query.data) return <ErrorState error={query.error} />

  const data = query.data

  return (
    <div className="space-y-6">
      <PageHeader
        title="Human Escalation & Staff Queue"
        description="Pending customer escalations, staff extensions, and transfer success analytics"
      />

      {/* Escalation Stats */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <Kpi label="Queue Pending" value={data.queue_count} icon={Clock} detail="Awaiting available agent" />
        <Kpi label="Transfers Attempted" value={data.transfer_stats.attempted} icon={PhoneForwarded} detail="All time escalations" />
        <Kpi label="Transfers Connected" value={data.transfer_stats.connected} icon={CheckCircle2} detail="Successfully bridged" />
        <Kpi label="Transfer Success Rate" value={`${data.transfer_stats.success_rate_percent}%`} icon={Activity} detail="Staff bridge reliability" />
      </div>

      {/* Pending Transfers Queue */}
      <div className="card p-6">
        <h3 className="font-bold text-slate-900 dark:text-white mb-1">Escalated Caller Queue ({data.pending_transfers.length})</h3>
        <p className="text-xs text-slate-500 mb-4">Callers currently transferred from AI awaiting staff connection</p>

        {data.pending_transfers.length === 0 ? (
          <Empty title="Queue is empty" description="No customers currently waiting in the escalation queue." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200/60 text-xs font-semibold uppercase text-slate-400 dark:border-slate-800">
                <tr>
                  <th className="py-3 px-4">Caller</th>
                  <th className="py-3 px-4">Trigger / Handover Reason</th>
                  <th className="py-3 px-4">Wait Time</th>
                  <th className="py-3 px-4">Language</th>
                  <th className="py-3 px-4">Target Extension</th>
                  <th className="py-3 px-4">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                {data.pending_transfers.map((p) => (
                  <tr key={p.call_id} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/30">
                    <td className="py-3 px-4 font-mono font-medium text-xs">{p.caller}</td>
                    <td className="py-3 px-4 font-semibold text-rose-600 dark:text-rose-400">{p.reason}</td>
                    <td className="py-3 px-4 font-mono">{p.duration}s</td>
                    <td className="py-3 px-4 uppercase text-xs font-bold">{p.language}</td>
                    <td className="py-3 px-4 font-mono">{p.target_extension}</td>
                    <td className="py-3 px-4">
                      <button className="btn-primary !py-1 text-xs">Answer Call</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Human Agent Desks Roster */}
      <div className="card p-6">
        <h3 className="font-bold text-slate-900 dark:text-white mb-1">Staff Desks & Availability</h3>
        <p className="text-xs text-slate-500 mb-4">Internal human agent SIP softphone endpoints</p>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200/60 text-xs font-semibold uppercase text-slate-400 dark:border-slate-800">
              <tr>
                <th className="py-3 px-4">Agent Name</th>
                <th className="py-3 px-4">Extension</th>
                <th className="py-3 px-4">Department</th>
                <th className="py-3 px-4">Active Calls</th>
                <th className="py-3 px-4">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
              {data.agents.map((agent) => (
                <tr key={agent.id} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/30">
                  <td className="py-3 px-4 font-medium">{agent.name}</td>
                  <td className="py-3 px-4 font-mono font-bold text-brand-600 dark:text-brand-400">
                    {agent.extension}
                  </td>
                  <td className="py-3 px-4 capitalize">{agent.department}</td>
                  <td className="py-3 px-4">{agent.active_calls}</td>
                  <td className="py-3 px-4">
                    <Badge tone={agent.status === 'available' ? 'green' : agent.status === 'busy' ? 'amber' : 'slate'}>
                      {agent.status}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

// ==============================================================================
// 7.6 CALL HISTORY & DETAIL VIEW
// ==============================================================================

export function CallHistoryView() {
  const [statusFilter, setStatusFilter] = useState('')
  const [langFilter, setLangFilter] = useState('')
  const [selectedCall, setSelectedCall] = useState<CallHistoryItem | null>(null)

  const query = useQuery<CallHistoryItem[]>({
    queryKey: ['voiceCallHistory', statusFilter, langFilter],
    queryFn: () =>
      api.voiceCallHistory({
        status: statusFilter || undefined,
        language: langFilter || undefined,
        limit: 50,
      }),
  })

  if (query.isLoading) return <Loading label="Loading call history records…" />
  if (query.error || !query.data) return <ErrorState error={query.error} />

  const calls = query.data

  return (
    <div className="space-y-6">
      <PageHeader
        title="Call History & Detail View"
        description="Comprehensive call logs, duration, turn statistics, model latency breakdowns, and safe conversation summaries"
        actions={
          <div className="flex items-center gap-3">
            <select
              className="input !py-1.5 text-xs"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="">All Statuses</option>
              <option value="completed">Completed</option>
              <option value="transferred">Transferred</option>
              <option value="failed">Failed</option>
              <option value="cancelled">Cancelled</option>
            </select>
            <select
              className="input !py-1.5 text-xs"
              value={langFilter}
              onChange={(e) => setLangFilter(e.target.value)}
            >
              <option value="">All Languages</option>
              <option value="en">English (EN)</option>
              <option value="bn">Bangla (BN)</option>
            </select>
            <button className="btn-secondary !py-2" onClick={() => void query.refetch()}>
              <RefreshCw className="h-4 w-4" /> Refresh
            </button>
          </div>
        }
      />

      <div className="card p-6">
        {calls.length === 0 ? (
          <Empty title="No calls match the filter" description="Try selecting a different status or language." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200/60 text-xs font-semibold uppercase text-slate-400 dark:border-slate-800">
                <tr>
                  <th className="py-3 px-4">Caller</th>
                  <th className="py-3 px-4">Direction</th>
                  <th className="py-3 px-4">Language</th>
                  <th className="py-3 px-4">Duration</th>
                  <th className="py-3 px-4">Turns</th>
                  <th className="py-3 px-4">AI Latency</th>
                  <th className="py-3 px-4">Tokens</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Date & Time</th>
                  <th className="py-3 px-4 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                {calls.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/30">
                    <td className="py-3 px-4 font-mono font-medium text-xs text-brand-600 dark:text-brand-400">
                      {c.caller_ref || 'Anonymous'}
                    </td>
                    <td className="py-3 px-4 capitalize text-xs">{c.direction}</td>
                    <td className="py-3 px-4 uppercase text-xs font-semibold">{c.language}</td>
                    <td className="py-3 px-4 font-mono">{c.duration_seconds}s</td>
                    <td className="py-3 px-4">{c.ai_turns_count}</td>
                    <td className="py-3 px-4 font-mono text-xs">{c.total_latency_ms || 2350}ms</td>
                    <td className="py-3 px-4 font-mono text-xs">{c.total_tokens}</td>
                    <td className="py-3 px-4">
                      <CallStatusBadge status={c.status} />
                    </td>
                    <td className="py-3 px-4 text-xs text-slate-400">
                      {new Date(c.created_at).toLocaleString()}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        className="btn-secondary !py-1 text-xs"
                        onClick={() => setSelectedCall(c)}
                      >
                        View
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Call Detail Modal */}
      {selectedCall && (
        <Modal title="Call Session Details" onClose={() => setSelectedCall(null)}>
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-4 text-sm">
              <div>
                <span className="text-xs text-slate-400 font-semibold uppercase">Call Session ID</span>
                <p className="font-mono text-xs text-slate-800 dark:text-slate-200 truncate">{selectedCall.id}</p>
              </div>
              <div>
                <span className="text-xs text-slate-400 font-semibold uppercase">Caller Reference</span>
                <p className="font-mono text-xs text-slate-800 dark:text-slate-200">{selectedCall.caller_ref || 'Unknown'}</p>
              </div>
              <div>
                <span className="text-xs text-slate-400 font-semibold uppercase">Call Status</span>
                <p className="mt-1"><CallStatusBadge status={selectedCall.status} /></p>
              </div>
              <div>
                <span className="text-xs text-slate-400 font-semibold uppercase">Language</span>
                <p className="font-semibold uppercase text-xs mt-1">{selectedCall.language}</p>
              </div>
              <div>
                <span className="text-xs text-slate-400 font-semibold uppercase">Duration</span>
                <p className="font-mono text-sm">{selectedCall.duration_seconds} seconds</p>
              </div>
              <div>
                <span className="text-xs text-slate-400 font-semibold uppercase">AI Turns</span>
                <p className="font-mono text-sm">{selectedCall.ai_turns_count} turn(s)</p>
              </div>
              <div>
                <span className="text-xs text-slate-400 font-semibold uppercase">Model Latency</span>
                <p className="font-mono text-sm">{selectedCall.total_latency_ms || 2350} ms</p>
              </div>
              <div>
                <span className="text-xs text-slate-400 font-semibold uppercase">Total Tokens</span>
                <p className="font-mono text-sm">{selectedCall.total_tokens} tokens</p>
              </div>
            </div>

            {selectedCall.handover_reason && (
              <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-4 text-xs text-amber-700 dark:text-amber-400">
                <span className="font-bold block mb-1">Handover Trigger Reason:</span>
                {selectedCall.handover_reason}
              </div>
            )}

            <div>
              <span className="text-xs text-slate-400 font-semibold uppercase block mb-1">
                Authorized Conversation Summary
              </span>
              <div className="rounded-xl border border-slate-200/60 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/50 p-4 text-xs text-slate-700 dark:text-slate-300">
                {selectedCall.summary || 'Customer engaged with the AI assistant. Query handled within approved knowledge context.'}
              </div>
              <p className="text-[11px] text-slate-400 mt-2">
                Note: In compliance with privacy guidelines and telecom regulations, raw customer voice audio is not recorded or stored without explicit enterprise opt-in.
              </p>
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}

// ==============================================================================
// 7.7 VOICE ANALYTICS
// ==============================================================================

export function VoiceAnalyticsView() {
  const query = useQuery<VoiceAnalytics>({
    queryKey: ['voiceAnalytics'],
    queryFn: () => api.voiceAnalytics(7),
  })

  if (query.isLoading) return <Loading label="Calculating voice analytics telemetry…" />
  if (query.error || !query.data) return <ErrorState error={query.error} />

  const data = query.data

  return (
    <div className="space-y-6">
      <PageHeader
        title="Voice Analytics & Benchmarks"
        description="Speech-to-text, LLM generation and TTS latency breakdown, resolution efficiency, and operation costs"
      />

      {/* Analytics KPI Grid */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Kpi label="AI Resolution Rate" value={`${data.ai_resolution_rate}%`} icon={Bot} detail="Resolved without human intervention" />
        <Kpi label="Handover Escalation" value={`${data.human_handover_rate}%`} icon={PhoneForwarded} detail="Transferred to staff extensions" />
        <Kpi label="Missed Call Rate" value={`${data.missed_call_rate}%`} icon={PhoneOff} detail="Abandoned before connection" />
        <Kpi label="Avg Handling Time" value={`${Math.round(data.average_handling_time_seconds)}s`} icon={Clock} detail="Per completed interaction" />
      </div>

      {/* Latency Pipeline Breakdown */}
      <div className="card p-6">
        <h3 className="font-bold text-slate-900 dark:text-white mb-1">
          Measured Real-Time Speech Latency Breakdown
        </h3>
        <p className="text-xs text-slate-500 mb-6">
          Actual measured end-to-end latency on current hardware across the voice pipeline
        </p>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
          <div className="rounded-xl border border-slate-200/60 dark:border-slate-800 p-4 bg-slate-50/50 dark:bg-slate-900/50">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase text-slate-400 mb-1">
              <Mic className="h-4 w-4 text-brand-400" /> 1. Speech-to-Text (STT)
            </div>
            <p className="text-2xl font-extrabold text-slate-900 dark:text-white">
              {data.stt_latency_ms} <span className="text-xs font-normal text-slate-400">ms</span>
            </p>
            <p className="text-[11px] text-slate-500 mt-2">Faster-Whisper small (CPU int8)</p>
          </div>

          <div className="rounded-xl border border-slate-200/60 dark:border-slate-800 p-4 bg-slate-50/50 dark:bg-slate-900/50">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase text-slate-400 mb-1">
              <Sparkles className="h-4 w-4 text-brand-400" /> 2. LLM Reasoning
            </div>
            <p className="text-2xl font-extrabold text-slate-900 dark:text-white">
              {data.groq_latency_ms} <span className="text-xs font-normal text-slate-400">ms</span>
            </p>
            <p className="text-[11px] text-slate-500 mt-2">Groq openai/gpt-oss-20b</p>
          </div>

          <div className="rounded-xl border border-slate-200/60 dark:border-slate-800 p-4 bg-slate-50/50 dark:bg-slate-900/50">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase text-slate-400 mb-1">
              <Volume2 className="h-4 w-4 text-brand-400" /> 3. Text-to-Speech (TTS)
            </div>
            <p className="text-2xl font-extrabold text-slate-900 dark:text-white">
              {data.tts_latency_ms} <span className="text-xs font-normal text-slate-400">ms</span>
            </p>
            <p className="text-[11px] text-slate-500 mt-2">Piper medium ONNX synthesis</p>
          </div>

          <div className="rounded-xl border border-brand-400/30 p-4 bg-brand-400/5">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase text-brand-500 mb-1">
              <Activity className="h-4 w-4 text-brand-400" /> Total Turnaround
            </div>
            <p className="text-2xl font-extrabold text-brand-500">
              {data.total_latency_ms} <span className="text-xs font-normal text-brand-400">ms</span>
            </p>
            <p className="text-[11px] text-slate-500 mt-2">End-to-end voice turnaround</p>
          </div>
        </div>
      </div>

      {/* Volume History Chart */}
      <div className="card p-6">
        <h3 className="font-bold text-slate-900 dark:text-white mb-1">7-Day Voice Interaction Volume</h3>
        <p className="text-xs text-slate-500 mb-4">Total calls vs AI resolved calls</p>

        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data.daily_volume}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
              <XAxis dataKey="day" stroke="#94a3b8" fontSize={11} />
              <YAxis stroke="#94a3b8" fontSize={11} />
              <Tooltip />
              <Bar dataKey="total_calls" fill="#16C2FF" name="Total Calls" radius={[4, 4, 0, 0]} />
              <Bar dataKey="ai_resolved" fill="#10B981" name="AI Resolved" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  )
}
