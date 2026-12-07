// Copies the existing static workbench (browser training, semantic search, grounded generation) to /workbench/.
import { cpSync, existsSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const source = join(root, '..', 'frontend')
const target = join(root, 'dist', 'workbench')
if (!existsSync(source)) throw new Error('frontend/ not found')
cpSync(source, target, { recursive: true })
// Mark the legacy workbench as a nested app so crawlers prefer the new site.
const index = join(target, 'index.html')
writeFileSync(index, readFileSync(index, 'utf8').replace('<head>', '<head>\n    <meta name="robots" content="noindex" />'))
console.log('Copied workbench to', target)
