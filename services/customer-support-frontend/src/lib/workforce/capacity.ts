import type { QueueWorkload, SupportAgentProfile } from "@/types/domain";

export type CapacityHealth = "healthy" | "approaching" | "at_capacity" | "understaffed" | "unavailable" | "review";
export type WorkforceSkillLevel = "trainee" | "standard" | "senior" | "specialist";

export type WorkforceFilters = {
  search: string;
  availability: string;
  shift: string;
  primarySpecialty: string;
  responsibilityType: string;
  capacityHealth: string;
  skillLevel: string;
};

export type AgentCapacity = {
  id: string;
  userId: string;
  name: string;
  role: string;
  availability: string;
  isAssignable: boolean;
  isActive: boolean;
  isOnShift: boolean;
  active: number;
  max: number | null;
  remaining: number | null;
  utilization: number | null;
  assignableRemaining: number;
  health: CapacityHealth;
  needsReview: boolean;
  primary: SupportAgentProfile["queue_memberships"];
  secondary: SupportAgentProfile["queue_memberships"];
  fallback: SupportAgentProfile["queue_memberships"];
  memberships: SupportAgentProfile["queue_memberships"];
};

export type SpecialtyCapacity = {
  queueId: string;
  name: string;
  primaryAgents: number;
  secondaryAgents: number;
  fallbackAgents: number;
  availableNow: number;
  activeConversations: number;
  totalCapacity: number | null;
  remainingCapacity: number | null;
  waitingConversations: number | null;
  utilization: number | null;
  health: CapacityHealth;
  restrictedSkillQueue: boolean;
  qualifiedAgents: number | null;
  availableQualifiedAgents: number | null;
  minimumSkill: WorkforceSkillLevel;
  fallbackPermitted: boolean;
};

export type WorkforceSummary = {
  totalAgents: number;
  availableNow: number;
  onShift: number;
  atCapacity: number;
  activeConversations: number;
  totalCapacity: number;
  remainingCapacity: number;
  assignableCapacity: number;
  understaffedSpecialties: number;
};

const SKILL_RANK: Record<WorkforceSkillLevel, number> = {
  trainee: 1,
  standard: 2,
  senior: 3,
  specialist: 4,
};

const MINIMUM_SKILL_BY_QUEUE: Partial<Record<string, WorkforceSkillLevel>> = {
  billing_support: "standard",
  refund_review: "standard",
  returns_team: "standard",
  payment_risk: "standard",
  fraud_review: "senior",
  supervisor_review: "standard",
};

const NO_FALLBACK_QUEUES = new Set(["payment_risk", "fraud_review"]);

export const DEFAULT_WORKFORCE_FILTERS: WorkforceFilters = {
  search: "",
  availability: "all",
  shift: "all",
  primarySpecialty: "all",
  responsibilityType: "all",
  capacityHealth: "all",
  skillLevel: "all",
};

