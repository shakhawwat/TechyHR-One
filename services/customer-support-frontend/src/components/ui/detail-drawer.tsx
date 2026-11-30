"use client";

import React, { useEffect, useRef } from "react";
import { X } from "lucide-react";

interface DetailDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}

export function DetailDrawer({
  isOpen,
  onClose,
  title,
  description,
  children,
  footer,
}: DetailDrawerProps) {
  const drawerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isOpen) return;

    // Escape key listener to close drawer
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    
    // Focus management: focus on drawer container when opened
    if (drawerRef.current) {
      drawerRef.current.focus();
    }

    // Prevent body scroll when drawer is open
    document.body.style.overflow = "hidden";

    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = "";
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      {/* Overlay Backdrop */}
      <div 
        className="fixed inset-0 bg-black/40 backdrop-blur-xs transition-opacity" 
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Drawer Container */}
      <div
        ref={drawerRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="drawer-title"
        aria-describedby={description ? "drawer-desc" : undefined}
        tabIndex={-1}
        className="relative z-10 flex h-full w-full flex-col bg-surface border-l border-border shadow-xl transition-transform sm:max-w-md md:max-w-lg lg:max-w-xl xl:max-w-2xl"
      >
        {/* Header */}
        <div className="flex items-start justify-between border-b border-border p-4 sm:p-5">
          <div className="space-y-1">
            <h2 id="drawer-title" className="text-base font-bold text-foreground">
              {title}
            </h2>
            {description && (
              <p id="drawer-desc" className="text-xs text-muted">
                {description}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="icon-button -mr-1 -mt-1 h-8 w-8 rounded-lg"
            aria-label="Close drawer"
          >
            <X size={15} />
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-5">
          {children}
        </div>

        {/* Footer */}
        {footer && (
          <div className="border-t border-border bg-surface-2 p-4 sm:p-5 flex justify-end gap-3">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}
