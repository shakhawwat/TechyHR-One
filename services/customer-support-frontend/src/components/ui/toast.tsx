"use client";

import { createContext, useCallback, useContext, useState } from "react";
import { X } from "lucide-react";

type Toast = { id: number; title: string; detail?: string; tone?: "success" | "error" };
const ToastContext = createContext<(toast: Omit<Toast, "id">) => void>(() => undefined);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const notify = useCallback((toast: Omit<Toast, "id">) => {
    const id = Date.now();
    setToasts((current) => [...current, { ...toast, id }]);
    window.setTimeout(() => setToasts((current) => current.filter((item) => item.id !== id)), 4500);
  }, []);

  return (
    <ToastContext.Provider value={notify}>
      {children}
      <div className="fixed bottom-5 right-5 z-[100] flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2" aria-live="polite">
        {toasts.map((toast) => (
          <div key={toast.id} className="panel flex items-start gap-3 border-l-4 border-l-[var(--accent)] p-4 shadow-xl">
            <div className="min-w-0 flex-1">
              <p className="font-semibold">{toast.title}</p>
              {toast.detail && <p className="mt-1 text-sm text-muted">{toast.detail}</p>}
            </div>
            <button className="icon-button" onClick={() => setToasts((items) => items.filter((item) => item.id !== toast.id))} aria-label="Dismiss notification">
              <X size={16} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);
