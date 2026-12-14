import { readFileSync } from 'node:fs'
import { marked } from 'marked'

export const routes = {
  Home:'docs',Quickstart:'docs/quickstart',CLI:'docs/cli',Actions:'docs/github-actions',
  Integrations:'docs/integrations',Privacy:'docs/privacy',Experiments:'experiments',
  Full:'docs/full',Metrics:'docs/metrics',Boundary:'docs/fifth-case',Troubleshooting:'docs/troubleshooting',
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
      const content=slug==='Media'?screening(base,body):body
      const html=`<!doctype html><html lang="en"><head><meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <title>${title} · T.R.U.S.T.</title><link rel="stylesheet" href="${base+css}">
        <link rel="icon" href="${base}mark.svg"><meta property="og:image" content="https://nicolasyusim.github.io/TRUST-AI-Engineering/social.png">
        </head><body class="docs">
        <header><a class="brand" href="${base}"><img src="${base}mark.svg" width="38" height="38" alt="">T.R.U.S.T.</a></header>
        <div class="reader"><nav aria-label="Documentation">${Object.entries(routes).map(([key,path])=>
        '<a '+(slug===key?'aria-current="page" ':'')+'href="'+base+path+'/">'+key+'</a>').join('')}</nav>
        <main>${content}</main></div>
        <footer><a href="${base}#fifth">Replay the experiment →</a></footer></body></html>`
      this.emitFile({type:'asset',fileName:route+'/index.html',source:html})
    }
  }}
}

function screening(base,body){
  const catalog=JSON.parse(readFileSync('public/films/catalog.json'))
  const formats={trailer:'Trailer',vertical:'Vertical',feed:'Feed',square:'Square',guide:'Walkthrough'}
  const cards=Object.entries(catalog).map(([id,file])=>{
    const path=base+'films/'+id
    const lines=readFileSync('public/films/'+id+'.vtt','utf8').split('\n')
      .filter(line=>!line.includes('-->')&&line!=='WEBVTT').join('\n')
      .replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
    return `<article class="film" id="${id}">
        <h2>${formats[id]} · ${Math.round(file.seconds)}s</h2>
        <video controls playsinline preload="none" aria-label="${formats[id]}" poster="${path}.jpg">
          <source src="${path}.mp4" type="video/mp4">
          ${id==='trailer'?'<source src="'+path+'.webm" type="video/webm">':''}
          <track kind="captions" label="English" srclang="en" src="${path}.vtt">
        </video>
        <a href="${file.url}">Download ${file.width} × ${file.height} · ${(file.size/1048576).toFixed(1)} MiB ↓</a>
        <details><summary>Read transcript</summary><pre>${lines}</pre></details>
      </article>`
  }).join('')
  const tabs=Object.entries(formats).map(([key,title])=>'<a href="#'+key+'">'+title+'</a>').join('')
  return body.split('<p><a href="https://nicolasyusim.github.io/TRUST-AI-Engineering/media/#trailer">')[0]+
    '<div class="formats">'+tabs+'</div><div class="films">'+cards+'</div>'+
    '<h2>Brand artwork</h2><div class="marks">'+['dark','light'].map(tone=>
      '<a download href="'+base+'wordmark-'+tone+'.svg"><img alt="Download the '+tone+' wordmark" src="'+base+'wordmark-'+tone+'.svg"></a>').join('')+
    '</div><a download href="'+base+'social.png">Download the social poster ↓</a><p>Credit T.R.U.S.T. contributors. The films use synthetic data and original instrumental audio.</p>'
}
