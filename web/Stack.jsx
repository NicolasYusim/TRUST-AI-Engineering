import React, {useEffect,useRef,useState} from 'react'
import {useReducedMotion} from 'motion/react'

export default function Stack({step}){
  const video=useRef(null),canvas=useRef(null),engine=useRef(null)
  const reduced=useReducedMotion()
  const [paused,pause]=useState(false),[live,enable]=useState(false)
  const [error,fail]=useState(false),[angle,turn]=useState(.67)
  const [seen,show]=useState(false)
  useEffect(()=>{
    const player=video.current
    let visible=false
    function sync(){
      if(!visible||document.hidden||reduced||paused||live||step!==0){
        player.pause()
        if(step!==0||reduced||live)show(false)
        return
      }
      player.play().then(()=>show(true)).catch(()=>show(false))
    }
    const observer=new IntersectionObserver(([item])=>{visible=item.isIntersecting;sync()})
    observer.observe(player)
    document.addEventListener('visibilitychange',sync)
    return ()=>{observer.disconnect();document.removeEventListener('visibilitychange',sync);player.pause()}
  },[step,live,paused,reduced])
  useEffect(()=>{
    if(!live)return
    let active=true
    import('./optics').then(({lens})=>{
      if(!active)return
      engine.current=lens(canvas.current)
      engine.current.draw(angle,step)
    }).catch(err=>{console.warn(err.message);if(active){fail(true);enable(false)}})
    return ()=>{active=false;engine.current?.dispose();engine.current=null}
  },[live])
  useEffect(()=>{engine.current?.draw(angle,step)},[angle,step])
  return <figure className="stack">
    <img src={'./state-'+(step+1)+'.webp'} fetchPriority="high" width="1440" height="1350"
      alt={['Aligned glass layers with a check mark','The model layer slides away from the saved result',
        'The report and the new model align','A fifth ray leaves the stack. Accuracy missed the target.'][step]}/>
    <video ref={video} muted loop playsInline preload="none" aria-hidden="true" hidden={!seen||step!==0||live||reduced}>
      <source src="./orbit.webm" type="video/webm"/><source src="./orbit.mp4" type="video/mp4"/>
    </video>
    {live&&<canvas ref={canvas} width="832" height="780" aria-hidden="true"/>}
    <figcaption>
      {live&&<input aria-label="Camera angle" type="range" min="0" max="3.14" step=".025" value={angle} onChange={e=>turn(+e.target.value)}/>}
      {!error?<button onClick={()=>enable(!live)} aria-pressed={live}>{live?'Exit 3D':'View in 3D'}</button>:<span>3D unavailable</span>}
      {!reduced&&!live&&step===0&&<button onClick={()=>pause(!paused)}>{paused?'Play':'Pause'}</button>}
    </figcaption>
  </figure>
}
