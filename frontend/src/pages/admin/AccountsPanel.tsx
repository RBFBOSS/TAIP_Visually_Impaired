import { useMemo, useState } from "react";
import type { Account, AccountStatus, Action, Role } from "./types";

type AccountsPanelProps = {
  users: Account[];
  loading: boolean;
  working: boolean;
  onRefresh: () => Promise<void> | void;
  onAction: (account: Account, action: Action) => Promise<void> | void;
};

const ACTION_LABELS: Record<Action, string> = {
  approve: "Approve",
  block: "Block",
  unblock: "Unblock",
};

export function AccountsPanel({
  users,
  loading,
  working,
  onRefresh,
  onAction,
}: AccountsPanelProps) {
  const [roleFilter, setRoleFilter] = useState<"all" | Role>("all");
  const [statusFilter, setStatusFilter] = useState<"all" | AccountStatus>(
    "all",
  );
  const [search, setSearch] = useState("");

  const filteredUsers = useMemo(() => {
    const normalizedSearch = search.trim().toLowerCase();
    return users.filter((user) => {
      const matchesRole = roleFilter === "all" || user.role === roleFilter;
      const matchesStatus =
        statusFilter === "all" || user.status === statusFilter;
      const matchesQuery =
        !normalizedSearch ||
        `${user.full_name ?? ""} ${user.email ?? ""} ${user.id}`
          .toLowerCase()
          .includes(normalizedSearch);
      return matchesRole && matchesStatus && matchesQuery;
    });
  }, [users, roleFilter, statusFilter, search]);

  return (
    <section aria-labelledby="accounts-heading">
      <h2 id="accounts-heading">Manage accounts</h2>
      <p>
        Approve pending validators, or block and unblock student and validator
        accounts.
      </p>

      <div className="admin-filters">
        <label>
          Search accounts
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>

        <label>
          Role
          <select
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value as "all" | Role)}
          >
            <option value="all">All roles</option>
            <option value="student">Students</option>
            <option value="validator">Validators</option>
            <option value="admin">Admin</option>
          </select>
        </label>

        <label>
          Status
          <select
            value={statusFilter}
            onChange={(e) =>
              setStatusFilter(e.target.value as "all" | AccountStatus)
            }
          >
            <option value="all">All statuses</option>
            <option value="PENDING">Pending</option>
            <option value="ACTIVE">Active</option>
            <option value="SUSPENDED">Blocked</option>
          </select>
        </label>

        <button
          type="button"
          className="button"
          disabled={loading || working}
          onClick={() => void onRefresh()}
        >
          Refresh
        </button>
      </div>

      {loading ? (
        <p role="status">Loading accounts…</p>
      ) : (
        <>
          <p>{filteredUsers.length} account(s)</p>
          <div
            className="admin-table-wrap"
            tabIndex={0}
            aria-label="User accounts table"
          >
            <table className="admin-table">
              <thead>
                <tr>
                  <th scope="col">Account</th>
                  <th scope="col">Role</th>
                  <th scope="col">Status</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredUsers.map((account) => {
                  const isBlocked = account.status === "SUSPENDED";
                  const toggleAction: Action = isBlocked ? "unblock" : "block";

                  return (
                    <tr key={account.id}>
                      <td>
                        <strong>{account.full_name ?? "Legacy account"}</strong>
                        <div>{account.email ?? account.id}</div>
                      </td>
                      <td>{account.role}</td>
                      <td>
                        <span className="admin-status">
                          {isBlocked ? "BLOCKED" : account.status}
                        </span>
                      </td>
                      <td>
                        <div className="admin-actions">
                          {account.role === "admin" ? (
                            "Protected"
                          ) : (
                            <>
                              {account.role === "validator" &&
                                account.status === "PENDING" && (
                                  <button
                                    type="button"
                                    className="button button--primary"
                                    disabled={working}
                                    onClick={() =>
                                      void onAction(account, "approve")
                                    }
                                  >
                                    {ACTION_LABELS.approve}
                                  </button>
                                )}
                              <button
                                type="button"
                                className="button"
                                disabled={working}
                                onClick={() =>
                                  void onAction(account, toggleAction)
                                }
                              >
                                {ACTION_LABELS[toggleAction]}
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {filteredUsers.length === 0 && <p>No matching accounts.</p>}
        </>
      )}
    </section>
  );
}
