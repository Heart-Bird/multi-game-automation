import React from 'react'
import { useSortable } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { Copy, GripVertical, Play, Plus, SlidersHorizontal, Trash2 } from 'lucide-react'
import type { FlowStep, NodeTemplate } from '../types'

export function summarizeStepOverrides(step: FlowStep, template: NodeTemplate | null): string[] {
  const tags: string[] = []
  const ov = step.config_overrides || {}
  const keys = Object.keys(ov)
  if (!keys.length) return tags

  if (step.task === 'HomeMillTask') {
    const merged = { ...(template?.saved_config || {}), ...ov }
    const enabledProds = Object.entries(merged)
      .filter(([k, v]) => k.startsWith('生产·') && v === true)
      .map(([k]) => k.replace('生产·', ''))
    if (enabledProds.length) {
      tags.push(`磨粉：${enabledProds.slice(0, 3).join('/')}${enabledProds.length > 3 ? ` 等${enabledProds.length}种` : ''}`)
    }
    if (merged['循环执行']) tags.push('循环磨完')
    return tags
  }

  for (const [k, v] of Object.entries(ov).slice(0, 3)) {
    const field = template?.fields?.find((item) => item.key === k)
    // Config keys must stay unchanged for the task runner; only localize the card label.
    const label = field?.label || (k === 'Claim Daily Rewards' ? '旧版日常奖励总开关（已弃用）' : k)
    if (typeof v === 'boolean') tags.push(`${label}: ${v ? '开' : '关'}`)
    else if (Array.isArray(v)) tags.push(`${label}: ${v.length}项`)
    else if (typeof v === 'string' && field?.option_labels?.[v])
      tags.push(`${label}: ${field.option_labels[v]}`)
    else tags.push(`${label}: ${String(v)}`)
  }
  if (keys.length > 3) tags.push(`另有 ${keys.length - 3} 项`)
  return tags
}

export const FlowConnector: React.FC<{
  onInsert?: () => void
  accent?: 'indigo' | 'amber'
  dimmed?: boolean
}> = ({ onInsert, accent = 'indigo', dimmed = false }) => {
  const lineGradient =
    accent === 'amber'
      ? 'from-amber-300/80 via-orange-300/80 to-amber-300/80 dark:from-amber-600/50 dark:to-amber-600/50'
      : 'from-indigo-300/90 via-sky-300/90 to-indigo-300/90 dark:from-indigo-500/50 dark:via-sky-500/50 dark:to-indigo-500/50'
  const dotColor = accent === 'amber' ? 'bg-amber-500' : 'bg-indigo-500'

  return (
    <div
      className={`group/conn relative flex h-8 items-center justify-center transition-opacity duration-150 ${
        dimmed ? 'pointer-events-none opacity-20' : ''
      }`}
    >
      <div className={`relative h-full w-[2px] overflow-hidden rounded-full bg-gradient-to-b ${lineGradient}`}>
        {!dimmed && <span className={`flow-energy-dot absolute -left-[1px] top-0 h-2.5 w-1 rounded-full ${dotColor}`} />}
      </div>
      {onInsert && !dimmed && (
        <button
          type="button"
          onClick={onInsert}
          title="在此处插入步骤"
          className="absolute flex h-6 w-6 items-center justify-center rounded-full border border-indigo-200 bg-white text-indigo-500 shadow-sm transition-colors duration-150 hover:border-indigo-500 hover:bg-indigo-600 hover:text-white active:scale-95 dark:border-slate-700 dark:bg-slate-900 dark:text-indigo-300 dark:hover:bg-indigo-500 dark:hover:text-white md:opacity-75 md:group-hover/conn:opacity-100"
        >
          <Plus className="h-3.5 w-3.5" />
        </button>
      )}
    </div>
  )
}

interface CardContentProps {
  step: FlowStep
  index: number
  phase: 'steps' | 'finally'
  template: NodeTemplate | null
  selected: boolean
  isOverlay?: boolean
  disableRun?: boolean
  dragHandleProps?: Record<string, any>
  onSelect?: () => void
  onRunSingle?: () => void
  onToggleEnabled?: () => void
  onDuplicate?: () => void
  onRemove?: () => void
}

