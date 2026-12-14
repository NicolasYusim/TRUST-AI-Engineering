import { readFileSync } from 'node:fs'
import { marked } from 'marked'

export const routes = {
  Home:'docs',Quickstart:'docs/quickstart',CLI:'docs/cli',Actions:'docs/github-actions',
  Integrations:'docs/integrations',Privacy:'docs/privacy',Experiments:'experiments',
  Full:'docs/full',Metrics:'docs/metrics',Boundary:'docs/fifth-case',Troubleshooting:'docs/troubleshooting',
  Media:'media',Changes:'changelog'
}
const site='https://nicolasyusim.github.io/TRUST-AI-Engineering/'
const descriptions={
  Home:'Start with the Python CLI, run an offline demo and check your first AI evaluation in CI.',
  Quickstart:'Change a classifier, inspect the stale report and record a fresh evaluation in your own project.',
  CLI:'Choose the right command for a saved report, a specific run or a comparison of two profiles.',
  Actions:'Check AI evaluations on pull requests and upload SARIF findings with GitHub Actions.',
  Integrations:'Import Promptfoo or DeepEval results and set a classification threshold on a reviewed dataset.',
  Privacy:'Review sensitive test IDs, published run data and compatibility before upgrading T.R.U.S.T.',
  Experiments:'Reproduce the micrograd experiment, ticket routing results and archived model comparisons.',
  Full:'Create an offline classifier project with a reviewed dataset, component inventory and evaluation profile.',
  Metrics:'Choose precision, recall or F1 and check class support before accepting a passing score.',
  Boundary:'See why two models can agree on four inputs and disagree on the fifth.',
  Troubleshooting:'Investigate stale inputs, failed checks and missing test outcomes in your repository.',
  Media:'Watch a model edit invalidate a real evaluation, then follow the terminal steps to refresh it.',
  Changes:'See what changed in test timeouts, the first check and the fifth case in T.R.U.S.T. 0.3.3.'
}
export function documents() {
  return {name:'project-docs',enforce:'post',generateBundle(_,bundle) {
    const css=Object.keys(bundle).find(key=>key.endsWith('.css'))
    for(const [slug,route] of Object.entries(routes)){
      const base='../'.repeat(route.split('/').length)
      const md=readFileSync('../docs/site/'+slug+'.md','utf8')
      const title=md.split('\n')[0].slice(2)
      const description=descriptions[slug]
      if(!description)throw Error('Missing preview for '+slug)
      const url=site+route+'/'
      const image=site+(slug==='Media'?'films/trailer.jpg':'social.png')
      const body=marked.parse(md).replace(/href="(\w+)\.md"/g,(_,name)=>{
        if(!routes[name])throw Error('Unknown document '+name)
        return 'href="'+base+routes[name]+'/"'
      })
      const content=slug==='Media'?screening(base,body):body
      const html=`<!doctype html><html lang="en"><head><meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <title>${title} · T.R.U.S.T.</title><link rel="stylesheet" href="${base+css}">
        <link rel="icon" href="${base}mark.svg"><link rel="canonical" href="${url}">
        <meta name="description" content="${description}">
        <meta property="og:title" content="${title} · T.R.U.S.T.">
        <meta property="og:description" content="${description}">
        <meta property="og:image" content="${image}"><meta property="og:url" content="${url}">
        <meta name="twitter:card" content="summary_large_image">
        <meta name="twitter:title" content="${title} · T.R.U.S.T.">
        <meta name="twitter:description" content="${description}"><meta name="twitter:image" content="${image}">
        </head><body class="docs">
        <header><a class="brand" href="${base}"><img src="${base}mark.svg" width="38" height="38" alt="">T.R.U.S.T.</a></header>
        <div class="reader"><nav aria-label="Documentation">${Object.entries(routes).map(([key,path])=>
        '<a '+(slug===key?'aria-current="page" ':'')+'href="'+base+path+'/">'+(key==='Media'?'Films':key)+'</a>').join('')}</nav>
        <main>${content}</main></div>
        <footer><a href="${base}#fifth">Replay the experiment →</a></footer></body></html>`
      this.emitFile({type:'asset',fileName:route+'/index.html',source:html})
    }
  }}
}

function screening(base,body){
  const catalog=JSON.parse(readFileSync('films.json'))
  const formats={trailer:'Trailer',workflow:'Terminal workflow',vertical:'Vertical',feed:'Feed',square:'Square',guide:'Walkthrough'}
  const cards=Object.entries(catalog).map(([id,file])=>{
    const path=base+'films/'+id
    const lines=readFileSync('public/films/'+id+'.vtt','utf8').split('\n')
      .filter(line=>!line.includes('-->')&&line!=='WEBVTT').join('\n')
      .replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
    return `<article class="film" id="${id}">
        <h2>${formats[id]} · ${Math.round(file.seconds)}s</h2>
        <video style="--frame:${file.width}/${file.height}" controls playsinline preload="none" aria-label="${formats[id]}" poster="${path}.jpg">
          <source src="${path}.mp4" type="video/mp4">
          ${id==='trailer'?'<source src="'+path+'.webm" type="video/webm">':''}
          <track kind="captions" label="English" srclang="en" src="${path}.vtt">
        </video>
        <details><summary>Read transcript</summary><pre>${lines}</pre></details>
      </article>`
  }).join('')
  const tabs=Object.entries(formats).map(([key,title])=>'<a href="#'+key+'">'+title+'</a>').join('')
  const [intro,links]=body.split('<!-- films -->')
  if(!links)throw Error('Missing films marker')
  return intro+'<div class="formats">'+tabs+'</div><div class="films">'+cards+'</div>'+
    '<p>These films use synthetic data and original instrumental audio. Credit T.R.U.S.T. contributors.</p>'
}
