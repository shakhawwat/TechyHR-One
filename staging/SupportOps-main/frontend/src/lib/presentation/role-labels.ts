export function formatRole(role: string): string {
  const labels: Record<string, string> = {
    customer: "Customer",
    support_agent: "Support Agent",
    supervisor: "Supervisor",
    administrator: "Administrator",
  };
  return labels[role] || role.replace(/_/g, " ").replace(/^./, c => c.toUpperCase());
}
