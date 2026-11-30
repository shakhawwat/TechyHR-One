import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import {
  Activity,
  AlertCircle,
  Bot,
  BrainCircuit,
  Building2,
  CheckCheck,
  CircleDollarSign,
  Clock3,
  Edit3,
  FileCheck2,
  Gauge,
  HandHelping,
  Inbox,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageCircle,
  Moon,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Sparkles,
  Sun,
  Trash2,
  Users,
  Zap,
  PhoneCall,
  Radio,
  History,
  Server,
  UserCheck,
  BarChart3,
} from 'lucide-react'
import {
  VoiceDashboardView,
  LiveCallsView,
  VoiceAgentSettingsView,
  VoiceIvrView,
  VoiceHandoverView,
  CallHistoryView,
  VoiceAnalyticsView,
} from './components/voice/VoiceCallCenter'
import { api, ApiError } from './lib/api'
import type {
  Conversation,
  Draft,
  HandoverRule,
  Knowledge,
  Message,
  Operations,
  RuleAuditEvent,
  RuleSimulationResult,
} from './lib/types'
import { TENANT_ID } from './lib/types'
import { useAuth } from './lib/auth'
import {
  Badge,
  Empty,
  ErrorState,
  Kpi,
  Loading,
  Modal,
  PageHeader,
  Unavailable,
  cn,
} from './components/ui'

export const nav = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/inbox', label: 'WhatsApp Inbox', icon: Inbox },
  { to: '/voice/dashboard', label: 'Voice Dashboard', icon: PhoneCall },
  { to: '/voice/live-calls', label: 'Live Voice Calls', icon: Radio },
  { to: '/voice/call-history', label: 'Voice Call History', icon: History },
  { to: '/voice/agents', label: 'Voice Agent Settings', icon: Bot },
  { to: '/voice/ivr', label: 'PBX & Extension IVR', icon: Server },
  { to: '/voice/handover', label: 'Voice Escalation Queue', icon: UserCheck },
  { to: '/voice/analytics', label: 'Voice Analytics', icon: BarChart3 },
  { to: '/ai', label: 'AI Control Center', icon: BrainCircuit },
  { to: '/handover-rules', label: 'Handover rules', icon: Settings2 },
  { to: '/knowledge', label: 'Knowledge', icon: FileCheck2 },
  { to: '/approvals', label: 'Draft approvals', icon: CheckCheck },
  { to: '/organizations', label: 'Organizations', icon: Building2 },
  { to: '/employees', label: 'Employees', icon: Users },
  { to: '/hr', label: 'HR operations', icon: Activity },
]

function Login() {
  const { login } = useAuth()
  return (
    <main className="relative grid min-h-screen place-items-center overflow-hidden bg-[#07111f] p-6 text-white">
      <div className="absolute left-1/4 top-1/4 h-80 w-80 rounded-full bg-brand-400/20 blur-[100px]" />
      <div className="relative w-full max-w-md rounded-3xl border border-white/10 bg-white/[.06] p-9 shadow-2xl backdrop-blur-xl">
        <Brand />
        <div className="my-8 border-t border-white/10" />
        <Badge tone="blue">Secure administration</Badge>
        <h1 className="mt-4 text-3xl font-extrabold tracking-tight">
          Everything your people operation needs.
        </h1>
        <p className="mt-3 text-sm leading-6 text-slate-300">
          Sign in with your TechyHR One administrator account. Keycloak handles MFA and your access
          stays tenant-scoped.
        </p>
        <button className="btn-primary mt-8 w-full py-3" onClick={() => void login()}>
          <ShieldCheck className="h-5 w-5" />
          Continue with Keycloak
        </button>
        <p className="mt-5 text-center text-xs text-slate-500">
          Authorization Code + PKCE · No browser-stored access token
        </p>
      </div>
    </main>
  )
}

function Brand({ small = false }: { small?: boolean }) {
  return (
    <div className="flex items-center gap-3">
      <div
        className={cn(
          'grid place-items-center rounded-xl bg-brand-400 text-slate-950 shadow-lg shadow-brand-400/20',
          small ? 'h-8 w-8' : 'h-10 w-10',
        )}
      >
        <Zap className={small ? 'h-4 w-4' : 'h-5 w-5'} fill="currentColor" />
      </div>
      <div>
        <div className={cn('font-extrabold tracking-tight', small ? 'text-sm' : 'text-lg')}>
          TechyHR One
        </div>
        {!small && <div className="text-xs text-slate-400">by Techy Fellow Limited</div>}
      </div>
    </div>
  )
}

