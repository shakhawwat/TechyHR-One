export function formatTicketStatus(status: string): string {
  const labels: Record<string, string> = {
    open: "Open",
    triaged: "Triaged",
    assigned: "Assigned",
    in_progress: "In progress",
    waiting_for_customer: "Waiting for customer",
    waiting_for_approval: "Waiting for approval",
    resolved: "Resolved",
    closed: "Closed",
  };
  return labels[status] || status.replace(/_/g, " ").replace(/^./, c => c.toUpperCase());
}

export function formatPriority(priority: string): string {
  const labels: Record<string, string> = {
    urgent: "Urgent",
    high: "High",
    normal: "Normal",
    low: "Low",
  };
  return labels[priority] || priority.replace(/_/g, " ").replace(/^./, c => c.toUpperCase());
}

export function formatApprovalStatus(status: string): string {
  const labels: Record<string, string> = {
    pending: "Pending",
    approved: "Approved",
    rejected: "Rejected",
  };
  return labels[status] || status.replace(/_/g, " ").replace(/^./, c => c.toUpperCase());
}
