// Capture the real quickstart outputs. Only render reviewed excerpts from the synthetic example.
import assert from 'node:assert/strict'
import {execFileSync, spawnSync} from 'node:child_process'
import {mkdtempSync,readFileSync,writeFileSync,unlinkSync} from 'node:fs'
import {resolve} from 'node:path'
import {route} from './edit.mjs'

function session(out) {
  const cwd=mkdtempSync(out+'/sample-')
  const env={...process.env,PYTHONPATH:process.cwd(),PYTHONDONTWRITEBYTECODE:'1'}
  const path=cwd+'/model.json'
  function run(command,status=0) {
    const [program,...args]=command.split(' ')
    const result=spawnSync('python3',program==='trust'?[resolve('trust'),...args]:args,
      {cwd,env,encoding:'utf8'})
    assert.equal(result.status,status,command)
    return (result.stdout+result.stderr).trim()
  }
  run('trust quickstart')
  const original=JSON.parse(readFileSync(path))
  const first=run('trust check')
  const changed={weights:[3,-2],bias:-1}
  writeFileSync(path,JSON.stringify(changed)+'\n')
  const stale=run('trust check',1)
  const explain=run('trust explain model.json')
  run('python evaluation.py')
  const last=run('trust check')
  assert.ok(first.includes('TRUST check passed')&&first===last)
  assert.ok(stale.includes('Changed inputs: model.json')&&stale.includes('TRUST check failed'))
  const details=explain.split('\n').filter(line=>/^(Previous hash|Current hash|Status)/.test(line))
  assert.equal(details.length,3)
  assert.match(details[2],/STALE/)
  const verdict=first.split('\n').at(-1)
  return [
    [5,0,'Start with a passing check.',original,'trust check',first,verdict],
    [4,1,'Change the model.',changed,'','', 'Save new weights and bias in model.json.'],
    [6,1,'The report belongs to the old file.',changed,'trust check',stale,'Changed inputs: model.json. TRUST check failed.'],
    [5,1,'Review the two fingerprints.',changed,'trust explain model.json',details.join('\n'),details.join('\n')],
    [7,2,'Evaluate again after review.',changed,'python evaluation.py\n$ trust check',last,verdict],
    [5,4,'Try it in an empty directory.',changed,'python -m pip install trust-ai-engineering\n$ trust quickstart\n$ trust check','',route]
  ]
}

export async function workflow({out,browser,sans,mono,music,stamp,accents}) {
  const shots=session(out), base=out+'/workflow'
  const page=await browser.newPage({viewport:{width:1920,height:1080}})
  await page.setContent(`<style>
    @font-face{font-family:m;src:url(${sans});font-weight:200 800}
    @font-face{font-family:c;src:url(${mono})}
    body{margin:84px 110px;font:700 32px m;color:#f4f8ff;background:radial-gradient(ellipse at top right,#112745,#030711 65%)}
    header,footer{display:flex;align-items:center;justify-content:space-between}
    header span,footer{font:28px c;color:#b6c6e0}
    h1{font-size:78px;letter-spacing:-.04em;margin:54px 0}
    main{display:grid;grid-template-columns:35% 65%;height:580px;background:#050b15;border:2px solid #273750;border-radius:26px;overflow:hidden}
    section:first-child{border-right:2px solid #273750;background:#0b1422}
    h2{margin:0;padding:20px 40px;font:30px c;color:#b6c6e0;border-bottom:2px solid #273750}
    pre{margin:32px 40px;white-space:pre-wrap;font:34px/1.46 c}
    #json{font-size:32px;line-height:1.8}
    b,#cmd,footer strong{color:var(--accent)}
    #cmd:after{content:'';display:inline-block;width:17px;height:34px;background:currentColor;vertical-align:middle}
    footer{margin-top:46px}
  </style><header>T.R.U.S.T.<span>CLASSIFIER　 /　 LOCAL WORKFLOW</span></header><h1></h1>
  <main><section><h2>model.json</h2><pre id="json"></pre></section>
  <section><h2>Terminal</h2><pre id="cmd"></pre><pre id="output"></pre></section></main>
  <footer><span></span><strong></strong></footer>`)
  const captions=['WEBVTT\n'], concat=['ffconcat version 1.0']
  let t=0,index=0
  for(const [j,[duration,state,title,model,command,output,note]] of shots.entries()){
    const text=JSON.stringify(model,null,2).replace(/\[\s+(-?\d+),\s+(-?\d+)\s+\]/,'[$1, $2]')
    await page.evaluate(([title,text,color,step,route])=>{
      document.body.style.setProperty('--accent',color)
      document.querySelector('h1').textContent=title
      const editor=document.querySelector('#json')
      editor.replaceChildren()
      for(const part of text.split(/(-?\d+)/)){
        const el=document.createElement(/^-?\d+$/.test(part)?'b':'span')
        el.textContent=part
        editor.append(el)
      }
      document.querySelector('footer span').textContent='0'+step+' / 06'
      document.querySelector('footer strong').textContent=route
    },[title,text,accents[state],j+1,route])
    await page.evaluate(()=>document.fonts.ready)
    const frames=command?Math.min(12,command.length):0
    for(let f=0;f<=frames;f++){
      const typed=command?'$ '+command.slice(0,Math.ceil(command.length*f/frames)):''
      await page.evaluate(([cmd,data])=>{
        document.querySelector('#cmd').textContent=cmd
        document.querySelector('#output').textContent=data
        for(const el of document.querySelectorAll('section')){
          if(el.scrollHeight>el.clientHeight||el.scrollWidth>el.clientWidth)throw Error('Clipped terminal')
        }
      },[typed,f===frames?output:''])
      const name='capture-'+(index++)+'.png'
      await page.screenshot({path:out+'/'+name})
      concat.push('file '+name,'duration '+(f===frames?duration-frames*.08:.08))
      if(j===shots.length-1&&f===frames)concat.push('file '+name)
    }
    captions.push(stamp(t)+' --> '+stamp(t+duration)+'\n'+[title,command,note].filter(Boolean).join('\n')+'\n')
    t+=duration
  }
  await page.close()
  writeFileSync(base+'.txt',concat.join('\n')+'\n')
  writeFileSync(base+'.vtt',captions.join('\n'))
  music(base,shots,t)
  execFileSync('ffmpeg',['-v','error','-y','-f','concat','-safe','0','-i',base+'.txt',
    '-f','s16le','-ar','48000','-ac','1','-i',base+'.pcm','-t',String(t),'-vf','fps=25',
    '-c:v','libx264','-crf','17','-pix_fmt','yuv420p','-map_metadata','-1','-c:a','aac',
    '-b:a','144k','-movflags','+faststart',base+'.mp4'])
  unlinkSync(base+'.pcm')
}
