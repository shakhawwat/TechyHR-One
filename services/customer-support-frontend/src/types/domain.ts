import type { components } from "./api.generated";

export type AccessToken = components["schemas"]["AccessTokenResponse"];
export type CurrentUser = components["schemas"]["UserRead"];
export type AuthenticatedUser = components["schemas"]["AuthenticatedUserResponse"];
export type TenantRole = "customer" | "support_agent" | "supervisor" | "administrator";
export type TenantContext = {
  user_id: string;
  tenant_id: string;
  tenant_slug: string;
  tenant_status: "active" | "inactive";
  membership_id: string;
  role: TenantRole;
  permissions: string[];
};
export type TenantMembershipOption = {
  tenant_id: string;
  tenant_slug: string;
  tenant_status: "active" | "inactive";
  membership_id: string;
  role: TenantRole;
  permissions: string[];
};
export type TenantHandoff = {
  memberships: TenantMembershipOption[];
  membership_count: number;
  default_tenant_id: string | null;
  requires_selection: boolean;
  no_workspace: boolean;
};
export type WorkspaceOnboardingStep = components["schemas"]["OnboardingStepRead"];
export type WorkspaceOnboarding = components["schemas"]["WorkspaceOnboardingRead"];
export type WorkspaceCreateResponse = components["schemas"]["WorkspaceCreateResponse"];
export type WorkspaceLaunchResponse = components["schemas"]["WorkspaceLaunchResponse"];
export type CompanyProfile = components["schemas"]["CompanyProfileRead"];
export type CompanyProfileUpdate = components["schemas"]["CompanyProfileUpdate"];
export type CompanyProfileUpdateResponse = components["schemas"]["CompanyProfileUpdateResponse"];
export type SupportChannel = components["schemas"]["SupportChannelRead"];
export type SupportChannelCreate = components["schemas"]["SupportChannelCreate"];
export type SupportChannelUpdate = components["schemas"]["SupportChannelUpdate"];
export type SupportChannelConnectResponse = components["schemas"]["SupportChannelConnectResponse"];
export type KnowledgeReadiness = components["schemas"]["KnowledgeReadinessRead"];
export type KnowledgeDocumentCreate = components["schemas"]["KnowledgeDocumentCreate"];
export type KnowledgeDocument = components["schemas"]["KnowledgeDocumentRead"];
export type KnowledgeDocumentUpdate = components["schemas"]["KnowledgeDocumentUpdate"];
export type KnowledgeIngestionResponse = components["schemas"]["KnowledgeIngestionResponse"];
export type WorkspaceAISettings = components["schemas"]["WorkspaceAISettingsRead"];
export type WorkspaceAISettingsUpdate = components["schemas"]["WorkspaceAISettingsUpdate"];
export type WorkspaceAIConfiguration = components["schemas"]["WorkspaceAIConfigurationRead"];
export type WorkspaceAIConfigurationUpdate = components["schemas"]["WorkspaceAIConfigurationUpdate"];
export type ActionPolicy = components["schemas"]["ActionPolicyRead"];
export type ActionPolicyUpdate = components["schemas"]["ActionPolicyUpdate"];
export type HandoffPolicy = components["schemas"]["HandoffPolicyRead"];
export type HandoffPolicyUpdate = components["schemas"]["HandoffPolicyUpdate"];
export type SimulationReadiness = components["schemas"]["SimulationReadinessRead"];
export type Simulation = components["schemas"]["SimulationRead"];
export type SimulationCreate = components["schemas"]["SimulationCreate"];
export type Subscription = components["schemas"]["SubscriptionRead"];
export type Entitlement = components["schemas"]["EntitlementRead"];
export type PlatformAccess = {
  user_id: string;
  role: "platform_admin";
  active: boolean;
};
export type PlatformOverview = {
  tenant_count: number;
  active_tenant_count: number;
  inactive_tenant_count: number;
  membership_count: number;
  user_count: number;
  customer_count: number;
  support_agent_count: number;
  ticket_count: number;
  open_ticket_count: number;
};
export type PlatformTenantSummary = {
  id: string;
  name: string;
  slug: string;
  status: "active" | "inactive";
  created_at: string;
  membership_count: number;
  administrator_count: number;
  supervisor_count: number;
  support_agent_count: number;
  customer_membership_count: number;
  customer_count: number;
  support_queue_count: number;
  support_agent_profile_count: number;
  ticket_count: number;
  open_ticket_count: number;
};
export type PlatformTenantList = {
  items: PlatformTenantSummary[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
};
export type PlatformTenantDetail = PlatformTenantSummary & {
  agent_run_count: number;
  approval_request_count: number;
};
export type AnalyticsOverview = components["schemas"]["AnalyticsOverviewRead"];
export type TicketMetrics = components["schemas"]["TicketMetricsRead"];
export type AgentRunMetrics = components["schemas"]["AgentRunMetricsRead"];
export type ApprovalMetrics = components["schemas"]["ApprovalMetricsRead"];
export type SlaMetrics = components["schemas"]["SLAMetricsRead"];
export type SafetyMetrics = components["schemas"]["SafetyMetricsRead"];
export type MemoryMetrics = components["schemas"]["MemoryMetricsRead"];
export type CommandCenter = components["schemas"]["CommandCenterRead"];
export type SupervisorDashboard = components["schemas"]["SupervisorDashboardRead"];
export type SupervisorWorkload = components["schemas"]["SupervisorWorkloadRead"];
export type SupervisorApprovals = components["schemas"]["SupervisorApprovalsRead"];
export type SupervisorSLA = components["schemas"]["SupervisorSLARead"];
export type SupervisorHandoffs = components["schemas"]["SupervisorHandoffsRead"];
export type SupervisorAI = components["schemas"]["SupervisorAIRead"];
export type DashboardActivity = components["schemas"]["DashboardActivityRead"];
export type DashboardAttentionItem = components["schemas"]["DashboardAttentionItemRead"];
export type DashboardQueue = components["schemas"]["DashboardQueueRead"];
export type QueueMetrics = components["schemas"]["QueueMetricsRead"];
export type QueueMetric = components["schemas"]["QueueMetricRead"];
export type QueueWorkloadRead = components["schemas"]["QueueWorkloadRead"];
export type QueueAIHandlingMode = components["schemas"]["QueueAIHandlingMode"];
export type SupportQueueCreate = components["schemas"]["SupportQueueCreate"];
export type SupportQueueUpdate = components["schemas"]["SupportQueueUpdate"];
export type QueueWorkload = {
  queue_id: string;
  queue_name: string;
  active_assignments: number;
  unassigned_waiting: number;
  eligible_agents: number;
  available_agents: number;
  busy_agents: number;
  capacity_total: number;
  capacity_used: number;
  capacity_remaining: number;
  average_ticket_age: number | null;
  sla_breach_count: number | null;
  approval_backlog: number | null;
};
export type AgentWorkload = {
  agent_id: string;
  agent_name: string;
  active_assignments: number;
  capacity: number | null;
  remaining_capacity: number | null;
  queue_memberships?: {
    queue_id: string;
    responsibility_type: string;
    is_active?: boolean;
  }[];
};
export type AgentMetrics = components["schemas"]["AgentMetricsRead"];
export type Ticket = components["schemas"]["TicketRead"];
export type TicketListItem = components["schemas"]["TicketListItem"] & {
  last_message_at?: string | null;
  last_customer_message_at?: string | null;
  last_message_preview?: string | null;
  needs_agent_response?: boolean;
};
export type TicketListResponse = Omit<
  components["schemas"]["TicketListResponse"],
  "items"
> & {
  items: TicketListItem[];
};
export type AgentRun = components["schemas"]["AgentRunRead"];
export type AgentRunListItem = components["schemas"]["AgentRunListItem"];
export type AgentRunListResponse = components["schemas"]["AgentRunListResponse"];
export type AIActivityFeed = components["schemas"]["AIActivityFeedRead"];
export type AIActivityItem = components["schemas"]["AIActivityItemRead"];
export type AIOperationsOverview = components["schemas"]["AIOperationsOverviewRead"];
export type ActionExecutionDetail = components["schemas"]["ActionExecutionDetailRead"];
export type ActionExecutionList = components["schemas"]["ActionExecutionListRead"];
export type ActionExecutionListItem = components["schemas"]["ActionExecutionRead"];
export type ActionExecutionStatus = components["schemas"]["ActionExecutionStatus"];
export type Approval = components["schemas"]["ApprovalRequestRead"];
export type ApprovalListItem = components["schemas"]["ApprovalListItem"];
export type ApprovalListResponse = components["schemas"]["ApprovalListResponse"];
export type ApprovalDecisionRequest = components["schemas"]["ApprovalDecisionRequest"];
export type ApprovalDecisionResponse = components["schemas"]["ApprovalDecisionResponse"];
export type AgentTrace = components["schemas"]["AgentRunTraceRead"];
export type TraceEvent = components["schemas"]["TraceEventRead"];
export type TraceStepDetail = components["schemas"]["TraceStepDetailRead"];
export type TicketTimeline = components["schemas"]["TicketTimelineRead"];
export type SupportContext = components["schemas"]["SupportContextRead"];
export type TicketCategory = components["schemas"]["TicketCategory"];
export type SupportQueue = components["schemas"]["SupportQueueRead"];
export type AssignmentPreview = components["schemas"]["AssignmentPreviewRead"];
export type TicketAssignment = components["schemas"]["TicketAssignmentRead"];
export type TicketAssignmentEvent = components["schemas"]["TicketAssignmentEventRead"];
export type SupportAgentProfile = components["schemas"]["SupportAgentProfileRead"];
export type StaffInvitation = {
  id: string;
  created_at: string;
  updated_at: string;
  tenant_id: string;
  invited_email: string;
  intended_role: TenantRole;
  invited_by_user_id: string;
  status: "pending" | "accepted" | "revoked" | "expired" | string;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  accepted_by_user_id: string | null;
  delivery_status: "not_attempted" | "copy_link" | "sent" | "failed" | string;
  delivery_error: string | null;
  delivery_attempted_at: string | null;
  reissued_at: string | null;
};
export type StaffInvitationCreateResponse = {
  invitation: StaffInvitation;
  invitation_token: string;
  invitation_url: string;
  delivery_status: string;
  delivery_error: string | null;
};
export type StaffInvitationResendResponse = StaffInvitationCreateResponse;
export type StaffInvitationPreview = {
  invited_email: string;
  workspace_name: string;
  role: TenantRole;
  expires_at: string;
};
export type Employee = {
  id: string;
  created_at: string;
  updated_at: string;
  membership_id: string;
  tenant_id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: TenantRole;
  is_active: boolean;
  support_agent_profile: SupportAgentProfile | null;
};
export type EmployeeListResponse = {
  employees: Employee[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
  generated_at: string;
};

export type SupportRequestCreate =
  Omit<components["schemas"]["SupportRequestCreate"], "order_number"> & {
    order_number?: string | null;
  };
export type SupportRequestRead = components["schemas"]["SupportRequestRead"] & {
  portal_claim_token: string;
  portal_claim_expires_at: string;
  portal_url: string;
};
export type SupportIntakeAction =
  | "REQUEST_ISSUE_DESCRIPTION"
  | "REQUEST_ORDER_ID"
  | "REQUEST_EMAIL_AND_PRODUCT"
  | "REQUEST_EMAIL_CORRECTION"
  | "REQUEST_APPROXIMATE_PURCHASE_DATE"
  | "CONFIRM_VERIFIED_ORDER"
  | "HUMAN_HANDOFF";
export type SupportIntakeEvaluateRequest = {
  issue_description?: string | null;
  order_number?: string | null;
  order_id_unavailable?: boolean;
  email?: string | null;
  product_name?: string | null;
  product_model?: string | null;
  approximate_purchase_date?: string | null;
  requested_resolution?: string | null;
  verification_attempts?: number;
  asked_fields?: string[];
};
export type SupportIntakeEvaluateRead = {
  customer_identity: Record<string, unknown>;
  customer_verification_status: string;
  email_validation_status: string;
  order_verification_status: string;
  alternative_order_evidence: Record<string, unknown>;
  known_fields: Record<string, unknown>;
  missing_fields: string[];
  verified_fields: Record<string, unknown>;
  unverified_fields: Record<string, unknown>;
  verification_attempts: number;
  next_required_action: SupportIntakeAction;
  customer_safe_message: string;
  internal_reason: string | null;
  order: {
    id: string;
    order_number: string;
    status: string;
    payment_status: string;
    fulfillment_status: string;
    currency: string;
    total_amount: string;
    items: Array<{
      product_name: string;
      sku: string;
      quantity: number;
      unit_price: string;
      total_price: string;
    }>;
  } | null;
};
export type Evaluation = components["schemas"]["AgentRunEvaluationRead"];
export type EvaluationCreate = components["schemas"]["AgentRunEvaluationCreate"];
export type EvaluationDataset = components["schemas"]["EvaluationDatasetRead"];
export type EvaluationDatasetCreate = components["schemas"]["EvaluationDatasetCreate"];
export type EvaluationCaseCreate = components["schemas"]["EvaluationCaseCreate"];
export type EvaluationExecution = components["schemas"]["EvaluationExecutionRead"];
export type EvaluationExecutionListItem = components["schemas"]["EvaluationExecutionListItem"];
export type EvaluationExecutionListResponse = components["schemas"]["EvaluationExecutionListResponse"];
export type EvaluationCaseResult = components["schemas"]["EvaluationCaseResultRead"];
export type WorkspaceRead = components["schemas"]["WorkspaceRead"];
export type InboxItem = components["schemas"]["InboxItemRead"];
export type InboxListResponse = components["schemas"]["InboxListRead"];
export type ConversationWorkspace = components["schemas"]["ConversationWorkspaceRead"];
export type ConversationAIWorkspace = components["schemas"]["ConversationAIWorkspaceRead"];
export type ConversationApprovalCard = components["schemas"]["ConversationApprovalCardRead"];
export type ConversationOwnership = components["schemas"]["ConversationOwnershipRead"];
export type WorkspaceCustomer = components["schemas"]["WorkspaceCustomerRead"];
export type WorkspaceConversation = components["schemas"]["WorkspaceConversationRead"];
export type AIContext = components["schemas"]["AIContextRead"];
export type SLASummary = components["schemas"]["SLASummaryRead"];
export type AllowedActions = components["schemas"]["AllowedActionsRead"];
export type WorkspaceLinks = components["schemas"]["WorkspaceLinksRead"];
export type TicketInternalNote = components["schemas"]["TicketInternalNoteRead"];
export type TicketInternalNoteCreate = components["schemas"]["TicketInternalNoteCreate"];
export type TicketInternalNoteUpdate = components["schemas"]["TicketInternalNoteUpdate"];
export type TicketInternalNoteListResponse = components["schemas"]["TicketInternalNoteListResponse"];
export type TicketResponseDraft = components["schemas"]["TicketResponseDraftRead"];
export type TicketResponseDraftCreate = components["schemas"]["TicketResponseDraftCreate"];
export type TicketResponseDraftUpdate = components["schemas"]["TicketResponseDraftUpdate"];
export type TicketResponseValidationRequest = components["schemas"]["TicketResponseValidationRequest"];
export type TicketResponseValidationResult = components["schemas"]["TicketResponseValidationResult"];
export type TicketResponseSendRequest = components["schemas"]["TicketResponseSendRequest"];
export type TicketResponseSendResult = components["schemas"]["TicketResponseSendResult"];
export type WorkspaceResponseWorkflow = components["schemas"]["WorkspaceResponseWorkflowRead"];
export type CustomerPortalClaimExchangeResponse = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  ticket_id: string;
  redirect_url: string;
};
export type CustomerTicketListItem = {
  ticket_id: string;
  ticket_number: string;
  subject: string;
  customer_facing_summary?: string | null;
  safe_status_code: string;
  safe_status_label: string;
  created_at: string;
  updated_at: string;
  last_message_preview?: string | null;
  last_message_at?: string | null;
};
export type CustomerTicketListResponse = {
  items: CustomerTicketListItem[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
};
export type CustomerTicketDetail = {
  ticket_id: string;
  ticket_number: string;
  subject: string;
  customer_facing_summary?: string | null;
  safe_category_label: string;
  safe_status_code: string;
  safe_status_label: string;
  created_at: string;
  updated_at: string;
  conversation_id: string;
  can_reply: boolean;
  reply_block_reason?: string | null;
  handoff_started_at?: string | null;
  assigned_to_id?: string | null;
  assigned_agent_name?: string | null;
  feedback_state?: string;
  resolution_confirmation_required?: boolean;
  feedback_requested?: boolean;
  has_feedback?: boolean;
};
export type CustomerMessage = {
  message_id: string;
  sender_type: "customer" | "ai_agent" | "support_agent" | "system";
  sender_user_id?: string | null;
  sender_name?: string | null;
  content: string;
  created_at: string;
  delivered_at?: string | null;
  read_at?: string | null;
  attachments?: components["schemas"]["MessageAttachmentRead"][];
};
export type CustomerConversation = {
  conversation_id: string;
  messages: CustomerMessage[];
};
export type CustomerFollowUpResult = {
  ticket_id: string;
  conversation_id: string;
  message: CustomerMessage;
  safe_status_code: string;
  safe_status_label: string;
  can_reply: boolean;
  reply_block_reason?: string | null;
};
export type CustomerResolutionConfirmationResult = {
  ticket_id: string;
  safe_status_code: string;
  safe_status_label: string;
  feedback_state: string;
  message: string;
  can_reply: boolean;
  reply_block_reason?: string | null;
};
export type CustomerFeedbackDeclineResult = {
  ticket_id: string;
  safe_status_code: string;
  safe_status_label: string;
  feedback_state: string;
  message: string;
};
