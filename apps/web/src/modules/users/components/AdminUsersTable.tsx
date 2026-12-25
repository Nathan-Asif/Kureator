"use client";

import { useEffect, useState } from "react";

import { ApiClientError } from "@/lib/api-client";
import { fetchAdminUsers } from "@/modules/users/api";
import type { AdminUserItem } from "@/modules/auth/types";

export function AdminUsersTable() {
  const [users, setUsers] = useState<AdminUserItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await fetchAdminUsers(1, 50);
        if (active) {
          setUsers(res.items);
          setTotal(res.pagination.total_items);
        }
      } catch (err) {
        if (active) {
          setError(
            err instanceof ApiClientError
              ? err.message
              : "Unable to load platform users."
          );
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="rounded-2xl border border-[#34343B] bg-[#1B1B21] p-6 text-sm text-[#A1A1AA]">
        Loading platform users...
      </div>
    );
  }

  if (error) {
    return (
      <div
        role="alert"
        className="rounded-2xl border border-[#F94B6C]/40 bg-[#F94B6C]/10 p-6 text-sm text-[#FF9DB0]"
      >
        {error}
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-[#34343B] bg-[#1B1B21]">
      <div className="flex items-center justify-between border-b border-[#34343B] px-6 py-4">
        <h2 className="text-sm font-semibold text-[#F8F8FA]">Registered Users</h2>
        <span className="text-xs text-[#A1A1AA]">{total} total</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[#34343B] bg-[#101014]/60 text-xs uppercase tracking-wider text-[#A1A1AA]">
            <tr>
              <th className="px-6 py-3">User</th>
              <th className="px-6 py-3">Platform Role</th>
              <th className="px-6 py-3">Workspace</th>
              <th className="px-6 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#34343B]">
            {users.map((u) => (
              <tr key={u.id} className="hover:bg-[#101014]/40">
                <td className="px-6 py-3.5">
                  <div className="font-medium text-[#F8F8FA]">{u.display_name}</div>
                  <div className="text-xs text-[#A1A1AA]">{u.email}</div>
                </td>
                <td className="px-6 py-3.5">
                  <span className="rounded-full border border-[#34343B] bg-[#101014] px-2.5 py-0.5 text-xs font-medium text-[#F8F8FA]">
                    {u.platform_role}
                  </span>
                </td>
                <td className="px-6 py-3.5 text-xs text-[#A1A1AA]">
                  {u.workspace_name ?? "—"}
                </td>
                <td className="px-6 py-3.5">
                  <span
                    className={`inline-flex items-center gap-1.5 text-xs font-medium ${
                      u.is_active ? "text-emerald-400" : "text-[#F94B6C]"
                    }`}
                  >
                    <span
                      className={`h-1.5 w-1.5 rounded-full ${
                        u.is_active ? "bg-emerald-400" : "bg-[#F94B6C]"
                      }`}
                    />
                    {u.is_active ? "Active" : "Disabled"}
                  </span>
                </td>
              </tr>
            ))}
            {users.length === 0 && (
              <tr>
                <td colSpan={4} className="px-6 py-8 text-center text-sm text-[#A1A1AA]">
                  No users found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
