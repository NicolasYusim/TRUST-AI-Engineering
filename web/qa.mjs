import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { routes } from './pages.mjs'
import { statSync,readdirSync } from 'node:fs'
import { chromium, webkit } from 'playwright'
import { preview } from 'vite'
const require = createRequire(import.meta.url)
const server = await preview({preview:{host:'127.0.0.1',port:4173,strictPort:true}})
const url = 'http://127.0.0.1:4173/'
const browser = process.env.WEBKIT ? await webkit.launch({executablePath:process.env.WEBKIT_PATH}) : await chromium.launch({args:['--enable-unsafe-swiftshader']})
for(const file of readdirSync('dist',{recursive:true})){
  assert.doesNotMatch(file,/(?:^|[\\/])(?:catalog\.json|wordmark[^/]*\.svg|SHA256SUMS|[^/]*\.zip)$/i)
}
const scripts=readdirSync('dist/assets').filter(f=>f.endsWith('.js'))
assert(scripts.reduce((n,f)=>n+statSync('dist/assets/'+f).size,0)<450000)
assert(statSync('dist/state-1.webp').size<500000)
// Playwright's automatic centering scroll can navigate to a different sticky chapter.
// Hit the actual visible button without changing the user's scroll position.
async function press(page, selector='.primary'){
  const box=await page.locator(selector).boundingBox()
  const x=box.x+box.width/2, y=box.y+box.height/2
  assert.ok(await page.evaluate(([x,y,s])=>document.elementFromPoint(x,y)?.closest(s)!=null,[x,y,selector]),selector+' is obscured')
  await page.mouse.click(x,y)
}
const capture = process.env.CAPTURE
const shot = async (page,name) => {
  if (capture) await page.screenshot({path:capture+'/'+name+'.png'})
}
const audit = async page => {
  const findings = await page.evaluate(async () => (await window.axe.run(document,{
    runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','wcag22aa']}
  })).violations.map(v=>[v.id,v.nodes.map(n=>n.target)]))
  assert.deepEqual(findings,[])
}
try {
  for (const width of [1440,980,821,820,390,320]) {
    const page=await browser.newPage({viewport:{width,height:width===320?568:width<=821?800:900},reducedMotion:width<500?'reduce':'no-preference'})
    await page.addInitScript(()=>{
      Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copied=text}}})
    })
    const errors=[]
    page.on('pageerror',err=>errors.push(err.message))
    page.on('request',r=>{if(new URL(r.url()).origin!==new URL(url).origin)errors.push(r.url())})
    await page.goto(url)
    await page.locator('figure').waitFor()
    await page.evaluate(()=>document.fonts.ready)
    await shot(page,'site'+width)
    assert.equal(await page.getByRole('slider').count(),0)
    if(width===1440&&process.env.LENS){
      await page.waitForSelector('canvas[data-frame="2"]',{timeout:10000})
      await page.getByRole('button',{name:'Pause'}).click()
      const lens=page.locator('canvas')
      await page.waitForTimeout(120)
      assert.ok(await lens.evaluate(canvas=>{
        const gl=canvas.getContext('webgl2'),viewport=gl.getParameter(gl.VIEWPORT)
        return viewport[2]===canvas.width&&viewport[3]===canvas.height
      }),'camera cropped after resizing')
      const first=await lens.screenshot()
      assert.ok(first.length>5000,'empty optical scene')
      assert.deepEqual(await lens.screenshot(),first)
      await page.getByRole('button',{name:'Play',exact:true}).click()
      await page.waitForTimeout(360)
      assert.notDeepEqual(await lens.screenshot(),first,'frozen scene')
      await shot(page,'optics')
    }
    if(width<500){
      assert.equal(await page.locator('canvas:visible').count(),0)
      assert.equal(await page.locator('figure video').count(),0)
      assert.equal(await page.locator('.mast nav a:visible').count(),4)
    }
    await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')})
    await audit(page)
    const viewport=page.viewportSize()
    const before=await page.locator('.primary').boundingBox()
    assert(before.y+before.height<=viewport.height,'primary outside viewport '+width+' '+JSON.stringify(before))
    await page.mouse.move(210,300)
    await page.locator('.primary').focus()
    await page.keyboard.press('Enter')
    await page.locator('.trace.stale').waitFor()
    assert.match(await page.locator('.trace').innerText(),/Changed inputs: model.json/)
    assert.equal(await page.locator('.stack img').getAttribute('src'),'./state-2.webp')
    if(width===1440&&process.env.LENS)assert.equal(await page.locator('canvas').getAttribute('data-step'),'1')
    await shot(page,'stale'+width)
    await press(page)
    await page.locator('.scene-2').waitFor({timeout:3500})
    await press(page)
    assert.match(await page.locator('.trace').textContent(),/4\/5 correct/)
    await audit(page)
    await press(page)
    assert.equal(await page.locator('.scene-4').count(),1)
    await press(page)
    await press(page,'.watch')
    await page.locator('dialog[open]').waitFor()
    await page.waitForFunction(()=>document.querySelector('dialog video').currentTime>0,null,{timeout:10000})
    await page.keyboard.press('Escape')
    await page.locator('dialog').waitFor({state:'hidden'})
    await page.waitForFunction(()=>document.querySelector('dialog video').paused,null,{timeout:2000})
    for (const id of ['experiments','demo']){
      await page.goto(url+'?view='+id+'#'+id,{waitUntil:'networkidle'})
      await page.evaluate(()=>document.fonts.ready)
      assert(Math.abs((await page.locator('#'+id).boundingBox()).y)<5,'cold anchor '+id)
    }
    await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')})
    await page.getByRole('button',{name:/Double the weights/}).click()
    const panel=page.locator('.lab')
    assert.match(await panel.innerText(),/Changed inputs: model.json/)
    await shot(page,'lab'+width)
    await page.getByRole('checkbox').check()
    assert.match(await panel.innerText(),/whitespace/)
    await audit(page)
    await page.locator('.steps').getByRole('button',{name:/Re-evaluate/}).click()
    assert.match(await panel.innerText(),/PASS/)

    const commands='trust init --minimal\ntrust track model.json --tests tests/test_model.py\ntrust check'
    const setup=page.locator('#track')
    assert.equal(await setup.locator('code').textContent(),commands)
    await setup.getByRole('button',{name:'Copy command'}).click()
    assert.equal(await page.evaluate(()=>window.copied),commands)
    await shot(page,'track'+width)
    await page.locator('details').evaluateAll(items=>items.forEach(d=>d.open=true))
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
    assert.deepEqual(errors,[])
    await page.close()
    console.log('Replay, keyboard, layout and axe checks passed at',width)
  }
  const fallback=await browser.newPage({viewport:{width:980,height:820}})
  await fallback.addInitScript(()=>{
    const original=HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext=function(type,...args){
      return type==='webgl2'?null:original.call(this,type,...args)
    }
  })
  await fallback.route('**/state-2.webp',async route=>{
    await new Promise(resolve=>setTimeout(resolve,700))
    await route.continue()
  })
  await fallback.goto(url)
  await fallback.waitForFunction(()=>document.querySelector('figure video')?.currentTime>0,null,{timeout:12000})
  await fallback.getByRole('button',{name:'Pause'}).click()
  assert.ok(await fallback.locator('figure video').evaluate(v=>v.paused))
  await fallback.getByRole('button',{name:'Play',exact:true}).click()
  await fallback.waitForFunction(()=>!document.querySelector('figure video').paused)
  await press(fallback)
  assert.equal(await fallback.locator('figure video').count(),0)
  assert.ok(await fallback.locator('.stack img').evaluate(img=>!img.currentSrc||img.currentSrc.endsWith('/state-2.webp')))
  await press(fallback)
  await press(fallback)
  await fallback.waitForTimeout(850)
  await fallback.locator('.scene-3').waitFor()
  await fallback.goBack()
  await fallback.locator('.scene-2').waitFor()
  await fallback.close()
  const doc=await browser.newPage({viewport:{width:320,height:568}})
  const descriptions=new Set()
  for(const route of Object.values(routes)){
    const response=await doc.goto(url+route+'/')
    assert.equal(response.status(),200)
    await doc.locator('nav [aria-current]').waitFor({timeout:3000})
    assert.equal(await doc.evaluate(()=>document.documentElement.scrollWidth),320,route)
    await doc.addScriptTag({path:require.resolve('axe-core/axe.min.js')})
    const canonical='https://nicolasyusim.github.io/TRUST-AI-Engineering/'+route+'/'
    assert.equal(await doc.locator('link[rel=canonical]').getAttribute('href'),canonical)
    assert.equal(await doc.locator('meta[property="og:url"]').getAttribute('content'),canonical)
    const description=await doc.locator('meta[name=description]').getAttribute('content')
    assert.ok(description && !descriptions.has(description))
    descriptions.add(description)
    for(const attr of ['property="og:description"','name="twitter:description"']){
      assert.equal(await doc.locator('meta['+attr+']').getAttribute('content'),description)
    }
    if(route==='media'){
      assert.equal(await doc.locator('a[download],a[href$=".zip"],a[href*="/releases/download/"]').count(),0)
      assert.equal(await doc.locator('#workflow video').count(),1)
      assert.equal(await doc.locator('video[controls][preload=none]').count(),6)
      assert.equal(await doc.locator('track[kind=captions]').count(),6)
    }
    await audit(doc)
  }
  console.log('Verified documentation pages',Object.keys(routes).length)
} finally {
  await browser.close()
  server.httpServer.close()
}
