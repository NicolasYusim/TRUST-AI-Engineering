import {createRequire} from 'node:module'
import {readFileSync,writeFileSync,unlinkSync} from 'node:fs'
import {spawnSync} from 'node:child_process'
import {resolve} from 'node:path'
import {workflow} from './workflow.mjs'
import {edits,route} from './edit.mjs'
const {chromium}=createRequire(resolve('web/package.json'))('playwright')
const out=resolve(process.argv[2])
const browser=await chromium.launch()
const font=path=>'data:font/woff2;base64,'+readFileSync('web/node_modules/'+path).toString('base64')
const sans=font('@fontsource-variable/manrope/files/manrope-latin-wght-normal.woff2')
const mono=font('@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-400-normal.woff2')
const names=['ORIGINAL','STALE REPORT','RE-EVALUATED','BELOW TARGET','T.R.U.S.T.']
const accents=['#81f5cd','#ffc378','#81f5cd','#ff948b','#9adaff']
const smooth=n=>n*n*(3-2*n)
const stamp=t=>new Date(1000*t).toISOString().slice(11,23)
function music(base,shots,seconds){
  const rate=48000,buf=Buffer.alloc(seconds*rate*2)
  const tone=(f,t)=>Math.sin(2*Math.PI*f*t)
  let i=0
  for(const [duration,state,,,shot] of shots){
    const note=[220,246.94,329.63,196,293.66][state]
    for(let j=0;j<duration*rate;j++,i++){
      const u=j/rate,t=i/rate
      const hush=shot==='between'&&state===2?.16:1
      const landing=shot==='lock'?.38:0
      const k=Math.max(0,u-landing)
      const env=Math.min(1,t*6,(seconds-t)*2,u*25,(duration-u)*12)
      const glass=(.13*tone(note*2,k)+.055*tone(note*4.013,k)+.04*tone(note*5.96,k))*Math.exp(-2.6*k)
      const bass=.31*tone((state===3?44:55)+65*Math.exp(-20*k),k)*Math.exp(-5*k)
      const tick=(shot==='lock'?.24:.04)*tone(1750,k)*Math.exp(-130*k)
      const pad=.082*tone(55,t)+.046*tone(110.15,t)+.04*tone(note,u)+.03*tone(164.81,t)
      buf.writeInt16LE(Math.round(30000*hush*env*(bass+glass+tick+pad)),i*2)
    }
  }
  writeFileSync(base+'.pcm',buf)
}
for(const id of process.argv.slice(3)){
  if(id==='workflow'){
    await workflow({out,browser,sans,mono,music,stamp,accents})
    continue
  }
  const [w,h,fps,shots]=edits[id],base=out+'/'+id,wide=w>h*1.3
  const seconds=shots.reduce((sum,row)=>sum+row[0],0), still=fps===1
  const surface=['gallery','states','hero'].includes(id),sound=!still&&!surface&&id!=='teaser'
  const page=await browser.newPage({viewport:{width:w,height:h}})
  const cam=[],titles=['ffconcat version 1.0'],captions=['WEBVTT\n']
  let elapsed=0
  for(const [j,[length,state,title,copy,shot]] of shots.entries()){
    const start=elapsed
    elapsed+=length
    const portrait=h>w, screen=shot==='screen'
    if(!surface){
      const text=copy.replace('engineering\n','engineering '+String.fromCharCode(92)+'\n')
      const scale=wide?h:w
      const width=wide?w*.51:w*.89
      const fit=(s,size,factor)=>Math.min(scale*size,width/Math.max(...s.split('\n').map(x=>x.length))/factor)
      const heading=fit(title,wide?.109:.092,.56)
      const small=fit(text,wide?.039:.041,.605)
      const top=wide?'50%':portrait&&h/w>1.4?'23%':'24%'
      await page.setContent(`<style>
        @font-face{font-family:m;src:url(${sans});font-weight:200 800}
        @font-face{font-family:c;src:url(${mono})}
        body{margin:0;color:#f4f8ff;font:700 ${scale*.033}px m;height:100vh;
        background:linear-gradient(${wide?'90deg,#02050b 0%,#02050be8 34%,transparent 65%':'180deg,#02050b 0%,#02050bef 26%,transparent 55%'})}
        b{position:absolute;left:5.5%;top:5%;letter-spacing:.11em}
        main{position:absolute;left:5.5%;top:${top};transform:translateY(-50%);white-space:pre}
        span,footer{font:400 ${scale*.023}px c;letter-spacing:.115em;color:${accents[state]}}
        h1{font:700 ${heading}px/1.04 m;letter-spacing:-.058em;margin:.24em 0 .38em}
        pre{font:400 ${small}px/1.44 c;margin:0;color:#e4eeff;${screen?'border-left:3px solid '+accents[state]+';padding-left:.65em;':''}}
        footer{position:absolute;bottom:5%;left:5.5%;color:#bccde5}
        footer.link{letter-spacing:0;font-size:3.6vmin;color:#9adaff}
        </style><b>T.R.U.S.T.</b><main><span></span><h1></h1><pre></pre></main><footer class="${shot==='mark'?'link':''}"></footer>`)
      await page.evaluate(([title,text,tag,label])=>{
        for(const [key,s] of Object.entries({h1:title,pre:text,span:tag,footer:label}))document.querySelector(key).textContent=s
      },[title,text,screen?'TERMINAL   /   '+names[state]:names[state],shot==='mark'?route:still?'AI ENGINEERING    /    0.3.3':'THE FIFTH CASE    /    '+String(j+1).padStart(2,'0')+' — '+String(shots.length).padStart(2,'0')])
      await page.evaluate(()=>document.fonts.ready)
      const [right,y]=await page.locator('main').evaluate(el=>[el.getBoundingClientRect().right/innerWidth,el.getBoundingClientRect().top/innerHeight])
      if(right>(wide?.61:.982)||y<.071)throw Error([id,j,right,y].join(' '))
      await page.screenshot({path:base+j+'.png',omitBackground:true})
      titles.push('file '+id+j+'.png','option framerate '+fps,'duration '+length)
      captions.push(stamp(start)+' --> '+stamp(elapsed)+'\n'+title.replaceAll('\n',' ')+'\n'+copy+(shot==='mark'?'\n'+route:'')+'\n')
    }
    for(let frame=0;frame<length*fps;frame++){
      const u=still?.58:frame/(length*fps), s=smooth(u),loop=id==='hero',a=2*Math.PI*u
      let yaw=.52+.32*s,pitch=.36+.12*s,gap=.37,zoom=3.81,variant=2
      let x=0,y=0,light=1
      if(shot==='split'){gap=.4;zoom=4.35;yaw=.88-.32*s;x=-.05}
      if(shot==='lock'){gap=.32+.14*(1-s);yaw=1.13-.42*s;pitch=.52-.19*s;zoom=4.2}
      if(shot==='macro'){pitch=.63-.23*s;yaw=1.16-.62*s;zoom=1.55+.68*s;y=-.26}
      if(shot==='between'){pitch=.085+.13*s;zoom=1.86+.59*s;yaw=.38+.39*s}
      if(shot==='plot'){yaw=.28*(1-s);pitch=1.32+.24*s;gap=.2;zoom=3.38-.23*s}
      if(shot==='mark'){zoom=4.4+.48*s;gap=.3-.12*s;yaw=.78;pitch=.45}
      if(id==='gallery'){variant=[2,1,2,2,0,2][j];yaw=j===3?0:yaw+.14*j}
      if(loop){yaw=.72+.18*Math.sin(a);pitch=.41+.05*Math.cos(a);gap=.38+.029*Math.sin(a)}
      if(!surface){
        if(wide){ x+=.258*w/h;zoom*=w/h>2?1.01:1.16 }
        else{y-=.17;zoom*=Math.max(h/w*1.04,1.62);if(shot==='macro')y+=.09}
      }
      const t=loop?2.3+1.18*Math.sin(a):1.5+start*.46+u*1.6
      cam.push([t,yaw,pitch,zoom,gap,+(state===1),+(state===3),variant,x,y,light,0].map(x=>x.toFixed(6)).join(' '))
    }
  }
  await page.close()
  writeFileSync(base+'.cam',cam.join('\n')+'\n')
  const args=['-v','error','-y','-f','rawvideo','-pix_fmt','rgba','-s',w+'x'+h,'-r',fps,'-i','pipe:0']
  if(!surface){
    writeFileSync(base+'.txt',titles.join('\n')+'\n')
    args.push('-f','concat','-safe','0','-i',base+'.txt')
  }
  if(sound){
    writeFileSync(base+'.vtt',captions.join('\n').replaceAll('engineering\n  trust demo','engineering trust demo').replaceAll('workflow step\n\n','workflow step\n'))
    music(base,shots,seconds)
    args.push('-f','s16le','-ar','48000','-ac','1','-i',base+'.pcm')
  }
  if(!surface)args.push('-filter_complex','[0:v][1:v]overlay=format=auto[v]','-map','[v]')
  if(sound)args.push('-map','2:a','-c:a','aac','-b:a','144k')
  args.push('-map_metadata','-1','-frames:v',String(cam.length))
  if(still)args.push('-threads','2',base+'-%d.png')
  else args.push('-c:v','libx264','-preset','veryfast','-crf',id==='guide'?'22':'19','-pix_fmt','yuv420p','-movflags','+faststart',base+'.mp4')
  console.log('Rendering',id,seconds)
  const result=spawnSync('/bin/bash',['-c','set -eo pipefail; "$1/still" "$2" "$3" media/studio/optics.metal < "$4.cam" | ffmpeg "${@:5}"','film',out,String(w),String(h),base,...args],{stdio:'inherit'})
  if(result.status!==0)throw Error('render failed '+id)
  if(sound)unlinkSync(base+'.pcm')
}
await browser.close()
