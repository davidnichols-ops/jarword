import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { FindReplaceBar } from './FindReplaceBar'

vi.mock('../api/client', () => ({
  api: {
    findInDocument: vi.fn(),
    replaceInDocument: vi.fn(),
  },
}))

import { api } from '../api/client'

describe('FindReplaceBar', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders nothing when no project/document', () => {
    const { container } = render(<FindReplaceBar projectId={null} documentId={null} />)
    expect(container.querySelector('[data-testid="find-replace-bar"]')).toBeNull()
  })

  it('renders find bar when project and document are set', () => {
    render(<FindReplaceBar projectId="proj1" documentId="doc1" />)
    expect(screen.getByTestId('find-replace-bar')).toBeTruthy()
    expect(screen.getByTestId('find-input')).toBeTruthy()
  })

  it('finds matches on button click', async () => {
    vi.mocked(api.findInDocument).mockResolvedValue({
      matches: [{ char_start: 0, char_end: 5, text: 'Hello', groups: [] }],
      count: 1,
      content: 'Hello World',
      replaced: 0,
    })
    render(<FindReplaceBar projectId="proj1" documentId="doc1" />)

    fireEvent.change(screen.getByTestId('find-input'), { target: { value: 'Hello' } })
    fireEvent.click(screen.getByTestId('find-btn'))

    await waitFor(() => {
      expect(api.findInDocument).toHaveBeenCalledWith('proj1', 'doc1', 'Hello', {
        case_sensitive: false,
        whole_word: false,
        regex: false,
      })
    })

    await waitFor(() => {
      expect(screen.getByTestId('match-count')).toBeTruthy()
      expect(screen.getByTestId('match-count').textContent).toContain('1 match')
    })
  })

  it('shows replace row when toggle clicked', async () => {
    render(<FindReplaceBar projectId="proj1" documentId="doc1" />)

    expect(screen.queryByTestId('replace-row')).toBeNull()
    fireEvent.click(screen.getByTestId('toggle-replace'))
    expect(screen.getByTestId('replace-row')).toBeTruthy()
    expect(screen.getByTestId('replace-input')).toBeTruthy()
  })

  it('replaces first match on replace button', async () => {
    vi.mocked(api.replaceInDocument).mockResolvedValue({
      matches: [],
      count: 2,
      content: 'Hi World',
      replaced: 1,
    })
    render(<FindReplaceBar projectId="proj1" documentId="doc1" />)

    fireEvent.change(screen.getByTestId('find-input'), { target: { value: 'Hello' } })
    fireEvent.click(screen.getByTestId('toggle-replace'))
    fireEvent.change(screen.getByTestId('replace-input'), { target: { value: 'Hi' } })
    fireEvent.click(screen.getByTestId('replace-btn'))

    await waitFor(() => {
      expect(api.replaceInDocument).toHaveBeenCalledWith('proj1', 'doc1', 'Hello', 'Hi', {
        case_sensitive: false,
        whole_word: false,
        regex: false,
        replace_all: false,
        apply: true,
      })
    })

    await waitFor(() => {
      expect(screen.getByTestId('replace-count').textContent).toContain('Replaced 1')
    })
  })

  it('replaces all on replace all button', async () => {
    vi.mocked(api.replaceInDocument).mockResolvedValue({
      matches: [],
      count: 3,
      content: 'Hi Hi Hi',
      replaced: 3,
    })
    render(<FindReplaceBar projectId="proj1" documentId="doc1" />)

    fireEvent.change(screen.getByTestId('find-input'), { target: { value: 'Hello' } })
    fireEvent.click(screen.getByTestId('toggle-replace'))
    fireEvent.change(screen.getByTestId('replace-input'), { target: { value: 'Hi' } })
    fireEvent.click(screen.getByTestId('replace-all-btn'))

    await waitFor(() => {
      expect(api.replaceInDocument).toHaveBeenCalledWith('proj1', 'doc1', 'Hello', 'Hi', {
        case_sensitive: false,
        whole_word: false,
        regex: false,
        replace_all: true,
        apply: true,
      })
    })
  })

  it('toggles case sensitive option', async () => {
    render(<FindReplaceBar projectId="proj1" documentId="doc1" />)

    const toggle = screen.getByTestId('case-sensitive-toggle') as HTMLInputElement
    expect(toggle.checked).toBe(false)
    fireEvent.click(toggle)
    expect(toggle.checked).toBe(true)
  })

  it('toggles regex option', async () => {
    render(<FindReplaceBar projectId="proj1" documentId="doc1" />)

    const toggle = screen.getByTestId('regex-toggle') as HTMLInputElement
    expect(toggle.checked).toBe(false)
    fireEvent.click(toggle)
    expect(toggle.checked).toBe(true)
  })

  it('displays error on API failure', async () => {
    vi.mocked(api.findInDocument).mockRejectedValue(new Error('Search failed'))
    render(<FindReplaceBar projectId="proj1" documentId="doc1" />)

    fireEvent.change(screen.getByTestId('find-input'), { target: { value: 'test' } })
    fireEvent.click(screen.getByTestId('find-btn'))

    await waitFor(() => {
      expect(screen.getByText('Search failed')).toBeTruthy()
    })
  })
})
