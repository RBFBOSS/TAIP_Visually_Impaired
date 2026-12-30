import type { TableData, TableInfo } from "./types";

type DatabaseExplorerPanelProps = {
  tables: TableInfo[];
  selectedTable: string;
  offset: number;
  limit: number;
  tableData: TableData | null;
  loading: boolean;
  onTableChange: (nextTable: string) => void;
  onPageChange: (nextOffset: number) => void;
};

function formatCellValue(value: unknown): string {
  if (value == null) return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export function DatabaseExplorerPanel({
  tables,
  selectedTable,
  offset,
  limit,
  tableData,
  loading,
  onTableChange,
  onPageChange,
}: DatabaseExplorerPanelProps) {
  const rangeStart = offset + 1;
  const rangeEnd = tableData ? Math.min(offset + limit, tableData.count) : 0;

  return (
    <section aria-labelledby="database-heading">
      <h2 id="database-heading">Database explorer</h2>
      <p>
        Read-only access to all application tables. Password hashes and session
        token hashes are hidden.
      </p>

      <div className="admin-filters">
        <label>
          Table
          <select
            value={selectedTable}
            onChange={(e) => onTableChange(e.target.value)}
          >
            {tables.map((t) => (
              <option value={t.name} key={t.name}>
                {t.name} ({t.count})
              </option>
            ))}
          </select>
        </label>
      </div>

      {loading ? (
        <p role="status">Loading table…</p>
      ) : (
        tableData && (
          <>
            <p>
              {tableData.count === 0
                ? "0 rows"
                : `Rows ${rangeStart}–${rangeEnd} of ${tableData.count}`}
            </p>

            <div
              className="admin-table-wrap"
              tabIndex={0}
              aria-label={`Database table ${selectedTable}`}
            >
              <table className="admin-table">
                <thead>
                  <tr>
                    {tableData.columns.map((column) => (
                      <th scope="col" key={column}>
                        {column}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {tableData.rows.map((row, rowIndex) => (
                    <tr key={String(row.id ?? rowIndex)}>
                      {tableData.columns.map((column) => (
                        <td key={column}>{formatCellValue(row[column])}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="admin-actions">
              <button
                type="button"
                className="button"
                disabled={offset === 0}
                onClick={() => onPageChange(Math.max(0, offset - limit))}
              >
                Previous
              </button>
              <button
                type="button"
                className="button"
                disabled={offset + limit >= tableData.count}
                onClick={() => onPageChange(offset + limit)}
              >
                Next
              </button>
            </div>
          </>
        )
      )}
    </section>
  );
}
