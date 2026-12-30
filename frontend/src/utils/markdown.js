/**
 * Agent 回复的安全 Markdown 子集渲染。
 *
 * 后端大模型回复可能包含标题、列表、加粗与行内代码。这里先转义全部 HTML，
 * 再只生成固定白名单标签，不使用第三方渲染器，也不支持原始 HTML / 链接。
 */

const ESCAPE_MAP = {
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;',
}

function escapeHtml(value) {
  return String(value || '').replace(/[&<>"']/g, (char) => ESCAPE_MAP[char])
}

function inline(value) {
  return value
    .replace(/`([^`\n]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
}

export function renderMarkdown(source) {
  const lines = escapeHtml(String(source || '').replace(/\r\n?/g, '\n')).split('\n')
  const html = []
  let paragraph = []
  let listType = ''
  let listItems = []
  let inCode = false
  let codeLines = []

  const flushParagraph = () => {
    if (!paragraph.length) return
    html.push(`<p>${paragraph.map(inline).join('<br>')}</p>`)
    paragraph = []
  }
  const flushList = () => {
    if (!listType || !listItems.length) {
      listType = ''
      listItems = []
      return
    }
    html.push(`<${listType}>${listItems.join('')}</${listType}>`)
    listType = ''
    listItems = []
  }
  const flushBlocks = () => {
    flushParagraph()
    flushList()
  }

  for (const line of lines) {
    if (/^\s*```/.test(line)) {
      if (inCode) {
        html.push(`<pre><code>${codeLines.join('\n')}</code></pre>`)
        codeLines = []
      } else {
        flushBlocks()
      }
      inCode = !inCode
      continue
    }
    if (inCode) {
      codeLines.push(line)
      continue
    }
    if (!line.trim()) {
      flushBlocks()
      continue
    }
    const heading = line.match(/^\s*#{1,4}\s+(.+)$/)
    if (heading) {
      flushBlocks()
      html.push(`<h4>${inline(heading[1])}</h4>`)
      continue
    }
    if (/^\s*([-*_])\s*\1\s*\1[\s\S]*$/.test(line)) {
      flushBlocks()
      html.push('<hr>')
      continue
    }
    const unordered = line.match(/^\s*[-*+]\s+(.+)$/)
    const ordered = unordered ? null : line.match(/^\s*\d+[.)]\s+(.+)$/)
    if (unordered || ordered) {
      flushParagraph()
      const desiredType = unordered ? 'ul' : 'ol'
      if (listType && listType !== desiredType) flushList()
      listType = desiredType
      listItems.push(`<li>${inline((unordered || ordered)[1])}</li>`)
      continue
    }
    flushList()
    paragraph.push(line.trim())
  }

  if (inCode) html.push(`<pre><code>${codeLines.join('\n')}</code></pre>`)
  flushBlocks()
  return html.join('')
}