function Shell({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(false),
    [mobile, setMobile] = useState(false),
    [dark, setDark] = useState(false)
  const { claims, logout } = useAuth(),
    location = useLocation()
  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
  }, [dark])
  const current = nav.find((x) => x.to === location.pathname)?.label || 'Administration'
  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 dark:bg-[#07111f] dark:text-slate-100">
      {mobile && (
        <button
          aria-label="Close navigation"
          className="fixed inset-0 z-30 bg-slate-950/40 lg:hidden"
          onClick={() => setMobile(false)}
        />
      )}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-40 flex flex-col border-r border-slate-800 bg-[#0b1728] text-slate-300 transition-all duration-200',
          collapsed ? 'w-[76px]' : 'w-64',
          mobile ? 'translate-x-0' : '-translate-x-full lg:translate-x-0',
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-white/5 px-5">
          <Brand small={collapsed} />
          {!collapsed && (
            <button
              className="hidden rounded-lg p-1.5 hover:bg-white/5 lg:block"
              onClick={() => setCollapsed(true)}
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )}
          {collapsed && (
            <button
              className="absolute -right-3 top-20 hidden rounded-full border border-slate-700 bg-slate-900 p-1.5 lg:block"
              onClick={() => setCollapsed(false)}
            >
              <PanelLeftOpen className="h-3 w-3" />
            </button>
          )}
        </div>
        <nav className="flex-1 space-y-1 overflow-y-auto p-3">
          {nav.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              onClick={() => setMobile(false)}
              title={collapsed ? label : undefined}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition',
                  isActive
                    ? 'bg-brand-400 text-slate-950 shadow-lg shadow-brand-400/10'
                    : 'hover:bg-white/5 hover:text-white',
                  collapsed && 'justify-center',
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-white/5 p-3">
          <div
            className={cn(
              'rounded-xl bg-white/5 p-3',
              collapsed && 'grid place-items-center p-2',
            )}
          >
            <div className="grid h-8 w-8 place-items-center rounded-full bg-brand-400/15 text-xs font-bold text-brand-400">
              {(claims?.preferred_username || 'A').slice(0, 2).toUpperCase()}
            </div>
            {!collapsed && (
              <div className="mt-2 truncate text-xs">
                <b className="block text-slate-200">
                  {claims?.preferred_username || 'Administrator'}
                </b>
                <span className="text-slate-500">Tenant administrator</span>
              </div>
            )}
          </div>
        </div>
      </aside>
      <div className={cn('transition-all duration-200', collapsed ? 'lg:pl-[76px]' : 'lg:pl-64')}>
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200/80 bg-white/90 px-4 backdrop-blur-xl dark:border-slate-800 dark:bg-[#07111f]/90 sm:px-6">
          <button className="btn-secondary !p-2 lg:hidden" onClick={() => setMobile(true)}>
            <Menu className="h-4 w-4" />
          </button>
          <div className="hidden text-sm text-slate-400 sm:block">
            TechyHR One <span className="mx-2">/</span>{' '}
            <b className="text-slate-700 dark:text-slate-200">{current}</b>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <label className="relative hidden md:block">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input className="input w-60 pl-9" placeholder="Search workspace…" />
            </label>
            <button
              aria-label="Toggle theme"
              className="btn-secondary !p-2"
              onClick={() => setDark(!dark)}
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <button className="btn-secondary !p-2" onClick={logout}>
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </header>
        <main className="page-enter mx-auto max-w-[1600px] p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  )
}

function Dashboard() {
  const ops = useQuery({ queryKey: ['operations'], queryFn: api.operations, refetchInterval: 15000 }),
    conversations = useQuery({
      queryKey: ['conversations'],
      queryFn: api.conversations,
      refetchInterval: 15000,
    }),
    drafts = useQuery({ queryKey: ['drafts'], queryFn: api.drafts }),
    settings = useQuery({ queryKey: ['settings'], queryFn: api.settings })
  if (ops.isLoading) return <Loading />
  if (ops.error) return <ErrorState error={ops.error} />
  const o = ops.data!,
    allConversations = conversations.data || [],
    active = allConversations.filter((x) => x.status === 'open' && !x.ai_paused && !x.assigned_agent_id).length,
    handoffs = allConversations.filter((x) => x.ai_paused || x.assigned_agent_id).length,
    pending = (drafts.data || []).filter((x) => x.approval_status === 'pending').length
  const chart = [
    { name: 'Incoming', value: o.incoming_messages },
    { name: 'Processed', value: o.completed_ai_jobs },
    { name: 'Drafts', value: o.ai_generated_drafts },
    { name: 'Approved', value: o.approved_drafts },
  ]
  return (
    <>
      <PageHeader
        title="Good day, Administrator"
        description="Live operational view for Techy Fellow Limited"
        actions={
          <div className="flex items-center gap-2">
            <Badge tone={settings.data?.mode === 'auto' ? 'green' : settings.data?.mode === 'suggest' ? 'blue' : 'amber'}>
              AI Mode · {settings.data?.mode?.toUpperCase() || '—'}
            </Badge>
            {settings.data?.mode === 'auto' && (
              <Badge tone="green">Autonomous Live</Badge>
            )}
          </div>
        }
      />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Active AI conversations" value={active} icon={Bot} detail="AI replies autonomously without human gating." />
        <Kpi label="Human handoffs" value={handoffs} icon={HandHelping} detail="Transferred to staff per critical escalation rules." />
        <Kpi label="WhatsApp incoming" value={o.incoming_messages} icon={Inbox} />
        <Kpi label="AI processed jobs" value={o.completed_ai_jobs} icon={Activity} />
        <Kpi label="Pending drafts" value={pending} icon={Clock3} />
        <Kpi label="AI token usage" value={o.total_tokens.toLocaleString()} icon={Gauge} />
        <Kpi
          label="Estimated cost"
          value={o.estimated_cost_usd ? `$${Number(o.estimated_cost_usd).toFixed(4)}` : '$0.0000'}
          icon={CircleDollarSign}
        />
        <Kpi label="Failed jobs" value={o.failed_ai_jobs} icon={AlertCircle} />
      </div>
      <div className="mt-6 grid gap-6 xl:grid-cols-[1.5fr_1fr]">
        <div className="card p-5">
          <div className="mb-5">
            <h2 className="font-bold">Conversation & AI activity</h2>
            <p className="text-xs text-slate-500">Current cumulative backend counters</p>
          </div>
          <div className="h-72">
            <ResponsiveContainer>
              <AreaChart data={chart}>
                <defs>
                  <linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0" stopColor="#16C2FF" stopOpacity={0.45} />
                    <stop offset="1" stopColor="#16C2FF" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#dbe3ee" />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Area dataKey="value" stroke="#00aeea" fill="url(#g)" strokeWidth={3} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="card p-5">
          <h2 className="font-bold">System status</h2>
          <div className="mt-5 space-y-4">
            {[
              ['FastAPI backend', 'Operational'],
              ['PostgreSQL RLS', 'Forced & Connected'],
              ['Keycloak OIDC', 'Protected (PKCE)'],
              ['AI Workflow Engine', 'LangGraph (8 nodes)'],
              ['LLM Model Provider', 'Groq (openai/gpt-oss-20b)'],
              ['WhatsApp queue', `${o.queued_deliveries} queued`],
              ['Ambiguous deliveries', String(o.ambiguous_deliveries)],
            ].map(([a, b], i) => (
              <div
                key={a}
                className="flex items-center justify-between border-b border-slate-100 pb-3 text-sm dark:border-slate-800"
              >
                <span>{a}</span>
                <Badge tone={i === 6 && Number(b) > 0 ? 'amber' : 'green'}>{b}</Badge>
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <RecentConversations data={allConversations} />
        <PendingDrafts
          data={(drafts.data || []).filter((x) => x.approval_status === 'pending').slice(0, 5)}
        />
      </div>
    </>
  )
}

function RecentConversations({ data }: { data: Conversation[] }) {
  return (
    <div className="card p-5">
      <h2 className="font-bold">Latest support conversations</h2>
      <div className="mt-4 divide-y divide-slate-100 dark:divide-slate-800">
        {data.slice(0, 5).map((c) => (
          <div key={c.id} className="flex items-center gap-3 py-3">
            <div
              className={cn(
                'grid h-9 w-9 place-items-center rounded-full',
                c.ai_paused ? 'bg-amber-100 text-amber-700' : 'bg-emerald-100 text-emerald-700',
              )}
            >
              {c.ai_paused ? <HandHelping className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold">
                Customer {c.external_participant_id ? `+${c.external_participant_id}` : c.id.slice(0, 8)}
              </p>
              <p className="text-xs text-slate-500">{new Date(c.last_message_at).toLocaleString()}</p>
            </div>
            <div className="flex gap-1.5">
              <Badge tone={c.ai_paused ? 'amber' : 'green'}>
                {c.ai_paused ? 'Human Managed' : 'AI Active'}
              </Badge>
              <Badge tone={c.status === 'open' ? 'green' : 'slate'}>{c.status}</Badge>
            </div>
          </div>
        ))}
        {!data.length && <Empty />}
      </div>
    </div>
  )
}

function PendingDrafts({ data }: { data: Draft[] }) {
  return (
    <div className="card p-5">
      <h2 className="font-bold">Pending approvals</h2>
      <div className="mt-4 divide-y divide-slate-100 dark:divide-slate-800">
        {data.map((d) => (
          <div key={d.id} className="py-3">
            <div className="flex justify-between">
              <b className="text-sm">{(d.intent || 'AI reply').replaceAll('_', ' ')}</b>
              <Badge tone="amber">pending</Badge>
            </div>
            <p className="mt-1 line-clamp-2 text-xs text-slate-500">{d.draft_body}</p>
          </div>
        ))}
        {!data.length && <Empty title="Approval queue clear" />}
      </div>
    </div>
  )
}

function InboxPage() {
  const [selected, setSelected] = useState<string | null>(null),
    [filter, setFilter] = useState(''),
    [editingSummary, setEditingSummary] = useState(false),
    [summaryText, setSummaryText] = useState(''),
    [outboundText, setOutboundText] = useState('')

  const qc = useQueryClient()
  const cs = useQuery({
    queryKey: ['conversations'],
    queryFn: api.conversations,
    refetchInterval: 2500,
    refetchIntervalInBackground: true,
  })
  const activeConversation = (cs.data || []).find((c) => c.id === (selected || cs.data?.[0]?.id))
  const id = activeConversation?.id || null

  const ms = useQuery({
    queryKey: ['messages', id],
    queryFn: () => api.messages(id!),
    enabled: !!id,
    refetchInterval: 2000,
    refetchIntervalInBackground: true,
  })
  const ds = useQuery({
    queryKey: ['conversationDrafts', id],
    queryFn: () => api.conversationDrafts(id!),
    enabled: !!id,
    refetchInterval: 3000,
    refetchIntervalInBackground: true,
  })

  useEffect(() => {
    if (activeConversation?.last_message_at && id) {
      void qc.invalidateQueries({ queryKey: ['messages', id] })
      void qc.invalidateQueries({ queryKey: ['conversationDrafts', id] })
    }
  }, [activeConversation?.last_message_at, id, qc])

  const sendMutation = useMutation({
    mutationFn: (text: string) => api.sendMessage(id!, text),
    onSuccess: () => {
      setOutboundText('')
      void qc.invalidateQueries({ queryKey: ['messages', id] })
      void qc.invalidateQueries({ queryKey: ['conversations'] })
    },
  })

  const resumeMutation = useMutation({
    mutationFn: (convId: string) => api.resumeAi(convId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['conversations'] })
      void qc.invalidateQueries({ queryKey: ['messages', id] })
    },
  })

  const summaryMutation = useMutation({
    mutationFn: ({ convId, text, version }: { convId: string; text: string; version: number }) =>
      api.updateSummary(convId, { expected_version: version, summary: text }),
    onSuccess: () => {
      setEditingSummary(false)
      void qc.invalidateQueries({ queryKey: ['conversations'] })
    },
  })

  if (cs.isLoading) return <Loading />
  if (cs.error) return <ErrorState error={cs.error} />

  const list = (cs.data || []).filter(
    (c) =>
      c.id.includes(filter) ||
      (c.external_participant_id && c.external_participant_id.includes(filter)) ||
      c.status.includes(filter.toLowerCase()),
  )

  return (
    <>
      <PageHeader
        title="WhatsApp inbox"
        description="Autonomous AI conversation management with dynamic human escalation"
        actions={
          activeConversation && (
            <div className="flex items-center gap-2">
              <Badge tone={activeConversation.ai_paused ? 'amber' : 'green'}>
                {activeConversation.ai_paused ? 'Human Managed' : 'AI Controlled'}
              </Badge>
              {activeConversation.ai_paused && (
                <button
                  className="btn-primary !py-1.5 !px-3 text-xs"
                  disabled={resumeMutation.isPending}
                  onClick={() => activeConversation && resumeMutation.mutate(activeConversation.id)}
                >
                  <Play className="h-3.5 w-3.5" />
                  Resume AI Automation
                </button>
              )}
            </div>
          )
        }
      />
      <div className="card grid min-h-[72vh] overflow-hidden xl:grid-cols-[320px_1fr_340px]">
        {/* Column 1: Conversations List */}
        <section className="border-r border-slate-200 dark:border-slate-800">
          <div className="border-b border-slate-200 p-4 dark:border-slate-800">
            <input
              className="input"
              placeholder="Search conversations…"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            />
          </div>
          <div className="max-h-[68vh] overflow-y-auto">
            {list.map((c) => (
              <button
                key={c.id}
                onClick={() => setSelected(c.id)}
                className={cn(
                  'w-full border-b border-slate-100 p-4 text-left transition hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/50',
                  id === c.id && 'bg-brand-50 dark:bg-brand-400/10',
                )}
              >
                <div className="flex items-center justify-between">
                  <b className="truncate text-sm font-semibold">
                    {c.external_participant_id ? `+${c.external_participant_id}` : `Customer · ${c.id.slice(-6)}`}
                  </b>
                  <span className="text-[10px] text-slate-400">
                    {new Date(c.last_message_at).toLocaleTimeString([], {
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </span>
                </div>
                <div className="mt-2 flex items-center justify-between">
                  <Badge tone={c.ai_paused ? 'amber' : 'green'}>
                    {c.ai_paused ? 'Human' : 'AI Active'}
                  </Badge>
                  <span className="text-xs text-slate-400 capitalize">{c.status}</span>
                </div>
              </button>
            ))}
            {!list.length && <Empty title="No conversations" />}
          </div>
        </section>

        {/* Column 2: Live Chat */}
        <section className="flex min-h-[60vh] flex-col bg-slate-50/60 dark:bg-slate-950/40">
          <div className="flex items-center justify-between border-b border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div>
              <b className="text-sm">
                {activeConversation?.external_participant_id
                  ? `+${activeConversation.external_participant_id}`
                  : 'Customer conversation'}
              </b>
              <p className="text-xs text-slate-500 font-mono">{id || 'Select a conversation'}</p>
            </div>
            <div className="flex items-center gap-2">
              <Badge tone={activeConversation?.ai_paused ? 'amber' : 'green'}>
                {activeConversation?.ai_paused ? 'Human Handover' : 'Autonomous AI'}
              </Badge>
              <Badge tone="green">Live polling</Badge>
            </div>
          </div>

          {/* Handover Alert Banner */}
          {activeConversation?.ai_paused && (
            <div className="border-b border-amber-200 bg-amber-50 px-4 py-3 text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-200">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs">
                  <ShieldAlert className="h-4 w-4 text-amber-600 dark:text-amber-400 shrink-0" />
                  <span>
                    <b>Handover Active:</b> AI automatic replies are paused.{' '}
                    {activeConversation.ai_pause_reason_code && (
                      <code className="rounded bg-amber-100 px-1 py-0.5 text-[11px] font-mono dark:bg-amber-900/40">
                        {activeConversation.ai_pause_reason_code}
                      </code>
                    )}
                  </span>
                </div>
                <button
                  className="btn-primary !py-1 !px-2.5 text-xs"
                  disabled={resumeMutation.isPending}
                  onClick={() => resumeMutation.mutate(activeConversation.id)}
                >
                  <Play className="h-3 w-3" />
                  Resume AI
                </button>
              </div>
            </div>
          )}

          {/* Message History */}
          <div className="flex-1 space-y-3 overflow-y-auto p-5">
            {ms.isLoading && <Loading />}
            {(ms.data || []).map((m) => (
              <div
                key={m.id}
                className={cn('flex', m.direction === 'outgoing' ? 'justify-end' : 'justify-start')}
              >
                <div
                  className={cn(
                    'max-w-[78%] rounded-2xl px-4 py-3 text-sm shadow-sm',
                    m.direction === 'outgoing'
                      ? 'rounded-br-sm bg-brand-400 text-slate-950'
                      : 'rounded-bl-sm border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800',
                  )}
                >
                  <p className="whitespace-pre-wrap">{m.body || `[${m.message_type}]`}</p>
                  <div className="mt-1.5 flex items-center justify-end gap-1.5 text-[10px] opacity-70">
                    <span>{new Date(m.occurred_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                    <span>·</span>
                    <span
                      className={cn(
                        'font-semibold capitalize',
                        m.delivery_status === 'failed' && 'text-red-500 font-bold',
                        m.delivery_status === 'queued' && 'text-amber-500',
                        m.delivery_status === 'sent' && 'text-blue-500',
                        (m.delivery_status === 'delivered' || m.delivery_status === 'read') && 'text-emerald-500',
                      )}
                    >
                      {m.delivery_status}
                    </span>
                  </div>
                </div>
              </div>
            ))}
            {id && !ms.isLoading && !ms.data?.length && <Empty title="No message history" />}
          </div>

          <div className="border-t border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <form
              onSubmit={(e) => {
                e.preventDefault()
                if (outboundText.trim() && activeConversation?.ai_paused && !sendMutation.isPending) {
                  sendMutation.mutate(outboundText.trim())
                }
              }}
              className="flex gap-2"
            >
              <input
                disabled={!activeConversation?.ai_paused}
                className="input"
                value={outboundText}
                onChange={(e) => setOutboundText(e.target.value)}
                placeholder={
                  activeConversation?.ai_paused
                    ? 'Type human response…'
                    : 'AI is communicating automatically. Manual replies active upon handover.'
                }
              />
              <button
                type="submit"
                disabled={!activeConversation?.ai_paused || !outboundText.trim() || sendMutation.isPending}
                className="btn-primary"
              >
                {sendMutation.isPending ? 'Sending…' : 'Send'}
              </button>
            </form>
            <p className="mt-2 text-[11px] text-slate-400">
              {activeConversation?.ai_paused
                ? 'Conversation is currently under human control. AI replies are paused.'
                : 'Always-On AI mode is active. Inbound messages are processed and replied to automatically.'}
            </p>
          </div>
        </section>

        {/* Column 3: Details & AI History */}
        <section className="border-l border-slate-200 p-5 dark:border-slate-800 space-y-5 overflow-y-auto max-h-[72vh]">
          <h3 className="font-bold text-sm">Conversation Details</h3>
          <dl className="space-y-3 text-sm">
            <div>
              <dt className="text-xs text-slate-400">Control State</dt>
              <dd className="mt-1">
                <Badge tone={activeConversation?.ai_paused ? 'amber' : 'green'}>
                  {activeConversation?.ai_paused ? 'Human Managed (Paused)' : 'Autonomous AI (Active)'}
                </Badge>
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-400">Assigned Staff / Queue</dt>
              <dd className="mt-1 text-xs font-semibold">
                {activeConversation?.assigned_agent_id
                  ? `Staff ID: ${activeConversation.assigned_agent_id.slice(0, 8)}`
                  : activeConversation?.ai_paused
                  ? 'Human Escalation Queue'
                  : 'AI Autonomous Agent'}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-400">Conversation ID</dt>
              <dd className="mt-1 break-all font-mono text-xs">{id || '—'}</dd>
            </div>
          </dl>

          {/* Conversation Summary */}
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-800/60">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                Conversation Summary
              </span>
              {activeConversation && !editingSummary && (
                <button
                  className="text-xs text-brand-600 hover:underline flex items-center gap-1"
                  onClick={() => {
                    setSummaryText(activeConversation.summary || '')
                    setEditingSummary(true)
                  }}
                >
                  <Edit3 className="h-3 w-3" /> Edit
                </button>
              )}
            </div>
            {editingSummary ? (
              <div className="space-y-2">
                <textarea
                  rows={4}
                  className="input text-xs resize-y"
                  value={summaryText}
                  onChange={(e) => setSummaryText(e.target.value)}
                />
                <div className="flex justify-end gap-1.5">
                  <button
                    className="btn-secondary !py-1 !px-2 text-xs"
                    onClick={() => setEditingSummary(false)}
                  >
                    Cancel
                  </button>
                  <button
                    className="btn-primary !py-1 !px-2 text-xs"
                    disabled={summaryMutation.isPending}
                    onClick={() =>
                      activeConversation &&
                      summaryMutation.mutate({
                        convId: activeConversation.id,
                        text: summaryText,
                        version: activeConversation.summary_version || 0,
                      })
                    }
                  >
                    Save
                  </button>
                </div>
              </div>
            ) : (
              <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
                {activeConversation?.summary || 'No summary generated yet.'}
              </p>
            )}
          </div>

          {/* AI Reply & Decision History */}
          <div>
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-3">
              AI Decision History ({ds.data?.length || 0})
            </h4>
            <div className="space-y-3">
              {(ds.data || []).map((d) => (
                <div
                  key={d.id}
                  className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm dark:border-slate-800 dark:bg-slate-900"
                >
                  <div className="flex items-center justify-between text-xs mb-1.5">
                    <b className="capitalize text-slate-800 dark:text-slate-200">
                      {(d.intent || 'reply').replaceAll('_', ' ')}
                    </b>
                    <Badge tone={d.decision === 'approved' ? 'green' : d.decision === 'human_handoff' ? 'red' : 'amber'}>
                      {d.decision || d.approval_status}
                    </Badge>
                  </div>
                  <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed mb-2 line-clamp-3">
                    {d.draft_body}
                  </p>
                  <div className="flex flex-wrap gap-1.5 text-[10px] text-slate-400">
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-slate-800">
                      {d.detected_language === 'bn' ? 'Bangla' : d.detected_language === 'mixed' ? 'Mixed' : 'English'}
                    </span>
                    {d.total_tokens !== undefined && d.total_tokens !== null && (
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-slate-800">
                        {d.total_tokens} tokens
                      </span>
                    )}
                    {d.latency_ms !== undefined && d.latency_ms !== null && (
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-slate-800">
                        {d.latency_ms}ms
                      </span>
                    )}
                  </div>
                </div>
              ))}
              {!ds.data?.length && <Empty title="No AI history" />}
            </div>
          </div>
        </section>
      </div>
    </>
  )
}

function AIControl() {
  const q = useQuery({ queryKey: ['operations'], queryFn: api.operations, refetchInterval: 10000 }),
    s = useQuery({ queryKey: ['settings'], queryFn: api.settings }),
    qc = useQueryClient()

  const mutation = useMutation({
    mutationFn: (mode: 'off' | 'suggest' | 'auto') =>
      api.updateSettings({
        expected_version: s.data!.version,
        mode,
        authorize_auto_outbound: mode === 'auto',
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['settings'] }),
  })

  if (q.isLoading || s.isLoading) return <Loading />
  if (q.error || s.error) return <ErrorState error={q.error || s.error} />
  const o = q.data!
  const isAuto = s.data?.mode === 'auto' && s.data?.auto_outbound_authorized

  return (
    <>
      <PageHeader
        title="AI Agent Control Center"
        description="Autonomous LangGraph conversation engine with Groq LLM integration"
        actions={
          <div className="flex items-center gap-2">
            <Badge tone={isAuto ? 'green' : s.data?.mode === 'suggest' ? 'blue' : 'red'}>
              {isAuto
                ? 'AUTONOMOUS REPLIES ACTIVE'
                : s.data?.mode === 'suggest'
                ? 'SUGGEST MODE'
                : 'AI OFF'}
            </Badge>
            {isAuto && (
              <button
                className="btn-secondary !text-rose-600 !border-rose-300 dark:!border-rose-900"
                onClick={() => mutation.mutate('off')}
              >
                <Pause className="h-4 w-4" /> Emergency OFF
              </button>
            )}
          </div>
        }
      />

      {/* Top Status & Architecture Banner */}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="card p-5">
          <div className="flex items-center justify-between">
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-400/10">
              <Bot className="h-5 w-5" />
            </div>
            <Badge tone={isAuto ? 'green' : 'amber'}>{isAuto ? 'Autonomous' : s.data?.mode}</Badge>
          </div>
          <p className="mt-4 text-xs font-bold text-brand-600">Conversation Mode</p>
          <h3 className="mt-1 font-bold text-base">Always-On WhatsApp AI</h3>
          <p className="mt-2 text-sm text-slate-500">
            Responds to incoming customer messages automatically without requiring manual approval for ordinary inquiries.
          </p>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between">
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-sky-50 text-sky-600 dark:bg-sky-400/10">
              <BrainCircuit className="h-5 w-5" />
            </div>
            <Badge tone="blue">openai/gpt-oss-20b</Badge>
          </div>
          <p className="mt-4 text-xs font-bold text-sky-600">LLM Provider</p>
          <h3 className="mt-1 font-bold text-base">Groq Fast Inference</h3>
          <p className="mt-2 text-sm text-slate-500">
            Natural English, Bangla, and Mixed conversations with token-optimized reasoning effort and structured output.
          </p>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between">
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-purple-50 text-purple-600 dark:bg-purple-400/10">
              <Sliders className="h-5 w-5" />
            </div>
            <Badge tone="green">LangGraph 8-Node</Badge>
          </div>
          <p className="mt-4 text-xs font-bold text-purple-600">Orchestration</p>
          <h3 className="mt-1 font-bold text-base">StateGraph & Handover Rules</h3>
          <p className="mt-2 text-sm text-slate-500">
            Bounded execution, knowledge retrieval, quality validation, multi-turn memory, and automatic escalation to humans.
          </p>
        </div>
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1fr_1.5fr]">
        {/* Mode Configuration Card */}
        <div className="card p-5">
          <h2 className="font-bold">Tenant AI Mode Control</h2>
          <p className="mt-1 text-xs text-slate-500">
            In AUTO mode, AI communicates autonomously with customers. Critical rules immediately escalate to human staff.
          </p>
          <div className="mt-5 grid grid-cols-3 gap-2">
            {(['off', 'suggest', 'auto'] as const).map((mode) => (
              <button
                key={mode}
                onClick={() => mutation.mutate(mode)}
                disabled={mutation.isPending}
                className={cn(
                  'btn-secondary capitalize py-3 text-center',
                  s.data?.mode === mode && '!border-brand-400 !bg-brand-50 !text-brand-600 font-bold',
                )}
              >
                {mode === 'auto' ? '⚡ AUTO (AI-First)' : mode}
              </button>
            ))}
          </div>
          {mutation.error && <p className="mt-3 text-xs text-rose-600">{mutation.error.message}</p>}
          <div className="mt-5 space-y-2 rounded-xl bg-slate-50 p-4 text-sm dark:bg-slate-800">
            <div className="flex justify-between">
              <span>Operating Mode</span>
              <Badge tone={isAuto ? 'green' : 'amber'}>{s.data!.mode.toUpperCase()}</Badge>
            </div>
            <div className="flex justify-between">
              <span>Outbound Authorization</span>
              <b>{s.data!.auto_outbound_authorized ? 'Authorized' : 'Pending Authorization'}</b>
            </div>
            <div className="flex justify-between">
              <span>Tenant Isolation</span>
              <span className="font-mono text-xs">Forced RLS</span>
            </div>
          </div>
        </div>

        {/* Processing Telemetry Card */}
        <div className="card p-5">
          <h2 className="font-bold">Operational Telemetry</h2>
          <div className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-4">
            {[
              ['Completed Jobs', o.completed_ai_jobs],
              ['Pending Jobs', o.pending_ai_jobs],
              ['Failed Replies', o.failed_ai_jobs],
              ['Model Calls', o.model_calls],
              ['Total Tokens', o.total_tokens],
              ['Estimated Cost', `$${Number(o.estimated_cost_usd).toFixed(4)}`],
              ['Human Handoffs', o.human_handoffs],
              ['Queued Outbound', o.queued_deliveries],
            ].map(([label, val]) => (
              <div key={label} className="rounded-xl bg-slate-50 p-3 dark:bg-slate-800">
                <p className="text-xs text-slate-500">{label}</p>
                <b className="mt-1 block text-lg">{typeof val === 'number' ? val.toLocaleString() : val}</b>
              </div>
            ))}
          </div>
          <p className="mt-4 text-xs text-slate-500">
            Configured model: <b>openai/gpt-oss-20b</b> · Provider: <b>Groq</b> · Reasoning effort: <b>low</b>
          </p>
        </div>
      </div>
    </>
  )
}

function HandoverRulesPage() {
  const qc = useQueryClient(),
    rulesQuery = useQuery({ queryKey: ['handoverRules'], queryFn: api.handoverRules }),
    auditQuery = useQuery({ queryKey: ['handoverAudit'], queryFn: api.handoverRuleAudit })

  const [editing, setEditing] = useState<HandoverRule | null | undefined>(undefined),
    [simMessage, setSimMessage] = useState(''),
    [simResult, setSimResult] = useState<RuleSimulationResult | null>(null),
    [simLoading, setSimLoading] = useState(false)

  const toggleMutation = useMutation({
    mutationFn: (rule: HandoverRule) =>
      api.updateHandoverRule(rule.id, { expected_version: rule.version, enabled: !rule.enabled }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['handoverRules'] }),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteHandoverRule(id),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['handoverRules'] }),
  })

  const handleSimulate = async () => {
    if (!simMessage.trim()) return
    setSimLoading(true)
    try {
      const res = await api.simulateRules({ message: simMessage })
      setSimResult(res)
    } finally {
      setSimLoading(false)
    }
  }

  if (rulesQuery.isLoading) return <Loading />
  if (rulesQuery.error) return <ErrorState error={rulesQuery.error} />

  const rules = rulesQuery.data || []

  return (
    <>
      <PageHeader
        title="Human Handover Rules Engine"
        description="Configure critical escalation triggers that pause AI and assign conversations to human teams"
        actions={
          <button className="btn-primary" onClick={() => setEditing(null)}>
            <Plus className="h-4 w-4" /> Create Handover Rule
          </button>
        }
      />

      {/* Real-time Rule Simulator Card */}
      <div className="card p-5 mb-6">
        <div className="flex items-center gap-2 mb-3">
          <Zap className="h-4 w-4 text-brand-500" />
          <h2 className="font-bold text-sm">Rule Simulator & Verification</h2>
        </div>
        <p className="text-xs text-slate-500 mb-4">
          Test any customer query against the active rule engine to verify deterministic routing and conflict resolution.
        </p>
        <div className="flex gap-2">
          <input
            className="input flex-1"
            placeholder="e.g., I have a serious billing dispute and need to speak with a manager"
            value={simMessage}
            onChange={(e) => setSimMessage(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && void handleSimulate()}
          />
          <button className="btn-primary" disabled={simLoading} onClick={() => void handleSimulate()}>
            {simLoading ? <RefreshCw className="h-4 w-4 animate-spin" /> : 'Simulate'}
          </button>
        </div>
        {simResult && (
          <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-800/60">
            <div className="flex items-center justify-between text-xs">
              <span>
                Detected Intent: <b>{simResult.intent}</b>
              </span>
              <Badge tone={simResult.matched ? 'amber' : 'green'}>
                {simResult.matched ? `Matched: ${simResult.rule_name}` : 'No Rule Matched (AI Continues)'}
              </Badge>
            </div>
            <div className="mt-2 text-xs text-slate-600 dark:text-slate-300">
              Resulting Action: <code className="font-mono font-bold">{simResult.action}</code>
            </div>
          </div>
        )}
      </div>

      {/* Rules Table */}
      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-400 dark:bg-slate-800/60">
              <tr>
                {['Priority', 'Rule', 'Match Type', 'Action', 'Target Dept', 'Status', 'Actions'].map((x) => (
                  <th className="px-4 py-3" key={x}>
                    {x}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {rules.map((r) => (
                <tr key={r.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                  <td className="px-4 py-4 font-mono font-bold text-xs text-slate-500">
                    #{r.priority}
                  </td>
                  <td className="px-4 max-w-xs">
                    <button onClick={() => setEditing(r)} className="font-semibold text-left hover:text-brand-600">
                      {r.name}
                    </button>
                    {r.description && <p className="mt-0.5 line-clamp-1 text-xs text-slate-500">{r.description}</p>}
                  </td>
                  <td className="px-4">
                    <Badge tone="blue">{r.match_type}</Badge>
                  </td>
                  <td className="px-4">
                    <Badge tone={r.action === 'human_handoff' || r.action === 'pause_ai' ? 'amber' : 'green'}>
                      {r.action.replaceAll('_', ' ')}
                    </Badge>
                  </td>
                  <td className="px-4 text-xs text-slate-500">
                    {r.target_department || '—'}
                  </td>
                  <td className="px-4">
                    <Badge tone={r.enabled ? 'green' : 'slate'}>{r.enabled ? 'Enabled' : 'Disabled'}</Badge>
                  </td>
                  <td className="px-4">
                    <div className="flex items-center gap-1.5">
                      <button
                        className="btn-secondary !p-1.5"
                        title={r.enabled ? 'Disable rule' : 'Enable rule'}
                        onClick={() => toggleMutation.mutate(r)}
                      >
                        {r.enabled ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                      </button>
                      <button className="btn-secondary !p-1.5" title="Edit rule" onClick={() => setEditing(r)}>
                        <Edit3 className="h-3.5 w-3.5" />
                      </button>
                      <button
                        className="btn-secondary !p-1.5 !text-rose-600"
                        title="Delete rule"
                        onClick={() => deleteMutation.mutate(r.id)}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!rules.length && <Empty title="No handover rules configured" description="Create a rule to define critical situation escalation." />}
        </div>
      </div>

      {/* Audit History Section */}
      <div className="card p-5 mt-6">
        <h3 className="font-bold text-sm mb-3">Handover Rules Audit History</h3>
        <div className="divide-y divide-slate-100 dark:divide-slate-800 max-h-60 overflow-y-auto">
          {(auditQuery.data || []).map((a, i) => (
            <div key={i} className="py-2.5 flex items-center justify-between text-xs">
              <div>
                <b className="text-slate-700 dark:text-slate-200">{a.action_type}</b>
                <span className="text-slate-400 ml-2 font-mono">{a.resource_id.slice(0, 8)}</span>
              </div>
              <span className="text-slate-400">{new Date(a.occurred_at).toLocaleString()}</span>
            </div>
          ))}
          {!auditQuery.data?.length && <Empty title="No rule audit events yet" />}
        </div>
      </div>

      {editing !== undefined && (
        <RuleModal
          rule={editing}
          onClose={() => setEditing(undefined)}
          onSaved={() => {
            setEditing(undefined)
            void qc.invalidateQueries({ queryKey: ['handoverRules'] })
          }}
        />
      )}
    </>
  )
}

function RuleModal({
  rule,
  onClose,
  onSaved,
}: {
  rule: HandoverRule | null
  onClose: () => void
  onSaved: () => void
}) {
  const [name, setName] = useState(rule?.name || '')
  const [description, setDescription] = useState(rule?.description || '')
  const [priority, setPriority] = useState(rule?.priority || 10)
  const [matchType, setMatchType] = useState<HandoverRule['match_type']>(rule?.match_type || 'keywords')
  const [action, setAction] = useState<HandoverRule['action']>(rule?.action || 'human_handoff')
  const [targetDepartment, setTargetDepartment] = useState(rule?.target_department || '')
  const [phrasesText, setPhrasesText] = useState(
    Array.isArray(rule?.match_conditions?.keywords)
      ? (rule.match_conditions.keywords as string[]).join(', ')
      : Array.isArray(rule?.match_conditions?.phrases)
      ? (rule.match_conditions.phrases as string[]).join(', ')
      : '',
  )
  const [intentsText, setIntentsText] = useState(
    Array.isArray(rule?.match_conditions?.intents)
      ? (rule.match_conditions.intents as string[]).join(', ')
      : '',
  )
  const [error, setError] = useState('')

  const save = async () => {
    try {
      const matchConditions: Record<string, unknown> = {}
      if (matchType === 'keywords' || matchType === 'semantic' || matchType === 'context' || matchType === 'department') {
        matchConditions.keywords = phrasesText.split(',').map((s) => s.trim()).filter(Boolean)
      } else if (matchType === 'intent') {
        matchConditions.intents = intentsText.split(',').map((s) => s.trim()).filter(Boolean)
      } else if (matchType === 'repeated_failure') {
        matchConditions.minimum_failures = 2
      }

      const payload = {
        name,
        description,
        priority: Number(priority),
        match_type: matchType,
        match_conditions: matchConditions,
        action,
        target_department: targetDepartment || null,
      }

      if (rule) {
        await api.updateHandoverRule(rule.id, { ...payload, expected_version: rule.version })
      } else {
        await api.createHandoverRule(payload)
      }
      onSaved()
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 409
          ? 'Rule changed by another administrator. Refresh and try again.'
          : e instanceof Error
          ? e.message
          : 'Save failed',
      )
    }
  }

  return (
    <Modal title={rule ? 'Edit Handover Rule' : 'Create Handover Rule'} onClose={onClose}>
      <div className="space-y-4">
        <label className="block text-sm font-semibold">
          Rule Name
          <input className="input mt-1.5" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Critical Billing Escalation" />
        </label>
        <label className="block text-sm font-semibold">
          Description
          <input className="input mt-1.5" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Why this rule triggers human handover" />
        </label>
        <div className="grid grid-cols-2 gap-4">
          <label className="block text-sm font-semibold">
            Priority (1 is highest)
            <input type="number" min={1} max={10000} className="input mt-1.5" value={priority} onChange={(e) => setPriority(Number(e.target.value))} />
          </label>
          <label className="block text-sm font-semibold">
            Match Type
            <select className="input mt-1.5" value={matchType} onChange={(e) => setMatchType(e.target.value as HandoverRule['match_type'])}>
              <option value="keywords">Keywords / Phrases</option>
              <option value="intent">Semantic Intent</option>
              <option value="human_request">Human Request ("talk to a person")</option>
              <option value="sensitive">Sensitive / Security Data</option>
              <option value="repeated_failure">Repeated Failure</option>
              <option value="department">Department Inquiry</option>
            </select>
          </label>
        </div>

        {matchType === 'intent' ? (
          <label className="block text-sm font-semibold">
            Target Intents (comma-separated)
            <input className="input mt-1.5" value={intentsText} onChange={(e) => setIntentsText(e.target.value)} placeholder="complaint, pricing, hr_related" />
          </label>
        ) : (
          <label className="block text-sm font-semibold">
            Keywords / Phrases (comma-separated)
            <input className="input mt-1.5" value={phrasesText} onChange={(e) => setPhrasesText(e.target.value)} placeholder="dispute, refund, attorney, urgent help" />
          </label>
        )}

        <div className="grid grid-cols-2 gap-4">
          <label className="block text-sm font-semibold">
            Action
            <select className="input mt-1.5" value={action} onChange={(e) => setAction(e.target.value as HandoverRule['action'])}>
              <option value="human_handoff">Human Handoff</option>
              <option value="pause_ai">Pause AI</option>
              <option value="assign_agent">Assign Support Agent</option>
              <option value="clarification_needed">Request Clarification</option>
              <option value="continue_ai">Continue AI</option>
            </select>
          </label>
          <label className="block text-sm font-semibold">
            Target Department / Team
            <input className="input mt-1.5" value={targetDepartment} onChange={(e) => setTargetDepartment(e.target.value)} placeholder="e.g. Billing, HR, Engineering" />
          </label>
        </div>

        {error && <p className="text-sm text-rose-600">{error}</p>}

        <div className="flex justify-end gap-2 pt-2">
          <button className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="btn-primary" onClick={() => void save()}>
            Save Rule
          </button>
        </div>
      </div>
    </Modal>
  )
}

function KnowledgePage() {
  const q = useQuery({ queryKey: ['knowledge'], queryFn: api.knowledge }),
    qc = useQueryClient(),
    [search, setSearch] = useState(''),
    [editing, setEditing] = useState<Knowledge | null | undefined>(),
    mutation = useMutation({
      mutationFn: ({ item, action }: { item: Knowledge; action: 'approve' | 'reject' | 'deactivate' }) =>
        api.knowledgeAction(item.id, action, item.version),
      onSuccess: () => void qc.invalidateQueries({ queryKey: ['knowledge'] }),
    })
  if (q.isLoading) return <Loading />
  if (q.error) return <ErrorState error={q.error} />
  const rows = (q.data || []).filter((x) =>
    (x.title + x.category + x.content).toLowerCase().includes(search.toLowerCase()),
  )
  return (
    <>
      <PageHeader
        title="Knowledge Management"
        description="Only approved, active records enter AI prompts"
        actions={
          <button className="btn-primary" onClick={() => setEditing(null)}>
            Create knowledge
          </button>
        }
      />
      <div className="card overflow-hidden">
        <div className="border-b border-slate-200 p-4 dark:border-slate-800">
          <input
            className="input max-w-md"
            placeholder="Search title, category or content…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-400 dark:bg-slate-800/60">
              <tr>
                {['Knowledge', 'Category', 'Source', 'Status', 'Updated', ''].map((x) => (
                  <th className="px-4 py-3" key={x}>
                    {x}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {rows.map((k) => (
                <tr key={k.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                  <td className="max-w-md px-4 py-4">
                    <button onClick={() => setEditing(k)} className="text-left font-semibold hover:text-brand-600">
                      {k.title}
                    </button>
                    <p className="mt-1 line-clamp-1 text-xs text-slate-500">{k.content}</p>
                  </td>
                  <td className="px-4">
                    <Badge>{k.category.replaceAll('_', ' ')}</Badge>
                  </td>
                  <td className="max-w-52 truncate px-4 text-xs text-slate-500">{k.source_reference}</td>
                  <td className="px-4">
                    <Badge tone={k.approval_status === 'approved' ? 'green' : k.approval_status === 'rejected' ? 'red' : 'amber'}>
                      {k.approval_status}
                    </Badge>
                  </td>
                  <td className="px-4 text-xs text-slate-500">{new Date(k.updated_at).toLocaleDateString()}</td>
                  <td className="px-4">
                    <div className="flex gap-1">
                      {k.approval_status === 'draft' && (
                        <>
                          <button
                            className="btn-secondary !px-2 !py-1 text-xs"
                            onClick={() => mutation.mutate({ item: k, action: 'approve' })}
                          >
                            Approve
                          </button>
                          <button
                            className="btn-secondary !px-2 !py-1 text-xs"
                            onClick={() => mutation.mutate({ item: k, action: 'reject' })}
                          >
                            Reject
                          </button>
                        </>
                      )}
                      {k.active && (
                        <button
                          title="Deactivate"
                          className="btn-secondary !p-1.5"
                          onClick={() => mutation.mutate({ item: k, action: 'deactivate' })}
                        >
                          <MoreHorizontal className="h-4 w-4" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!rows.length && <Empty />}
        </div>
      </div>
      {editing !== undefined && (
        <KnowledgeModal
          item={editing}
          onClose={() => setEditing(undefined)}
          onSaved={() => {
            setEditing(undefined)
            void qc.invalidateQueries({ queryKey: ['knowledge'] })
          }}
        />
      )}
    </>
  )
}

function KnowledgeModal({
  item,
  onClose,
  onSaved,
}: {
  item: Knowledge | null
  onClose: () => void
  onSaved: () => void
}) {
  const [form, setForm] = useState({
      title: item?.title || '',
      category: item?.category || 'general_company_information',
      content: item?.content || '',
      source_reference: item?.source_reference || '',
    }),
    [error, setError] = useState('')
  const save = async () => {
    try {
      if (item) await api.updateKnowledge(item.id, { ...form, expected_version: item.version })
      else await api.createKnowledge(form)
      onSaved()
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 409
          ? 'This record changed. Refresh and try again.'
          : e instanceof Error
          ? e.message
          : 'Save failed',
      )
    }
  }
  return (
    <Modal title={item ? 'Knowledge details' : 'Create knowledge'} onClose={onClose}>
      <div className="space-y-4">
        <label className="block text-sm font-semibold">
          Title
          <input className="input mt-1.5" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        </label>
        <label className="block text-sm font-semibold">
          Category
          <input className="input mt-1.5" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />
        </label>
        <label className="block text-sm font-semibold">
          Source reference
          <input className="input mt-1.5" value={form.source_reference} onChange={(e) => setForm({ ...form, source_reference: e.target.value })} />
        </label>
        <label className="block text-sm font-semibold">
          Content
          <textarea rows={8} className="input mt-1.5 resize-y" value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} />
        </label>
        {item && (
          <div className="flex gap-2">
            <Badge tone={item.approval_status === 'approved' ? 'green' : 'amber'}>{item.approval_status}</Badge>
            <Badge>version {item.version}</Badge>
          </div>
        )}
        {error && <p className="text-sm text-rose-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <button className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="btn-primary" onClick={() => void save()}>
            Save
          </button>
        </div>
      </div>
    </Modal>
  )
}

function Approvals() {
  const q = useQuery({ queryKey: ['drafts'], queryFn: api.drafts, refetchInterval: 10000 }),
    qc = useQueryClient(),
    [selected, setSelected] = useState<Draft | null>(null),
    [edited, setEdited] = useState('')
  const act = useMutation({
    mutationFn: ({ draft, action }: { draft: Draft; action: 'approve' | 'reject' | 'regenerate' | 'escalate' }) =>
      api.reviewDraft(draft.id, action, {
        expected_version: draft.version,
        reason_code: `admin_${action}`,
        ...(action === 'approve' && edited ? { edited_body: edited } : {}),
      }),
    onSuccess: () => {
      setSelected(null)
      void qc.invalidateQueries({ queryKey: ['drafts'] })
    },
  })
  if (q.isLoading) return <Loading />
  if (q.error) return <ErrorState error={q.error} />
  return (
    <>
      <PageHeader
        title="Human Support & Approval"
        description="Review AI drafts, preserve human ownership and inspect delivery state"
      />
      <div className="grid gap-5 lg:grid-cols-2">
        {(q.data || []).map((d) => (
          <button
            key={d.id}
            onClick={() => {
              setSelected(d)
              setEdited(d.draft_body)
            }}
            className="card p-5 text-left transition hover:-translate-y-0.5 hover:border-brand-400"
          >
            <div className="flex items-start justify-between">
              <div>
                <Badge tone={d.approval_status === 'pending' ? 'amber' : d.approval_status === 'approved' ? 'green' : 'slate'}>
                  {d.approval_status}
                </Badge>
                <h3 className="mt-3 font-bold capitalize">{(d.intent || 'AI reply').replaceAll('_', ' ')}</h3>
              </div>
              <span className="text-xs text-slate-400">{new Date(d.created_at).toLocaleDateString()}</span>
            </div>
            <p className="mt-3 line-clamp-3 text-sm leading-6 text-slate-600 dark:text-slate-300">
              {d.draft_body}
            </p>
            <div className="mt-4 flex gap-2">
              <Badge>{d.detected_language || 'tenant scoped'}</Badge>
              {d.decision && <Badge tone={d.decision === 'approved' ? 'green' : 'amber'}>{d.decision}</Badge>}
            </div>
          </button>
        ))}
        {!q.data?.length && (
          <div className="card lg:col-span-2">
            <Empty title="No AI drafts" />
          </div>
        )}
      </div>
      {selected && (
        <Modal title="Review AI draft" onClose={() => setSelected(null)}>
          <div className="space-y-4">
            <div className="flex gap-2">
              <Badge tone="amber">{selected.approval_status}</Badge>
              {selected.decision && <Badge>{selected.decision}</Badge>}
              <Badge>version {selected.version}</Badge>
            </div>
            <textarea className="input min-h-40" value={edited} onChange={(e) => setEdited(e.target.value)} />
            <p className="text-xs text-slate-500">
              Changes are submitted through the authorized review API with optimistic version checks. Approval does not
              bypass outbound queue controls.
            </p>
            {act.error && <p className="text-sm text-rose-600">{act.error.message}</p>}
            <div className="flex flex-wrap justify-end gap-2">
              <button className="btn-secondary" onClick={() => act.mutate({ draft: selected, action: 'escalate' })}>
                Human handoff
              </button>
              <button className="btn-secondary" onClick={() => act.mutate({ draft: selected, action: 'regenerate' })}>
                Regenerate
              </button>
              <button className="btn-secondary !text-rose-600" onClick={() => act.mutate({ draft: selected, action: 'reject' })}>
                Reject
              </button>
              <button className="btn-primary" onClick={() => act.mutate({ draft: selected, action: 'approve' })}>
                Approve draft
              </button>
            </div>
          </div>
        </Modal>
      )}
    </>
  )
}

function Placeholder({ name }: { name: string }) {
  return (
    <>
      <PageHeader title={name} description="Administrative module availability follows the current backend contract" />
      <Unavailable module={name} />
    </>
  )
}

function Protected() {
  const auth = useAuth()
  if (auth.loading)
    return (
      <div className="grid min-h-screen place-items-center">
        <Loading label="Completing secure sign-in…" />
      </div>
    )
  if (!auth.authenticated) return <Login />
  return (
    <Shell>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/inbox" element={<InboxPage />} />
        <Route path="/voice/dashboard" element={<VoiceDashboardView />} />
        <Route path="/voice/live-calls" element={<LiveCallsView />} />
        <Route path="/voice/call-history" element={<CallHistoryView />} />
        <Route path="/voice/agents" element={<VoiceAgentSettingsView />} />
        <Route path="/voice/ivr" element={<VoiceIvrView />} />
        <Route path="/voice/handover" element={<VoiceHandoverView />} />
        <Route path="/voice/analytics" element={<VoiceAnalyticsView />} />
        <Route path="/voice/settings" element={<VoiceAgentSettingsView />} />
        <Route path="/ai" element={<AIControl />} />
        <Route path="/handover-rules" element={<HandoverRulesPage />} />
        <Route path="/knowledge" element={<KnowledgePage />} />
        <Route path="/approvals" element={<Approvals />} />
        <Route path="/organizations" element={<Placeholder name="Organizations & tenants" />} />
        <Route path="/employees" element={<Placeholder name="Employee administration" />} />
        <Route path="/hr" element={<Placeholder name="Attendance, leave, payroll & recruitment" />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Shell>
  )
}

export default function App() {
  return <Protected />
}
