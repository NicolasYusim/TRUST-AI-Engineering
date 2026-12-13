import React from 'react'
import { Vector3 } from 'three'

// Orthographic projection. Each plate and its circuitry share the same local plane.
const layers = ['Model', 'Tests', 'Evaluation', 'Evidence', 'CI gate']
const corner = [[-123,-141],[123,-141],[141,-123],[141,123],[123,141],[-123,141],[-141,123],[-141,-123]]
const pins = [[-112,-112],[112,-112],[112,112],[-112,112]]
const network = [[-80,-30],[-80,30],[0,-58],[0,0],[0,58],[80,0]]
const shift = (x,z,i,stale) => new Vector3(x, (2-i)*78+(stale && i===0 ? 19:0), z)
const axes = (yaw,pitch,stale) => (x,z,i) => {
  const p = shift(x,z,i,stale).applyAxisAngle(new Vector3(0,1,0), yaw)
  p.applyAxisAngle(new Vector3(1,0,0), pitch)
  return [+(248+p.x-(stale && !i ? 25 : 0)).toFixed(2), +(305-p.y).toFixed(2)]
}
function Circuit({i,stale}) {
  const ink = i===4 ? '#94f5ff' : i===3 && stale ? '#b83216' : '#0056d3'
  return <g stroke={ink} fill="none" strokeWidth="3">
    {i===0 && <>
      {[0,1].flatMap(j=>[2,3,4].map(k=><line key={j+'-'+k} x1={network[j][0]} y1={network[j][1]} x2={network[k][0]} y2={network[k][1]}/>))}
      {[2,3,4].map(j=><line key={j} x1={network[j][0]} y1={network[j][1]} x2="80" y2="0"/>)}
      {network.map(([x,y],j)=><g key={j}><circle cx={x} cy={y} r="14" fill="#fff" strokeWidth="4"/><circle cx={x} cy={y} r="6" fill={ink}/></g>)}
    </>}
    {i===1 && [-33,33].map(y=><g transform={'translate(-60 '+y+')'} key={y}>
      <rect x="-18" y="-18" width="36" height="36" rx="6"/><path strokeWidth="6" d="M-10 0l7 7 14-15M38 0h92"/></g>)}
    {i===2 && [27,76,56,101,113].map((h,j)=><rect key={j} x={j*35-80} width="20" y={50-h} height={h} fill={ink}/>)}
    {i===3 && <><path strokeWidth="5" d="M-53-70H24L53-41V70H-53ZM24-70v29h29"/><path strokeWidth="10" d={stale?'M-21-14l42 42M21-14l-42 42':'M-28 2l20 21 36-40'}/></>}
    {i===4 && <><rect x="-62" y="-62" width="124" height="124" rx="10" fill="#061733"/>
      <path d={stale?'M-24-24l48 48M24-24l-48 48':'M-37-4l27 27 48-52'} strokeWidth="13" stroke={stale?'#ff6943':'#71ffd5'}/></>}
  </g>
}

