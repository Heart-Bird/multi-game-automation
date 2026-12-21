import React, { useMemo, useState } from 'react'
import { Play, Plus, Search, Sparkles } from 'lucide-react'
import type { CatalogResponse, NodeTemplate } from '../types'

interface Props {
  catalog: CatalogResponse | null
  compact?: boolean
  selectedNodeId?: string | null
  disableRun?: boolean
  onAdd: (node: NodeTemplate) => void
  onInspect?: (node: NodeTemplate) => void
  onQuickRun?: (node: NodeTemplate) => void
}

const CAT_LABELS: Record<string, string> = {
  lifecycle: '启停控制',
  daily: '日常任务',
  onetime: '玩法任务',
  custom: '扩展功能',
  trigger: '辅助触发',
  system: '通知与控制',
  debug: '调试',
}

const CAT_ORDER = ['lifecycle', 'daily', 'onetime', 'custom', 'trigger', 'system', 'debug']

export const NodeLibraryContent: React.FC<Props> = ({
  catalog,
  compact = false,
  selectedNodeId = null,
  disableRun = false,
  onAdd,
  onInspect,
  onQuickRun,
}) => {
  const [toolTab, setToolTab] = useState<string>('all')
  const [query, setQuery] = useState('')

  const grouped = useMemo(() => {
    if (!catalog) return []
    const q = query.trim().toLowerCase()
    const filtered = catalog.nodes.filter((n) => {
      if (n.category === 'debug' && !q) return false
      if (toolTab !== 'all' && n.tool_id !== toolTab) return false
      if (!q) return true
      return (
        n.title.toLowerCase().includes(q) ||
        n.task_key.toLowerCase().includes(q) ||
        n.description.toLowerCase().includes(q)
      )
    })

    const map = new Map<string, NodeTemplate[]>()
    for (const n of filtered) {
      const arr = map.get(n.category) || []
      arr.push(n)
      map.set(n.category, arr)
    }

    return CAT_ORDER.filter((c) => map.has(c)).map((c) => ({
      category: c,
      label: CAT_LABELS[c] || c,
      items: map.get(c)!,
    }))
  }, [catalog, toolTab, query])

  return (
    <div className="flex h-full flex-col">
      {/* Search + wrapped filter pills */}
      <div className="space-y-2.5 border-b border-slate-200/80 p-3.5 dark:border-slate-800">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索任务..."
            className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2 pl-9 pr-3 text-xs text-slate-800 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          />
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setToolTab('all')}
            className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold transition-colors ${
              toolTab === 'all'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300'
            }`}
          >
            全部
          </button>
          {catalog?.tools.map((t) => (
            <button
              type="button"
              key={t.id}
              onClick={() => setToolTab(t.id)}
              className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold transition-colors ${
                toolTab === t.id
                  ? t.id === 'ok-ap'
                    ? 'bg-sky-500 text-white shadow-sm'
                    : t.id === 'ok-spa'
                      ? 'bg-amber-500 text-white shadow-sm'
                      : t.id === 'maa-petit'
                        ? 'bg-emerald-500 text-white shadow-sm'
                        : 'bg-indigo-600 text-white shadow-sm'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300'
              }`}
            >
              {t.short_name}
            </button>
          ))}
        </div>
      </div>

      {/* Grouped list */}
      <div className="flex-1 space-y-4 overflow-y-auto p-3.5 pb-safe">
        {grouped.length === 0 ? (
          <div className="py-10 text-center text-xs text-slate-400">没有匹配的任务</div>
        ) : (
          grouped.map((g) => (
            <div key={g.category} className="space-y-1.5">
              <div className="flex items-center gap-1.5 px-1 text-[11px] font-semibold text-slate-400">
                <Sparkles className="h-3 w-3 text-indigo-400" />
                <span>{g.label}</span>
              </div>
              <div className={compact ? 'space-y-1.5' : 'grid grid-cols-1 gap-2 sm:grid-cols-2'}>
                {g.items.map((node) => {
                  const badge =
                    node.tool_id === 'ok-nte'
                      ? 'bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-500/20 dark:text-indigo-200 dark:border-indigo-500/30'
                      : node.tool_id === 'ok-ap'
                        ? 'bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-500/20 dark:text-sky-200 dark:border-sky-500/30'
                        : node.tool_id === 'ok-spa'
                          ? 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/20 dark:text-amber-200 dark:border-amber-500/30'
                          : node.tool_id === 'maa-petit'
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/20 dark:text-emerald-200 dark:border-emerald-500/30'
                            : 'bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700'
                  const desc = node.description && node.description !== node.title ? node.description : ''
                  const isSelected = selectedNodeId === node.id
                  return (
                    <div
                      key={node.id}
                      className={`group flex w-full items-center justify-between gap-2 rounded-xl border bg-white p-2.5 shadow-sm transition-colors dark:bg-slate-900/90 ${
                        isSelected
                          ? 'border-indigo-400 ring-2 ring-indigo-500/20 dark:border-indigo-400'
                          : 'border-slate-200/80 hover:border-indigo-300 dark:border-slate-800 dark:hover:border-indigo-500/60'
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => onInspect?.(node)}
                        disabled={!onInspect}
                        title={onInspect ? '点击配置参数或试跑' : undefined}
                        className={`min-w-0 flex-1 text-left ${onInspect ? 'cursor-pointer' : 'cursor-default'}`}
                      >
                        <div className="flex items-center gap-1.5">
                          <span className={`shrink-0 rounded-md border px-1.5 py-0.5 text-[10px] font-semibold ${badge}`}>
                            {node.tool_id === 'ok-nte'
                              ? '异环'
                              : node.tool_id === 'ok-ap'
                                ? '蓝原'
                                : node.tool_id === 'ok-spa'
                                  ? '白银'
                                  : node.tool_id === 'maa-petit'
                                    ? '星布'
                                    : '通用'}
                          </span>
                          <span className="truncate text-xs font-semibold text-slate-800 dark:text-slate-100">
                            {node.title}
                          </span>
                        </div>
                        {desc && <div className="mt-0.5 truncate text-[11px] text-slate-400">{desc}</div>}
                      </button>

                      <div className="flex shrink-0 items-center gap-1.5">
                        {onQuickRun && (
                          <button
                            type="button"
                            disabled={disableRun}
                            onClick={() => onQuickRun(node)}
                            title="直接试跑此任务"
                            aria-label={`直接试跑 ${node.title}`}
                            className="flex h-8 w-8 items-center justify-center rounded-lg border border-emerald-200 bg-emerald-50 text-emerald-600 transition-colors hover:bg-emerald-600 hover:text-white active:scale-95 disabled:opacity-40 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-300 dark:hover:bg-emerald-500 dark:hover:text-white"
                          >
                            <Play className="h-3.5 w-3.5 fill-current" />
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => onAdd(node)}
                          title="添加到当前流程"
                          aria-label={`添加 ${node.title} 到流程`}
                          className="flex h-8 w-8 items-center justify-center rounded-lg border border-indigo-200 bg-indigo-50 text-indigo-600 transition-colors hover:bg-indigo-600 hover:text-white active:scale-95 dark:border-indigo-500/30 dark:bg-indigo-500/15 dark:text-indigo-300 dark:hover:bg-indigo-500 dark:hover:text-white"
                        >
                          <Plus className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  )
}
