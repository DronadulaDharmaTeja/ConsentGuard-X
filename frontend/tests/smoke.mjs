import { createServer } from 'vite'
import assert from 'node:assert/strict'

const server = await createServer({ server: { port: 0, open: false } })
try {
  await server.listen()
  const base = server.resolvedUrls.local[0]
  for (const [path, marker] of [['/', 'ConsentGuard-X'], ['/src/main.tsx', 'createRoot'], ['/src/App.tsx', 'ConsentGuard-X']]) {
    const response = await fetch(new URL(path, base))
    assert.equal(response.status, 200)
    assert.ok((await response.text()).includes(marker))
  }
  console.log('Vite HTTP smoke check passed')
} finally {
  await server.close()
}

