import React, { useState, useEffect } from 'react'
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
const source = repo+'/tree/v0.3.1/'
const command = 'uvx --from trust-ai-engineering trust demo'
const fifth = command+' --fifth-case'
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
    <div className="label">02 / Reproducible experiments</div>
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
    <Experiment num="D / Boundary case" title="What four tests missed" href="docs/fifth-case.md"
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
const action=['Change the model','Re-evaluate','Add the fifth case','Replay']
const status=['Evidence matches','Changed inputs: model.json','Evidence matches','Accuracy below 100%']
const message=[
  'The original classifier has four correct predictions. Change its weights and bias.',
  'Both tests still pass. The saved report belongs to the previous model.',
  'The new report matches. Could a missing test still change your verdict?',
  'We added [−2, −3]. The model predicts negative. The expected label is positive.'
]

function Experience() {
  const [step,choose]=useState(0)
  const [classic,change]=useState(0), [format,setFormat]=useState(false)
  const state=replay[step]
  useEffect(()=>{
    const visit=()=>document.getElementById(location.hash.slice(1))?.scrollIntoView()
    let ready=true
    document.fonts.ready.then(()=>{if(ready)requestAnimationFrame(visit)})
    window.addEventListener('hashchange',visit)
    return ()=>{ready=false;window.removeEventListener('hashchange',visit)}
  },[])
  return <>
    <a className="skip" href="#fifth">Skip to experiment</a>
    <header className="flex justify-between items-center"><Brand/>
      <nav className="flex items-center"><a href="#experiments">Experiments</a><a href="./docs/">Docs</a>
        <a href="./media/">Media</a><a href={repo}>GitHub ↗</a></nav>
    </header>
    <main>
      <section className="hero" id="fifth">
        <div className="intro">
          <div className="label">T.R.U.S.T. 0.3.1　 /　 The fifth case</div>
          <h1>Your tests passed.<br/><em>Your model changed.</em></h1>
          <p>Catch stale AI evaluations before you merge. Check models, prompts and required tests in CI.</p>
        </div>
        <Stack step={step}/>
        <div className="panel">
          <div role="status" aria-atomic="true" className={'trace '+state.decision}>
            <strong>{state.decision==='passed'?'✓ PASS':'× FAIL'}　{status[step]}</strong>
            <div>{state.correct}/{state.total} correct　 {state.passed}/{state.required} tests　 {step===3?'80%':'100%'}</div>
            <p>{message[step]}</p>
          </div>
          <div className="flex items-center gap-4">
            <button className="primary" onClick={()=>choose((step+1)%4)}>{action[step]} <span aria-hidden="true">→</span></button>
            <a href={repo+'/releases/download/v0.3.1/trust-0.3.1.mp4'}>Watch 24s ↗</a>
          </div>
          <Copy text={fifth}/>
          <details><summary>Inspect model.json and the recorded verdict</summary>
            <pre>{JSON.stringify(state.model)}<br/>File　 {state.sha256.slice(0,12)}<br/>Report {state.bound_sha256.slice(0,12)}</pre>
            <p>Recorded by the Python demo. We chose the fifth input to test a boundary. A matching file hash cannot reveal an omitted test.</p>
            <a href="./docs/quickstart/">Run this locally →</a>
          </details>
        </div>
      </section>
      <Demo step={classic} setStep={change} format={format} setFormat={setFormat}/>
      <Catalogue/>
      <section className="outro">
        <div className="label">03 / Start with one file</div><h2>What changed since your last run?</h2>
        <p>Pin a model and its passing tests, then check them on each pull request.</p>
        <Copy text={'trust init --minimal\ntrust track model.json --tests tests/test_model.py\ntrust check'}/>
        <a href="./docs/github-actions/">GitHub Actions →</a>　<a href="./docs/integrations/">Integrations →</a>
      </section>
    </main>
    <footer className="flex flex-wrap gap-5 justify-between"><Brand/><a href="./changelog/">Release notes</a>
      <a href={repo+'/wiki'}>Wiki</a><a href={repo}>Source ↗</a>
      <a href="https://pypi.org/project/trust-ai-engineering/">PyPI ↗</a></footer>
  </>
}
createRoot(document.getElementById('root')).render(<MotionConfig reducedMotion="user"><Experience/></MotionConfig>)
