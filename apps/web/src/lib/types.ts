export type Conversation = {
  id: string
  channel: string
  status: string
  assigned_agent_id: string | null
  ai_paused?: boolean
  ai_pause_reason_code?: string | null
  summary?: string | null
  summary_version?: number
  external_participant_id?: string
  last_message_at: string
  created_at: string
}
export type Message = {
  id: string
  direction: 'incoming' | 'outgoing'
  message_type: string
  body: string | null
  delivery_status: string
  occurred_at: string
}
export type Knowledge = {
  id: string
  title: string
  category: string
  content: string
  source_reference: string
  approval_status: 'draft' | 'approved' | 'rejected'
  approved: boolean
  active: boolean
  version: number
  created_at: string
  updated_at: string
}
export type Draft = {
  id: string
  conversation_id: string
  incoming_message_id: string
  draft_body: string
  detected_language?: string
  intent?: string
  approval_status: string
  decision?: string
  reason_code?: string
  version: number
  created_at: string
  updated_at: string
  provider?: string | null
  model?: string | null
  prompt_tokens?: number | null
  completion_tokens?: number | null
  total_tokens?: number | null
  latency_ms?: number | null
  estimated_cost_usd?: number | null
  grounded_knowledge_ids?: string[]
}
export type Delivery = {
  id: string
  draft_id: string
  conversation_id: string
  outgoing_message_id: string
  idempotency_key: string
  automatic: boolean
  status: string
  attempt_count: number
  maximum_attempts: number
  provider_message_id: string | null
  provider_acceptance: string | null
  last_error_code: string | null
  created_at: string
  updated_at: string
  sent_at: string | null
}
export type AISettings = {
  mode: 'off' | 'suggest' | 'auto'
  auto_outbound_authorized: boolean
  version: number
  updated_by: string | null
  updated_at: string
}
export type Operations = {
  incoming_messages: number
  pending_ai_jobs: number
  completed_ai_jobs: number
  failed_ai_jobs: number
  ai_generated_drafts: number
  approved_drafts: number
  human_handoffs: number
  model_calls: number
  total_tokens: number
  estimated_cost_usd: number
  queued_deliveries: number
  ambiguous_deliveries: number
}
export type HandoverRule = {
  id: string
  name: string
  description: string
  enabled: boolean
  priority: number
  match_type: 'intent' | 'keywords' | 'semantic' | 'context' | 'human_request' | 'sensitive' | 'repeated_failure' | 'department'
  match_conditions: Record<string, unknown>
  action: 'human_handoff' | 'pause_ai' | 'continue_ai' | 'assign_agent' | 'clarification_needed' | 'trigger_workflow'
  target_department?: string | null
  created_by: string
  updated_by: string
  version: number
  created_at: string
  updated_at: string
}
export type RuleSimulationResult = {
  intent: string
  matched: boolean
  rule_id: string | null
  rule_name: string | null
  action: string
}
export type RuleAuditEvent = {
  action_type: string
  resource_id: string
  actor_reference: string
  sanitized_metadata: Record<string, unknown>
  occurred_at: string
}

// ==============================================================================
// AI VOICE CALL CENTER TYPES
// ==============================================================================

export type VoiceDashboard = {
  total_calls: number
  active_calls: number
  ai_answered_calls: number
  human_transferred_calls: number
  missed_calls: number
  failed_calls: number
  average_duration_seconds: number
  average_ai_latency_ms: number
  total_ai_tokens: number
  estimated_ai_cost_usd: number
  traffic_series: Array<{ day: string; calls: number; transferred: number }>
  distribution: { ai_resolved: number; human_transferred: number }
  recent_calls: Array<{
    id: string
    direction: string
    caller: string
    status: string
    language: string
    duration: number
    handover_reason?: string | null
    turns: number
    created_at: string
  }>
  gateway_health: {
    sip_gateway: string
    sip_port: number
    transport: string
    media_gateway: string
    media_codecs: string[]
    brilliant_pbx_status: string
    business_number: string
  }
}

export type LiveCall = {
  call_id: string
  caller: string
  callee: string
  extension: string
  ai_agent: string
  language: string
  duration: number
  current_status: 'ringing' | 'connecting' | 'ai_speaking' | 'caller_speaking' | 'thinking' | 'transferring' | 'human_connected' | 'ended' | 'failed' | string
  handover_status: 'none' | 'pending' | 'in_progress' | 'transferred' | 'failed' | string
  started_at?: string | null
  ai_turns_count: number
}

export type LiveCallTimelineEvent = {
  id: string
  event_type: string
  source_event_id?: string | null
  created_at: string
  metadata: Record<string, unknown>
}

export type VoiceAgentSettings = {
  agent_name: string
  greeting_en: string
  greeting_bn: string
  preferred_language: 'en' | 'bn'
  stt_model: string
  llm_model: string
  tts_voice_en: string
  tts_voice_bn: string
  max_output_tokens: number
  silence_timeout_seconds: number
  max_call_duration_seconds: number
  escalation_behavior: string
  version: number
  updated_at: string
}

export type VoiceAgentSettingsUpdate = {
  expected_version: number
  agent_name?: string
  greeting_en?: string
  greeting_bn?: string
  preferred_language?: 'en' | 'bn'
  stt_model?: string
  llm_model?: string
  tts_voice_en?: string
  tts_voice_bn?: string
  max_output_tokens?: number
  silence_timeout_seconds?: number
  max_call_duration_seconds?: number
  escalation_behavior?: string
}

export type VoiceIvrSettings = {
  business_number: string
  provider_name: string
  connection_status: string
  sip_gateway_status: string
  sip_host: string
  sip_port: number
  supported_codecs: string[]
  extensions: Array<{
    extension: string
    role: string
    target: string
    status: string
  }>
  inbound_routing_mode: string
  external_portal_note: string
}

export type VoiceHandoverQueue = {
  queue_count: number
  pending_transfers: Array<{
    call_id: string
    caller: string
    reason: string
    duration: number
    language: string
    requested_at: string
    target_extension: string
  }>
  agents: Array<{
    id: string
    name: string
    extension: string
    department: string
    status: 'available' | 'busy' | 'offline' | string
    active_calls: number
  }>
  transfer_stats: {
    attempted: number
    connected: number
    failed: number
    success_rate_percent: number
  }
}

export type CallHistoryItem = {
  id: string
  direction: string
  channel: string
  provider?: string | null
  status: string
  caller_ref?: string | null
  assigned_agent_ref?: string | null
  language: string
  duration_seconds: number
  handover_reason?: string | null
  ai_turns_count: number
  total_tokens: number
  total_latency_ms: number
  summary?: string | null
  created_at: string
  started_at?: string | null
  ended_at?: string | null
}

export type VoiceAnalytics = {
  daily_volume: Array<{ day: string; total_calls: number; ai_resolved: number; transferred: number }>
  ai_resolution_rate: number
  human_handover_rate: number
  missed_call_rate: number
  average_handling_time_seconds: number
  stt_latency_ms: number
  groq_latency_ms: number
  tts_latency_ms: number
  total_latency_ms: number
  total_ai_cost_usd: number
  total_ai_tokens: number
}

export const TENANT_ID = import.meta.env.VITE_TENANT_ID || '33f45006-6d99-4934-a88c-3f8c11d8a27d'
