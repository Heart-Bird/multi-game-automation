import React, { useState } from 'react'
import {
  closestCenter,
  defaultDropAnimationSideEffects,
  DndContext,
  DragEndEvent,
  DragOverlay,
  DragStartEvent,
  DropAnimation,
  KeyboardSensor,
  MouseSensor,
  TouchSensor,
  useSensor,
  useSensors,
} from '@dnd-kit/core'
import {
  arrayMove,
  rectSortingStrategy,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { GripVertical, Layers, Plus } from 'lucide-react'
import type { FlowDoc } from '../types'

interface Props {
  flows: FlowDoc[]
  selectedId?: string
  onSelect: (id: string) => void
  onReorder: (ids: string[]) => void
  onCreateBlank: () => void
  onCreateTemplate: () => void
}

const dropAnimation: DropAnimation = {
  duration: 180,
  easing: 'cubic-bezier(0.2, 0, 0, 1)',
  sideEffects: defaultDropAnimationSideEffects({
    styles: {
      active: { opacity: '0.25' },
    },
  }),
}

const FlowChipView: React.FC<{
  flow: FlowDoc
  selected: boolean
  canDrag: boolean
  isOverlay?: boolean
  handleProps?: Record<string, any>
  onSelect?: () => void
  onKeyMove?: (dir: -1 | 1) => void
}> = ({ flow, selected, canDrag, isOverlay = false, handleProps, onSelect, onKeyMove }) => (
  <div
    className={`group inline-flex items-stretch rounded-2xl border text-xs font-semibold transition-colors duration-150 ${
      isOverlay
        ? 'border-indigo-400 bg-indigo-600 text-white shadow-float ring-2 ring-indigo-500/30'
        : selected
          ? 'border-indigo-500 bg-indigo-600 text-white shadow-md shadow-indigo-500/20'
          : 'border-slate-200/90 bg-white text-slate-700 shadow-sm hover:border-indigo-300 hover:text-indigo-600 dark:border-slate-700/80 dark:bg-slate-900 dark:text-slate-200 dark:hover:border-indigo-500/60'
    }`}
  >
    {canDrag && (
      <button
        type="button"
        aria-label={`拖动调整「${flow.name}」顺序`}
        title="拖动排序"
        {...handleProps}
        onKeyDown={(e) => {
          if (e.key === 'ArrowLeft') {
            e.preventDefault()
            onKeyMove?.(-1)
          } else if (e.key === 'ArrowRight') {
            e.preventDefault()
            onKeyMove?.(1)
          }
        }}
        className={`flex touch-none cursor-grab select-none items-center rounded-l-2xl pl-2.5 pr-1 active:cursor-grabbing ${
          selected || isOverlay
            ? 'text-indigo-200 hover:text-white'
            : 'text-slate-300 hover:text-indigo-500 dark:text-slate-600 dark:hover:text-indigo-300'
        }`}
      >
        <GripVertical className="h-3.5 w-3.5" />
      </button>
    )}
    <button
      type="button"
      aria-pressed={selected}
      onClick={onSelect}
      className={`flex items-center gap-1.5 rounded-2xl py-2 pr-3.5 ${canDrag ? 'pl-1' : 'pl-3.5'}`}
    >
      <span className="max-w-[14rem] truncate">{flow.name}</span>
      <span
        className={`rounded-full px-1.5 py-0.5 text-[10px] font-medium ${
          selected || isOverlay
            ? 'bg-white/20 text-white'
            : 'bg-slate-100 text-slate-400 dark:bg-slate-800 dark:text-slate-400'
        }`}
      >
        {flow.steps.length}
      </span>
    </button>
  </div>
)

const SortableFlowChip: React.FC<{
  flow: FlowDoc
  selected: boolean
  canDrag: boolean
  onSelect: () => void
  onKeyMove: (dir: -1 | 1) => void
}> = ({ flow, selected, canDrag, onSelect, onKeyMove }) => {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: flow.id,
    disabled: !canDrag,
  })
  const style: React.CSSProperties = {
    transform: CSS.Translate.toString(transform),
    transition,
  }
  return (
    <div ref={setNodeRef} style={style} className={isDragging ? 'opacity-25' : ''}>
      <FlowChipView
        flow={flow}
        selected={selected}
        canDrag={canDrag}
        handleProps={{ ...attributes, ...listeners }}
        onSelect={onSelect}
        onKeyMove={onKeyMove}
      />
    </div>
  )
}

