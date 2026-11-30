import { describe, expect, it } from "vitest";

import {
  DEFAULT_WORKFORCE_FILTERS,
  buildSpecialtyCapacity,
  filterAgents,
  normalizeAgent,
} from "@/lib/workforce/capacity";
import type { QueueWorkload, SupportAgentProfile } from "@/types/domain";

function profile(skillLevel: string): SupportAgentProfile {
  return {
    id: `profile-${skillLevel}`,
    user_id: `user-${skillLevel}`,
    user_full_name: `${skillLevel} agent`,
    user_role: "support_agent",
    user_is_active: true,
    availability_status: "available",
    is_assignable: true,
    max_active_assignments: 5,
    current_shift_started_at: "2026-08-20T12:00:00Z",
    active_workload: 1,
    queue_memberships: [
      {
        id: `membership-${skillLevel}`,
        agent_profile_id: `profile-${skillLevel}`,
        queue_id: "queue-fraud",
        queue_name: "fraud_review",
        skill_level: skillLevel,
        responsibility_type: "primary",
        is_active: true,
        created_at: "2026-08-20T12:00:00Z",
        updated_at: "2026-08-20T12:00:00Z",
      },
    ],
    created_at: "2026-08-20T12:00:00Z",
    updated_at: "2026-08-20T12:00:00Z",
  } as SupportAgentProfile;
}

const queue: QueueWorkload = {
  queue_id: "queue-fraud",
  queue_name: "fraud_review",
  active_assignments: 2,
  unassigned_waiting: 1,
  eligible_agents: 2,
  available_agents: 2,
  busy_agents: 0,
  capacity_total: 8,
  capacity_used: 2,
  capacity_remaining: 6,
  average_ticket_age: null,
  sla_breach_count: null,
  approval_backlog: null,
};

describe("workforce skill contract", () => {
  it.each(["trainee", "standard", "senior", "specialist"])(
    "filters the backend skill value %s without aliases",
    (skillLevel) => {
      const normalized = [profile(skillLevel)].map(normalizeAgent);
      const result = filterAgents(normalized, {
        ...DEFAULT_WORKFORCE_FILTERS,
        skillLevel,
      });
      expect(result).toHaveLength(1);
    },
  );

  it("does not treat advanced or expert as backend skill aliases", () => {
    const normalized = [profile("senior"), profile("specialist")].map(normalizeAgent);

    expect(filterAgents(normalized, {
      ...DEFAULT_WORKFORCE_FILTERS,
      skillLevel: "advanced",
    })).toHaveLength(0);
    expect(filterAgents(normalized, {
      ...DEFAULT_WORKFORCE_FILTERS,
      skillLevel: "expert",
    })).toHaveLength(0);
  });

  it("uses the backend fraud-review senior threshold for coverage", () => {
    const specialties = buildSpecialtyCapacity(
      [queue],
      [profile("standard"), profile("senior"), profile("specialist")],
    );

    expect(specialties[0]).toMatchObject({
      minimumSkill: "senior",
      qualifiedAgents: 2,
      availableQualifiedAgents: 2,
      fallbackPermitted: false,
      totalCapacity: 8,
      remainingCapacity: 6,
      waitingConversations: 1,
    });
  });
});
