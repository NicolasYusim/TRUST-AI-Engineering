import React, {useEffect,useLayoutEffect,useRef,useState} from 'react'
import {useReducedMotion} from 'motion/react'

const descriptions=[
  'Three aligned glass plates. The evaluation matches.',
  'The model plate slips out of alignment with the old report.',
  'A fresh report aligns the three plates.',
  'The fifth point lies between the two decision lines. Its score changes from positive to negative.'
]

function Loop({running}){
  const video=useRef(null)
  useEffect(()=>{
    const v=video.current
    if(running)v.play().catch(()=>{}) // The matching still stays visible if autoplay is blocked.
    else v.pause()
    return ()=>v.pause()
  },[running])
  return <video ref={video} muted loop playsInline preload="none" aria-hidden="true" poster="./state-1.webp">
    <source src="./orbit.webm" type="video/webm"/><source src="./orbit.mp4" type="video/mp4"/>
  </video>
}

export default function Stack({step,paused}){
  const reduced=useReducedMotion()
  const surface=useRef(null),frame=useRef(null),camera=useRef(null)
  const target=useRef({x:0,y:0}),drag=useRef(null)
  const [visible,see]=useState(false),[engine,enable]=useState(null),[failed,fail]=useState(false)
  const save=navigator.connection?.saveData
  const lite=reduced||save
  useEffect(()=>{
    const node=frame.current
    let here=false
    function sync(){see(here&&!document.hidden)}
    const observer=new IntersectionObserver(([entry])=>{here=entry.isIntersecting;sync()})
    observer.observe(node)
    document.addEventListener('visibilitychange',sync)
    return ()=>{observer.disconnect();document.removeEventListener('visibilitychange',sync)}
  },[])
  useEffect(()=>{
    if(lite||failed)return
    let active=true,renderer
    const canvas=surface.current
    const loss=()=>fail(true)
    canvas.addEventListener('webglcontextlost',loss)
    import('./optics').then(({lens})=>{
      if(!active)return
      renderer=lens(canvas)
      enable(renderer)
    }).catch(err=>{if(active){console.warn(err.message);fail(true)}})
    return ()=>{active=false;canvas.removeEventListener('webglcontextlost',loss);renderer?.dispose();enable(null)}
  },[lite,failed])

  // Update the glyph and the verdict in the same paint. Only the camera interpolates.
  useLayoutEffect(()=>{
    if(!engine||lite||failed||!visible)return
    const canvas=surface.current
    let id,prev=0,slow=0,lightweight=false
    const scene=engine.pose(step)
    const c=camera.current??={pose:scene.slice(),x:0,y:0,t:1.6}
    const initial=c.pose.slice(),start=performance.now()
    let width=0
    const resize=new ResizeObserver(([entry])=>{width=entry.contentRect.width})
    resize.observe(canvas)
    function render(now){
      const dt=prev?now-prev:16
      if(dt>54)slow++
      else slow=Math.max(0,slow-1)
      if(slow>6)lightweight=true
      const max=lightweight?480:960
      const pixels=Math.min(max,Math.ceil((width||480)*Math.min(devicePixelRatio,2)/10)*10)
      if(canvas.width!==pixels){canvas.width=pixels;canvas.height=pixels*.8}
      prev=now
      const k=paused?1:Math.min(1,(now-start)/830)
      const ease=k*k*(3-2*k)
      c.pose=initial.map((val,i)=>val+(scene[i]-val)*ease)
      if(!paused){
        c.t+=Math.min(dt,60)*.00052
        const gain=1-Math.exp(-dt/140)
        for(const a of ['x','y'])c[a]+=(target.current[a]-c[a])*gain
      }
      const orbit=step===3?.012:1
      engine.draw(step,c.pose,c.t,{
        x:orbit*(.17*Math.sin(c.t)+c.x),
        y:orbit*(.052*Math.cos(c.t)+c.y)
      })
      if(canvas.dataset.frame===undefined)canvas.dataset.frame="1"
      else if(canvas.dataset.frame==="1")canvas.dataset.frame="2"
      canvas.dataset.step=String(step)
      if(!paused)id=requestAnimationFrame(render)
    }
    render(start)
    return ()=>{cancelAnimationFrame(id);resize.disconnect()}
  },[step,engine,paused,visible,lite,failed])
  function point(e){
    if(paused||lite||step===3)return
    if(drag.current!=null)target.current.x=(e.clientX-drag.current)*.014
    else if(e.pointerType==='mouse'){
      target.current.x=(e.clientX/innerWidth-.5)*.45
      target.current.y=(e.clientY/innerHeight-.5)*.24
    }
  }
  function rest(){drag.current=null;target.current={x:0,y:0}}
  return <figure ref={frame} className="stack" aria-label={descriptions[step]}
    onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);drag.current=e.clientX}}
    onPointerMove={point} onLostPointerCapture={rest} onPointerLeave={rest} onPointerCancel={rest}>
    <img key={step} draggable="false" src={'./state-'+(step+1)+'.webp'} alt={descriptions[step]}
      width="1500" height="1200" fetchPriority="high"/>
    {!lite&&failed&&step===0&&<Loop running={visible&&!paused}/>}
    <canvas aria-hidden="true" ref={surface} hidden={!engine||!visible||lite||failed}/>
  </figure>
}