export const FlowNodeCardView: React.FC<CardContentProps> = ({
  step,
  index,
  phase,
  template,
  selected,
  isOverlay = false,
  disableRun = false,
  dragHandleProps,
  onSelect,
  onRunSingle,
  onToggleEnabled,
  onDuplicate,
  onRemove,
}) => {
  const tags = summarizeStepOverrides(step, template)
  const isNte = step.tool === 'ok-nte'
  const isAp = step.tool === 'ok-ap'
  const isSpa = step.tool === 'ok-spa'
  const isPetit = step.tool === 'maa-petit'

  const stripe = isNte
    ? 'from-indigo-500 to-violet-500'
    : isAp
      ? 'from-sky-500 to-cyan-500'
      : isSpa
        ? 'from-amber-500 to-orange-500'
        : isPetit
          ? 'from-emerald-500 to-teal-500'
          : 'from-slate-400 to-slate-500'

  const toolPill = isNte
    ? 'bg-indigo-50 text-indigo-700 border-indigo-200/80 dark:bg-indigo-500/20 dark:text-indigo-200 dark:border-indigo-500/30'
    : isAp
      ? 'bg-sky-50 text-sky-700 border-sky-200/80 dark:bg-sky-500/20 dark:text-sky-200 dark:border-sky-500/30'
      : isSpa
        ? 'bg-amber-50 text-amber-700 border-amber-200/80 dark:bg-amber-500/20 dark:text-amber-200 dark:border-amber-500/30'
        : isPetit
          ? 'bg-emerald-50 text-emerald-700 border-emerald-200/80 dark:bg-emerald-500/20 dark:text-emerald-200 dark:border-emerald-500/30'
          : 'bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700'

  const desc = template?.description && template.description !== template.title ? template.description : ''

  return (
    <div
      className={`group relative overflow-hidden rounded-2xl border bg-white/95 backdrop-blur-sm transition-[border-color,box-shadow,opacity] duration-150 dark:bg-slate-900/95 ${
        isOverlay
          ? 'border-indigo-400 shadow-float ring-2 ring-indigo-500/30'
          : selected
            ? 'border-indigo-400 shadow-card-hover ring-2 ring-indigo-500/20 dark:border-indigo-400'
            : 'border-slate-200/90 shadow-card hover:border-indigo-300/80 hover:shadow-card-hover dark:border-slate-800 dark:hover:border-indigo-500/50'
      } ${!step.enabled && !isOverlay ? 'opacity-55' : ''}`}
    >
      {/* Left gradient accent bar */}
      <div className={`absolute inset-y-0 left-0 w-1.5 bg-gradient-to-b ${stripe}`} />

      <div className="flex items-center gap-2.5 py-3 pl-3.5 pr-3">
        {/* Touch-friendly drag handle */}
        <button
          type="button"
          {...dragHandleProps}
          title="拖动排序"
          className="flex h-10 w-8 shrink-0 touch-none cursor-grab flex-col items-center justify-center rounded-xl text-slate-400 transition-colors hover:bg-slate-100 hover:text-indigo-600 active:cursor-grabbing dark:hover:bg-slate-800 dark:hover:text-indigo-300"
        >
          <GripVertical className="h-4 w-4" />
          <span className="font-mono text-[9px] font-bold leading-none text-slate-400">{index + 1}</span>
        </button>

        {/* Main clickable info */}
        <button type="button" onClick={onSelect} className="min-w-0 flex-1 text-left">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className={`rounded-md border px-1.5 py-0.5 text-[10px] font-semibold ${toolPill}`}>
              {isNte ? '异环' : isAp ? '蓝原' : isSpa ? '白银' : isPetit ? '星布' : '通用'}
            </span>
            <span className="text-sm font-bold text-slate-800 dark:text-slate-100">
              {template?.title || step.title || step.task}
            </span>
            {step.on_error === 'stop' && phase === 'steps' && (
              <span className="rounded-full bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-rose-600 dark:bg-rose-500/20 dark:text-rose-300">
                失败中止
              </span>
            )}
            {step.retry > 0 && (
              <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-700 dark:bg-amber-500/20 dark:text-amber-300">
                重试 {step.retry}次
              </span>
            )}
          </div>

          {(tags.length > 0 || desc) && (
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
              {tags.length > 0 ? (
                tags.map((t, i) => (
                  <span
                    key={i}
                    className="rounded-lg border border-indigo-200/70 bg-indigo-50/70 px-2 py-0.5 text-[11px] font-medium text-indigo-700 dark:border-indigo-500/30 dark:bg-indigo-950/50 dark:text-indigo-200"
                  >
                    {t}
                  </span>
                ))
              ) : (
                <span className="truncate text-xs text-slate-400">{desc}</span>
              )}
            </div>
          )}
        </button>

        {/* Actions */}
        {!isOverlay && (
          <div className="flex shrink-0 flex-col items-end gap-2">
            <button
              type="button"
              onClick={onToggleEnabled}
              title={step.enabled ? '点击禁用此步' : '点击启用此步'}
              className={`relative inline-flex h-5 w-9 items-center rounded-full transition-colors ${
                step.enabled ? 'bg-indigo-600' : 'bg-slate-300 dark:bg-slate-700'
              }`}
            >
              <span
                className={`inline-block h-3.5 w-3.5 transform rounded-full bg-white shadow transition-transform ${
                  step.enabled ? 'translate-x-5' : 'translate-x-0.5'
                }`}
              />
            </button>
            <div className="flex items-center gap-1">
              {onRunSingle && (
                <button
                  type="button"
                  disabled={disableRun}
                  onClick={onRunSingle}
                  className="rounded-lg bg-emerald-50 p-1.5 text-emerald-600 transition-colors hover:bg-emerald-600 hover:text-white disabled:opacity-40 dark:bg-emerald-500/15 dark:text-emerald-300 dark:hover:bg-emerald-500 dark:hover:text-white"
                  title="试跑这一步"
                  aria-label="试跑这一步"
                >
                  <Play className="h-3.5 w-3.5 fill-current" />
                </button>
              )}
              <button
                type="button"
                onClick={onSelect}
                className="rounded-lg bg-slate-100 p-1.5 text-slate-500 transition-colors hover:bg-indigo-600 hover:text-white dark:bg-slate-800 dark:text-slate-300"
                title="编辑配置"
              >
                <SlidersHorizontal className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={onDuplicate}
                className="hidden rounded-lg bg-slate-100 p-1.5 text-slate-500 transition-colors hover:bg-sky-500 hover:text-white dark:bg-slate-800 dark:text-slate-300 sm:inline-flex"
                title="复制此步骤"
              >
                <Copy className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={onRemove}
                className="rounded-lg bg-slate-100 p-1.5 text-slate-400 transition-colors hover:bg-rose-500 hover:text-white dark:bg-slate-800 dark:text-slate-400"
                title="移除步骤"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

interface SortableProps {
  step: FlowStep
  index: number
  phase: 'steps' | 'finally'
  template: NodeTemplate | null
  selected: boolean
  disableRun?: boolean
  isAnyDragging: boolean
  onSelect: () => void
  onRunSingle: () => void
  onToggleEnabled: () => void
  onDuplicate: () => void
  onRemove: () => void
  onInsertAfter: () => void
}

export const SortableFlowNode: React.FC<SortableProps> = ({
  isAnyDragging,
  onInsertAfter,
  ...cardProps
}) => {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: cardProps.step.id,
    data: { phase: cardProps.phase },
  })

  const style: React.CSSProperties = {
    transform: CSS.Translate.toString(transform),
    transition,
  }

  return (
    <div ref={setNodeRef} style={style}>
      <div className={isDragging ? 'opacity-25' : ''}>
        <FlowNodeCardView
          {...cardProps}
          dragHandleProps={{ ...attributes, ...listeners }}
        />
      </div>
      <FlowConnector
        accent={cardProps.phase === 'finally' ? 'amber' : 'indigo'}
        dimmed={isAnyDragging}
        onInsert={onInsertAfter}
      />
    </div>
  )
}
