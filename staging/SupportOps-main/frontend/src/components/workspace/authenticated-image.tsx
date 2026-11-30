"use client";

import { useEffect, useState } from "react";
import { Maximize2, X } from "lucide-react";
import { env } from "@/config/env";
import { customerTokenStore, tenantContextStore, tokenStore } from "@/lib/api/auth";

interface AuthenticatedImageAttachmentProps {
  storageKey: string;
  fileName: string;
  authScope?: "staff" | "customer";
  previewUrl?: string;
  className?: string;
}

export function AuthenticatedImageAttachment({
  storageKey,
  fileName,
  authScope = "staff",
  previewUrl,
  className = "",
}: AuthenticatedImageAttachmentProps) {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(!previewUrl);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const displayUrl = previewUrl ?? blobUrl;

  useEffect(() => {
    if (previewUrl) {
      return;
    }

    let active = true;
    let url: string | null = null;

    async function fetchImage() {
      try {
        const token = authScope === "customer" ? customerTokenStore.get() : tokenStore.get();
        if (!token) throw new Error("No token available");
        const headers = new Headers();
        headers.set("Authorization", `Bearer ${token}`);
        if (authScope === "staff") {
          const tenantId = tenantContextStore.getTenantId();
          if (tenantId) headers.set("X-Tenant-ID", tenantId);
        }

        const response = await fetch(`${env.apiBaseUrl}/storage/download/${storageKey}`, {
          headers,
        });

        if (!response.ok) throw new Error("Failed to fetch image");

        const blob = await response.blob();
        if (active) {
          url = URL.createObjectURL(blob);
          setBlobUrl(url);
          setLoading(false);
        }
      } catch {
        if (active) {
          setError(true);
          setLoading(false);
        }
      }
    }

    void fetchImage();

    return () => {
      active = false;
      if (url) {
        URL.revokeObjectURL(url);
      }
    };
  }, [authScope, previewUrl, storageKey]);

  if (loading) {
    return (
      <div className={`h-32 w-32 bg-gray-200 dark:bg-gray-800 animate-pulse rounded-lg flex items-center justify-center text-xs text-muted ${className}`}>
        Loading...
      </div>
    );
  }

  if (error || !displayUrl) {
    return (
      <div className={`h-32 w-32 bg-rose-50 dark:bg-rose-950/20 border border-rose-200 dark:border-rose-800 rounded-lg flex flex-col items-center justify-center text-xs text-rose-500 p-2 text-center ${className}`}>
        <span>Failed to load</span>
        <span className="truncate w-full mt-1 opacity-70">{fileName}</span>
      </div>
    );
  }

  return (
    <>
      <div 
          className={`relative group cursor-pointer ${className}`}
        onClick={() => setIsModalOpen(true)}
      >
        {/* eslint-disable-next-line @next/next/no-img-element -- Private attachments are fetched with bearer auth and rendered from revokable object URLs; next/image cannot preserve that auth/blob lifecycle. */}
        <img
          src={displayUrl}
          alt={fileName}
          className="h-32 w-32 object-cover rounded-lg border border-black/10 hover:opacity-90 transition-opacity"
        />
        <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center rounded-lg">
          <Maximize2 className="text-white w-6 h-6" />
        </div>
      </div>

      {isModalOpen && (
        <div 
          className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4"
          onClick={() => setIsModalOpen(false)}
        >
          <div 
            className="relative max-w-[90vw] max-h-[90vh] bg-black rounded-lg overflow-hidden flex items-center justify-center shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              onClick={() => setIsModalOpen(false)}
              className="absolute top-4 right-4 bg-black/50 text-white p-2 rounded-full hover:bg-black/80 transition-colors z-10"
              aria-label="Close modal"
            >
              <X size={24} />
            </button>
            
            <div className="absolute top-4 left-4 bg-black/50 text-white px-3 py-1.5 rounded text-sm font-medium z-10 max-w-[50vw] truncate">
              {fileName}
            </div>

            <div className="absolute bottom-4 left-4 z-10">
              <a 
                href={displayUrl}
                download={fileName}
                className="button-primary bg-white text-black hover:bg-gray-200 border-none px-4 py-2 text-sm"
              >
                Download
              </a>
            </div>

            {/* eslint-disable-next-line @next/next/no-img-element -- Private attachments are fetched with bearer auth and rendered from revokable object URLs; next/image cannot preserve that auth/blob lifecycle. */}
            <img
              src={displayUrl}
              alt={fileName}
              className="max-w-[90vw] max-h-[90vh] object-contain"
            />
          </div>
        </div>
      )}
    </>
  );
}
