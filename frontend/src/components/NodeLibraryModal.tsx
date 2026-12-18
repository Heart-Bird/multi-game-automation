import React from 'react'
import { X } from 'lucide-react'
import type { CatalogResponse, NodeTemplate } from '../types'
import { NodeLibraryContent } from './NodeLibraryContent'

interface Props {
  open: boolean
  targetLabel: string
  catalog: CatalogResponse | null
  onClose: () => void
  onPick: (node: NodeTemplate) => void
}

export const NodeLibraryModal: React.FC<Props> = ({ open, targetLabel, catalog, onClose, onPick }) => {
  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/45 backdrop-blur-sm md:items-center md:p-4">
      <div className="animate-fade-up flex h-[84vh] w-full max-w-2xl flex-col overflow-hidden rounded-t-3xl border border-slate-200/80 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-950 md:rounded-3xl">
        <div className="flex items-center justify-between border-b border-slate-200/80 px-5 py-3.5 dark:border-slate-800">
          <h3 className="text-base font-bold text-slate-900 dark:text-white">添加节点 · {targetLabel}</h3>
          <button
            onClick={onClose}
            className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-100 text-slate-500 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="min-h-0 flex-1">
          <NodeLibraryContent catalog={catalog} onPick={(n) => onPick(n)} />
        </div>
      </div>
    </div>
  )
}
