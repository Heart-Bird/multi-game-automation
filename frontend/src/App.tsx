import React, { useCallback, useEffect, useState } from 'react'
import { Activity, LogOut, Monitor, Moon, Package, Pause, Play, Sparkles, Square, Sun, Workflow } from 'lucide-react'
import { api, wsUrl } from './api'
import { DashboardPage } from './pages/DashboardPage'
import { FlowsPage } from './pages/FlowsPage'
import { ToolsPage } from './pages/ToolsPage'
import { TwinPage } from './pages/TwinPage'
import { SESSION_LABELS } from './types'
import type { CatalogResponse, FlowDoc, RunRecord, SessionTarget, ToolJob, ToolUpdateInfo, TwinStatus } from './types'

type NavTab = 'dashboard' | 'flows' | 'twin' | 'tools'

export default function App() {
  const [tab, setTab] = useState<NavTab>('flows')
  const [focusFlowId, setFocusFlowId] = useState<string | null>(null)
  const [twinPageOpened, setTwinPageOpened] = useState(false)
  const [dark, setDark] = useState<boolean>(() => {
    try {
      return localStorage.getItem('mga-theme') === 'dark'
    } catch {
      return false
    }
  })

  const navigate = useCallback((nextTab: NavTab) => {
    setTab(nextTab)
    if (nextTab === 'twin') setTwinPageOpened(true)
  }, [])

  const [catalog, setCatalog] = useState<CatalogResponse | null>(null)
  const [flows, setFlows] = useState<FlowDoc[]>([])
  const [runs, setRuns] = useState<RunRecord[]>([])
  const [runTarget, setRunTarget] = useState<SessionTarget>('twin')
  const [activeRunIds, setActiveRunIds] = useState<Record<SessionTarget, string | null>>({ twin: null, desktop: null })
  const [pauseBusy, setPauseBusy] = useState<Record<SessionTarget, boolean>>({ twin: false, desktop: false })
  const [logsByRun, setLogsByRun] = useState<Record<string, string[]>>({})
  const activeRunId = activeRunIds[runTarget]
  const [twin, setTwin] = useState<TwinStatus | null>(null)
  const [desktop, setDesktop] = useState<TwinStatus | null>(null)
  const [tools, setTools] = useState<ToolUpdateInfo[]>([])
  const [toolProgress, setToolProgress] = useState<Record<string, ToolJob>>({})

  const [toast, setToast] = useState<{ msg: string; isErr?: boolean } | null>(null)

  useEffect(() => {
    const root = document.documentElement
    if (dark) root.classList.add('dark')
    else root.classList.remove('dark')
    try {
      localStorage.setItem('mga-theme', dark ? 'dark' : 'light')
    } catch {}
  }, [dark])

  const showToast = useCallback((msg: string, isErr = false) => {
    setToast({ msg, isErr })
    setTimeout(() => {
      setToast((cur) => (cur?.msg === msg ? null : cur))
    }, 3000)
  }, [])

  const toggleRunPause = async (target: SessionTarget, run: RunRecord) => {
    setPauseBusy((previous) => ({ ...previous, [target]: true }))
    try {
      const updated = await api.setRunPaused(run.id, run.pause_state === 'running')
      setRuns((previous) => previous.map((item) => {
        if (item.id !== updated.id || item.status !== 'running') return item
        if (updated.pause_state === 'pausing' && item.pause_state === 'paused') return item
        return { ...item, ...updated }
      }))
    } catch (error) {
      showToast(error instanceof Error ? error.message : '切换暂停状态失败', true)
    } finally {
      setPauseBusy((previous) => ({ ...previous, [target]: false }))
    }
  }

  const refreshRuns = useCallback(async () => {
    try {
      const res = await api.listRuns(40)
      setRuns(res.runs)
      setActiveRunIds(res.active_run_ids ?? { twin: res.active_run_id, desktop: null })
    } catch {}
  }, [])

  const refreshFlows = useCallback(async () => {
    try {
      setFlows(await api.listFlows())
    } catch {}
  }, [])

  const handleReorderFlows = useCallback(
    async (orderedIds: string[]) => {
      const prev = flows
      const byId = new Map(prev.map((f) => [f.id, f]))
      const optimistic = orderedIds.map((id) => byId.get(id)).filter((x): x is FlowDoc => Boolean(x))
      for (const f of prev) {
        if (!orderedIds.includes(f.id)) optimistic.push(f)
      }
      setFlows(optimistic)
      try {
        const saved = await api.reorderFlows(optimistic.map((f) => f.id))
        setFlows(saved)
      } catch (err: any) {
        setFlows(prev)
        showToast(err.message || '保存顺序失败', true)
      }
    },
    [flows, showToast]
  )

  const refreshTwin = useCallback(async () => {
    try {
      const [child, main] = await Promise.all([api.getTwinStatus(), api.getTwinStatus('desktop')])
      setTwin(child)
      setDesktop(main)
    } catch {}
  }, [])

  const refreshToolsAndCatalog = useCallback(async () => {
    try {
      const [tRes, cRes] = await Promise.all([api.listTools(), api.getCatalog(false)])
      setTools(tRes.tools)
      setCatalog(cRes)
    } catch {}
  }, [])

  const refreshAll = useCallback(async () => {
    await Promise.all([refreshFlows(), refreshRuns(), refreshTwin(), refreshToolsAndCatalog()])
  }, [refreshFlows, refreshRuns, refreshTwin, refreshToolsAndCatalog])

  useEffect(() => {
    refreshAll()
    const poll = setInterval(() => {
      refreshTwin()
    }, 8000)
    return () => clearInterval(poll)
  }, [refreshAll, refreshTwin])

  useEffect(() => {
    let ws: WebSocket | null = null
    let timer: ReturnType<typeof setTimeout> | undefined
    let disposed = false

    const connect = () => {
      if (disposed) return
      ws = new WebSocket(wsUrl('/ws/events'))
      ws.onopen = () => { void refreshRuns() }
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data)
          if (msg.type === 'run.updated' && msg.data) {
            const rec: RunRecord = msg.data
            setRuns((prev) => {
              const idx = prev.findIndex((r) => r.id === rec.id)
              if (idx >= 0) {
                const copy = [...prev]
                copy[idx] = rec
                return copy
              }
              return [rec, ...prev]
            })
            const target = rec.target ?? 'twin'
            setActiveRunIds((prev) => {
              if (rec.status === 'running') return { ...prev, [target]: rec.id }
              return prev[target] === rec.id ? { ...prev, [target]: null } : prev
            })
            if (rec.status !== 'running') {
              setLogsByRun((prev) => {
                const next = { ...prev }
                delete next[rec.id]
                return next
              })
            }
          } else if (msg.type === 'run.log' && msg.data?.line && msg.data.run_id) {
            const { run_id, line } = msg.data
            setLogsByRun((prev) => ({ ...prev, [run_id]: [...(prev[run_id] ?? []).slice(-80), line] }))
          } else if (msg.type === 'twin.status' && msg.data) {
            setTwin(msg.data)
          } else if (msg.type === 'tool.progress' && msg.data) {
            const job: ToolJob = msg.data
            setToolProgress((prev) => ({ ...prev, [job.tool_id]: job }))
          } else if (msg.type === 'tool.updated' || msg.type === 'catalog.updated') {
            refreshToolsAndCatalog()
          }
        } catch {}
      }
      ws.onclose = () => {
        if (!disposed) timer = setTimeout(connect, 2500)
      }
    }

    connect()
    return () => {
      disposed = true
      clearTimeout(timer)
      ws?.close()
    }
  }, [refreshRuns, refreshToolsAndCatalog])

  const navItems: { id: NavTab; label: string; icon: React.ReactNode; badge?: number }[] = [
    { id: 'dashboard', label: '总览', icon: <Activity className="h-4 w-4" /> },
    { id: 'flows', label: '编排', icon: <Workflow className="h-4 w-4" /> },
    { id: 'twin', label: '分身', icon: <Monitor className="h-4 w-4" /> },
    {
      id: 'tools',
      label: '工具',
      icon: <Package className="h-4 w-4" />,
      badge: tools.filter((t) => t.update_available).length || undefined,
    },
  ]

  return (
    <div className="app-ambient-bg flex min-h-screen flex-col text-slate-800 transition-colors duration-200 dark:text-slate-100 md:flex-row">
      {/* Desktop Sidebar */}
      <aside className="hidden w-56 shrink-0 flex-col border-r border-slate-200/80 bg-white/80 p-4 backdrop-blur-md dark:border-slate-800 dark:bg-slate-900/80 md:flex">
        <div className="mb-6 flex items-center gap-2.5 px-1.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 to-sky-500 text-white shadow-md shadow-indigo-500/25">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-tight text-slate-900 dark:text-white">游戏自动化</div>
            <div className="text-[11px] text-slate-400">多游戏日常助手</div>
          </div>
        </div>

        <nav className="space-y-1">
          {navItems.map((item) => {
            const active = tab === item.id
            return (
              <button
                key={item.id}
                onClick={() => navigate(item.id)}
                className={`flex w-full items-center justify-between rounded-2xl px-3.5 py-2.5 text-sm font-semibold transition-all ${
                  active
                    ? 'bg-indigo-600 text-white shadow-md shadow-indigo-500/25'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800'
                }`}
              >
                <span className="flex items-center gap-2.5">
                  {item.icon}
                  {item.label}
                </span>
                {item.badge && (
                  <span className="rounded-full bg-amber-400 px-1.5 py-0.5 text-[10px] font-bold text-slate-950">
                    {item.badge}
                  </span>
                )}
              </button>
            )
          })}
        </nav>

        <div className="mt-auto">
          <div className="flex items-center gap-2 rounded-2xl border border-slate-200/80 bg-slate-50/90 px-3 py-2.5 text-xs dark:border-slate-800 dark:bg-slate-950/70">
            <span
              className={`h-2.5 w-2.5 rounded-full ${
                twin?.state === 'active'
                  ? 'bg-emerald-500'
                  : twin?.state === 'disconnected'
                    ? 'bg-amber-500'
                    : 'bg-slate-400'
              }`}
            />
            <span className="font-semibold text-slate-700 dark:text-slate-200">
              {twin?.state === 'active'
                ? '分身在线'
                : twin?.state === 'disconnected'
                  ? '分身已断连'
                  : '分身未开启'}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Glass Top Header */}
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200/70 bg-white/75 px-4 py-3 backdrop-blur-md dark:border-slate-800/80 dark:bg-slate-950/75 md:px-6">
          <div className="flex items-center gap-2.5">
            <span
              className={`h-2.5 w-2.5 rounded-full ${
                twin?.state === 'active'
                  ? 'bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.5)]'
                  : twin?.state === 'disconnected'
                    ? 'bg-amber-500'
                    : 'bg-slate-400'
              }`}
            />
            <h1 className="text-base font-bold text-slate-900 dark:text-white">
              {navItems.find((n) => n.id === tab)?.label}
            </h1>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-500 dark:bg-slate-800 dark:text-slate-400">
              {twin?.state === 'active'
                ? '分身在线'
                : twin?.state === 'disconnected'
                  ? '分身已断连'
                  : '分身未开启'}
            </span>
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2">
            {(tab === 'flows' || tab === 'dashboard') && (
              <label className="flex items-center gap-1.5 text-xs font-semibold">
                <span className="hidden lg:inline">运行位置</span>
                <select
                  aria-label="运行位置"
                  value={runTarget}
                  onChange={(event) => setRunTarget(event.target.value as SessionTarget)}
                  className="rounded-xl border border-slate-200 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                >
                  <option value="twin">运行于分身</option>
                  <option value="desktop">运行于主桌面</option>
                </select>
              </label>
            )}
            {(['twin', 'desktop'] as const).map((target) => {
              const activeId = activeRunIds[target]
              if (!activeId) return null
              const active = runs.find((run) => run.id === activeId)
              const pauseState = active?.pause_state
              const session = SESSION_LABELS[target]
              return (
                <div key={target} className="flex items-center gap-1.5">
                  {active && pauseState && (
                    <button
                      type="button"
                      disabled={pauseBusy[target]}
                      onClick={() => void toggleRunPause(target, active)}
                      className="flex items-center gap-1.5 rounded-xl border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100 disabled:opacity-50 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200"
                    >
                      {pauseState === 'running' ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                      {pauseState === 'pausing' ? `${session}正在暂停 · 取消` : `${pauseState === 'paused' ? '继续' : '暂停'}${session}任务`}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => api.stopRun(target).then((r) => showToast(r.message, !r.ok)).catch((err) => showToast(err.message, true))}
                    className="flex items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-1.5 text-xs font-semibold text-white shadow-sm hover:bg-rose-600"
                  >
                    <Square className="h-3 w-3 fill-current" />
                    停止{session}任务
                  </button>
                </div>
              )
            })}
            <button
              onClick={() => setDark((v) => !v)}
              title={dark ? '切换明亮浅色主题' : '切换柔和深色主题'}
              aria-label={dark ? '切换明亮浅色主题' : '切换柔和深色主题'}
              className="flex h-9 w-9 items-center justify-center rounded-xl border border-slate-200/80 bg-white text-slate-600 shadow-sm transition-colors hover:border-indigo-300 hover:text-indigo-600 dark:border-slate-700 dark:bg-slate-800 dark:text-amber-300"
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <form action="/logout" method="post">
              <button
                type="submit"
                aria-label="退出登录"
                title="退出登录"
                className="flex h-9 items-center gap-1.5 rounded-xl border border-slate-200/80 bg-white px-3 text-xs font-semibold text-slate-600 shadow-sm transition-colors hover:border-rose-300 hover:text-rose-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:text-white"
              >
                <LogOut className="h-4 w-4" />
                <span className="hidden sm:inline">退出登录</span>
              </button>
            </form>
          </div>
        </header>

        <main
          className={`mx-auto w-full flex-1 p-4 pb-28 md:p-6 md:pb-8 ${
            tab === 'flows' ? 'max-w-[1520px]' : 'max-w-5xl'
          }`}
        >
          {tab === 'dashboard' && (
            <DashboardPage
              flows={flows}
              runs={runs}
              activeRunId={activeRunId}
              runTarget={runTarget}
              liveLogs={activeRunId ? logsByRun[activeRunId] ?? [] : []}
              twin={twin}
              onRefresh={refreshRuns}
              onGoFlows={(fid) => {
                setFocusFlowId(fid)
                navigate('flows')
              }}
              onGoTwin={() => navigate('twin')}
              onToast={showToast}
            />
          )}
          {tab === 'flows' && (
            <FlowsPage
              flows={flows}
              initialFlowId={focusFlowId}
              catalog={catalog}
              runTarget={runTarget}
              activeRunId={activeRunId}
              onFlowsChanged={refreshFlows}
              onReorderFlows={handleReorderFlows}
              onRunStarted={() => {
                refreshRuns()
                navigate('dashboard')
              }}
              onToast={showToast}
            />
          )}
          {twinPageOpened && (
            <div hidden={tab !== 'twin'}>
              <TwinPage twin={twin} desktop={desktop} onRefreshTwin={refreshTwin} onToast={showToast} />
            </div>
          )}
          {tab === 'tools' && (
            <ToolsPage
              tools={tools}
              toolProgress={toolProgress}
              twin={twin}
              onRefreshAll={refreshAll}
              onToast={showToast}
            />
          )}
        </main>
      </div>

      {/* Floating Glass Mobile Bottom Nav */}
      <div className="pointer-events-none fixed inset-x-0 bottom-0 z-40 px-3 pb-safe pt-2 md:hidden">
        <nav className="pointer-events-auto mx-auto grid max-w-md grid-cols-4 gap-1 rounded-3xl border border-slate-200/90 bg-white/90 p-1.5 shadow-float backdrop-blur-xl dark:border-slate-700/80 dark:bg-slate-900/90">
          {navItems.map((item) => {
            const active = tab === item.id
            return (
              <button
                key={item.id}
                onClick={() => navigate(item.id)}
                className={`relative flex flex-col items-center gap-0.5 rounded-2xl py-2 text-[11px] font-semibold transition-all ${
                  active
                    ? 'bg-indigo-600 text-white shadow-sm'
                    : 'text-slate-500 hover:text-slate-800 dark:text-slate-400'
                }`}
              >
                {item.icon}
                <span>{item.label}</span>
                {item.badge && (
                  <span className="absolute right-3 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-amber-400 px-1 text-[9px] font-bold text-slate-950">
                    {item.badge}
                  </span>
                )}
              </button>
            )
          })}
        </nav>
      </div>

      {/* Toast */}
      {toast && (
        <div
          className={`animate-fade-up fixed left-1/2 top-16 z-50 -translate-x-1/2 rounded-2xl border px-4 py-2.5 text-xs font-semibold shadow-float ${
            toast.isErr
              ? 'border-rose-200 bg-rose-600 text-white'
              : 'border-slate-200 bg-slate-900 text-white dark:border-slate-700 dark:bg-white dark:text-slate-900'
          }`}
        >
          {toast.msg}
        </div>
      )}
    </div>
  )
}
