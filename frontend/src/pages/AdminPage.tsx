import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { useAuth } from '../auth/useAuth'
import { apiRequest } from '../auth/apiAuthService'
import { usePageTitle } from '../hooks/usePageTitle'
import { useRouteFocus } from '../hooks/useRouteFocus'
import './admin.css'

type Account = {
  id: string; email: string | null; full_name: string | null
  role: 'admin' | 'student' | 'validator'
  status: 'ACTIVE' | 'PENDING' | 'SUSPENDED'
  created_at: string; verified_at: string | null
}
type TableInfo = { name: string; count: number }
type TableData = { columns: string[]; rows: Record<string, unknown>[]; count: number }
type Action = 'approve' | 'block' | 'unblock'
const LIMIT = 25
const describe = (e: unknown) => e instanceof Error ? e.message : 'Request failed'
const display = (value: unknown) => value == null ? '—' : typeof value === 'object' ? JSON.stringify(value) : String(value)

export default function AdminPage() {
  const { signOut, session } = useAuth()
  const navigate = useNavigate()
  const [users, setUsers] = useState<Account[]>([])
  const [tables, setTables] = useState<TableInfo[]>([])
  const [tab, setTab] = useState<'accounts' | 'database'>('accounts')
  const [role, setRole] = useState('all')
  const [status, setStatus] = useState('all')
  const [search, setSearch] = useState('')
  const [table, setTable] = useState('users')
  const [offset, setOffset] = useState(0)
  const [data, setData] = useState<TableData | null>(null)
  const [loading, setLoading] = useState(true)
  const [tableLoading, setTableLoading] = useState(false)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  usePageTitle('Administration – EVIS')
  useRouteFocus('admin-heading')

  async function refresh() {
    setLoading(true); setError('')
    try {
      const [accounts, allTables] = await Promise.all([
        apiRequest<Account[]>('/admin/users'), apiRequest<TableInfo[]>('/admin/tables'),
      ])
      setUsers(accounts); setTables(allTables)
    } catch (e) { setError(describe(e)) }
    finally { setLoading(false) }
  }
  useEffect(() => {
    const controller = new AbortController()
    Promise.all([
      apiRequest<Account[]>('/admin/users', { signal: controller.signal }),
      apiRequest<TableInfo[]>('/admin/tables', { signal: controller.signal }),
    ]).then(([accounts, allTables]) => { setUsers(accounts); setTables(allTables) })
      .catch(e => { if (!controller.signal.aborted) setError(describe(e)) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [])
  useEffect(() => {
    if (tab !== 'database') return
    const controller = new AbortController()
    apiRequest<TableData>(`/admin/tables/${encodeURIComponent(table)}?limit=${LIMIT}&offset=${offset}`, { signal: controller.signal })
      .then(result => { setData(result); setTableLoading(false) })
      .catch(e => { if (!controller.signal.aborted) { setError(describe(e)); setTableLoading(false) } })
    return () => controller.abort()
  }, [tab, table, offset])

  async function change(user: Account, action: Action) {
    if (!window.confirm(`${action[0].toUpperCase() + action.slice(1)} ${user.email ?? user.id}?`)) return
    setWorking(true); setError(''); setNotice('')
    try {
      await apiRequest(`/admin/users/${user.id}/${action}`, { method: 'PATCH' })
      setNotice(`Account ${action === 'approve' ? 'approved' : action === 'block' ? 'blocked' : 'unblocked'}.`)
      await refresh()
    } catch (e) { setError(describe(e)) }
    finally { setWorking(false) }
  }
  const filtered = users.filter(u => (role === 'all' || u.role === role) &&
    (status === 'all' || u.status === status) &&
    `${u.full_name ?? ''} ${u.email ?? ''} ${u.id}`.toLowerCase().includes(search.trim().toLowerCase()))
  const pending = users.filter(u => u.role === 'validator' && u.status === 'PENDING').length
  function selectTab(next: 'accounts' | 'database') {
    if (next === tab) return
    setError(''); setTab(next)
    if (next === 'database') { setData(null); setTableLoading(true) }
  }
  function selectPage(next: number) { setData(null); setTableLoading(true); setOffset(next) }
  return <section className="admin-dashboard">
    <div className="admin-top">
      <div><p className="admin-kicker">EVIS / Administration</p><h1 id="admin-heading" tabIndex={-1}>Admin dashboard</h1><p>Signed in as {session?.email}</p></div>
      <button className="button" onClick={async () => { try { await signOut() } finally { navigate('/sign-in?signed-out=1') } }}>Sign out</button>
    </div>
    <div className="admin-stats">
      {[['Accounts', users.length], ['Pending validators', pending], ['Blocked accounts', users.filter(u => u.status === 'SUSPENDED').length], ['Database tables', tables.length]].map(([label, value]) =>
        <div className="admin-stat" key={label}><strong>{value}</strong><span>{label}</span></div>)}
    </div>
    <nav className="admin-nav" aria-label="Admin sections">
      <button className="button" aria-pressed={tab === 'accounts'} onClick={() => selectTab('accounts')}>User management</button>
      <button className="button" aria-pressed={tab === 'database'} onClick={() => selectTab('database')}>Database explorer</button>
    </nav>
    {error && <p role="alert" className="admin-error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {tab === 'accounts' ? <>
      <h2>Manage accounts</h2>
      <p>Approve pending validators, or block and unblock student and validator accounts.</p>
      <div className="admin-filters">
        <label>Search accounts<input type="search" value={search} onChange={e => setSearch(e.target.value)} /></label>
        <label>Role<select value={role} onChange={e => setRole(e.target.value)}><option value="all">All roles</option><option value="student">Students</option><option value="validator">Validators</option><option value="admin">Admin</option></select></label>
        <label>Status<select value={status} onChange={e => setStatus(e.target.value)}><option value="all">All statuses</option><option value="PENDING">Pending</option><option value="ACTIVE">Active</option><option value="SUSPENDED">Blocked</option></select></label>
        <button className="button" disabled={loading || working} onClick={refresh}>Refresh</button>
      </div>
      {loading ? <p role="status">Loading accounts…</p> : <>
      <p>{filtered.length} account(s)</p>
      <div className="admin-table-wrap" tabIndex={0} aria-label="User accounts table"><table className="admin-table">
        <thead><tr><th scope="col">Account</th><th scope="col">Role</th><th scope="col">Status</th><th scope="col">Actions</th></tr></thead>
        <tbody>{filtered.map(u => <tr key={u.id}>
          <td><strong>{u.full_name ?? 'Legacy account'}</strong><div>{u.email ?? u.id}</div></td><td>{u.role}</td>
          <td><span className="admin-status">{u.status === 'SUSPENDED' ? 'BLOCKED' : u.status}</span></td>
          <td><div className="admin-actions">{u.role === 'admin' ? 'Protected' : <>
            {u.role === 'validator' && u.status === 'PENDING' && <button className="button button--primary" disabled={working} onClick={() => change(u, 'approve')}>Approve</button>}
            <button className="button" disabled={working} onClick={() => change(u, u.status === 'SUSPENDED' ? 'unblock' : 'block')}>{u.status === 'SUSPENDED' ? 'Unblock' : 'Block'}</button>
          </>}</div></td>
        </tr>)}</tbody>
      </table></div>{!filtered.length && <p>No matching accounts.</p>}</>}
    </> : <>
      <h2>Database explorer</h2><p>Read-only access to all application tables. Password hashes and session token hashes are hidden.</p>
      <div className="admin-filters"><label>Table<select value={table} onChange={e => { setTable(e.target.value); selectPage(0) }}>
        {tables.map(t => <option value={t.name} key={t.name}>{t.name} ({t.count})</option>)}
      </select></label></div>
      {tableLoading ? <p role="status">Loading table…</p> : data && <>
        <p>{data.count === 0 ? '0 rows' : `Rows ${offset + 1}–${Math.min(offset + LIMIT, data.count)} of ${data.count}`}</p>
        <div className="admin-table-wrap" tabIndex={0} aria-label={`Database table ${table}`}><table className="admin-table">
          <thead><tr>{data.columns.map(c => <th scope="col" key={c}>{c}</th>)}</tr></thead>
          <tbody>{data.rows.map((r, i) => <tr key={i}>{data.columns.map(c => <td key={c}>{display(r[c])}</td>)}</tr>)}</tbody>
        </table></div>
        <div className="admin-actions"><button className="button" disabled={!offset} onClick={() => selectPage(Math.max(0, offset - LIMIT))}>Previous</button><button className="button" disabled={offset + LIMIT >= data.count} onClick={() => selectPage(offset + LIMIT)}>Next</button></div>
      </>}
    </>}
  </section>
}
