// Offline film production. Run from the checkout after npm ci in web.
import { createRequire } from 'node:module'
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs'
import { spawnSync } from 'node:child_process'
import { resolve } from 'node:path'
const { chromium } = createRequire(resolve('web/package.json'))('playwright')
const out = resolve(process.argv[2])
const read = file => readFileSync(file,'utf8')
const data = JSON.parse(read('web/replay.json'))
const [original,stale,fresh,fifth]=data
const result = r => r.correct+'/'+r.total+' correct   /   '+r.passed+'/'+r.required+' tests'
const command='uvx --from trust-ai-engineering trust demo --fifth-case'
const hash = r=>r.sha256.slice(0,12)
const studio = 'media/studio/'
const run=(cmd,args,options={})=>{
  const result=spawnSync(cmd,args,{stdio:'inherit',...options})
  if(result.status!==0)throw Error(cmd+' failed '+result.status)
}
const browser=await chromium.launch()
const font=path=>'data:font/woff2;base64,'+readFileSync('web/node_modules/'+path).toString('base64')
const sans=font('@fontsource-variable/manrope/files/manrope-latin-wght-normal.woff2')
const mono=font('@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-400-normal.woff2')
const tags=['ORIGINAL','STALE REPORT','RE-EVALUATED','BELOW TARGET']
const scenes=[
  [0,'Four cases.\nFour correct.',result(original)],
  [1,'New model.\nSame labels.',result(stale)],
  [1,'Old report.','Saved   '+hash(original)+'\nFile    '+hash(stale)],
  [2,'Run it again.',result(fresh)+'\nEvidence matches.'],
  [3,'One more input.','[−2, −3]   +1 → −1\nExpected positive. Got negative.'],
  [3,'Four out of five.',result(fifth)+'\nAccuracy   80% < 100%'],
  [0,'Try it offline.',command]
]
const walkthrough=[
  [0,'The fifth case','A synthetic classifier in T.R.U.S.T.'],
  [0,'Start offline.',command],
  [0,'A simple rule.','Predict positive if x > y.\nSend ties to review.'],
  [0,'Run four inputs.','Weights [1, −1]   bias 0\n'+result(original)],
  [0,'Save a report.','model.json\nSHA-256   '+hash(original)+'…'],
  [1,'Move the boundary.','Weights [3, −2]   bias −1\n'+result(stale)],
  [1,'The gate stops.','Changed inputs: model.json\nSaved   '+hash(original)+'\nFile    '+hash(stale)],
  [2,'Evaluate again.','Both hashes now match.\n'+result(fresh)],
  [2,'What did we miss?','We supply a fifth input.\nThe gate cannot invent test cases.'],
  [3,'Test [−2, −3].','Original   +1   positive\nChanged    −1   negative'],
  [3,'Below target.',result(fifth)+'\nAccuracy   80% < 100%'],
  [3,'Two questions.','Does the report match the model?\nDid we test the right inputs?'],
  [0,'Inspect the run.',command+' --json']
]
const color=['#8bffe1','#ffbc68','#8bffe1','#ff837a']
const smooth=n=>n*n*(3-2*n)
const fmt = n=>n.toFixed(6)
const plans={
  trailer:[1920,1080,60,24,scenes],
  vertical:[1080,1920,30,18,scenes.filter((_,i)=>i!==2)],
  feed:[1080,1350,30,21,scenes],
  square:[1080,1080,30,8,[scenes[0],scenes[1],scenes[5],scenes[6]]],
  guide:[1920,1080,30,65,walkthrough],
  teaser:[800,400,12,6,[scenes[0],scenes[1],scenes[5]]],
  social:[1280,640,1,1,[[1,'Your tests passed.\nYour model changed.','Catch stale AI evaluations in CI.']]],
  hero:[960,900,30,6,[[0]]],
  states:[1440,1350,1,4,data.map((_,i)=>[i])],
  gallery:[840,600,1,6,[0,3,1,2,0,3].map(i=>[i])]
}
function pcm(id,seconds,cuts) {
  const rate=48000, buf=Buffer.alloc(rate*seconds*2)
  const freq=[110,138.59,164.81,220,277.18,329.63,440]
  for(let i=0;i<buf.length/2;i++){
    const t=i/rate, u=t%(seconds/cuts), k=Math.floor(t*cuts/seconds)
    const tone=(f,time)=>Math.sin(Math.PI*2*f*time)
    const env=Math.min(1,t*4,(seconds-t)*2)
    const bed=.06*tone(55,t)*(.6+.4*tone(.16,t))+.029*tone(164.81,t)+.018*tone(220.2,t)
    const hit=.31*tone(61+70*Math.exp(-22*u),u)*Math.exp(-6*u)
    const bell=(.11*tone(freq[k%7]*2,u)+.041*tone(freq[k%7]*4.01,u))*Math.exp(-2.7*u)*Math.min(1,u*80)
    const pulse=.053*tone(freq[(Math.floor(t*4)+2)%7],t)*Math.exp(-19*(t%.25))*Math.min(1,(t%.25)*160)
    buf.writeInt16LE(Math.round((bed+hit+bell+pulse)*env*30000),2*i)
  }
  writeFileSync(out+'/'+id+'.pcm',buf)
}
for(const id of process.argv.slice(3)){
  const [w,h,fps,duration,list]=plans[id], n=fps*duration, wide=w>h*1.3, base=out+'/'+id
  const staticOnly=['social','gallery','states'].includes(id)
  const surface=['hero','gallery','states'].includes(id)
  const page=await browser.newPage({viewport:{width:w,height:h}})
  const params=[]
  for(let j=0;j<list.length;j++){
    const [state,title,copy]=list[j]
    const large=wide?h:w
    if(!surface){
      const code=copy.startsWith('uvx')
      const text=code?copy.replace(' trust demo','\ntrust demo').replace('engineering\n','engineering \\\n'):copy
      const size=Math.min(wide?.086:.077,(wide?.85:.86)/Math.max(...title.split('\n').map(s=>s.length)) * 1.85)
      await page.setContent(`<style>
        @font-face{font-family:m;src:url(`+sans+`);font-weight:200 800}
        @font-face{font-family:c;src:url(`+mono+`)}
        body{margin:0;color:#f3f7ff;font:700 `+large*.034+`px m;background:linear-gradient(`+(wide?'90deg,#030711 1%,#030711db 38%,transparent 60%':'180deg,#030711 1%,#030711bc 30%,transparent 55%')+`);height:100vh}
        main{position:absolute;left:6%;top:`+(wide?'46%':'25%')+`;transform:translateY(-42%);white-space:pre}
        b{position:absolute;top:6%;left:6%;letter-spacing:.015em}
        span{font:400 `+large*.022+`px c;color:`+color[state]+`;letter-spacing:.105em}
        h1{font-weight:750;font-size:`+size*large+`px;line-height:1.06;letter-spacing:-.047em;margin:.25em 0 .46em}
        pre{font:400 `+(large*(code?.029:.034))+`px/1.5 c;margin:0;color:#dce7fa}
        footer{font:400 `+large*.02+`px c;color:#b2caea;position:absolute;left:6%;bottom:6%}
        </style><b>T.R.U.S.T.</b><main><span></span><h1></h1><pre></pre></main><footer></footer>`)
      await page.evaluate(([title,text,tag,label])=>{
        for(const [name,s] of Object.entries({h1:title,pre:text,span:tag,footer:label}))document.querySelector(name).textContent=s
      },[title,text,id==='social'?'AI ENGINEERING    /    PYTHON CLI':tags[state],id==='social'?'THE FIFTH CASE    /    0.3.1':'THE FIFTH CASE    /    '+String(j+1).padStart(2,'0')+'   —   '+String(list.length).padStart(2,'0')])
      await page.evaluate(()=>document.fonts.ready)
      const overflow=await page.locator('main').evaluate(e=>e.getBoundingClientRect().right/innerWidth)
      if(overflow>(wide?.59:.975))throw Error(id+' copy too wide '+j+' '+overflow)
      await page.screenshot({path:base+j+'.png',omitBackground:true})
    }
    const start=Math.round(j*n/list.length), end=Math.round((j+1)*n/list.length)
    for(let frame=start;frame<end;frame++){
      const u=(frame-start)/(end-start),time=frame/fps, loop=id==='hero',angle=2*Math.PI*u
      const s=smooth(u), v=loop?Math.sin(angle):s
      let yaw=.54+.33*v+.08*(j%3),pitch=.49+.11*v, zoom=3.98+.19*v, gap=.445+.041*v
      let x=wide?.405:0,ypos=wide?.01:-.195, shift=state===1?1:0, fail=state===3?1:0
      if(id==='trailer'||id==='guide'){
        const macro=id==='trailer'?[0,2,4].includes(j):[0,4,6,9].includes(j)
        if(macro){zoom=1.87+.46*s;pitch=.86-.23*s;yaw=1.26-.48*v;ypos=-.29+.14*s;x=.49}
        else if(state===1){gap=.45+.14*v;shift=smooth(Math.min(1,u*2.8))}
        if(state===3&&macro){pitch=.4-.08*s;zoom=2.12+.32*s; ypos=-.14;x=.33;fail=smooth(Math.min(1,u*2.4))}
        if(state===2)shift=1-smooth(Math.min(1,u*2.5))
      }
      if(!wide&&!surface){zoom=4.65*h/w;ypos=-.197}
      if(surface){x=state===1?-.05:0;ypos=.014;zoom=4.38}
      if(loop){yaw=.71+.15*v;pitch=.53+.052*Math.cos(angle);gap=.46+.03*v}
      if(id==='gallery'){zoom=[2.2,3.65,2.42,3.51,1.81,2.17][j];pitch=[.85,.4,.54,.23,.85,.35][j];ypos=[-.27,.03,-.17,0,-.31,-.14][j];yaw=j*.21+.33}
      const light=staticOnly?1:loop?1:1-.2*Math.exp(-17*u)
      params.push([loop?angle:time*.64+1,yaw,pitch,zoom,gap,shift,fail,0,x,ypos,light,0].map(fmt).join(' '))
    }
  }
  await page.close()
  writeFileSync(base+'.cam',params.join('\n')+'\n')
  if(process.env.PREPARE)continue
  const args=['-v','error','-y','-f','rawvideo','-pix_fmt','rgba','-s',w+'x'+h,'-r',fps,'-i','pipe:0']
  if(!surface){
    // The slow image sequence advances on the same shot boundaries as the camera.
    args.push('-framerate',list.length+'/'+duration,'-i',base+'%d.png')
  }
  const sound=!surface&&!staticOnly&&id!=='teaser'
  if(sound){
    pcm(id,duration,list.length)
    args.push('-f','s16le','-ar','48000','-ac','1','-i',base+'.pcm')
  }
  if(!surface)args.push('-filter_complex','[0:v][1:v]overlay=format=auto[v]','-map','[v]')
  if(sound)args.push('-map','2:a','-c:a','aac','-b:a','144k')
  args.push('-map_metadata','-1','-frames:v',String(n))
  if(staticOnly) args.push('-threads','2',base+'-%d.png')
  else args.push('-c:v','libx264','-preset','veryfast','-crf',id==='guide'?'20':'17','-pix_fmt','yuv420p','-movflags','+faststart',base+'.mp4')
  console.log('Rendering',id)
  run('/bin/bash',['-c','set -eo pipefail; "$1/still" "$2" "$3" media/studio/optics.metal < "$4.cam" | ffmpeg "${@:5}"','film',out,String(w),String(h),base,...args])
}
await browser.close()