export function humanize(value: string | null | undefined) {
  if (!value) return "Unavailable";
  return value
    .replace(/_/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function isAgentEligible(agent: Pick<SupportAgentProfile, "user_is_active" | "is_assignable" | "availability_status" | "current_shift_started_at">) {
  return (
    agent.user_is_active &&
    agent.is_assignable &&
    agent.availability_status === "available" &&
    Boolean(agent.current_shift_started_at)
  );
}

export function getHealth(used: number, max: number | null, eligible = true): CapacityHealth {
  if (!eligible) return "unavailable";
  if (max == null) return "healthy";
  if (max <= 0) return used > 0 ? "review" : "unavailable";
  const utilization = used / max;
  if (used > max) return "review";
  if (utilization >= 0.9) return "at_capacity";
  if (utilization >= 0.7) return "approaching";
  return "healthy";
}

export function normalizeAgent(agent: SupportAgentProfile): AgentCapacity {
  const max = agent.max_active_assignments;
  const active = Math.max(agent.active_workload ?? 0, 0);
  const isOnShift = Boolean(agent.current_shift_started_at);
  const eligible = isAgentEligible(agent);
  const remaining = max == null ? null : Math.max(max - active, 0);
  const utilization = max == null || max <= 0 ? null : Math.round((active / max) * 100);
  const health = getHealth(active, max, eligible);
  const activeMemberships = (agent.queue_memberships ?? []).filter((membership) => membership.is_active);

  return {
    id: agent.id,
    userId: agent.user_id,
    name: agent.user_full_name,
    role: agent.user_role,
    availability: agent.availability_status,
    isAssignable: agent.is_assignable,
    isActive: agent.user_is_active,
    isOnShift,
    active,
    max,
    remaining,
    utilization,
    assignableRemaining: eligible ? (remaining ?? 0) : 0,
    health,
    needsReview: max != null && (max <= 0 || active > max),
    primary: activeMemberships.filter((membership) => membership.responsibility_type === "primary"),
    secondary: activeMemberships.filter((membership) => membership.responsibility_type === "secondary"),
    fallback: activeMemberships.filter((membership) => membership.responsibility_type === "fallback"),
    memberships: activeMemberships,
  };
}

function meetsMinimumSkill(skillLevel: string, minimumSkill: WorkforceSkillLevel) {
  const rank = SKILL_RANK[skillLevel as WorkforceSkillLevel];
  return rank != null && rank >= SKILL_RANK[minimumSkill];
}

export function buildSpecialtyCapacity(queues: QueueWorkload[], agents: SupportAgentProfile[]): SpecialtyCapacity[] {
  const normalizedAgents = agents.map(normalizeAgent);

  return queues.map((queue) => {
    const memberships = normalizedAgents.flatMap((agent) =>
      agent.memberships
        .filter((membership) => membership.queue_id === queue.queue_id)
        .map((membership) => ({ agent, membership })),
    );
    const primaryAgents = memberships.filter(({ membership }) => membership.responsibility_type === "primary").length;
    const secondaryAgents = memberships.filter(({ membership }) => membership.responsibility_type === "secondary").length;
    const fallbackAgents = memberships.filter(({ membership }) => membership.responsibility_type === "fallback").length;
    const availableNow = queue.available_agents ?? 0;
    const totalCapacity = queue.capacity_total;
    const remainingCapacity = queue.capacity_remaining;
    const activeConversations = queue.capacity_used ?? queue.active_assignments ?? 0;
    const utilization = totalCapacity && totalCapacity > 0 ? Math.round((activeConversations / totalCapacity) * 100) : null;
    const waiting = queue.unassigned_waiting;
    const minimumSkill = MINIMUM_SKILL_BY_QUEUE[queue.queue_name] ?? "trainee";
    const restrictedSkillQueue = minimumSkill !== "trainee";
    const qualifiedAgents = restrictedSkillQueue
      ? memberships.filter(({ membership }) => meetsMinimumSkill(membership.skill_level, minimumSkill)).length
      : null;
    const availableQualifiedAgents = restrictedSkillQueue
      ? memberships.filter(({ agent, membership }) => agent.assignableRemaining > 0 && meetsMinimumSkill(membership.skill_level, minimumSkill)).length
      : null;
    const baseHealth = getHealth(activeConversations, totalCapacity, availableNow > 0);
    const health = waiting != null && remainingCapacity != null && waiting > remainingCapacity ? "understaffed" : baseHealth;

    return {
      queueId: queue.queue_id,
      name: queue.queue_name,
      primaryAgents,
      secondaryAgents,
      fallbackAgents,
      availableNow,
      activeConversations,
      totalCapacity,
      remainingCapacity,
      waitingConversations: waiting,
      utilization,
      health,
      restrictedSkillQueue,
      qualifiedAgents,
      availableQualifiedAgents,
      minimumSkill,
      fallbackPermitted: !NO_FALLBACK_QUEUES.has(queue.queue_name),
    };
  });
}

export function buildWorkforceSummary(agents: SupportAgentProfile[], specialties: SpecialtyCapacity[]): WorkforceSummary {
  const normalizedAgents = agents.map(normalizeAgent);
  return {
    totalAgents: normalizedAgents.length,
    availableNow: normalizedAgents.filter((agent) => agent.assignableRemaining > 0).length,
    onShift: normalizedAgents.filter((agent) => agent.isOnShift).length,
    atCapacity: normalizedAgents.filter((agent) => agent.health === "at_capacity" || agent.health === "review").length,
    activeConversations: normalizedAgents.reduce((sum, agent) => sum + agent.active, 0),
    totalCapacity: normalizedAgents.reduce((sum, agent) => sum + (agent.max ?? 0), 0),
    remainingCapacity: normalizedAgents.reduce((sum, agent) => sum + (agent.remaining ?? 0), 0),
    assignableCapacity: normalizedAgents.reduce((sum, agent) => sum + agent.assignableRemaining, 0),
    understaffedSpecialties: specialties.filter((specialty) => specialty.health === "understaffed" || specialty.health === "unavailable").length,
  };
}

export function filterAgents(agents: AgentCapacity[], filters: WorkforceFilters) {
  const query = filters.search.trim().toLowerCase();
  return agents.filter((agent) => {
    const matchesSearch =
      !query ||
      agent.name.toLowerCase().includes(query) ||
      agent.role.toLowerCase().includes(query) ||
      agent.memberships.some((membership) => (membership.queue_name ?? "").toLowerCase().includes(query));
    const matchesAvailability = filters.availability === "all" || agent.availability === filters.availability;
    const matchesShift = filters.shift === "all" || (filters.shift === "on_shift" ? agent.isOnShift : !agent.isOnShift);
    const matchesPrimary =
      filters.primarySpecialty === "all" || agent.primary.some((membership) => membership.queue_id === filters.primarySpecialty);
    const matchesResponsibility =
      filters.responsibilityType === "all" || agent.memberships.some((membership) => membership.responsibility_type === filters.responsibilityType);
    const matchesHealth = filters.capacityHealth === "all" || agent.health === filters.capacityHealth;
    const matchesSkill =
      filters.skillLevel === "all" || agent.memberships.some((membership) => membership.skill_level === filters.skillLevel);

    return matchesSearch && matchesAvailability && matchesShift && matchesPrimary && matchesResponsibility && matchesHealth && matchesSkill;
  });
}

export function buildAttentionItems(agents: AgentCapacity[], specialties: SpecialtyCapacity[]) {
  const items: { title: string; detail: string; action: string; severity: CapacityHealth }[] = [];
  const atCapacity = agents.filter((agent) => agent.health === "at_capacity" || agent.health === "review");
  const offShift = agents.filter((agent) => !agent.isOnShift);
  const incomplete = agents.filter((agent) => agent.primary.length === 0);

  if (atCapacity.length > 0) {
    items.push({
      title: `${atCapacity.length} agents are at or over capacity`,
      detail: "Review assignment load before routing more conversations.",
      action: "View agents",
      severity: "at_capacity",
    });
  }
  for (const specialty of specialties.filter((item) => item.health === "understaffed" || item.health === "unavailable").slice(0, 4)) {
    items.push({
      title: `${humanize(specialty.name)} needs staffing attention`,
      detail:
        specialty.waitingConversations == null
          ? "Waiting workload is unavailable, but eligible coverage is limited."
          : `${specialty.waitingConversations} waiting and ${specialty.remainingCapacity ?? "unavailable"} remaining slots.`,
      action: "Open queue",
      severity: specialty.health,
    });
  }
  if (offShift.length > 0) {
    items.push({
      title: `${offShift.length} agents are off shift`,
      detail: "Off-shift agents are excluded from assignable capacity.",
      action: "View agents",
      severity: "unavailable",
    });
  }
  if (incomplete.length > 0) {
    items.push({
      title: `${incomplete.length} agents have no primary specialty`,
      detail: "Primary responsibility is required for clear coverage planning.",
      action: "Review specialties",
      severity: "approaching",
    });
  }

  return items;
}
