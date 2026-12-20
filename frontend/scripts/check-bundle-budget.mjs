import fs from 'node:fs'
import path from 'node:path'
import zlib from 'node:zlib'
import { fileURLToPath } from 'node:url'

const BUDGET_KB = 150

const scriptDir = path.dirname(fileURLToPath(import.meta.url))
const distDir = path.resolve(scriptDir, '..', 'dist')
const indexPath = path.join(distDir, 'index.html')

if (!fs.existsSync(indexPath)) {
  const msg = `Missing ${indexPath}. Run "npm run build" before checking the bundle budget.`
  console.error(msg)
  if (process.env.GITHUB_ACTIONS) console.log(`::error title=Bundle budget::${msg}`)
  process.exit(1)
}

const html = fs.readFileSync(indexPath, 'utf8')
const assetPaths = new Set(['index.html'])

const patterns = [
  /<script\b[^>]*\btype=["']module["'][^>]*\bsrc=["']([^"']+)["'][^>]*>/gi,
  /<script\b[^>]*\bsrc=["']([^"']+)["'][^>]*\btype=["']module["'][^>]*>/gi,
  /<link\b[^>]*\brel=["']modulepreload["'][^>]*\bhref=["']([^"']+)["'][^>]*>/gi,
  /<link\b[^>]*\bhref=["']([^"']+)["'][^>]*\brel=["']modulepreload["'][^>]*>/gi,
  /<link\b[^>]*\brel=["']stylesheet["'][^>]*\bhref=["']([^"']+)["'][^>]*>/gi,
  /<link\b[^>]*\bhref=["']([^"']+)["'][^>]*\brel=["']stylesheet["'][^>]*>/gi,
]

for (const re of patterns) {
  for (const match of html.matchAll(re)) {
    const raw = match[1].trim()
    if (!raw || /^(https?:)?\/\//i.test(raw) || raw.startsWith('data:')) continue
    const rel = raw.replace(/^\/+/, '').split(/[?#]/)[0]
    if (rel) assetPaths.add(rel)
  }
}

const rows = []
let totalRaw = 0
let totalGzip = 0

for (const rel of assetPaths) {
  const full = path.resolve(distDir, rel)
  if (!full.startsWith(distDir + path.sep) && full !== indexPath) {
    console.error(`Refusing asset outside dist: ${rel}`)
    process.exit(1)
  }
  const buf = fs.readFileSync(full)
  const gz = zlib.gzipSync(buf, { level: 9 })
  totalRaw += buf.length
  totalGzip += gz.length
  rows.push({ file: rel, rawKb: buf.length / 1000, gzipKb: gz.length / 1000 })
}

const fileWidth = Math.max(4, ...rows.map((r) => r.file.length))
console.log(`${'File'.padEnd(fileWidth)}  ${'Raw (kB)'.padStart(10)}  ${'Gzip (kB)'.padStart(10)}`)
console.log(`${'-'.repeat(fileWidth)}  ${'-'.repeat(10)}  ${'-'.repeat(10)}`)
for (const r of rows) {
  console.log(`${r.file.padEnd(fileWidth)}  ${r.rawKb.toFixed(2).padStart(10)}  ${r.gzipKb.toFixed(2).padStart(10)}`)
}
console.log(`${'-'.repeat(fileWidth)}  ${'-'.repeat(10)}  ${'-'.repeat(10)}`)

const totalRawKb = totalRaw / 1000
const totalGzipKb = totalGzip / 1000
console.log(`${'Total'.padEnd(fileWidth)}  ${totalRawKb.toFixed(2).padStart(10)}  ${totalGzipKb.toFixed(2).padStart(10)}`)

const summary = `Home initial payload: ${totalGzipKb.toFixed(2)} kB gzip / budget ${BUDGET_KB} kB`
console.log(summary)

if (totalGzipKb > BUDGET_KB) {
  if (process.env.GITHUB_ACTIONS) console.log(`::error title=Bundle budget::${summary}`)
  process.exit(1)
}

if (process.env.GITHUB_ACTIONS) console.log(`::notice title=Bundle budget::${summary}`)
