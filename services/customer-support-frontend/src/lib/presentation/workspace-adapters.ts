export function formatMessageSender(role: string, name?: string | null): string {
  if (role === "customer") return name || "Customer";
  if (role === "support_agent") return name || "Support Agent";
  if (role === "system") return "System";
  if (role === "ai") return "AI Agent";
  return role;
}
