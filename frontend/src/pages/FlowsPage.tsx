import React, { useEffect, useMemo, useState } from 'react'
import {
  closestCenter,
  defaultDropAnimationSideEffects,
  DndContext,
  DragEndEvent,
  DragOverEvent,
  DragOverlay,
  DragStartEvent,
  DropAnimation,
  KeyboardSensor,
  MouseSensor,
  TouchSensor,
  useDroppable,
  useSensor,
  useSensors,
} from '@dnd-kit/core'
import { arrayMove, SortableContext, sortableKeyboardCoordinates, verticalListSortingStrategy } from '@dnd-kit/sortable'
import {
  Copy,
  Flag,
  ListChecks,
  Play,
  Plus,
  Rocket,
  Save,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react'
import { api } from '../api'
import { SESSION_LABELS } from '../types'
import type { SessionTarget } from '../types'
import { FlowSelector } from '../components/FlowSelector'
import { NodeConfigPanel } from '../components/NodeConfigPanel'
import { NodeLibraryContent } from '../components/NodeLibraryContent'
import { NodeLibraryModal } from '../components/NodeLibraryModal'
import { FlowNodeCardView, SortableFlowNode } from '../components/SortableFlowNode'
import type { CatalogResponse, FlowDoc, FlowStep, NodeTemplate } from '../types'

type MobileStudioTab = 'canvas' | 'library'

const nodeDropAnimation: DropAnimation = {
  duration: 180,
  easing: 'cubic-bezier(0.2, 0, 0, 1)',
  sideEffects: defaultDropAnimationSideEffects({
    styles: {
      active: { opacity: '0.25' },
    },
  }),
}

interface Props {
  flows: FlowDoc[]
  initialFlowId: string | null
  catalog: CatalogResponse | null
  activeRunId: string | null
  runTarget: SessionTarget
  onFlowsChanged: () => Promise<void>
  onReorderFlows: (ids: string[]) => void
  onRunStarted: () => void
  onToast: (msg: string, isErr?: boolean) => void
}

const DroppableZone: React.FC<{ id: string; children: React.ReactNode; className?: string }> = ({
  id,
  children,
  className,
}) => {
  const { setNodeRef, isOver } = useDroppable({ id })
  return (
    <div
      ref={setNodeRef}
      className={`${className || ''} transition-colors ${
        isOver ? 'ring-2 ring-indigo-400/60 bg-indigo-50/40 dark:bg-indigo-950/20' : ''
      }`}
    >
      {children}
    </div>
  )
}

function buildStepFromTemplate(node: NodeTemplate, phase: 'steps' | 'finally' = 'steps'): FlowStep {
  return {
    id: `n_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 5)}`,
    tool: node.tool_id,
    task: node.task_key,
    title: node.title,
    enabled: true,
    on_error:
      phase === 'steps' && node.category === 'lifecycle' && node.task_key.endsWith('.start') ? 'stop' : 'continue',
    retry: 0,
    timeout_sec: node.default_timeout_sec,
    config_overrides: {},
  }
}

export const FlowsPage: React.FC<Props> = ({
  flows,
  initialFlowId,
  catalog,
  activeRunId,
  runTarget,
  onFlowsChanged,
  onReorderFlows,
  onRunStarted,
  onToast,
}) => {
  const [selectedId, setSelectedId] = useState<string | null>(initialFlowId)
  const [editedFlow, setEditedFlow] = useState<FlowDoc | null>(null)
  const [saving, setSaving] = useState(false)

  // Modal state for inline "+" insertion between two steps
  const [insertTarget, setInsertTarget] = useState<{ phase: 'steps' | 'finally'; index: number | null } | null>(null)
  const [selectedStepId, setSelectedStepId] = useState<string | null>(null)
  // Standalone preview step opened from task library (configure & run without mutating current flow)
  const [standaloneStep, setStandaloneStep] = useState<FlowStep | null>(null)
  const [configModalOpen, setConfigModalOpen] = useState(false)
  const [mobileTab, setMobileTab] = useState<MobileStudioTab>('canvas')
  const [activeDragId, setActiveDragId] = useState<string | null>(null)

  const sensors = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 5 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 120, tolerance: 8 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  )

  const nodeMap = useMemo(() => {
    const m = new Map<string, NodeTemplate>()
    for (const n of catalog?.nodes || []) {
      m.set(`${n.tool_id}:${n.task_key}`, n)
      m.set(n.task_key, n)
    }
    return m
  }, [catalog])

  useEffect(() => {
    if (initialFlowId && flows.some((f) => f.id === initialFlowId)) {
      setSelectedId(initialFlowId)
      setEditedFlow(null)
    }
  }, [initialFlowId, flows])

  const selectedFlow = flows.find((flow) => flow.id === selectedId) ?? flows[0] ?? null
  const draft = editedFlow ?? selectedFlow
  const isNew = draft?.id === ''
  const dirty = editedFlow !== null
  const canSave = !!draft?.name.trim() && (draft.steps.length > 0 || draft.finally.length > 0)

  const selectFlow = (id: string | null) => {
    setSelectedId(id)
    setEditedFlow(null)
    setInsertTarget(null)
    setStandaloneStep(null)
    setSelectedStepId(null)
    setConfigModalOpen(false)
    setMobileTab('canvas')
  }

  const handleCreateBlank = () => {
    setEditedFlow({ id: '', name: '', description: '', steps: [], finally: [] })
    setInsertTarget(null)
    setSelectedStepId(null)
    setStandaloneStep(null)
    setConfigModalOpen(false)
    setMobileTab('canvas')
  }

  const patchDraft = (updater: (prev: FlowDoc) => FlowDoc) => {
    setEditedFlow((prev) => {
      const current = prev ?? (selectedFlow ? (JSON.parse(JSON.stringify(selectedFlow)) as FlowDoc) : null)
      return current ? updater(current) : null
    })
  }

  const findContainer = (id: string, doc: FlowDoc): 'steps' | 'finally' | null => {
    if (id === 'zone-steps') return 'steps'
    if (id === 'zone-finally') return 'finally'
    if (doc.steps.some((s) => s.id === id)) return 'steps'
    if (doc.finally.some((s) => s.id === id)) return 'finally'
    return null
  }

  const handleDragStart = (event: DragStartEvent) => {
    setActiveDragId(String(event.active.id))
  }

  const handleDragOver = (event: DragOverEvent) => {
    const { active, over } = event
    if (!over || !draft) return
    const activeId = String(active.id)
    const overId = String(over.id)
    const activePhase = findContainer(activeId, draft)
    const overPhase = findContainer(overId, draft)
    if (!activePhase || !overPhase || activePhase === overPhase) return

    patchDraft((prev) => {
      const srcList = [...prev[activePhase]]
      const dstList = [...prev[overPhase]]
      const srcIdx = srcList.findIndex((s) => s.id === activeId)
      if (srcIdx < 0) return prev
      const [moved] = srcList.splice(srcIdx, 1)
      const normalized = overPhase === 'finally' ? { ...moved, on_error: 'continue' as const } : moved
      const overIdx = dstList.findIndex((s) => s.id === overId)
      if (overIdx >= 0) {
        dstList.splice(overIdx, 0, normalized)
      } else {
        dstList.push(normalized)
      }
      return { ...prev, [activePhase]: srcList, [overPhase]: dstList }
    })
  }

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event
    setActiveDragId(null)
    if (!over || !draft) return
    const activeId = String(active.id)
    const overId = String(over.id)
    if (activeId === overId) return

    const activePhase = findContainer(activeId, draft)
    const overPhase = findContainer(overId, draft)
    if (!activePhase || !overPhase || activePhase !== overPhase) return

    patchDraft((prev) => {
      const list = prev[activePhase]
      const oldIdx = list.findIndex((s) => s.id === activeId)
      const newIdx = list.findIndex((s) => s.id === overId)
      if (oldIdx < 0 || newIdx < 0) return prev
      return { ...prev, [activePhase]: arrayMove(list, oldIdx, newIdx) }
    })
  }

  const insertStepAt = (step: FlowStep, phase: 'steps' | 'finally', atIndex: number | null) => {
    if (!draft) {
      onToast('请先选择或新建一个流程', true)
      return
    }
    patchDraft((prev) => {
      const arr = [...prev[phase]]
      if (atIndex === null || atIndex >= arr.length) arr.push(step)
      else arr.splice(Math.max(0, atIndex), 0, step)
      return { ...prev, [phase]: arr }
    })
    setStandaloneStep(null)
    setSelectedStepId(step.id)
    setInsertTarget(null)
    onToast(`已添加「${step.title || step.task}」`)
  }

  const insertNodeAt = (node: NodeTemplate, phase: 'steps' | 'finally', atIndex: number | null) => {
    insertStepAt(buildStepFromTemplate(node, phase), phase, atIndex)
  }

  const handleInspectTemplate = (node: NodeTemplate) => {
    setSelectedStepId(null)
    setStandaloneStep(buildStepFromTemplate(node, 'steps'))
    setConfigModalOpen(true)
  }

  const handleSave = async () => {
    if (!draft || !canSave) return null
    setSaving(true)
    try {
      const payload = {
        name: draft.name,
        description: draft.description,
        steps: draft.steps,
        finally: draft.finally,
      }
      const saved = isNew ? await api.createFlow(payload) : await api.updateFlow(draft.id, payload)
      await onFlowsChanged()
      selectFlow(saved.id)
      onToast(`已保存「${saved.name}」`)
      return saved
    } catch (err: any) {
      onToast(err.message || '保存失败', true)
      return null
    } finally {
      setSaving(false)
    }
  }

  const handleCreateDualTemplate = async () => {
    try {
      const created = await api.createFlow({
        name: '双游连肝（异环 + 蓝原）',
        description: '同一个分身依次清理异环日常与蓝色星原日常',
        steps: [
          { id: 's1', tool: 'ok-nte', task: 'nte.start', enabled: true, on_error: 'stop', retry: 1, timeout_sec: 420, config_overrides: {} },
          { id: 's2', tool: 'ok-nte', task: 'AnomalyTask', enabled: true, on_error: 'continue', retry: 0, timeout_sec: 3600, config_overrides: { 任务类型: '经验与甲硬币', 具体奖励目标: '甲硬币', 领取奖励次数: 0 } },
          { id: 's3', tool: 'ok-nte', task: 'nte.coffee_income_only', enabled: true, on_error: 'continue', retry: 0, timeout_sec: 300, config_overrides: {} },
          { id: 's4', tool: 'ok-nte', task: 'ElymsDailyGiftTask', enabled: true, on_error: 'continue', retry: 0, timeout_sec: 600, config_overrides: {} },
          { id: 's5', tool: 'ok-nte', task: 'DailyClaimTask', enabled: true, on_error: 'continue', retry: 0, timeout_sec: 600, config_overrides: {} },
          { id: 's6', tool: 'ok-nte', task: 'nte.close', enabled: true, on_error: 'continue', retry: 0, timeout_sec: 60, config_overrides: {} },
          { id: 's7', tool: 'ok-ap', task: 'ap.start', enabled: true, on_error: 'stop', retry: 1, timeout_sec: 420, config_overrides: {} },
          { id: 's8', tool: 'ok-ap', task: 'CommissionDailyTask', enabled: true, on_error: 'continue', retry: 0, timeout_sec: 3600, config_overrides: {} },
          { id: 's9', tool: 'ok-ap', task: 'SeedShopTask', enabled: true, on_error: 'continue', retry: 0, timeout_sec: 600, config_overrides: {} },
          { id: 's10', tool: 'ok-ap', task: 'ap.harvest_only', enabled: true, on_error: 'continue', retry: 0, timeout_sec: 600, config_overrides: {} },
          { id: 's11', tool: 'ok-ap', task: 'HomeOrderTask', enabled: true, on_error: 'continue', retry: 0, timeout_sec: 600, config_overrides: {} },
          { id: 's12', tool: 'ok-ap', task: 'ClaimDailyTask', enabled: true, on_error: 'continue', retry: 0, timeout_sec: 600, config_overrides: {} },
        ],
        finally: [
          { id: 'f1', tool: 'ok-nte', task: 'nte.close', enabled: true, on_error: 'continue', retry: 0, timeout_sec: 60, config_overrides: {} },
          { id: 'f2', tool: 'ok-ap', task: 'ap.close', enabled: true, on_error: 'continue', retry: 0, timeout_sec: 60, config_overrides: {} },
        ],
      })
      await onFlowsChanged()
      selectFlow(created.id)
      onToast('已新建「双游连肝」流程模板')
    } catch (err: any) {
      onToast(err.message || '创建失败', true)
    }
  }

  const handleDuplicateFlow = async () => {
    if (!draft) return
    try {
      const created = await api.createFlow({
        name: `${draft.name} (副本)`,
        description: draft.description,
        steps: draft.steps,
        finally: draft.finally,
      })
      await onFlowsChanged()
      selectFlow(created.id)
      onToast('已复制流程')
    } catch (err: any) {
      onToast(err.message || '复制失败', true)
    }
  }

  const handleDeleteFlow = async () => {
    if (!draft?.id) return
    if (!window.confirm(`确定删除流程「${draft.name}」吗？`)) return
    try {
      await api.deleteFlow(draft.id)
      await onFlowsChanged()
      selectFlow(null)
      onToast('已删除流程')
    } catch (err: any) {
      onToast(err.message || '删除失败', true)
    }
  }

  const handleRunCurrent = async () => {
    if (!draft?.id) return
    if (editedFlow && !(await handleSave())) return
    try {
      await api.startRun({ flow_id: draft.id, target: runTarget })
      onToast(`已启动「${draft.name}」`)
      onRunStarted()
    } catch (err: any) {
      onToast(err.message || '启动失败', true)
    }
  }

  const handleRunSingle = async (step: FlowStep) => {
    if (activeRunId) {
      onToast('当前已有任务正在运行，请先停止后再试跑', true)
      return
    }
    try {
      await api.startRun({ single_step: step, target: runTarget })
      setConfigModalOpen(false)
      onToast(`开始试跑：${step.title || step.task}`)
      onRunStarted()
    } catch (err: any) {
      onToast(err.message || '启动失败', true)
    }
  }

  const handleQuickRunTemplate = (node: NodeTemplate) => {
    handleRunSingle(buildStepFromTemplate(node, 'steps'))
  }

  // Locate currently selected step across both phases
  const selectedLocator = useMemo(() => {
    if (!draft || !selectedStepId) return null
    const si = draft.steps.findIndex((s) => s.id === selectedStepId)
    if (si >= 0) return { phase: 'steps' as const, index: si, step: draft.steps[si] }
    const fi = draft.finally.findIndex((s) => s.id === selectedStepId)
    if (fi >= 0) return { phase: 'finally' as const, index: fi, step: draft.finally[fi] }
    return null
  }, [draft, selectedStepId])

  const activeConfigStep = standaloneStep || selectedLocator?.step || null
  const activeConfigPhase = standaloneStep ? 'steps' : selectedLocator?.phase || 'steps'
  const activeConfigTemplate = activeConfigStep
    ? nodeMap.get(`${activeConfigStep.tool}:${activeConfigStep.task}`) ||
      nodeMap.get(activeConfigStep.task) ||
      null
    : null
  const selectedLibraryNodeId = standaloneStep ? `${standaloneStep.tool}:${standaloneStep.task}` : null

  const activeDragLocator = useMemo(() => {
    if (!draft || !activeDragId) return null
    const si = draft.steps.findIndex((s) => s.id === activeDragId)
    if (si >= 0) return { phase: 'steps' as const, index: si, step: draft.steps[si] }
    const fi = draft.finally.findIndex((s) => s.id === activeDragId)
    if (fi >= 0) return { phase: 'finally' as const, index: fi, step: draft.finally[fi] }
    return null
  }, [draft, activeDragId])

  const renderConfigModal = () => {
    if (!configModalOpen || !activeConfigStep) return null
    return (
      <NodeConfigPanel
        mode="drawer"
        step={activeConfigStep}
        phase={activeConfigPhase}
        template={activeConfigTemplate}
        isStandalone={standaloneStep !== null}
        disableRun={!!activeRunId}
        onClose={() => setConfigModalOpen(false)}
        onUpdate={(nextStep) => {
          if (standaloneStep) {
            setStandaloneStep(nextStep)
            return
          }
          if (!selectedLocator) return
          patchDraft((prev) => {
            const arr = [...prev[selectedLocator.phase]]
            arr[selectedLocator.index] = nextStep
            return { ...prev, [selectedLocator.phase]: arr }
          })
        }}
        onRunSingle={handleRunSingle}
        onAddToFlow={
          standaloneStep && draft
            ? (stepToAdd) => {
                const copy: FlowStep = {
                  ...JSON.parse(JSON.stringify(stepToAdd)),
                  id: `n_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 5)}`,
                }
                insertStepAt(copy, 'steps', null)
                setConfigModalOpen(false)
                setMobileTab('canvas')
              }
            : undefined
        }
        onToast={onToast}
      />
    )
  }

  const renderPhasePipeline = (phase: 'steps' | 'finally') => {
    if (!draft) return null
    const list = draft[phase]
    const isFinally = phase === 'finally'

    return (
      <DroppableZone
        id={`zone-${phase}`}
        className="rounded-3xl border border-slate-200/70 bg-white/60 p-3.5 shadow-sm backdrop-blur-sm dark:border-slate-800/80 dark:bg-slate-900/40 sm:p-5"
      >
        <div className="mb-3 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span
              className={`flex h-7 w-7 items-center justify-center rounded-xl ${
                isFinally
                  ? 'bg-amber-100 text-amber-600 dark:bg-amber-500/20 dark:text-amber-300'
                  : 'bg-indigo-100 text-indigo-600 dark:bg-indigo-500/20 dark:text-indigo-300'
              }`}
            >
              {isFinally ? <ShieldCheck className="h-4 w-4" /> : <Rocket className="h-4 w-4" />}
            </span>
            <div>
              <h3 className="text-sm font-bold text-slate-800 dark:text-white">
                {isFinally ? '结束收尾' : '执行步骤'}
              </h3>
              <p className="text-[11px] text-slate-400">
                {isFinally ? '流程结束后自动执行' : '按顺序依次执行，可拖动排序'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setInsertTarget({ phase, index: null })}
            className="flex shrink-0 items-center gap-1 rounded-xl bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition-all hover:bg-indigo-500 active:scale-95"
          >
            <Plus className="h-3.5 w-3.5" />
            添加
          </button>
        </div>

        <SortableContext items={list.map((s) => s.id)} strategy={verticalListSortingStrategy}>
          {list.length === 0 ? (
            <button
              type="button"
              onClick={() => setInsertTarget({ phase, index: 0 })}
              className="flex w-full flex-col items-center justify-center gap-1.5 rounded-2xl border-2 border-dashed border-slate-200 py-8 text-xs text-slate-400 transition-colors hover:border-indigo-300 hover:bg-indigo-50/40 hover:text-indigo-600 dark:border-slate-700 dark:hover:border-indigo-500/50"
            >
              <Plus className="h-5 w-5" />
              <span>拖拽步骤到此处，或点击添加</span>
            </button>
          ) : (
            <div className="mx-auto max-w-2xl">
              {list.map((step, idx) => {
                const tpl = nodeMap.get(`${step.tool}:${step.task}`) || nodeMap.get(step.task) || null
                return (
                  <SortableFlowNode
                    key={step.id}
                    step={step}
                    index={idx}
                    phase={phase}
                    template={tpl}
                    selected={!standaloneStep && selectedStepId === step.id}
                    disableRun={!!activeRunId}
                    isAnyDragging={activeDragId !== null}
                    onSelect={() => {
                      setStandaloneStep(null)
                      setSelectedStepId(step.id)
                      setConfigModalOpen(true)
                    }}
                    onRunSingle={() => handleRunSingle(step)}
                    onToggleEnabled={() =>
                      patchDraft((prev) => {
                        const arr = [...prev[phase]]
                        arr[idx] = { ...arr[idx], enabled: !arr[idx].enabled }
                        return { ...prev, [phase]: arr }
                      })
                    }
                    onDuplicate={() => {
                      const cloned: FlowStep = {
                        ...JSON.parse(JSON.stringify(step)),
                        id: `n_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 5)}`,
                      }
                      patchDraft((prev) => {
                        const arr = [...prev[phase]]
                        arr.splice(idx + 1, 0, cloned)
                        return { ...prev, [phase]: arr }
                      })
                      setStandaloneStep(null)
                      setSelectedStepId(cloned.id)
                      onToast('已复制步骤')
                    }}
                    onRemove={() => {
                      patchDraft((prev) => ({
                        ...prev,
                        [phase]: prev[phase].filter((s) => s.id !== step.id),
                      }))
                      if (selectedStepId === step.id) setSelectedStepId(null)
                    }}
                    onInsertAfter={() => setInsertTarget({ phase, index: idx + 1 })}
                  />
                )
              })}
              <div className="flex justify-center">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200/80 bg-white px-3 py-1 text-[11px] font-medium text-slate-400 shadow-sm dark:border-slate-700 dark:bg-slate-900">
                  <Flag className="h-3 w-3 text-emerald-500" />
                  {isFinally ? '流程结束' : '进入结束收尾'}
                </span>
              </div>
            </div>
          )}
        </SortableContext>
      </DroppableZone>
    )
  }

  return (
    <fieldset disabled={saving} className="min-w-0 space-y-4">
      <FlowSelector
        flows={flows}
        selectedId={draft?.id || undefined}
        onSelect={(id) => selectFlow(id)}
        onReorder={onReorderFlows}
        onCreateBlank={handleCreateBlank}
        onCreateTemplate={handleCreateDualTemplate}
      />

      {/* Mobile / Tablet 2-way Segmented Switcher */}
      <div className="sticky top-[57px] z-20 rounded-2xl border border-slate-200/80 bg-white/90 p-1 shadow-sm backdrop-blur-md dark:border-slate-800 dark:bg-slate-900/90 xl:hidden">
        <div className="grid grid-cols-2 gap-1">
          <button
            type="button"
            onClick={() => setMobileTab('canvas')}
            className={`flex items-center justify-center gap-1.5 rounded-xl py-2 text-xs font-semibold transition-all ${
              mobileTab === 'canvas'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
            }`}
          >
            <ListChecks className="h-3.5 w-3.5" />
            流程步骤
          </button>
          <button
            type="button"
            onClick={() => setMobileTab('library')}
            className={`flex items-center justify-center gap-1.5 rounded-xl py-2 text-xs font-semibold transition-all ${
              mobileTab === 'library'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
            }`}
          >
            <Sparkles className="h-3.5 w-3.5" />
            任务库 · 单跑
          </button>
        </div>
      </div>

      {/* Responsive 2-column Workspace: Left Task Library + Right Flow Canvas (Config opens in Modal) */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[310px_minmax(0,1fr)]">
        {/* Column 1: Task Library & Quick Single Run */}
        <aside
          className={`${
            mobileTab === 'library' ? 'flex h-[calc(100dvh-15.5rem)] min-h-[420px]' : 'hidden'
          } flex-col overflow-hidden rounded-3xl border border-slate-200/80 bg-white shadow-card dark:border-slate-800 dark:bg-slate-900/90 xl:flex xl:h-[calc(100vh-11rem)]`}
        >
          <div className="flex items-center justify-between border-b border-slate-200/80 px-4 py-3 dark:border-slate-800">
            <div className="flex items-center gap-1.5 text-xs font-bold text-slate-800 dark:text-white">
              <Sparkles className="h-4 w-4 text-indigo-500" />
              任务库
            </div>
            <span className="text-[11px] text-slate-400">▶ 试跑 · + 添加</span>
          </div>
          <div className="min-h-0 flex-1">
            <NodeLibraryContent
              catalog={catalog}
              compact
              selectedNodeId={selectedLibraryNodeId}
              disableRun={!!activeRunId}
              onAdd={(node) => insertNodeAt(node, 'steps', null)}
              onInspect={handleInspectTemplate}
              onQuickRun={handleQuickRunTemplate}
            />
          </div>
        </aside>

        {/* Column 2: Dotted Interactive Flow Canvas */}
        <div className={`${mobileTab === 'canvas' ? 'block' : 'hidden'} space-y-4 xl:block`}>
          {draft ? (
            <>
              {/* Flow Meta & Action Header */}
              <div className="rounded-3xl border border-slate-200/80 bg-white p-4 shadow-card dark:border-slate-800 dark:bg-slate-900/90">
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <input
                    value={draft.name}
                    onChange={(e) => patchDraft((p) => ({ ...p, name: e.target.value }))}
                    aria-label="配置名称"
                    placeholder="流程名称"
                    className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm font-bold text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-white"
                  />
                  <input
                    value={draft.description}
                    onChange={(e) => patchDraft((p) => ({ ...p, description: e.target.value }))}
                    placeholder="备注说明（可选）"
                    className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm text-slate-600 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300"
                  />
                </div>

                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={!dirty || !canSave}
                    onClick={handleSave}
                    className="relative flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm transition-all hover:bg-indigo-500 disabled:opacity-40"
                  >
                    <Save className="h-3.5 w-3.5" />
                    {saving ? '保存中...' : isNew ? '保存配置' : dirty ? '保存修改' : '已保存'}
                    {dirty && !isNew && <span className="h-2 w-2 rounded-full bg-amber-300" />}
                  </button>
                  {isNew ? (
                    <button
                      type="button"
                      onClick={() => selectFlow(selectedId)}
                      className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
                    >
                      取消新建
                    </button>
                  ) : (
                    <>
                      <button
                        type="button"
                        disabled={!!activeRunId || !canSave}
                        onClick={handleRunCurrent}
                        className="flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 px-4 py-2 text-xs font-semibold text-white shadow-sm transition-all hover:brightness-105 disabled:opacity-40"
                      >
                        <Play className="h-3.5 w-3.5 fill-current" />
                        在{SESSION_LABELS[runTarget]}运行
                      </button>
                      <button
                        type="button"
                        onClick={handleDuplicateFlow}
                        className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
                      >
                        <Copy className="h-3.5 w-3.5" />
                        复制
                      </button>
                      <button
                        type="button"
                        onClick={handleDeleteFlow}
                        className="ml-auto flex items-center gap-1 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-600 hover:bg-rose-100 dark:border-rose-500/30 dark:bg-rose-950/30 dark:text-rose-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        删除
                      </button>
                    </>
                  )}
                </div>
                {isNew && !canSave && (
                  <p className="mt-2 text-xs text-slate-400">填写流程名称并添加至少一个步骤后保存。</p>
                )}
              </div>

              {/* Dotted Visual Pipeline Canvas with DnD */}
              <div className="flow-dot-canvas space-y-5 rounded-3xl border border-slate-200/80 p-3.5 shadow-inner dark:border-slate-800 sm:p-5">
                <DndContext
                  sensors={sensors}
                  collisionDetection={closestCenter}
                  onDragStart={handleDragStart}
                  onDragOver={handleDragOver}
                  onDragEnd={handleDragEnd}
                  onDragCancel={() => setActiveDragId(null)}
                >
                  {renderPhasePipeline('steps')}
                  {renderPhasePipeline('finally')}

                  <DragOverlay dropAnimation={nodeDropAnimation}>
                    {activeDragLocator ? (
                      <FlowNodeCardView
                        step={activeDragLocator.step}
                        index={activeDragLocator.index}
                        phase={activeDragLocator.phase}
                        template={
                          nodeMap.get(`${activeDragLocator.step.tool}:${activeDragLocator.step.task}`) ||
                          nodeMap.get(activeDragLocator.step.task) ||
                          null
                        }
                        selected
                        isOverlay
                      />
                    ) : null}
                  </DragOverlay>
                </DndContext>
              </div>
            </>
          ) : (
            <div className="rounded-3xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500 shadow-card dark:border-slate-800 dark:bg-slate-900">
              点击上方「新建流程」开始编排，或切换到「任务库 · 单跑」直接单任务试跑
            </div>
          )}
        </div>

      </div>

      {/* Node / Standalone Task Configuration Modal */}
      {renderConfigModal()}

      {/* Inline Insert-at-Index Node Library Modal */}
      <NodeLibraryModal
        open={insertTarget !== null}
        targetLabel={
          insertTarget?.phase === 'finally'
            ? '结束收尾'
            : insertTarget?.index !== null && insertTarget?.index !== undefined
              ? `第 ${insertTarget.index + 1} 步`
              : '执行步骤'
        }
        catalog={catalog}
        disableRun={!!activeRunId}
        onClose={() => setInsertTarget(null)}
        onAdd={(node) => {
          if (!insertTarget) return
          insertNodeAt(node, insertTarget.phase, insertTarget.index)
        }}
        onInspect={handleInspectTemplate}
        onQuickRun={handleQuickRunTemplate}
      />
    </fieldset>
  )
}
