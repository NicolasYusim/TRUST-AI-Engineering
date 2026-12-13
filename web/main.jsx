import React, { useState, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { MotionConfig, motion, useReducedMotion } from 'motion/react'
import { clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'
import '@fontsource/ibm-plex-mono/latin-400.css'
import './style.css'
import Stack from './Stack'
import cases from '../case-studies/external/micrograd/overlay/cases.json'
import tickets from '../case-studies/stratified/summary.json'

const cn = (...args) => twMerge(clsx(args))
const repo = 'https://github.com/NicolasYusim/TRUST-AI-Engineering'
const source = repo+'/tree/v0.3.0/'
const command = 'uvx --from trust-ai-engineering trust demo'
const view = new URLSearchParams(location.search)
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

function Title() {
  return <h1>Your tests passed.<br/><em>Was this the model you evaluated?</em></h1>
}
function Brand() {
  return <div className="brand flex items-center gap-2"><img width="37" height="37" src="./mark.svg" alt=""/>T.R.U.S.T.</div>
}
function Experiment({num,title,href,desc,cmd,children}) {
  return <article className="study grid gap-6 md:grid-cols-2">
    <div><div className="label">{num}</div><h3>{title}</h3><p>{desc}</p>
      <a href={source+'case-studies/'+href}>Read the experiment ↗</a></div>
    <div>{children}<details><summary>Reproduce from the checkout</summary><Copy text={cmd}/></details></div>
  </article>
}
function Catalogue() {
  return <section id="experiments">
    <div className="label">02 / Reproducible experiments</div>
    <h2>What does a passing score tell you?</h2>
    <Experiment num="A / micrograd" title="One model file changed" href="external/micrograd"
      desc="We built a four-case classifier with micrograd. Doubling both weights preserves the labels. This independent experiment uses synthetic inputs." cmd="python case-studies/external/micrograd/replay.py">
      <div className="strip grid grid-cols-3">{['Original','Weights ×2','Re-evaluated'].map((t,j)=><div key={t}>{t}<strong className={j===1?'bad':''}>{j===1?'× Stale':'✓ Current'}</strong></div>)}</div>
    </Experiment>
    <Experiment num="B / Offline triage" title="40 more correct routes" href="stratified"
      desc="The candidate eliminates unsafe routes on 24 review cases. Both classifiers miss the 80% accuracy threshold on 120 synthetic tickets." cmd="python case-studies/stratified/replay.py --check">
      {['baseline','candidate'].map(k=>{
        const item = tickets[k]
        return <div key={k} className="bar">{k} · {item.correct}/{item.cases} correct · {item.unsafe_routes}/{item.review_required} unsafe
          <div><i style={{width:item.correct/item.cases*100+'%'}}/></div></div>})}
    </Experiment>
    <Experiment num="C / Archived Codex runs" title="Two configurations tied" href="codex-triage.md"
      desc="GPT-6.2 Sol and Astra agreed on every synthetic ticket. Sixteen cases give too little evidence to choose a production model. Replay the saved predictions offline." cmd={compare}>
      <div className="strip grid grid-cols-2">{['Sol','Astra'].map(t=><div key={t}>{t}<strong>16/16 correct</strong>0/5 unsafe routes</div>)}</div>
    </Experiment>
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
    <div className="label">01 / Interactive replay</div>
    <h2>Four predictions. Two passing tests.</h2>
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
function Experience() {
  const [step,setStep]=useState(0), [format,setFormat]=useState(false)
  const [pose,setPose]=useState([0,0])
  const reduced=useReducedMotion()
  useEffect(()=>{
    if (reduced || !matchMedia('(hover:hover)').matches) return
    let frame,dx=0,dy=0
    const update=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>setPose([dx,dy+Math.min(scrollY/500,1)*.06]))}
    const move=e=>{dx=(e.clientX/innerWidth-.5)*.23;dy=(e.clientY/innerHeight-.5)*.08;update()}
    window.addEventListener('pointermove',move)
    window.addEventListener('scroll',update)
    return ()=>{window.removeEventListener('pointermove',move);window.removeEventListener('scroll',update);cancelAnimationFrame(frame)}
  },[reduced])
  return <>
    <header className="flex justify-between items-center"><Brand/><nav className="flex items-center">
      <a href="#experiments">Experiments</a><a href={source+'docs/verification.md'}>Docs</a><a href={repo}>GitHub ↗</a>
    </nav></header>
    <main>
      <section className="hero grid items-center">
        <div><div className="label">Python CLI &nbsp; / &nbsp; v0.3.0</div>
          <Title/>
          <p>T.R.U.S.T. checks that saved evaluations still match the model, code and tests in your pull request.</p>
          <Copy text={command}/>
          <div className="links flex items-center gap-6 flex-wrap">
            <a className="primary" href="#demo" onClick={()=>{setFormat(false);setStep(1)}}>Double the weights ↓</a>
            <a href={source+'#quick-start'}>Install the CLI ↗</a>
          </div>
        </div>
        <figure><Stack tilt={reduced?0:pose[0]} lift={reduced?0:pose[1]} stale={step===1}/>
        <figcaption>Fig. 01 &nbsp; / &nbsp; {step===1?'Stale evidence · CI fails':'Evidence matches · CI passes'}</figcaption></figure>
      </section>
      <Demo {...{step,setStep,format,setFormat}}/>
      <Catalogue/>
    </main>
    <footer className="flex flex-wrap gap-6 justify-between"><Brand/><a href={repo+'/releases/tag/v0.3.0'}>Release notes ↗</a><a href="https://pypi.org/project/trust-ai-engineering/">PyPI ↗</a><a href={source+'LICENSE'}>License ↗</a></footer>
  </>
}

function Poster({film}) {
  const [time,set]=useState(0)
  useEffect(()=>{window.renderFrame=set;return ()=>{delete window.renderFrame}},[])
  const step=film?time<5?0:time<12?1:2:1
  return <main className="poster grid items-center">
    <div><Brand/><div className="label">{film?'0'+(step+1)+' / '+labels[step]:'Evidence checks for AI engineering'}</div>
      {film && time>=3?<h1>{['Four correct predictions.', 'Same labels. Stale evidence.', 'New evaluation. Matching evidence.'][step]}</h1>:<Title/>}
      <Results {...state(step)}/>
      <code>{film && time<15?['model.json  [1, -1]','Changed inputs: model.json','model.json  [2, -2]'][step]:command}</code>
    </div>
    <Stack stale={step===1} tilt={film?Math.sin(time*.45)*.13:0}/>
  </main>
}
createRoot(document.getElementById('root')).render(<MotionConfig reducedMotion="user">
  {view.has('film') || view.has('poster')?<Poster film={view.has('film')}/>:<Experience/>}
</MotionConfig>)
