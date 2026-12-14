import React, { useState, useEffect, useRef } from 'react'
import { createRoot } from 'react-dom/client'
import { MotionConfig, motion, useReducedMotion } from 'motion/react'
import { clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'
import '@fontsource/ibm-plex-mono/latin-400.css'
import './style.css'
import Stack from './Stack'
import cases from '../case-studies/external/micrograd/overlay/cases.json'
import replay from './replay.json'
import tickets from '../case-studies/stratified/summary.json'

const cn = (...args) => twMerge(clsx(args))
const repo = 'https://github.com/NicolasYusim/TRUST-AI-Engineering'
const source = repo+'/tree/v0.3.3/'
const command = 'uvx --from trust-ai-engineering trust demo'
const fifth = command+' --fifth-case'
const tracking = [
  'trust init --minimal',
  'trust track model.json --tests tests/test_model.py',
  'trust check'
].join('\n')
const labels = ['Original', 'Double the weights', 'Re-evaluate']
const compare = 'trust compare 0d989a7b-da5b-45bb-afde-03b55627365a 9a53c912-6583-4880-b6bb-a5ad3ba0d9fc'

function Copy({text}) {
  const [status,set] = useState('')
  useEffect(()=>{if (status) {const id=setTimeout(()=>set(''),2400);return ()=>clearTimeout(id)}},[status])
  async function copy() {
    try {await navigator.clipboard.writeText(text);set('Copied')}
    catch {set('Select the command to copy')}
  }
  return <div className="copy flex items-center">
    <code>{text}</code><button onClick={copy} aria-label="Copy command">
      <svg viewBox="0 0 24 24" width="20" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
        <rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 5V3H4v13h1"/></svg>
    </button><span role="status">{status}</span></div>
}

function Brand() {
  return <div className="brand flex items-center gap-2"><img width="37" height="37" src="./mark.svg" alt=""/>T.R.U.S.T.</div>
}
function Experiment({num,title,href,desc,cmd,children}) {
  return <article className="study">
    <img loading="lazy" width="840" height="600" alt="" src={'./shot-'+('ABCDEF'.indexOf(num[0])+1)+'.webp'}/>
    <div><div className="label">{num}</div><h3>{title}</h3><p>{desc}</p>
      <a href={source+href}>Read the experiment ↗</a></div>
    <div>{children}<details><summary>Reproduce from the checkout</summary><Copy text={cmd}/></details></div>
  </article>
}
function Catalogue() {
  return <section id="experiments">
    <div className="label">Field notes  /  Six reproducible experiments</div>
    <h2>What does a passing score tell you?</h2>
    <div className="shelf">
    <Experiment num="A / micrograd" title="One model file changed" href="case-studies/external/micrograd"
      desc="We built a four-case classifier with micrograd. Doubling both weights preserves the labels. This independent experiment uses synthetic inputs." cmd="python case-studies/external/micrograd/replay.py">
      <div className="strip grid grid-cols-3">{['Original','Weights ×2','Re-evaluated'].map((t,j)=><div key={t}>{t}<strong className={j===1?'bad':''}>{j===1?'× Stale':'✓ Current'}</strong></div>)}</div>
    </Experiment>
    <Experiment num="B / Offline triage" title="40 more correct routes" href="case-studies/stratified"
      desc="The candidate eliminates unsafe routes on 24 review cases. Both classifiers miss the 80% accuracy threshold on 120 synthetic tickets." cmd="python case-studies/stratified/replay.py --check">
      {['baseline','candidate'].map(k=>{
        const item = tickets[k]
        return <div key={k} className="bar">{k} · {item.correct}/{item.cases} correct · {item.unsafe_routes}/{item.review_required} unsafe
          <div><i style={{width:item.correct/item.cases*100+'%'}}/></div></div>})}
    </Experiment>
    <Experiment num="C / Archived Codex runs" title="Two configurations tied" href="case-studies/codex-triage.md"
      desc="GPT-6.2 Sol and Astra agreed on every synthetic ticket. Sixteen cases give too little evidence to choose a production model. Replay the saved predictions offline." cmd={compare}>
      <div className="strip grid grid-cols-2">{['Sol','Astra'].map(t=><div key={t}>{t}<strong>16/16 correct</strong>0/5 unsafe routes</div>)}</div>
    </Experiment>
    <Experiment num="D / Boundary case" title="What four cases missed" href="docs/fifth-case.md"
      desc="An extra input exposes a changed decision. We supply the case and evaluate all five." cmd={fifth}/>
    <Experiment num="E / Agent actions" title="Revoke a permit" href="docs/ticket-runtime.md"
      desc="See how an SQLite controller handles a revoked action and a lost response on a synthetic ticket."
      cmd="trust runtime demo components/support-ticket-triage/trust.yaml"/>
    <Experiment num="F / Exceptions" title="Approval expires" href="docs/decisions-and-exceptions.md"
      desc="Replay independent approval and a time-limited exception against the same policy."
      cmd="python -m unittest discover -s tests -p test_framework.py -k exception_expiry"/>
    </div>
  </section>
}
function predict(model) {
  return cases.map(c=>{
    const score=c.features.reduce((s,n,i)=>s+n*model.weights[i],model.bias)
    return {...c,score,label:score===0?'review':score>0?'positive':'negative'}
  })
}
function state(step,format=false) {
  const model=__MODELS__[step ? format?2:1:0]
  const saved=step===2 ? model : __MODELS__[0]
  const rows=predict(model)
  return {model,saved,rows,stale:saved.digest!==model.digest,correct:rows.filter(r=>r.expected===r.label).length}
}
function Results({stale,correct}) {
  return <div className="results grid grid-cols-3">
    <div>Predictions<strong>{correct}/{cases.length}</strong></div>
    <div>Unit tests<strong>2/2</strong></div>
    <div>Evidence<strong className={stale?'bad':''}>{stale?'× FAIL':'✓ PASS'}</strong></div>
  </div>
}
function Demo({step,setStep,format,setFormat}) {
  const {model,saved,rows,stale,correct}=state(step,format)
  const reduced=useReducedMotion()
  return <section id="demo">
    <div className="label">Separate experiment  /  File identity</div>
    <h2>Same labels, different bytes.</h2>
    <div className="steps flex flex-wrap">
      {labels.map((label,j)=><button key={j} onClick={()=>setStep(j)} aria-pressed={j===step}>
        0{j+1}  {j===1 && format?'Reformat JSON':label}</button>)}
    </div>
    <div className="lab grid gap-10 lg:grid-cols-2">
      <div>
        <div className="flex items-center justify-between flex-wrap gap-3"><code>model.json</code>
          <label className="flex items-center gap-2"><input type="checkbox" checked={format} onChange={e=>{setFormat(e.target.checked);setStep(1)}}/>Only change JSON spacing</label>
        </div>
        <table><caption>Weights [{model.weights.join(', ')}] · bias {model.bias}</caption>
          <thead><tr><th>Input</th><th>Original</th><th>Score</th><th>Label</th></tr></thead>
          <tbody>{rows.map((row,i)=><tr key={row.id}><td>[{row.features.join(', ')}]</td>
            <td>{predict(__MODELS__[0])[i].score}</td><td>{row.score}</td><td>{row.label}</td></tr>)}</tbody>
        </table>
      </div>
      <div role="status" aria-atomic="true">
        <Results stale={stale} correct={correct}/>
        <motion.div key={step+String(format)} initial={reduced?false:{opacity:.97,y:4}} animate={{opacity:1,y:0}} transition={{duration:.16}}>
          <h3 className={cn(stale&&'bad')}>{['The saved result matches.', 'Changed inputs: model.json', 'The new result matches.'][step]}</h3>
          <p>{[ 'The saved evaluation records a fingerprint of the original file.',
            format?'Even whitespace changes the file fingerprint. The scores and labels are identical.':'Each score doubled. The labels stayed the same. The saved evaluation still describes the original weights.',
            'Re-evaluation records the new fingerprint. Review the change before accepting a new baseline.'][step]}</p>
          <code className="block">SHA-256 · saved {saved.digest.slice(0,10)}<br/>SHA-256 · file &nbsp;{model.digest.slice(0,10)}</code>
        </motion.div>
      </div>
    </div>
    <p className="note">The browser calculates scores from the four fixtures and compares file hashes. Test counts come from the Python demo. Run the CLI to execute the tests locally.</p>
  </section>
}
const chapters=[
  ['fifth','Original','Your tests passed.','Was this the model you evaluated?', 'Change the model'],
  ['changed','New model','Same four answers.','The old report no longer matches.', 'Re-evaluate'],
  ['evaluated','New report','Back to 100%.','Could one more case change the verdict?', 'Add the fifth case'],
  ['boundary','Fifth case','4/5 correct.','One input changed the verdict.', 'Try it locally'],
  ['start','Run locally','Your turn.','Replay the experiment in your terminal.', 'Replay']
]
const status=['✓ PASS · Evidence matches','× FAIL · Changed inputs: model.json',
  '✓ PASS · Evidence matches','× FAIL · Accuracy below 100%']
const message=[
  'T.R.U.S.T. checks saved AI evaluations against your model, prompts and tests in CI.',
  'We changed the weights and bias. Both tests pass, but the saved report belongs to the old file.',
  'We evaluated the new model on the same four inputs. The missing example is still missing.',
  'We supplied [−2, −3]. The score flipped from +1 to −1. We expected positive.',
  'The Python demo runs offline after download. No model account or API key needed.'
]
function Film({onOpen}){
  const dialog=useRef(null),player=useRef(null)
  function open(){
    dialog.current.showModal()
    onOpen(true)
    player.current.play().catch(()=>{})
  }
  return <>
    <button className="watch" onClick={open}><span aria-hidden="true">▷</span> Watch 25s</button>
    <dialog aria-label="The fifth case — trailer" ref={dialog} onCancel={()=>player.current.pause()} onClose={()=>{player.current.pause();onOpen(false)}}>
      <div className="flex justify-between items-center"><strong>The fifth case</strong>
        <button autoFocus onClick={()=>dialog.current.close()}>Close ×</button></div>
      <video ref={player} controls playsInline preload="none" poster="./films/trailer.jpg">
        <source src="./films/trailer.mp4" type="video/mp4"/>
        <source src="./films/trailer.webm" type="video/webm"/>
        <track kind="captions" srcLang="en" label="English" src="./films/trailer.vtt"/>
      </video>
      <a href="./media/#trailer">Transcript and more films →</a>
    </dialog>
  </>
}

function Story(){
  const initial=Math.max(0,chapters.findIndex(([id])=>id===location.hash.slice(1)))
  const [step,choose]=useState(initial),[paused,pause]=useState(false),[watching,watch]=useState(false)
  const reduced=useReducedMotion(), [id,title,heading,line,action]=chapters[step]
  const state=replay[step]
  useEffect(()=>{
    let observer
    function observe(){
      observer?.disconnect()
      if(innerHeight<=500)return
      const edge=Math.round(innerHeight*.46)
      const cues=Array.from(document.querySelectorAll('.cue'))
      observer=new IntersectionObserver(()=>{
        // Ignore delayed callbacks from a previous chapter after rapid navigation.
        const mid=innerHeight/2
        const index=cues.findIndex(node=>{
          const box=node.getBoundingClientRect()
          return box.top<=mid&&box.bottom>mid
        })
        if(index>=0)choose(index)
      },{rootMargin:'-'+edge+'px 0px -'+edge+'px 0px'})
      cues.forEach(node=>observer.observe(node))
    }
    observe()
    window.addEventListener('resize',observe)
    return ()=>{observer?.disconnect();window.removeEventListener('resize',observe)}
  },[])
  function go(i){
    const name=chapters[i][0]
    history.pushState(null,'','#'+name)
    document.getElementById(name).scrollIntoView({behavior:'instant'})
    choose(i)
  }
  return <section className="story" aria-label="The fifth case">
    <div className="cues" aria-hidden="true">{chapters.map(([name],i)=>
      <div key={name} className="cue" id={name} data-index={i}/>)}</div>
    <div className={'stage scene-'+step}>
      <div className="intro" key={id}>
        <div className="chapter label">T.R.U.S.T. <span>/</span> 0{step+1}　{title}</div>
        <h1>{heading}<br/><em>{line}</em></h1>
        <p>{message[step]}</p>
      </div>
      <div className="theatre">
        <svg className="field" viewBox="0 0 1440 400" preserveAspectRatio="none" aria-hidden="true">
          {Array.from({length:36},(_,i)=><path key={i} opacity={.15+i/94}
            d={'M-60 '+(20+i*9)+' C260 '+(380-i*7)+' 390 '+(60+i*7)+' 720 200 S1180 '+(20+i*7)+' 1500 '+(370-i*9)}/>)}
        </svg>
        {state?<Stack step={step} paused={paused||watching}/>:<img className="seal" src="./mark.svg" alt="T.R.U.S.T."/>}
        {state&&<>
          <div className="instrument left"><span>{step===3?'Original score':'Predictions'}</span>
            <b>{step===3?'+1':state.correct+'/'+state.total}</b>
            <small>{step===3?'x − y':'Saved · '+state.bound_sha256.slice(0,10)}</small></div>
          <div className="instrument right"><span>{step===3?'New score':'Unit tests'}</span>
            <b>{step===3?'−1':state.passed+'/'+state.required}</b>
            <small>{step===3?'3x − 2y − 1':'File · '+state.sha256.slice(0,10)}</small></div>
        </>}
      </div>
      <div className="panel">
        <div role="status" aria-atomic="true" className={'trace '+(state?.decision||'ready')}>
          {state?<><strong>{status[step]}</strong>
            <span>{state.correct}/{state.total} correct　{state.passed}/{state.required} tests</span></>:
            <a href="#track">Try it on your own file →</a>}
        </div>
        <div className="actions">
          <button className="primary" onClick={()=>go((step+1)%chapters.length)}>{action} <span aria-hidden="true">→</span></button>
          <Film onOpen={watch}/>
        </div>
        <Copy text={fifth}/>
        <div className="rail">
          <div role="group" aria-label="Choose a chapter">{chapters.map(([name,label],i)=>
            <button key={name} aria-label={label} aria-pressed={step===i} onClick={()=>go(i)}>0{i+1}</button>)}</div>
          {!reduced&&!navigator.connection?.saveData&&state&&
            <button className="pause" onClick={()=>pause(!paused)}>{paused?'Play':'Pause'}</button>}
        </div>
        {state?<details key={step}><summary>Inspect model.json and the verdict</summary>
          <pre>{JSON.stringify(state.model)}<br/>File　 {state.sha256.slice(0,12)}<br/>Report {state.bound_sha256.slice(0,12)}</pre>
          <p>Recorded by the Python demo. We supplied the fifth input. A matching hash cannot reveal an omitted case.</p>
          <a href="./docs/fifth-case/">See the decision lines →</a>
        </details>:<a href="#experiments">Explore six experiments ↓</a>}
      </div>
    </div>
  </section>
}

function Experience() {
  const [classic,change]=useState(0), [format,setFormat]=useState(false)
  useEffect(()=>{
    const visit=()=>document.getElementById(location.hash.slice(1))?.scrollIntoView({behavior:'instant'})
    let ready=true
    document.fonts.ready.then(()=>{if(ready&&location.hash)requestAnimationFrame(visit)})
    window.addEventListener('popstate',visit)
    return ()=>{ready=false;window.removeEventListener('popstate',visit)}
  },[])
  return <>
    <a className="skip" href="#experiments">Skip the replay</a>
    <header className="mast flex justify-between items-center"><a href="#fifth"><Brand/></a>
      <nav className="flex items-center"><a href="#experiments">Experiments</a><a href="./docs/">Docs</a>
        <a href="./media/">Films</a><a href={repo}>GitHub ↗</a></nav>
    </header>
    <main>
      <Story/>
      <Catalogue/>
      <Demo step={classic} setStep={change} format={format} setFormat={setFormat}/>
      <section className="outro" id="track">
        <div className="label">In your repository</div><h2>Start with one file.</h2>
        <p><a href="./docs/quickstart/">Install the Python CLI</a>, then run these commands in a repository you trust. Replace the paths with your file and its tests.</p>
        <Copy text={tracking}/>
        <p>Tracking checks file identity and passing tests. For scores and thresholds, try the <a href="./docs/full/">full example</a>.</p>
        <a href="./media/#workflow">Watch a real check · 32s →</a>　<a href="./docs/github-actions/">GitHub Actions →</a>
      </section>
    </main>
    <footer className="flex flex-wrap gap-5 justify-between"><Brand/><a href="./changelog/">Release notes</a>
      <a href={repo+'/wiki'}>Wiki</a><a href={repo}>Source ↗</a>
      <a href="https://pypi.org/project/trust-ai-engineering/">PyPI ↗</a></footer>
  </>
}
createRoot(document.getElementById('root')).render(<MotionConfig reducedMotion="user"><Experience/></MotionConfig>)
