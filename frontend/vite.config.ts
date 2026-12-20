import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig, loadEnv } from 'vite'
import { fileURLToPath } from 'node:url'
import { sharedFixtures } from './mock/server.ts'

export default defineConfig(({command, mode}) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_')
  const local = command === 'serve' || mode === 'demo'
  const flag = env.VITE_API_BASE_URL?.trim() || env.VITE_CONNECTED_DEMO === 'true'
    ? 'false' : env.VITE_USE_MOCKS ?? String(local)
  return {
    define: { 'import.meta.env.VITE_USE_MOCKS': JSON.stringify(flag) },
    server: { watch: {ignored: ['**/*.local/**']}, fs: { allow: ['.', ...['centres','shelters','volunteers','donations','requests','deliveries']
      .map(name=>fileURLToPath(new URL('../datasets/'+name+'.json',import.meta.url)))] } },
    plugins: [react(), tailwindcss(), sharedFixtures(flag === 'true')],
  }
})
