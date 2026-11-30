"use client";

import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { formatDate } from "@/lib/utils";

interface EcommerceStore {
  id: string;
  store_type: string;
  store_name: string;
  store_url: string;
  status: string;
  webhook_status: string;
  last_synced_at: string | null;
  created_at: string;
}

export default function StoresIntegrationsPage() {
  const stores = useQuery({
    queryKey: ["ecommerce-stores"],
    queryFn: () => apiRequest<EcommerceStore[]>("/ecommerce/stores"),
    staleTime: 15_000,
  });

  return (
    <>
      <PageHeader
        eyebrow="E-Commerce & Ecosystem"
        title="Stores & Integrations"
        description="Connected e-commerce storefronts (Shopify, WooCommerce) and official API webhooks for unified customer & order context."
        onRefresh={() => stores.refetch()}
      />

      {stores.isLoading && <LoadingSkeleton />}
      {stores.isError && <ErrorState title="Failed to load stores" detail="Could not retrieve e-commerce store configurations." />}

      {stores.data && (
        <div className="space-y-6">
          <div className="panel p-5">
            <h3 className="text-lg font-bold">Connect E-Commerce Store</h3>
            <p className="mt-1 text-sm text-muted">
              Connect your online store via official OAuth or API tokens. Webhooks ingest customer inquiries, orders, and fulfillment updates automatically.
            </p>
            <div className="mt-4 flex gap-3">
              <button className="button-primary" onClick={() => alert("Shopify OAuth flow: In production, enter your myshopify.com store domain.")}>
                Connect Shopify Store
              </button>
              <button className="button-secondary" onClick={() => alert("WooCommerce REST API setup: Enter Consumer Key and Consumer Secret.")}>
                Connect WooCommerce Store
              </button>
            </div>
          </div>

          {stores.data.length === 0 ? (
            <EmptyState title="No stores connected" detail="Connect a Shopify or WooCommerce store to enable live order tracking and customer syncing." />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {stores.data.map((store) => (
                <article key={store.id} className="panel p-5">
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="flex items-center gap-2">
                        <StatusBadge value={store.status === "active" ? "Connected" : store.status} />
                        <span className="rounded-full bg-[var(--surface-2)] px-2.5 py-0.5 text-xs font-bold uppercase tracking-wider">
                          {store.store_type}
                        </span>
                      </div>
                      <h2 className="mt-2 text-xl font-extrabold">{store.store_name}</h2>
                      <a href={store.store_url} target="_blank" rel="noreferrer" className="text-xs text-[#16C2FF] hover:underline">
                        {store.store_url}
                      </a>
                    </div>
                  </div>

                  <dl className="mt-4 grid grid-cols-2 gap-2 text-xs">
                    <div className="rounded-xl bg-[var(--surface-2)] p-3">
                      <dt className="font-bold uppercase text-muted">Webhook Status</dt>
                      <dd className="mt-1 font-extrabold text-foreground">{store.webhook_status}</dd>
                    </div>
                    <div className="rounded-xl bg-[var(--surface-2)] p-3">
                      <dt className="font-bold uppercase text-muted">Last Synced</dt>
                      <dd className="mt-1 font-extrabold text-foreground">
                        {store.last_synced_at ? formatDate(store.last_synced_at) : "Active Webhook"}
                      </dd>
                    </div>
                  </dl>
                </article>
              ))}
            </div>
          )}
        </div>
      )}
    </>
  );
}