export default function Stack({stale, tilt=0, lift=0}) {
  const project = axes(-Math.PI/4+tilt,.43+lift,stale)
  return <svg viewBox="0 0 620 604" className="stack" aria-hidden="true">
    <defs>
      <pattern id="dots" patternUnits="userSpaceOnUse" width="19" height="19"><circle cx="2" cy="2" r="1" fill="#abc2d9"/></pattern>
      {['#0e76ff','#00bceb','#0050aa','#ff6039','#03183b'].map((col,j)=>
        <linearGradient id={'tint'+j} key={j} x1="0" y1="0" x2=".9" y2=".6">
          <stop stopColor={col}/><stop offset=".26" stopColor="#ecfcff"/><stop offset=".85" stopColor={col}/><stop offset="1" stopColor="#fff"/>
        </linearGradient>)}
    </defs>
    <rect width="620" height="604" fill="url(#dots)" opacity=".55"/>
    <path d="M249 4V600M16 301H604" stroke="#769fc2" strokeDasharray="12 5 2 5" opacity=".55"/>
    {[[12,12],[608,12],[12,592],[608,592]].map(([x,y])=><path key={x+'-'+y} d={'M'+(x-7)+' '+y+'h14m-7-7v14'} stroke="#366590"/>)}
    <g fill="#134d9a" opacity=".1"><polygon points={corner.map(([x,z])=>project(x,z,4.45)).join(' ')}/></g>
    {pins.map(([x,z],k)=><path d={'M'+project(x,z,-.48)+' L'+project(x,z,4.5)} key={k} stroke="#3574c6" strokeDasharray="4 5"/>)}
    {[4,3,2,1,0].map(i=>{
      const alert = stale && (i===3 || i===4)
      const edge = alert?'#d13916':i===4?'#03183b':'#086aff'
      const at = (x,z)=>project(x,z,i)
      const [x,y]=at(0,0), a=at(1,0), b=at(0,1)
      const points = corner.map(([u,v])=>at(u,v))
      const rim = points.map(([u,v])=>[u,v+(i===4?17:10)])
      const [rx,ry] = at(120,-115)
      const tint = alert?3:i===4?4:i%2
      return <g key={i}>
        <polygon points={rim.join(' ')} fill={edge} opacity={i===4?1:.37} stroke={edge}/>
        {points.map((p,k)=>{
          const j=(k+1)%8
          return <polygon points={[p,points[j],rim[j],rim[k]].join(' ')} key={k} stroke={edge} strokeWidth=".8" fill={'url(#tint'+tint+')'} opacity=".83"/>
        })}
        <polygon points={points.join(' ')} stroke={edge} strokeWidth="2" fill={i===4?'#082f68':alert?'#ffb8a1':'#d2f4ff'} fillOpacity={i===4?1:.79}/>
        <polygon points={points.join(' ')} fill={'url(#tint'+tint+')'} opacity={i===4?.12:.29}/>
        <g transform={'matrix('+[a[0]-x,a[1]-y,b[0]-x,b[1]-y,x,y].join(' ')+')'}>
          <polygon points={corner.map(([u,v])=>[u*.948,v*.948]).join(' ')} fill="none" stroke="white" strokeWidth="2"/>
          {pins.map(([u,v],j)=><g key={j}><circle cx={u} cy={v} r="8" stroke="#fff" strokeWidth="3" fill={edge}/><circle cx={u} cy={v} r="3" fill="#fff"/></g>)}
          {[0,90,180,270].map(r=><g key={r} transform={'rotate('+r+')'} stroke={i===4?'#74d9ff':edge} opacity=".78">
            {Array.from({length:23},(_,j)=><path key={j} strokeWidth={i===4?4:1.6} d={'M'+(j-11)*8+' 131v-'+(j%5===1?15:7)}/>)}
            <path fill="none" d="M-89 111v-28l-19-19V-65l19-18v-27M-47 96v9h94v-9"/>
          </g>)}
          <Circuit i={i} stale={stale}/>
        </g>
        <g stroke={alert?'#ac300e':'#154b91'} strokeWidth="1.3" fill="none">
          <path d={'M'+rx+' '+ry+'H451l19 -19H602'}/>
          <circle cx={rx} cy={ry} r="4.5" fill="white"/>
        </g>
        <text x="477" y={ry-28} fontSize="16" fill={alert?'#a32a0d':'#061733'}>{layers[i].toUpperCase()}</text>
        <text x="477" y={ry+1} fontSize="14" fill={alert?'#a32a0d':'#174b8d'}>{[stale?'CHANGED':'BOUND','2 / 2','4 / 4',stale?'STALE':'CURRENT',stale?'× FAIL':'✓ PASS'][i]}</text>
      </g>
    })}
    {stale && <path d="M49 151V320m0 32v33" stroke="#dc4419" strokeWidth="3" strokeDasharray="6 5"/>}
    {stale && <path d="M41 328l16 16m0-16-16 16" stroke="#dc4419" strokeWidth="4"/>}
  </svg>
}
