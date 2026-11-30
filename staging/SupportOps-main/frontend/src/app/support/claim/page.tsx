import { ClaimPageClient } from "./claim-page-client";

export default async function SupportClaimPage({
  searchParams,
}: {
  searchParams: Promise<{ token?: string }>;
}) {
  const resolvedSearchParams = await searchParams;
  return <ClaimPageClient token={resolvedSearchParams.token ?? null} />;
}
