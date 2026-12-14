import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { routes } from './pages.mjs'
import { statSync,readdirSync } from 'node:fs'
import { chromium, webkit } from 'playwright'
import { preview } from 'vite'
const require = createRequire(import.meta.url)
const server = await preview({preview:{host:'127.0.0.1',port:4173,strictPort:true}})
const url = 'http://127.0.0.1:4173/'
const browser = process.env.WEBKIT ? await webkit.launch() : await chromium.launch({args:['--enable-unsafe-swiftshader']})
const scripts=readdirSync('dist/assets').filter(f=>f.endsWith('.js'))
assert(scripts.reduce((n,f)=>n+statSync('dist/assets/'+f).size,0)<450000)
assert(statSync('dist/state-1.webp').size<500000)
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
  for (const width of [1440,980,390,320]) {
    const page=await browser.newPage({viewport:{width,height:width===320?568:900},reducedMotion:width<500?'reduce':'no-preference'})
    const errors=[]
    page.on('pageerror',err=>errors.push(err.message))
    page.on('request',r=>{if(!r.url().startsWith(url))errors.push(r.url())})
    await page.goto(url)
    await page.locator('figure').waitFor()
    await page.evaluate(()=>document.fonts.ready)
    await shot(page,'site'+width)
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
    await shot(page,'stale'+width)
    await page.locator('.primary').click()
    await page.locator('.primary').click()
    assert.match(await page.locator('.trace').innerText(),/4\/5 correct/)
    await audit(page)
    await page.locator('.primary').click()
    if(width<500)assert(await page.locator('video').evaluate(v=>v.paused))
    if(width===1440&&process.env.LENS){
      page.on('console',msg=>console.log(msg.text().slice(0,900)))
      await page.getByText('View in 3D').click()
      await page.evaluate(()=>window.scrollTo(0,0))
      await page.waitForFunction(()=>document.querySelector('canvas')?.getContext('webgl2')?.getParameter(0x8B8D),null,{timeout:8000})
      await shot(page,'optics')
      assert.equal(await page.locator('canvas').count(),1)
    }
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

    await page.locator('details').evaluateAll(items=>items.forEach(d=>d.open=true))
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
    assert.deepEqual(errors,[])
    await page.close()
    console.log('Replay, keyboard, layout and axe checks passed at',width)
  }
  const doc=await browser.newPage({viewport:{width:320,height:568}})
  for(const route of Object.values(routes)){
    const response=await doc.goto(url+route+'/')
    assert.equal(response.status(),200)
    await doc.locator('nav [aria-current]').waitFor({timeout:3000})
    assert.equal(await doc.evaluate(()=>document.documentElement.scrollWidth),320,route)
    await doc.addScriptTag({path:require.resolve('axe-core/axe.min.js')})
    await audit(doc)
  }
  console.log('Verified documentation pages',Object.keys(routes).length)
} finally {
  await browser.close()
  server.httpServer.close()
}
