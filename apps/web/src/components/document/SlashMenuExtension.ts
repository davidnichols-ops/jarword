/** SlashMenuExtension — TipTap extension that powers the slash command menu.
 *
 * When the user types `/` at the start of a line or after whitespace, the
 * extension opens a floating menu of block types. As the user continues
 * typing, the query is used to fuzzy-filter the options. Arrow keys navigate,
 * Enter selects, Escape closes.
 *
 * State (open/closed, query, selected index, cursor coordinates) is stored on
 * the extension's storage object so the React component can read it and react
 * to changes via a lightweight subscribe/emit pattern.
 */

import { Extension } from '@tiptap/core'

export interface SlashMenuState {
  /** Whether the menu is currently open. */
  open: boolean
  /** The query string typed after `/` (not including the slash). */
  query: string
  /** Index of the currently highlighted item. */
  selectedIndex: number
  /** Cursor coordinates (viewport-relative) for positioning the menu. */
  coords: { top: number; left: number } | null
  /** Range start position of the `/` character in the editor. */
  rangeStart: number
}

export const INITIAL_STATE: SlashMenuState = {
  open: false,
  query: '',
  selectedIndex: 0,
  coords: null,
  rangeStart: -1,
}

type Listener = (state: SlashMenuState) => void

/** A simple pub/sub wrapper around the menu state so React can subscribe. */
class SlashMenuStore {
  private state: SlashMenuState = { ...INITIAL_STATE }
  private listeners = new Set<Listener>()

  getState(): SlashMenuState {
    return this.state
  }

  setState(patch: Partial<SlashMenuState>): void {
    this.state = { ...this.state, ...patch }
    this.emit()
  }

  subscribe(listener: Listener): () => void {
    this.listeners.add(listener)
    return () => {
      this.listeners.delete(listener)
    }
  }

  private emit(): void {
    for (const listener of this.listeners) {
      listener(this.state)
    }
  }
}

export const slashMenuStore = new SlashMenuStore()

/** Check whether the character immediately before `from` is a valid trigger
 * context for the slash menu (start of line or whitespace). */
function isValidTriggerContext(textBefore: string): boolean {
  if (textBefore.length === 0) return true
  const last = textBefore[textBefore.length - 1]
  return /\s/.test(last)
}

/** Read the current query (text after the `/` up to the cursor). */
function readQuery(editor: { state: { selection: { from: number }; doc: { textBetween: (a: number, b: number, c?: string) => string } } }, rangeStart: number): string {
  const from = editor.state.selection.from
  return editor.state.doc.textBetween(rangeStart, from, '')
}

