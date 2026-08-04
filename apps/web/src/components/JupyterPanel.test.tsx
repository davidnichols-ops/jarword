/** Component tests for JupyterPanel. */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { JupyterPanel } from './JupyterPanel'

vi.mock('../api/client', () => ({
  api: {
    getJupyterStatus: vi.fn(),
    startJupyterKernel: vi.fn(),
    listJupyterKernels: vi.fn(),
    stopJupyterKernel: vi.fn(),
    restartJupyterKernel: vi.fn(),
    executeJupyterCode: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockKernel = {
  kernel_id: 'k1',
  kernel_name: 'python3',
  status: 'running',
  started_at: 1700000000,
  mock: true,
}

describe('JupyterPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders empty state when no project is selected', () => {
    render(<JupyterPanel projectId={null} />)
    expect(screen.getByTestId('jupyter-empty')).toBeTruthy()
  })

  it('shows unavailable status when Jupyter is not installed', async () => {
    vi.mocked(api.getJupyterStatus).mockResolvedValue({ available: false, kernels: [] })
    render(<JupyterPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('jupyter-status-badge').textContent).toBe('Unavailable')
    })
    expect(screen.getByTestId('jupyter-unavailable')).toBeTruthy()
  })

  it('shows available status and no kernels message', async () => {
    vi.mocked(api.getJupyterStatus).mockResolvedValue({ available: true, kernels: [] })
    render(<JupyterPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('jupyter-status-badge').textContent).toBe('Available')
    })
    expect(screen.getByTestId('jupyter-no-kernels')).toBeTruthy()
  })

  it('starts a kernel and lists it', async () => {
    vi.mocked(api.getJupyterStatus).mockResolvedValue({ available: true, kernels: [] })
    vi.mocked(api.startJupyterKernel).mockResolvedValue({ kernel_id: 'k1' })

    // After starting, the reload returns the new kernel.
    vi.mocked(api.getJupyterStatus)
      .mockResolvedValueOnce({ available: true, kernels: [] })
      .mockResolvedValueOnce({ available: true, kernels: [mockKernel] })

    render(<JupyterPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('jupyter-start-kernel')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('jupyter-start-kernel'))

    await waitFor(() => {
      expect(api.startJupyterKernel).toHaveBeenCalledWith('proj1', 'python3')
    })
    await waitFor(() => {
      expect(screen.getByTestId('jupyter-kernel-k1')).toBeTruthy()
    })
  })

  it('lists kernels returned by the status endpoint', async () => {
    vi.mocked(api.getJupyterStatus).mockResolvedValue({
      available: true,
      kernels: [mockKernel],
    })
    render(<JupyterPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('jupyter-kernel-k1')).toBeTruthy()
    })
    expect(screen.getByTestId('jupyter-kernel-list').children.length).toBe(1)
  })

  it('executes code and shows the result', async () => {
    vi.mocked(api.getJupyterStatus).mockResolvedValue({
      available: true,
      kernels: [mockKernel],
    })
    vi.mocked(api.executeJupyterCode).mockResolvedValue({
      status: 'ok',
      stdout: 'hello world',
      stderr: '',
      result: null,
      execution_count: 1,
      error_name: null,
      error_value: null,
      traceback: [],
    })

    render(<JupyterPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('jupyter-execute')).toBeTruthy()
    })

    fireEvent.change(screen.getByTestId('jupyter-code-input'), {
      target: { value: "print('hello world')" },
    })
    fireEvent.click(screen.getByTestId('jupyter-execute'))

    await waitFor(() => {
      expect(api.executeJupyterCode).toHaveBeenCalledWith('proj1', 'k1', "print('hello world')")
    })
    await waitFor(() => {
      expect(screen.getByTestId('jupyter-stdout').textContent).toContain('hello world')
    })
  })

  it('shows error output for a failed execution', async () => {
    vi.mocked(api.getJupyterStatus).mockResolvedValue({
      available: true,
      kernels: [mockKernel],
    })
    vi.mocked(api.executeJupyterCode).mockResolvedValue({
      status: 'error',
      stdout: '',
      stderr: 'ZeroDivisionError: division by zero',
      result: null,
      execution_count: 1,
      error_name: 'ZeroDivisionError',
      error_value: 'division by zero',
      traceback: ['Traceback (most recent call last):', 'ZeroDivisionError: division by zero'],
    })

    render(<JupyterPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('jupyter-execute')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('jupyter-execute'))

    await waitFor(() => {
      expect(screen.getByTestId('jupyter-stderr').textContent).toContain('ZeroDivisionError')
    })
    expect(screen.getByTestId('jupyter-traceback')).toBeTruthy()
  })

  it('displays an error message when the status request fails', async () => {
    vi.mocked(api.getJupyterStatus).mockRejectedValue(new Error('network down'))
    render(<JupyterPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('jupyter-error')).toBeTruthy()
    })
    expect(screen.getByTestId('jupyter-error').textContent).toContain('network down')
  })

  it('stops a kernel on button click', async () => {
    vi.mocked(api.getJupyterStatus)
      .mockResolvedValueOnce({ available: true, kernels: [mockKernel] })
      .mockResolvedValueOnce({ available: true, kernels: [] })
    vi.mocked(api.stopJupyterKernel).mockResolvedValue({ stopped: true })

    render(<JupyterPanel projectId="proj1" />)

    await waitFor(() => {
      expect(screen.getByTestId('jupyter-stop-k1')).toBeTruthy()
    })

    fireEvent.click(screen.getByTestId('jupyter-stop-k1'))

    await waitFor(() => {
      expect(api.stopJupyterKernel).toHaveBeenCalledWith('proj1', 'k1')
    })
  })
})
