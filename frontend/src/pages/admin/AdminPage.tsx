import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { useAuth } from "../../auth/useAuth";
import { apiRequest } from "../../auth/apiAuthService";
import { usePageTitle } from "../../hooks/usePageTitle";
import { useRouteFocus } from "../../hooks/useRouteFocus";
import { AccountsPanel } from "./AccountsPanel";
import { DatabaseExplorerPanel } from "./DatabaseExplorerPanel";
import type {
  Account,
  Action,
  AdminStat,
  AdminTab,
  TableData,
  TableInfo,
} from "./types";
import "./styles.css";

const PAGE_LIMIT = 25;

const ACTION_PAST_TENSE: Record<Action, string> = {
  approve: "approved",
  block: "blocked",
  unblock: "unblocked",
};

function getErrorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Request failed";
}

export default function AdminPage() {
  const { signOut, session } = useAuth();
  const navigate = useNavigate();

  usePageTitle("Administration – EVIS");
  useRouteFocus("admin-heading");

  // Navigation & feedback state
  const [tab, setTab] = useState<AdminTab>("accounts");
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Accounts overview state
  const [users, setUsers] = useState<Account[]>([]);
  const [loadingUsers, setLoadingUsers] = useState(true);

  // Database explorer state
  const [tables, setTables] = useState<TableInfo[]>([]);
  const [selectedTable, setSelectedTable] = useState("users");
  const [offset, setOffset] = useState(0);
  const [tableData, setTableData] = useState<TableData | null>(null);
  const [loadingTable, setLoadingTable] = useState(false);

  const fetchAdminOverview = useCallback(async (signal?: AbortSignal) => {
    const [accounts, allTables] = await Promise.all([
      apiRequest<Account[]>("/admin/users", { signal }),
      apiRequest<TableInfo[]>("/admin/tables", { signal }),
    ]);
    return { accounts, allTables };
  }, []);

  const loadAdminOverview = useCallback(
    async (showSpinner = true) => {
      if (showSpinner) {
        setLoadingUsers(true);
      }
      setError("");

      try {
        const { accounts, allTables } = await fetchAdminOverview();
        setUsers(accounts);
        setTables(allTables);
      } catch (err) {
        setError(getErrorMessage(err));
      } finally {
        if (showSpinner) {
          setLoadingUsers(false);
        }
      }
    },
    [fetchAdminOverview],
  );

  // Initial load for accounts and table metadata
  useEffect(() => {
    const controller = new AbortController();

    fetchAdminOverview(controller.signal)
      .then(({ accounts, allTables }) => {
        if (controller.signal.aborted) return;
        setUsers(accounts);
        setTables(allTables);
        setError("");
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(getErrorMessage(err));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingUsers(false);
        }
      });

    return () => controller.abort();
  }, [fetchAdminOverview]);

  // Load paginated rows when viewing the database tab
  useEffect(() => {
    if (tab !== "database") return;

    const controller = new AbortController();

    Promise.resolve()
      .then(() => {
        if (controller.signal.aborted) return;
        setLoadingTable(true);
        setError("");
        return apiRequest<TableData>(
          `/admin/tables/${encodeURIComponent(selectedTable)}?limit=${PAGE_LIMIT}&offset=${offset}`,
          { signal: controller.signal },
        );
      })
      .then((result) => {
        if (!result || controller.signal.aborted) return;
        setTableData(result);
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(getErrorMessage(err));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingTable(false);
        }
      });

    return () => controller.abort();
  }, [tab, selectedTable, offset]);

  const stats = useMemo<AdminStat[]>(() => {
    const pendingValidators = users.filter(
      (u) => u.role === "validator" && u.status === "PENDING",
    ).length;
    const blockedAccounts = users.filter(
      (u) => u.status === "SUSPENDED",
    ).length;

    return [
      { label: "Accounts", value: users.length },
      { label: "Pending validators", value: pendingValidators },
      { label: "Blocked accounts", value: blockedAccounts },
      { label: "Database tables", value: tables.length },
    ];
  }, [users, tables.length]);

  async function handleSignOut() {
    try {
      await signOut();
    } finally {
      navigate("/sign-in?signed-out=1");
    }
  }

  async function handleAccountAction(account: Account, action: Action) {
    const verb = action[0].toUpperCase() + action.slice(1);
    const target = account.email ?? account.id;
    if (!window.confirm(`${verb} ${target}?`)) return;

    setWorking(true);
    setError("");
    setNotice("");

    try {
      await apiRequest(`/admin/users/${account.id}/${action}`, {
        method: "PATCH",
      });
      setNotice(`Account ${ACTION_PAST_TENSE[action]}.`);
      await loadAdminOverview(false);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setWorking(false);
    }
  }

  function handleTabChange(nextTab: AdminTab) {
    if (nextTab === tab) return;
    setError("");
    setTab(nextTab);
    if (nextTab === "database") {
      setTableData(null);
    }
  }

  function handleTableChange(nextTable: string) {
    setSelectedTable(nextTable);
    setOffset(0);
    setTableData(null);
  }

  function handlePageChange(nextOffset: number) {
    setOffset(nextOffset);
    setTableData(null);
  }

  return (
    <section className="admin-dashboard">
      <header className="admin-top">
        <div>
          <p className="admin-kicker">EVIS / Administration</p>
          <h1 id="admin-heading" tabIndex={-1}>
            Admin dashboard
          </h1>
          <p>Signed in as {session?.email}</p>
        </div>
        <button type="button" className="button" onClick={handleSignOut}>
          Sign out
        </button>
      </header>

      <div className="admin-stats">
        {stats.map(({ label, value }) => (
          <div className="admin-stat" key={label}>
            <strong>{value}</strong>
            <span>{label}</span>
          </div>
        ))}
      </div>

      <nav className="admin-nav" aria-label="Admin sections">
        <button
          type="button"
          className="button"
          aria-pressed={tab === "accounts"}
          onClick={() => handleTabChange("accounts")}
        >
          User management
        </button>
        <button
          type="button"
          className="button"
          aria-pressed={tab === "database"}
          onClick={() => handleTabChange("database")}
        >
          Database explorer
        </button>
      </nav>

      {error && (
        <p role="alert" className="admin-error">
          {error}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}

      {tab === "accounts" ? (
        <AccountsPanel
          users={users}
          loading={loadingUsers}
          working={working}
          onRefresh={() => loadAdminOverview(true)}
          onAction={handleAccountAction}
        />
      ) : (
        <DatabaseExplorerPanel
          tables={tables}
          selectedTable={selectedTable}
          offset={offset}
          limit={PAGE_LIMIT}
          tableData={tableData}
          loading={loadingTable}
          onTableChange={handleTableChange}
          onPageChange={handlePageChange}
        />
      )}
    </section>
  );
}
