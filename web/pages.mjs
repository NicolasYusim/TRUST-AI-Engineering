import { readFileSync } from 'node:fs'
import { marked } from 'marked'

export const routes = {
  Home:'docs',Quickstart:'docs/quickstart',CLI:'docs/cli',Actions:'docs/github-actions',
  Integrations:'docs/integrations',Privacy:'docs/privacy',Experiments:'experiments',
  Media:'media',Changes:'changelog'
}
export function documents() {
  return {name:'project-docs',enforce:'post',generateBundle(_,bundle) {
    const css=Object.keys(bundle).find(key=>key.endsWith('.css'))
    for(const [slug,route] of Object.entries(routes)){
      const base='../'.repeat(route.split('/').length)
      const md=readFileSync('../docs/site/'+slug+'.md','utf8')
      const title=md.split('\n')[0].slice(2)
      const body=marked.parse(md).replace(/href="(\w+)\.md"/g,(_,name)=>{
        if(!routes[name])throw Error('Unknown document '+name)
        return 'href="'+base+routes[name]+'/"'
      })
      const html=`<!doctype html><html lang="en"><head><meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <title>${title} · T.R.U.S.T.</title><link rel="stylesheet" href="${base+css}">
        <link rel="icon" href="${base}mark.svg"><meta property="og:image" content="https://nicolasyusim.github.io/TRUST-AI-Engineering/social.png">
        </head><body class="docs">
        <header><a class="brand" href="${base}"><img src="${base}mark.svg" width="38" height="38" alt="">T.R.U.S.T.</a></header>
        <div class="reader"><nav aria-label="Documentation">${Object.entries(routes).map(([key,path])=>
        '<a '+(slug===key?'aria-current="page" ':'')+'href="'+base+path+'/">'+key+'</a>').join('')}</nav>
        <main>${slug==='Media'?'<img width="1280" height="640" src="'+base+'social.png" alt="Glass plates showing a stale evaluation">':''}${body}</main></div>
        <footer><a href="${base}#fifth">Replay the experiment →</a></footer></body></html>`
      this.emitFile({type:'asset',fileName:route+'/index.html',source:html})
    }
  }}
}
