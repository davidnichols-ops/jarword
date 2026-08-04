/**
 * JupyterPanel — manage Jupyter kernels and execute code.
 *
 * Shows Jupyter availability status, lets the user start/list/stop/restart
 * kernels, and provides a code input + execute button that displays the
 * execution results (stdout, stderr, errors, return value).
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { api, type ExecutionResult, type JupyterKernel } from '../api/client'

interface JupyterPanelProps {
  projectId: string | null
}

export function JupyterPanel({ projectId }: JupyterPanelProps) {
  const [available, setAvailable] = useState<boolean | null>(null)
  const [kernels, setKernels] = useState<JupyterKernel[]>([])
  const [selectedKernelId, setSelectedKernelId] = useState<string | null>(null)
  const [code, setCode] = useState<string>("print('hello world')")
  const [result, setResult] = useState<ExecutionResult | null>(null)
  const [loading, setLoading] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)

  // Track the selected kernel id in a ref so `reload` stays stable and
  // doesn't re-trigger the status fetch on every selection change.
  const selectedKernelIdRef = useRef<string | null>(null)
  useEffect(() => {
    selectedKernelIdRef.current = selectedKernelId
  }, [selectedKernelId])

  const reload = useCallback(async () => {
    if (!projectId) return
    setLoading(true)
    setError(null)
    try {
      const resp = await api.getJupyterStatus(projectId)
      setAvailable(resp.available)
      setKernels(resp.kernels)
      // Keep the selected kernel if still present, else pick the first.
      if (resp.kernels.length > 0) {
        const current = selectedKernelIdRef.current
        const stillThere = resp.kernels.find((k) => k.kernel_id === current)
        const next = stillThere ? stillThere.kernel_id : resp.kernels[0].kernel_id
        setSelectedKernelId(next)
        selectedKernelIdRef.current = next
      } else {
        setSelectedKernelId(null)
        selectedKernelIdRef.current = null
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load Jupyter status')
      setAvailable(null)
      setKernels([])
    } finally {
      setLoading(false)
    }
  }, [projectId])

  useEffect(() => {
    void reload()
  }, [reload])

  const handleStartKernel = useCallback(async () => {
    if (!projectId) return
    setLoading(true)
    setError(null)
    try {
      const resp = await api.startJupyterKernel(projectId, 'python3')
      await reload()
      setSelectedKernelId(resp.kernel_id)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to start kernel')
    } finally {
      setLoading(false)
    }
  }, [projectId, reload])

  const handleStopKernel = useCallback(
    async (kernelId: string) => {
      if (!projectId) return
      setLoading(true)
      setError(null)
      try {
        await api.stopJupyterKernel(projectId, kernelId)
        await reload()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to stop kernel')
      } finally {
        setLoading(false)
      }
    },
    [projectId, reload],
  )

  const handleRestartKernel = useCallback(
    async (kernelId: string) => {
      if (!projectId) return
      setLoading(true)
      setError(null)
      try {
        await api.restartJupyterKernel(projectId, kernelId)
        await reload()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to restart kernel')
      } finally {
        setLoading(false)
      }
    },
    [projectId, reload],
  )

  const handleExecute = useCallback(async () => {
    if (!projectId || !selectedKernelId) return
    setLoading(true)
    setError(null)
    setResult(null)
    try {
      const res = await api.executeJupyterCode(projectId, selectedKernelId, code)
      setResult(res)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to execute code')
    } finally {
      setLoading(false)
    }
  }, [projectId, selectedKernelId, code])

  if (!projectId) {
    return (
      <div className="jupyter-panel empty" data-testid="jupyter-empty">
        <p>Select a project to use Jupyter kernels.</p>
      </div>
    )
  }

  return (
    <div className="jupyter-panel" data-testid="jupyter-panel">
      <div className="jupyter-header">
        <h3>Jupyter</h3>
        <span
          className={`jupyter-status-badge ${available ? 'available' : 'unavailable'}`}
          data-testid="jupyter-status-badge"
        >
          {available === null ? 'Checking…' : available ? 'Available' : 'Unavailable'}
        </span>
      </div>

      {available === false && (
        <p className="jupyter-unavailable" data-testid="jupyter-unavailable">
          Jupyter is not installed. A mock kernel is used so you can still try
          the interface.
        </p>
      )}

      {error && (
        <div className="jupyter-error" role="alert" data-testid="jupyter-error">
          {error}
        </div>
      )}

      <div className="jupyter-kernels">
        <button
          type="button"
          className="jupyter-start-btn"
          onClick={() => void handleStartKernel()}
          disabled={loading}
          data-testid="jupyter-start-kernel"
        >
          Start Kernel
        </button>

        {kernels.length > 0 ? (
          <ul className="jupyter-kernel-list" role="list" data-testid="jupyter-kernel-list">
            {kernels.map((k) => (
              <li
                key={k.kernel_id}
                className={`jupyter-kernel-item ${selectedKernelId === k.kernel_id ? 'selected' : ''}`}
                data-testid={`jupyter-kernel-${k.kernel_id}`}
              >
                <span
                  className="jupyter-kernel-label"
                  onClick={() => setSelectedKernelId(k.kernel_id)}
                  role="button"
                  tabIndex={0}
                >
                  {k.kernel_name} · {k.status}
                  {k.mock ? ' (mock)' : ''}
                </span>
                <button
                  type="button"
                  onClick={() => void handleRestartKernel(k.kernel_id)}
                  disabled={loading}
                  data-testid={`jupyter-restart-${k.kernel_id}`}
                >
                  Restart
                </button>
                <button
                  type="button"
                  onClick={() => void handleStopKernel(k.kernel_id)}
                  disabled={loading}
                  data-testid={`jupyter-stop-${k.kernel_id}`}
                >
                  Stop
                </button>
              </li>
            ))}
          </ul>
        ) : (
          !loading && (
            <p className="jupyter-no-kernels" data-testid="jupyter-no-kernels">
              No kernels running.
            </p>
          )
        )}
      </div>

      <div className="jupyter-executor">
        <textarea
          className="jupyter-code-input"
          value={code}
          onChange={(e) => setCode(e.target.value)}
          rows={5}
          placeholder="Enter Python code…"
          disabled={!selectedKernelId}
          data-testid="jupyter-code-input"
        />
        <button
          type="button"
          className="jupyter-execute-btn"
          onClick={() => void handleExecute()}
          disabled={loading || !selectedKernelId}
          data-testid="jupyter-execute"
        >
          Execute
        </button>
      </div>

      {loading && <p className="jupyter-loading">Working…</p>}

      {result && (
        <div className="jupyter-result" data-testid="jupyter-result">
          <div className={`jupyter-result-status jupyter-status-${result.status}`}>
            [{result.status}] · execution #{result.execution_count}
          </div>
          {result.stdout && (
            <pre className="jupyter-stdout" data-testid="jupyter-stdout">
              {result.stdout}
            </pre>
          )}
          {result.stderr && (
            <pre className="jupyter-stderr" data-testid="jupyter-stderr">
              {result.stderr}
            </pre>
          )}
          {result.status === 'error' && result.traceback.length > 0 && (
            <pre className="jupyter-traceback" data-testid="jupyter-traceback">
              {result.traceback.join('\n')}
            </pre>
          )}
          {result.result !== null && result.result !== undefined && (
            <pre className="jupyter-result-value" data-testid="jupyter-result-value">
              {String(result.result)}
            </pre>
          )}
        </div>
      )}
    </div>
  )
}

export default JupyterPanel
