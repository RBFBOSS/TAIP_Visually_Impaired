export type Role = "admin" | "student" | "validator";
export type AccountStatus = "ACTIVE" | "PENDING" | "SUSPENDED";
export type Action = "approve" | "block" | "unblock";
export type AdminTab = "accounts" | "database";

export type Account = {
  id: string;
  email: string | null;
  full_name: string | null;
  role: Role;
  status: AccountStatus;
  created_at: string;
  verified_at: string | null;
};

export type TableInfo = {
  name: string;
  count: number;
};

export type TableData = {
  columns: string[];
  rows: Record<string, unknown>[];
  count: number;
};

export type AdminStat = {
  label: string;
  value: number;
};
