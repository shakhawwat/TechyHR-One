"use client";

import { ChevronLeft, ChevronRight, Search } from "lucide-react";

type Option = {
  label: string;
  value: string;
};

export function SearchInput({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
}) {
  return (
    <label className="relative block text-sm font-bold">
      <span className="sr-only">Search</span>
      <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" size={16} />
      <input
        className="field pl-9"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
      />
    </label>
  );
}

export function SelectFilter({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Option[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="text-xs font-bold uppercase text-muted">
      {label}
      <select
        className="field mt-1 h-10 min-h-0 min-w-36 text-sm normal-case"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">All</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function ResultCount({
  total,
  page,
  totalPages,
}: {
  total: number;
  page: number;
  totalPages: number;
}) {
  return (
    <p className="text-sm text-muted">
      {total.toLocaleString()} results · Page {page} of {Math.max(totalPages, 1)}
    </p>
  );
}

export function PaginationControls({
  page,
  totalPages,
  pageSize,
  onPageChange,
  onPageSizeChange,
}: {
  page: number;
  totalPages: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  onPageSizeChange: (pageSize: number) => void;
}) {
  const safeTotalPages = Math.max(totalPages, 1);
  return (
    <div className="flex flex-wrap items-center gap-2">
      <button
        className="icon-button"
        type="button"
        onClick={() => onPageChange(page - 1)}
        disabled={page <= 1}
        aria-label="Previous page"
      >
        <ChevronLeft size={17} />
      </button>
      <span className="min-w-24 text-center text-sm font-bold">
        {page} / {safeTotalPages}
      </span>
      <button
        className="icon-button"
        type="button"
        onClick={() => onPageChange(page + 1)}
        disabled={page >= safeTotalPages}
        aria-label="Next page"
      >
        <ChevronRight size={17} />
      </button>
      <select
        className="field h-10 min-h-0 w-28"
        value={String(pageSize)}
        onChange={(event) => onPageSizeChange(Number(event.target.value))}
        aria-label="Page size"
      >
        <option value="10">10 rows</option>
        <option value="25">25 rows</option>
        <option value="50">50 rows</option>
        <option value="100">100 rows</option>
      </select>
    </div>
  );
}
