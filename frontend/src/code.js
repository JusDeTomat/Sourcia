/** Syntax highlighting of source code (highlight.js, common languages only, to keep the app light). */
import hljs from 'highlight.js/lib/core'
import bash from 'highlight.js/lib/languages/bash'
import c from 'highlight.js/lib/languages/c'
import cpp from 'highlight.js/lib/languages/cpp'
import csharp from 'highlight.js/lib/languages/csharp'
import css from 'highlight.js/lib/languages/css'
import dart from 'highlight.js/lib/languages/dart'
import dos from 'highlight.js/lib/languages/dos'
import elixir from 'highlight.js/lib/languages/elixir'
import go from 'highlight.js/lib/languages/go'
import ini from 'highlight.js/lib/languages/ini'
import java from 'highlight.js/lib/languages/java'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import kotlin from 'highlight.js/lib/languages/kotlin'
import lua from 'highlight.js/lib/languages/lua'
import perl from 'highlight.js/lib/languages/perl'
import php from 'highlight.js/lib/languages/php'
import powershell from 'highlight.js/lib/languages/powershell'
import python from 'highlight.js/lib/languages/python'
import r from 'highlight.js/lib/languages/r'
import ruby from 'highlight.js/lib/languages/ruby'
import rust from 'highlight.js/lib/languages/rust'
import scala from 'highlight.js/lib/languages/scala'
import scss from 'highlight.js/lib/languages/scss'
import sql from 'highlight.js/lib/languages/sql'
import swift from 'highlight.js/lib/languages/swift'
import typescript from 'highlight.js/lib/languages/typescript'
import xml from 'highlight.js/lib/languages/xml'
import yaml from 'highlight.js/lib/languages/yaml'

const REGISTERED = { bash, c, cpp, csharp, css, dart, dos, elixir, go, ini, java, javascript, json, kotlin, lua, perl, php, powershell, python, r, ruby, rust, scala, scss, sql, swift, typescript, xml, yaml }
for (const [name, language] of Object.entries(REGISTERED)) hljs.registerLanguage(name, language)

/** File extension (or the language named after a ``` fence) -> [highlight.js language, name shown]. */
const LANGUAGES = {
  py: ['python', 'Python'], gd: ['python', 'GDScript'], js: ['javascript', 'JavaScript'], mjs: ['javascript', 'JavaScript'],
  cjs: ['javascript', 'JavaScript'], jsx: ['javascript', 'JSX'], ts: ['typescript', 'TypeScript'], tsx: ['typescript', 'TSX'],
  vue: ['xml', 'Vue'], svelte: ['xml', 'Svelte'], java: ['java', 'Java'], kt: ['kotlin', 'Kotlin'], kts: ['kotlin', 'Kotlin'],
  scala: ['scala', 'Scala'], go: ['go', 'Go'], rs: ['rust', 'Rust'], c: ['c', 'C'], h: ['c', 'C'], cc: ['cpp', 'C++'],
  cpp: ['cpp', 'C++'], hpp: ['cpp', 'C++'], cs: ['csharp', 'C#'], swift: ['swift', 'Swift'], rb: ['ruby', 'Ruby'],
  php: ['php', 'PHP'], pl: ['perl', 'Perl'], r: ['r', 'R'], sql: ['sql', 'SQL'], sh: ['bash', 'Shell'], bash: ['bash', 'Bash'],
  zsh: ['bash', 'Zsh'], ps1: ['powershell', 'PowerShell'], bat: ['dos', 'Batch'], json: ['json', 'JSON'], yaml: ['yaml', 'YAML'],
  yml: ['yaml', 'YAML'], toml: ['ini', 'TOML'], ini: ['ini', 'INI'], cfg: ['ini', 'Config'], conf: ['ini', 'Config'],
  xml: ['xml', 'XML'], html: ['xml', 'HTML'], css: ['css', 'CSS'], scss: ['scss', 'SCSS'], lua: ['lua', 'Lua'],
  dart: ['dart', 'Dart'], ex: ['elixir', 'Elixir'], exs: ['elixir', 'Elixir'], m: [null, 'Objective-C / MATLAB'],
  // Names written after ``` in Markdown
  python: ['python', 'Python'], javascript: ['javascript', 'JavaScript'], typescript: ['typescript', 'TypeScript'],
  shell: ['bash', 'Shell'], console: ['bash', 'Shell'], csharp: ['csharp', 'C#'], 'c++': ['cpp', 'C++'], rust: ['rust', 'Rust'],
  golang: ['go', 'Go'], ruby: ['ruby', 'Ruby'], powershell: ['powershell', 'PowerShell'], kotlin: ['kotlin', 'Kotlin'],
}

export const isCode = (extension) => Boolean(LANGUAGES[extension])
export const languageName = (extension) => LANGUAGES[extension]?.[1] || extension?.toUpperCase() || ''

const MAX_HIGHLIGHT = 400_000 // larger files are shown without colours (highlighting would be slow)

const escape = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

/** Highlighted HTML (highlight.js escapes the code itself), or the escaped code. */
export function highlight(code, extension) {
  const language = LANGUAGES[extension?.toLowerCase()]?.[0]
  if (!language || code.length > MAX_HIGHLIGHT) return escape(code)
  try {
    return hljs.highlight(code, { language, ignoreIllegals: true }).value
  } catch {
    return escape(code)
  }
}

/** The highlighted HTML cut into lines, each with its own opening and closing tags (comments and strings
 *  spanning several lines stay coloured). */
export function highlightLines(code, extension) {
  const lines = []
  const open = []
  let current = ''
  for (const [token] of highlight(code, extension).matchAll(/<span[^>]*>|<\/span>|\n|[^<\n]+/g)) {
    if (token === '\n') {
      lines.push(current + '</span>'.repeat(open.length))
      current = open.join('')
    } else {
      if (token.startsWith('<span')) open.push(token)
      else if (token === '</span>') open.pop()
      current += token
    }
  }
  lines.push(current + '</span>'.repeat(open.length))
  return lines
}
