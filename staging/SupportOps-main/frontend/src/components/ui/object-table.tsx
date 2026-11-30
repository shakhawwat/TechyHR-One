import { humanize } from "@/lib/utils";
import { JsonViewer } from "./json-viewer";
import { EmptyState } from "./states";

export function ObjectTable({ rows, columns }: { rows: Array<Record<string, unknown>>; columns?: string[] }) {
  if (!rows.length) return <EmptyState title="No records in this window" detail="The API returned an empty collection." />;
  const visible = columns ?? Object.keys(rows[0]).slice(0, 8);
  return (
    <div className="panel overflow-x-auto">
      <table>
        <thead><tr>{visible.map((column) => <th key={column}>{humanize(column)}</th>)}</tr></thead>
        <tbody>{rows.map((row, index) => <tr key={String(row.id ?? row.queue_id ?? row.agent_profile_id ?? index)}>{visible.map((column) => <td key={column} className="max-w-xs text-sm">{typeof row[column] === "object" ? <details><summary className="cursor-pointer text-[var(--accent)]">View data</summary><div className="mt-2 min-w-72"><JsonViewer value={row[column]} /></div></details> : String(row[column] ?? "—")}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}