export const FlowSelector: React.FC<Props> = ({
  flows,
  selectedId,
  onSelect,
  onReorder,
  onCreateBlank,
  onCreateTemplate,
}) => {
  const [activeId, setActiveId] = useState<string | null>(null)
  const canDrag = flows.length > 1

  const sensors = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 5 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 120, tolerance: 8 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  )

  const handleDragStart = (event: DragStartEvent) => {
    setActiveId(String(event.active.id))
  }

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event
    setActiveId(null)
    if (!over || active.id === over.id) return
    const oldIndex = flows.findIndex((f) => f.id === active.id)
    const newIndex = flows.findIndex((f) => f.id === over.id)
    if (oldIndex < 0 || newIndex < 0) return
    onReorder(arrayMove(flows, oldIndex, newIndex).map((f) => f.id))
  }

  const moveByOffset = (index: number, dir: -1 | 1) => {
    const target = index + dir
    if (target < 0 || target >= flows.length) return
    onReorder(arrayMove(flows, index, target).map((f) => f.id))
  }

  const activeFlow = activeId ? flows.find((f) => f.id === activeId) || null : null

  return (
    <div className="rounded-3xl border border-slate-200/80 bg-white/85 p-3.5 shadow-card backdrop-blur-sm dark:border-slate-800 dark:bg-slate-900/85 sm:p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-xs font-bold text-slate-800 dark:text-slate-100">我的流程</span>
          {canDrag && <span className="text-[11px] text-slate-400">可拖动排序</span>}
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onCreateBlank}
            className="flex items-center gap-1 rounded-xl bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition-colors hover:bg-indigo-500 active:scale-95"
          >
            <Plus className="h-3.5 w-3.5" />
            新建流程
          </button>
          <button
            type="button"
            onClick={onCreateTemplate}
            className="flex items-center gap-1 rounded-xl border border-indigo-200 bg-indigo-50/70 px-3 py-1.5 text-xs font-semibold text-indigo-600 transition-colors hover:bg-indigo-100 dark:border-indigo-500/40 dark:bg-indigo-950/30 dark:text-indigo-300"
          >
            <Layers className="h-3.5 w-3.5" />
            双游模板
          </button>
        </div>
      </div>

      {flows.length > 0 && (
        <div className="mt-3">
          <DndContext
            sensors={sensors}
            collisionDetection={closestCenter}
            onDragStart={handleDragStart}
            onDragEnd={handleDragEnd}
            onDragCancel={() => setActiveId(null)}
          >
            <SortableContext items={flows.map((f) => f.id)} strategy={rectSortingStrategy}>
              <div role="group" aria-label="流程列表" className="flex flex-wrap items-center gap-2">
                {flows.map((flow, idx) => (
                  <SortableFlowChip
                    key={flow.id}
                    flow={flow}
                    selected={selectedId === flow.id}
                    canDrag={canDrag}
                    onSelect={() => onSelect(flow.id)}
                    onKeyMove={(dir) => moveByOffset(idx, dir)}
                  />
                ))}
              </div>
            </SortableContext>
            <DragOverlay dropAnimation={dropAnimation}>
              {activeFlow ? (
                <FlowChipView flow={activeFlow} selected={selectedId === activeFlow.id} canDrag={canDrag} isOverlay />
              ) : null}
            </DragOverlay>
          </DndContext>
        </div>
      )}
    </div>
  )
}
