import { NavLink, Outlet } from 'react-router-dom'

const nav = [
  ['Overview', '/'],
  ['Markets', '/markets'],
  ['AI Analysis', '/analysis'],
  ['Trading', '/trading'],
  ['Performance', '/performance'],
  ['Settings', '/settings'],
] as const

export default function AppLayout() {
  return (
    <div className="min-h-screen bg-base text-ink">
      <div className="mx-auto max-w-7xl px-4 py-6 md:px-6">
        <header className="mb-6 flex flex-col gap-4 border-b border-line pb-4 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-muted">Personal System</p>
            <h1 className="text-xl font-semibold tracking-tight">AI Trading Platform</h1>
          </div>
          <nav className="flex flex-wrap gap-2 text-sm">
            {nav.map(([label, to]) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  `rounded-md px-3 py-2 ${isActive ? 'bg-ink text-white' : 'text-muted hover:bg-white hover:text-ink'}`
                }
              >
                {label}
              </NavLink>
            ))}
          </nav>
        </header>
        <main>
          <Outlet />
        </main>
      </div>
    </div>
  )
}
