/** Component tests for the Google Drive import flow.
 *
 * Covers GoogleDriveConnect, GoogleDrivePicker, ImportProgress, and
 * GoogleDriveImport: rendering, search/filter, multi-select, import
 * triggering, progress display, cancel, error handling, loading and
 * empty states.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { getClientId } from '../api/client'
import { GoogleDriveConnect } from './GoogleDriveConnect'
import { GoogleDrivePicker } from './GoogleDrivePicker'
import { ImportProgress, type ImportFileEntry } from './ImportProgress'
import { GoogleDriveImport } from './GoogleDriveImport'

// ─── Mock API client ────────────────────────────────────────────────────

const mockFiles = [
  { id: 'f1', name: 'Notes.md', mimeType: 'text/markdown', modifiedTime: '2026-01-01T10:00:00Z', size: '1024' },
  { id: 'f2', name: 'Report.pdf', mimeType: 'application/pdf', modifiedTime: '2026-01-02T10:00:00Z', size: '2048000' },
  { id: 'f3', name: 'Budget.xlsx', mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', modifiedTime: '2026-01-03T10:00:00Z', size: '51200' },
  { id: 'f4', name: 'Slides.pptx', mimeType: 'application/vnd.openxmlformats-officedocument.presentationml.presentation', modifiedTime: '2026-01-04T10:00:00Z', size: '102400' },
]

// vi.mock factories are hoisted above imports, so the mock object must be
// created with vi.hoisted to be referenceable inside the factory.
const { apiMock } = vi.hoisted(() => ({
  apiMock: {
    getGoogleConfig: vi.fn(),
    getGoogleAuthUrl: vi.fn(),
    exchangeGoogleCode: vi.fn(),
    getGoogleStatus: vi.fn(),
    disconnectGoogle: vi.fn(),
    listDriveFiles: vi.fn(),
    importDriveFile: vi.fn(),
  },
}))

vi.mock('../api/client', () => ({
  api: apiMock,
  getClientId: vi.fn().mockReturnValue('test-client-id'),
}))

beforeEach(() => {
  vi.clearAllMocks()
  // Ensure the stable per-client user id is available even if a previous test
  // called vi.restoreAllMocks().
  vi.mocked(getClientId).mockReturnValue('test-client-id')
  // Default: Google Drive is configured server-side.
  apiMock.getGoogleConfig.mockResolvedValue({
    client_id: 'test-client-id.apps.googleusercontent.com',
    configured: true,
    picker_api_key: null,
  })
  apiMock.getGoogleStatus.mockResolvedValue({ connected: false, email: null })
  apiMock.getGoogleAuthUrl.mockResolvedValue({ auth_url: 'https://accounts.google.com/o/oauth2/auth?test=1' })
  apiMock.exchangeGoogleCode.mockResolvedValue({ connected: true, email: 'user@example.com' })
  apiMock.disconnectGoogle.mockResolvedValue({ disconnected: true })
  apiMock.listDriveFiles.mockResolvedValue({ files: mockFiles })
  apiMock.importDriveFile.mockResolvedValue({ imported: true, document_id: 'd1', graph_id: 'g1' })
})

afterEach(() => {
  vi.useRealTimers()
})

// ─── GoogleDriveConnect ─────────────────────────────────────────────────

describe('GoogleDriveConnect', () => {
  it('renders connect button when not connected', async () => {
    render(<GoogleDriveConnect />)
    expect(await screen.findByRole('button', { name: 'Connect to Google Drive' })).toBeInTheDocument()
  })

  it('shows setup message when Google Drive is not configured', async () => {
    apiMock.getGoogleConfig.mockResolvedValueOnce({
      client_id: '',
      configured: false,
      picker_api_key: null,
    })
    render(<GoogleDriveConnect />)
    expect(await screen.findByText(/Google Drive is not configured/)).toBeInTheDocument()
    // The connect button must not be rendered.
    expect(screen.queryByRole('button', { name: 'Connect to Google Drive' })).not.toBeInTheDocument()
    // A link to the setup guide is shown.
    expect(screen.getByRole('link', { name: 'Open the Google Drive setup guide' })).toHaveAttribute(
      'href',
      '/docs/google-drive-setup.md',
    )
  })

  it('shows connect button when configured', async () => {
    apiMock.getGoogleConfig.mockResolvedValueOnce({
      client_id: 'test-client-id.apps.googleusercontent.com',
      configured: true,
      picker_api_key: null,
    })
    render(<GoogleDriveConnect />)
    expect(await screen.findByRole('button', { name: 'Connect to Google Drive' })).toBeInTheDocument()
    expect(screen.queryByText(/Google Drive is not configured/)).not.toBeInTheDocument()
  })

  it('calls getGoogleConfig on mount', async () => {
    render(<GoogleDriveConnect />)
    await waitFor(() => expect(apiMock.getGoogleConfig).toHaveBeenCalled())
  })

  it('opens auth URL on click', async () => {
    const user = userEvent.setup()
    const openSpy = vi.spyOn(window, 'open').mockReturnValue({ closed: false, close: vi.fn() } as any)
    render(<GoogleDriveConnect />)
    const btn = await screen.findByRole('button', { name: 'Connect to Google Drive' })
    await user.click(btn)
    await waitFor(() => expect(apiMock.getGoogleAuthUrl).toHaveBeenCalled())
    expect(openSpy).toHaveBeenCalledWith(
      expect.stringContaining('accounts.google.com'),
      'google-auth',
      expect.any(String),
    )
    openSpy.mockRestore()
  })

  it('shows connected email after successful auth', async () => {
    apiMock.getGoogleStatus.mockResolvedValueOnce({ connected: true, email: 'user@example.com' })
    render(<GoogleDriveConnect />)
    expect(await screen.findByText('Connected as user@example.com')).toBeInTheDocument()
  })

  it('disconnect button works', async () => {
    const user = userEvent.setup()
    apiMock.getGoogleStatus.mockResolvedValueOnce({ connected: true, email: 'user@example.com' })
    const onDisconnected = vi.fn()
    render(<GoogleDriveConnect onDisconnected={onDisconnected} />)
    const disconnectBtn = await screen.findByRole('button', { name: 'Disconnect Google Drive' })
    await user.click(disconnectBtn)
    await waitFor(() => expect(apiMock.disconnectGoogle).toHaveBeenCalledWith('test-client-id'))
    await waitFor(() => expect(onDisconnected).toHaveBeenCalled())
    expect(await screen.findByRole('button', { name: 'Connect to Google Drive' })).toBeInTheDocument()
  })

  it('shows error when popup is blocked', async () => {
    const user = userEvent.setup()
    vi.spyOn(window, 'open').mockReturnValue(null as any)
    render(<GoogleDriveConnect />)
    const btn = await screen.findByRole('button', { name: 'Connect to Google Drive' })
    await user.click(btn)
    expect(await screen.findByText(/Popup blocked/)).toBeInTheDocument()
    vi.restoreAllMocks()
  })

  it('exchanges code posted from popup callback', async () => {
    const user = userEvent.setup()
    vi.spyOn(window, 'open').mockReturnValue({ closed: false, close: vi.fn() } as any)
    const onConnected = vi.fn()
    render(<GoogleDriveConnect onConnected={onConnected} />)
    const btn = await screen.findByRole('button', { name: 'Connect to Google Drive' })
    await user.click(btn)
    await waitFor(() => expect(apiMock.getGoogleAuthUrl).toHaveBeenCalled())
    // Simulate the popup callback page posting the code back.
    act(() => {
      window.dispatchEvent(
        new MessageEvent('message', {
          origin: window.location.origin,
          data: { type: 'google-auth-callback', code: 'test-code' },
        }),
      )
    })
    await waitFor(() => expect(apiMock.exchangeGoogleCode).toHaveBeenCalledWith('test-code', expect.any(String), 'test-client-id'))
    await waitFor(() => expect(onConnected).toHaveBeenCalledWith('user@example.com'))
    expect(await screen.findByText('Connected as user@example.com')).toBeInTheDocument()
    vi.restoreAllMocks()
  })
})

// ─── GoogleDrivePicker ──────────────────────────────────────────────────

describe('GoogleDrivePicker', () => {
  it('renders file list after loading', async () => {
    render(<GoogleDrivePicker projectId="p1" />)
    expect(await screen.findByText('Notes.md')).toBeInTheDocument()
    expect(screen.getByText('Report.pdf')).toBeInTheDocument()
  })

  it('shows loading state while fetching', async () => {
    let resolveList: (v: { files: any[] }) => void = () => {}
    apiMock.listDriveFiles.mockReturnValueOnce(new Promise((r) => { resolveList = r }))
    render(<GoogleDrivePicker projectId="p1" />)
    expect(screen.getByText('Loading files...')).toBeInTheDocument()
    await act(async () => { resolveList({ files: mockFiles }) })
  })

  it('search filters files', async () => {
    const user = userEvent.setup()
    render(<GoogleDrivePicker projectId="p1" />)
    await screen.findByText('Notes.md')
    const input = screen.getByLabelText('Search files')
    await user.type(input, 'Report')
    expect(screen.getByText('Report.pdf')).toBeInTheDocument()
    expect(screen.queryByText('Notes.md')).not.toBeInTheDocument()
  })

  it('file type filter calls listDriveFiles with file_type', async () => {
    const user = userEvent.setup()
    render(<GoogleDrivePicker projectId="p1" />)
    await screen.findByText('Notes.md')
    const select = screen.getByLabelText('Filter file type')
    await user.selectOptions(select, 'pdfs')
    await waitFor(() => {
      expect(apiMock.listDriveFiles).toHaveBeenCalledWith('test-client-id', expect.objectContaining({ file_type: 'pdf' }))
    })
  })

  it('multi-select updates selected count', async () => {
    const user = userEvent.setup()
    render(<GoogleDrivePicker projectId="p1" />)
    await screen.findByText('Notes.md')
    await user.click(screen.getByLabelText('Select Notes.md'))
    await user.click(screen.getByLabelText('Select Report.pdf'))
    expect(screen.getByText('2 selected')).toBeInTheDocument()
  })

  it('import button triggers importDriveFile for each selected file', async () => {
    const user = userEvent.setup()
    const onImported = vi.fn()
    render(<GoogleDrivePicker projectId="p1" onImported={onImported} />)
    await screen.findByText('Notes.md')
    await user.click(screen.getByLabelText('Select Notes.md'))
    await user.click(screen.getByLabelText('Select Report.pdf'))
    await user.click(screen.getByRole('button', { name: 'Import selected files' }))
    await waitFor(() => expect(apiMock.importDriveFile).toHaveBeenCalledTimes(2))
    expect(onImported).toHaveBeenCalled()
  })

  it('shows empty state when no files', async () => {
    apiMock.listDriveFiles.mockResolvedValueOnce({ files: [] })
    render(<GoogleDrivePicker projectId="p1" />)
    expect(await screen.findByText('No files found.')).toBeInTheDocument()
  })

  it('shows error when fetching fails', async () => {
    apiMock.listDriveFiles.mockRejectedValueOnce(new Error('network down'))
    render(<GoogleDrivePicker projectId="p1" />)
    expect(await screen.findByText(/Failed to load files: network down/)).toBeInTheDocument()
  })

  it('cancel button calls onClose', async () => {
    const user = userEvent.setup()
    const onClose = vi.fn()
    render(<GoogleDrivePicker projectId="p1" onClose={onClose} />)
    await screen.findByText('Notes.md')
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(onClose).toHaveBeenCalled()
  })
})

// ─── ImportProgress ─────────────────────────────────────────────────────

describe('ImportProgress', () => {
  it('shows progress bar with X of Y files', () => {
    const files: ImportFileEntry[] = [
      { name: 'a.md', status: 'done' },
      { name: 'b.md', status: 'downloading' },
      { name: 'c.md', status: 'pending' },
    ]
    render(<ImportProgress files={files} />)
    expect(screen.getByText('Importing 1 of 3 files')).toBeInTheDocument()
    const bar = screen.getByRole('progressbar')
    expect(bar).toHaveAttribute('aria-valuenow', '33')
  })

  it('per-file status is displayed', () => {
    const files: ImportFileEntry[] = [
      { name: 'a.md', status: 'done' },
      { name: 'b.md', status: 'error', error: 'boom' },
    ]
    render(<ImportProgress files={files} />)
    expect(screen.getByText('a.md')).toBeInTheDocument()
    expect(screen.getByText('boom')).toBeInTheDocument()
  })

  it('cancel button calls onCancel', async () => {
    const user = userEvent.setup()
    const onCancel = vi.fn()
    const files: ImportFileEntry[] = [{ name: 'a.md', status: 'downloading' }]
    render(<ImportProgress files={files} onCancel={onCancel} />)
    await user.click(screen.getByRole('button', { name: 'Cancel remaining imports' }))
    expect(onCancel).toHaveBeenCalled()
  })

  it('auto-closes 2s after completion', async () => {
    vi.useFakeTimers()
    const onComplete = vi.fn()
    const files: ImportFileEntry[] = [{ name: 'a.md', status: 'done' }]
    render(<ImportProgress files={files} onComplete={onComplete} />)
    expect(onComplete).not.toHaveBeenCalled()
    act(() => { vi.advanceTimersByTime(2000) })
    expect(onComplete).toHaveBeenCalled()
  })
})

// ─── GoogleDriveImport orchestrator ─────────────────────────────────────

describe('GoogleDriveImport', () => {
  it('shows connect step first, then picker after connecting', async () => {
    const user = userEvent.setup()
    vi.spyOn(window, 'open').mockReturnValue({ closed: false, close: vi.fn() } as any)
    render(<GoogleDriveImport projectId="p1" />)
    expect(await screen.findByRole('button', { name: 'Connect to Google Drive' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Connect to Google Drive' }))
    await waitFor(() => expect(apiMock.getGoogleAuthUrl).toHaveBeenCalled())
    act(() => {
      window.dispatchEvent(
        new MessageEvent('message', {
          origin: window.location.origin,
          data: { type: 'google-auth-callback', code: 'c' },
        }),
      )
    })
    // Picker now visible with file list.
    expect(await screen.findByText('Notes.md')).toBeInTheDocument()
    vi.restoreAllMocks()
  })
})
