import React from 'react'
import { X } from 'lucide-react'
import type { CatalogResponse, NodeTemplate } from '../types'
import { NodeLibraryContent } from './NodeLibraryContent'

interface Props {
  open: boolean
  targetLabel: string
  catalog: CatalogResponse | null
  disableRun?: boolean
  onClose: () => void
  onAdd: (node: NodeTemplate) => void
  onInspect?: (node: NodeTemplate) => void
  onQuickRun?: (node: NodeTemplate) => void
}

export const NodeLibraryModal: React.FC<Props> = ({
  open,
  targetLabel,
  catalog,
  disableRun = false,
  onClose,
  onAdd,
  onInspect,
  onQuickRun,
}) => {
  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/45 backdrop-blur-sm md:items-center md:p-4">
      <div className="animate-fade-up flex h-[84vh] w-full max-w-2xl flex-col overflow-hidden rounded-t-3xl border border-slate-200/80 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-950 md:rounded-3xl">
        <div className="flex items-center justify-between border-b border-slate-200/80 px-5 py-3.5 dark:border-slate-800">
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white">插入步骤 · {targetLabel}</h3>
            <p className="text-[11px] text-slate-400">点右侧 + 插入到该位置，点卡片或 ▶ 可直接试跑</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-100 text-slate-500 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="min-h-0 flex-1">
          <NodeLibraryContent
            catalog={catalog}
            disableRun={disableRun}
            onAdd={(n) => onAdd(n)}
            onInspect={
              onInspect
                ? (n) => {
                    onClose()
                    onInspect(n)
                  }
                : undefined
            }
            onQuickRun={
              onQuickRun
                ? (n) => {
                    onClose()
                    onQuickRun(n)
                  }
                : undefined
            }
          />
        </div>
      </div>
    </div>
  )
}
