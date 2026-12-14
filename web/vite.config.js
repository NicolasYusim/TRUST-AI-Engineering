import {documents} from "./pages.mjs"
import { defineConfig } from 'vite'
import tailwindcss from '@tailwindcss/vite'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'

const source = readFileSync('../case-studies/external/micrograd/overlay/model.json','utf8')
const model = JSON.parse(source)
const doubled = { ...model, weights: model.weights.map(n => n * 2) }
const sha = value => createHash('sha256').update(value).digest('hex')
const frames = [source, JSON.stringify(doubled,null,2)+'\n', JSON.stringify(model,null,2)+'\n']
  .map(text => ({ ...JSON.parse(text), digest: sha(text) }))

export default defineConfig({
  base: './',
  build: {
    rollupOptions: {
      onwarn(warning, warn) {
        if (warning.code === 'MODULE_LEVEL_DIRECTIVE' && warning.message.includes('use client')) return
        warn(warning)
      }
    }
  },
  plugins: [tailwindcss(),documents(), {
    name: 'font-notices',
    generateBundle() {
      for (const [family, dir] of Object.entries({manrope:'@fontsource-variable/manrope',plex:'@fontsource/ibm-plex-mono'})) {
        this.emitFile({type:'asset', fileName:'licenses/'+family+'.txt', source:readFileSync('node_modules/'+dir+'/LICENSE')})
      }
    }
  }],
  define: { __MODELS__: JSON.stringify(frames) }
})
