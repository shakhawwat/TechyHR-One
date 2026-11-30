export function formatSpecialty(specialty: string): string {
  const labels: Record<string, string> = {
    general_support: "General Support",
    shipping_support: "Shipping Support",
    returns_and_replacement: "Returns and Replacement",
    billing_support: "Billing Support",
    technical_support: "Technical Support",
  };
  return labels[specialty] || specialty.replace(/_/g, " ").replace(/^./, c => c.toUpperCase());
}
