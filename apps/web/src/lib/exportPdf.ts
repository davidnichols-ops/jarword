/** exportPdf — export a document to PDF via the browser print API.
 *
 * Approach: create a hidden iframe, clone the document content into it, apply
 * print-specific CSS (including KaTeX styles), and call the iframe's
 * `contentWindow.print()`. The browser's "Save as PDF" dialog lets the user
 * produce a PDF file.
 *
 * MAOS task #601.
 */

/** KaTeX CSS — inlined so the print iframe (which has no access to the app's
 * bundled styles) can render math. We import the raw CSS string at build time
 * via Vite's `?inline` suffix. */
import katexCssRaw from 'katex/dist/katex.min.css?inline'

/** Print-specific styles applied inside the export iframe. */
const printStyles = `
@page {
  margin: 2cm;
}

html, body {
  margin: 0;
  padding: 0;
  background: #ffffff;
  color: #000000;
  font-family: Georgia, 'Times New Roman', serif;
  font-size: 12pt;
  line-height: 1.5;
}

/* Headings hierarchy */
h1 {
  font-size: 24pt;
  font-weight: 700;
  page-break-before: always;
  margin-top: 0;
  margin-bottom: 0.5em;
}
/* First h1 should not force a page break (it's already at the top) */
h1:first-of-type {
  page-break-before: avoid;
}
h2 {
  font-size: 20pt;
  font-weight: 700;
  page-break-after: avoid;
  margin-top: 1.2em;
  margin-bottom: 0.4em;
}
h3 {
  font-size: 16pt;
  font-weight: 700;
  page-break-after: avoid;
  margin-top: 1em;
  margin-bottom: 0.3em;
}
h4, h5, h6 {
  font-size: 13pt;
  font-weight: 700;
  page-break-after: avoid;
  margin-top: 0.8em;
  margin-bottom: 0.2em;
}

p {
  margin: 0 0 0.8em 0;
  orphans: 3;
  widows: 3;
}

/* Code blocks */
pre {
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  font-size: 10pt;
  background: #f4f4f4;
  border: 1px solid #d0d0d0;
  border-radius: 4px;
  padding: 0.6em 0.8em;
  overflow-x: auto;
  white-space: pre-wrap;
  page-break-inside: avoid;
}
code {
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  font-size: 10pt;
}
p code, li code {
  background: #f4f4f4;
  padding: 0.1em 0.3em;
  border-radius: 3px;
}

/* Blockquotes */
blockquote {
  font-style: italic;
  border-left: 3px solid #999;
  margin: 0 0 0.8em 0;
  padding: 0.2em 0 0.2em 1em;
  color: #333;
  page-break-inside: avoid;
}

/* Lists */
ul, ol {
  margin: 0 0 0.8em 0;
  padding-left: 1.5em;
}
li {
  margin-bottom: 0.2em;
}

/* Task lists (TipTap) */
ul[data-type="taskList"] {
  list-style: none;
  padding-left: 0;
}
ul[data-type="taskList"] li {
  display: flex;
  align-items: flex-start;
  gap: 0.4em;
}
ul[data-type="taskList"] li > label {
  flex-shrink: 0;
}

/* Tables */
table {
  border-collapse: collapse;
  width: 100%;
  margin: 0 0 0.8em 0;
  page-break-inside: avoid;
}
th, td {
  border: 1px solid #999;
  padding: 0.3em 0.6em;
  text-align: left;
}
th {
  background: #eee;
  font-weight: 700;
}

/* Links — show URL in parentheses after the link text (print-only) */
a {
  color: #000;
  text-decoration: underline;
}
a[href]::after {
  content: " (" attr(href) ")";
  font-size: 9pt;
  color: #555;
}
/* Don't show URL for anchor-only links */
a[href^="#"]::after,
a[href^="javascript:"]::after {
  content: "";
}

/* Images — max width, centered */
img {
  max-width: 100%;
  height: auto;
  display: block;
  margin: 0.8em auto;
  page-break-inside: avoid;
}

/* Horizontal rules */
hr {
  border: none;
  border-top: 1px solid #999;
  margin: 1.2em 0;
}

/* KaTeX math — ensure it renders. The full KaTeX CSS is appended below. */
.katex {
  font-size: 1.1em;
}
.katex-display {
  margin: 0.8em 0;
  page-break-inside: avoid;
}

/* ProseMirror editor wrapper — strip editor-specific styling */
.ProseMirror {
  outline: none;
  min-height: auto;
}

/* Hide editor placeholder text in print output */
.ProseMirror p.is-editor-empty:first-child::before {
  content: "";
}

/* KaTeX CSS (inlined) */
${katexCssRaw}
`

/**
 * Export the given document content to PDF using the browser's print API.
 *
 * @param title   The document title (used for the PDF page title / filename).
 * @param content The HTMLElement whose `innerHTML` will be cloned into the
 *                print iframe.
 * @returns A promise that resolves once the print dialog has been triggered.
 */
export async function exportDocumentToPdf(
  title: string,
  content: HTMLElement,
): Promise<void> {
  const iframe = document.createElement('iframe')
  iframe.style.position = 'fixed'
  iframe.style.right = '0'
  iframe.style.bottom = '0'
  iframe.style.width = '0'
  iframe.style.height = '0'
  iframe.style.border = '0'
  document.body.appendChild(iframe)

  const doc = iframe.contentWindow!.document
  doc.open()
  doc.write(
    `<html><head><title>${escapeHtml(title)}</title><style>${printStyles}</style></head><body>${content.innerHTML}</body></html>`,
  )
  doc.close()

  // Give the browser a tick to lay out the cloned content before printing.
  await new Promise((resolve) => setTimeout(resolve, 50))

  iframe.contentWindow!.focus()
  iframe.contentWindow!.print()

  // Clean up after print. The delay accommodates the print dialog lifecycle.
  setTimeout(() => {
    if (iframe.parentNode) {
      document.body.removeChild(iframe)
    }
  }, 1000)
}

/** Escape HTML special characters in the title to avoid breaking the iframe. */
function escapeHtml(str: string): string {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

/** Exported for testing. */
export { printStyles as PRINT_STYLES }
