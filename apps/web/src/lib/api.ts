import type {
  AISettings,
  Conversation,
  Delivery,
  Draft,
  HandoverRule,
  Knowledge,
  Message,
  Operations,
  RuleAuditEvent,
  RuleSimulationResult,
  VoiceDashboard,
  LiveCall,
  LiveCallTimelineEvent,
  VoiceAgentSettings,
  VoiceAgentSettingsUpdate,
  VoiceIvrSettings,
  VoiceHandoverQueue,
  CallHistoryItem,
  VoiceAnalytics,
} from './types'
import { TENANT_ID } from './types'

type TokenProvider = () => string | null
let tokenProvider: TokenProvider = () => null
export const configureApiAuth = (provider:TokenProvider) => { tokenProvider = provider }

export class ApiError extends Error {
  constructor(public status:number, message:string) { super(message) }
}

export async function request<T>(path:string, init:RequestInit = {}):Promise<T> {
  const token = tokenProvider()
  const response = await fetch(path, {
    ...init,
    headers: { 'Content-Type':'application/json', ...(token ? { Authorization:`Bearer ${token}` } : {}), ...init.headers },
  })
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try { const body = await response.json(); message = body.detail || message } catch { /* safe fallback */ }
    throw new ApiError(response.status, message)
  }
  return response.status === 204 ? undefined as T : response.json()
}

const root = `/api/v1/tenants/${TENANT_ID}`
export const api = {
  ready: () => request<{status:string}>('/api/v1/ready'),
  operations: () => request<Operations>(`${root}/ai/operations`),
  settings: () => request<AISettings>(`${root}/ai/settings`),
  updateSettings: (body:{expected_version:number;mode:string;authorize_auto_outbound:boolean}) => request<AISettings>(`${root}/ai/settings`,{method:'PUT',body:JSON.stringify(body)}),
  conversations: () => request<Conversation[]>(`${root}/messaging/conversations`),
  messages: (id:string) => request<Message[]>(`${root}/messaging/conversations/${id}/messages`),
  sendMessage: (id:string, body:string, clientMessageId?:string) =>
    request<Message>(`${root}/messaging/conversations/${id}/messages`, {
      method: 'POST',
      body: JSON.stringify({ message_type: 'text', body, client_message_id: clientMessageId || `admin-${Date.now()}` }),
    }),
  conversationDrafts: (id:string) => request<Draft[]>(`${root}/messaging/conversations/${id}/ai-drafts`),
  drafts: () => request<Draft[]>(`${root}/ai/drafts`),
  draftContext: (id:string) => request<Record<string,unknown>>(`${root}/ai/drafts/${id}/context`),
  reviewDraft: (id:string, action:'approve'|'reject'|'regenerate'|'escalate', body:Record<string,unknown>) => request<Draft>(`${root}/ai/drafts/${id}/${action}`,{method:'POST',body:JSON.stringify(body)}),
  knowledge: () => request<Knowledge[]>(`${root}/ai/knowledge`),
  createKnowledge: (body:Record<string,unknown>) => request<Knowledge>(`${root}/ai/knowledge`,{method:'POST',body:JSON.stringify(body)}),
  updateKnowledge: (id:string,body:Record<string,unknown>) => request<Knowledge>(`${root}/ai/knowledge/${id}`,{method:'PATCH',body:JSON.stringify(body)}),
  knowledgeAction: (id:string,action:'approve'|'reject'|'deactivate',version:number) => request<Knowledge>(`${root}/ai/knowledge/${id}/${action}`,{method:'POST',body:JSON.stringify({expected_version:version})}),
  deliveries: () => request<Delivery[]>(`${root}/messaging/deliveries`),
  handoff: (id:string,body:Record<string,unknown>) => request<Record<string,unknown>>(`${root}/messaging/conversations/${id}/handoff`,{method:'POST',body:JSON.stringify(body)}),
  resumeAi: (id:string) => request<Record<string,unknown>>(`${root}/messaging/conversations/${id}/resume-ai`,{method:'POST',body:'{}'}),
  updateSummary: (id:string,body:Record<string,unknown>) => request<Record<string,unknown>>(`${root}/messaging/conversations/${id}/summary`,{method:'PATCH',body:JSON.stringify(body)}),
  handoverRules: () => request<HandoverRule[]>(`${root}/ai/handover-rules`),
  createHandoverRule: (body:Record<string,unknown>) => request<HandoverRule>(`${root}/ai/handover-rules`,{method:'POST',body:JSON.stringify(body)}),
  updateHandoverRule: (id:string,body:Record<string,unknown>) => request<HandoverRule>(`${root}/ai/handover-rules/${id}`,{method:'PATCH',body:JSON.stringify(body)}),
  deleteHandoverRule: (id:string) => request<void>(`${root}/ai/handover-rules/${id}`,{method:'DELETE'}),
  simulateRules: (body:{message:string;failure_count?:number}) => request<RuleSimulationResult>(`${root}/ai/handover-rules/simulate`,{method:'POST',body:JSON.stringify(body)}),
  handoverRuleAudit: () => request<RuleAuditEvent[]>(`${root}/ai/handover-rules/audit`),
  voiceDashboard: () => request<VoiceDashboard>(`${root}/voice/dashboard`),
  liveCalls: () => request<LiveCall[]>(`${root}/voice/live-calls`),
  liveCallTimeline: (callId: string) => request<LiveCallTimelineEvent[]>(`${root}/voice/live-calls/${callId}/timeline`),
  triggerCallHandover: (callId: string, reason?: string, targetExtension?: string) =>
    request<Record<string, unknown>>(`${root}/voice/live-calls/${callId}/handover`, {
      method: 'POST',
      body: JSON.stringify({ reason: reason || 'Admin requested escalation', target_extension: targetExtension || '1002' }),
    }),
  assignCall: (callId: string, agentId: string, extension: string) =>
    request<Record<string, unknown>>(`${root}/voice/live-calls/${callId}/assign`, {
      method: 'POST',
      body: JSON.stringify({ agent_id: agentId, extension }),
    }),
  endCall: (callId: string, reason?: string) =>
    request<Record<string, unknown>>(`${root}/voice/live-calls/${callId}/end`, {
      method: 'POST',
      body: JSON.stringify({ reason: reason || 'Terminated by administrator' }),
    }),
  voiceAgentSettings: () => request<VoiceAgentSettings>(`${root}/voice/agents/settings`),
  updateVoiceAgentSettings: (body: VoiceAgentSettingsUpdate) =>
    request<VoiceAgentSettings>(`${root}/voice/agents/settings`, {
      method: 'PUT',
      body: JSON.stringify(body),
    }),
  voiceIvrSettings: () => request<VoiceIvrSettings>(`${root}/voice/ivr/settings`),
  voiceHandoverQueue: () => request<VoiceHandoverQueue>(`${root}/voice/handover/queue`),
  voiceCallHistory: (params?: { limit?: number; status?: string; language?: string; direction?: string }) => {
    const qs = params ? '?' + new URLSearchParams(params as Record<string, string>).toString() : ''
    return request<CallHistoryItem[]>(`${root}/voice/call-history${qs}`)
  },
  voiceAnalytics: (days?: number) => request<VoiceAnalytics>(`${root}/voice/analytics?days=${days || 7}`),
}