export const SlashMenuExtension = Extension.create<{
  char: string
}>({
  name: 'slashMenu',

  addOptions() {
    return {
      char: '/',
    }
  },

  addStorage() {
    return {
      store: slashMenuStore,
    }
  },

  addCommands() {
    return {
      /** Open the slash menu at the current cursor position. */
      openSlashMenu:
        () =>
        ({ editor }) => {
          const { selection } = editor.state
          const coords = editor.view.coordsAtPos(selection.from)
          const textBefore = editor.state.doc.textBetween(
            0,
            selection.from - 1,
            ''
          )
          if (!isValidTriggerContext(textBefore)) return false
          slashMenuStore.setState({
            open: true,
            query: '',
            selectedIndex: 0,
            coords: { top: coords.bottom, left: coords.left },
            rangeStart: selection.from,
          })
          return true
        },
      /** Close the slash menu and reset state. */
      closeSlashMenu:
        () =>
        () => {
          slashMenuStore.setState({ ...INITIAL_STATE })
          return true
        },
      /** Update the query and recompute cursor coordinates. */
      updateSlashMenuQuery:
        () =>
        ({ editor }) => {
          const state = slashMenuStore.getState()
          if (!state.open) return false
          const query = readQuery(editor, state.rangeStart)
          const coords = editor.view.coordsAtPos(editor.state.selection.from)
          slashMenuStore.setState({
            query,
            selectedIndex: 0,
            coords: { top: coords.bottom, left: coords.left },
          })
          return true
        },
      /** Move the selection up/down within the menu. */
      moveSlashMenuSelection:
        (direction: 'up' | 'down') =>
        ({ editor }) => {
          const state = slashMenuStore.getState()
          if (!state.open) return false
          // The actual clamping against the filtered list length is done by
          // the React component via the onSelect callback; here we just emit
          // a raw movement and let the component clamp. We pass the editor so
          // the component can read the current filtered items.
          void editor
          const next =
            direction === 'up' ? state.selectedIndex - 1 : state.selectedIndex + 1
          slashMenuStore.setState({ selectedIndex: next })
          return true
        },
      /** Set the selected index explicitly (used by the React component
       *  to clamp/wrap after computing the filtered list length). */
      setSlashMenuSelection:
        (index: number) =>
        () => {
          slashMenuStore.setState({ selectedIndex: index })
          return true
        },
    }
  },

  addKeyboardShortcuts() {
    return {
      // Open the menu when `/` is typed in a valid context.
      '/': ({ editor }) => {
        const { selection } = editor.state
        const textBefore = editor.state.doc.textBetween(
          0,
          selection.from,
          ''
        )
        if (!isValidTriggerContext(textBefore)) return false
        const coords = editor.view.coordsAtPos(selection.from)
        slashMenuStore.setState({
          open: true,
          query: '',
          selectedIndex: 0,
          coords: { top: coords.bottom, left: coords.left },
          rangeStart: selection.from,
        })
        return false // let the `/` character be inserted
      },
      // Navigate up.
      ArrowUp: () => {
        const state = slashMenuStore.getState()
        if (!state.open) return false
        slashMenuStore.setState({ selectedIndex: state.selectedIndex - 1 })
        return true
      },
      // Navigate down.
      ArrowDown: () => {
        const state = slashMenuStore.getState()
        if (!state.open) return false
        slashMenuStore.setState({ selectedIndex: state.selectedIndex + 1 })
        return true
      },
      // Select the current item.
      Enter: () => {
        const state = slashMenuStore.getState()
        if (!state.open) return false
        // The React component listens for a "select" signal. We emit a
        // synthetic event by toggling a flag the component watches. Instead,
        // we dispatch a custom DOM event the component can listen for.
        window.dispatchEvent(new CustomEvent('slashmenu:select'))
        return true
      },
      // Close on Escape.
      Escape: () => {
        const state = slashMenuStore.getState()
        if (!state.open) return false
        slashMenuStore.setState({ ...INITIAL_STATE })
        return true
      },
    }
  },

  onUpdate() {
    // After each content update, refresh the query / close if needed.
    const state = slashMenuStore.getState()
    if (!state.open) return
    const editor = this.editor
    const { selection } = editor.state
    // If the cursor moved before the `/`, close the menu.
    if (selection.from < state.rangeStart) {
      slashMenuStore.setState({ ...INITIAL_STATE })
      return
    }
    const text = editor.state.doc.textBetween(state.rangeStart, selection.from, '')
    // Close if a space was typed (query contains whitespace).
    if (/\s/.test(text)) {
      slashMenuStore.setState({ ...INITIAL_STATE })
      return
    }
    const coords = editor.view.coordsAtPos(selection.from)
    slashMenuStore.setState({
      query: text,
      selectedIndex: 0,
      coords: { top: coords.bottom, left: coords.left },
    })
  },

  onBlur() {
    // Close the menu when the editor loses focus.
    slashMenuStore.setState({ ...INITIAL_STATE })
  },
})

// Augment the Commands interface so TypeScript knows about our commands.
declare module '@tiptap/core' {
  interface Commands<ReturnType> {
    slashMenu: {
      openSlashMenu: () => ReturnType
      closeSlashMenu: () => ReturnType
      updateSlashMenuQuery: () => ReturnType
      moveSlashMenuSelection: (direction: 'up' | 'down') => ReturnType
      setSlashMenuSelection: (index: number) => ReturnType
    }
  }
}
