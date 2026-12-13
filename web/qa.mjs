import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { chromium } from 'playwright'
import { preview } from 'vite'
const require = createRequire(import.meta.url)
const server = await preview({preview:{host:'127.0.0.1',port:4173,strictPort:true}})
const url = 'http://127.0.0.1:4173/'
const browser = await chromium.launch()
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
    const page=await browser.newPage({viewport:{width,height:900},reducedMotion:width<500?'reduce':'no-preference'})
    const errors=[]
    page.on('pageerror',err=>errors.push(err.message))
    page.on('request',r=>{if(!r.url().startsWith(url))errors.push(r.url())})
    await page.goto(url)
    await page.locator('figure').waitFor()
    await page.evaluate(()=>document.fonts.ready)
    await shot(page,'site'+width)
    await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')})
    await audit(page)
    const still=await page.locator('.stack').innerHTML()
    await page.mouse.move(210,300)
    await page.locator('.primary').focus()
    await page.keyboard.press('Enter')
    await page.getByText('× FAIL',{exact:true}).last().waitFor()
    const panel=page.locator('.lab')
    assert.match(await panel.innerText(),/Changed inputs: model.json/)
    await shot(page,'lab'+width)
    await page.getByRole('checkbox').check()
    assert.match(await panel.innerText(),/whitespace/)
    await audit(page)
    await page.getByRole('button',{name:/Re-evaluate/}).click()
    assert.match(await panel.innerText(),/PASS/)
    if (width<500) assert.equal(still,await page.locator('.stack').innerHTML())
    await page.locator('details').evaluateAll(items=>items.forEach(d=>d.open=true))
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
    assert.deepEqual(errors,[])
    await page.close()
    console.log('Replay, keyboard, layout and axe checks passed at',width)
  }
  if(capture){
    const page=await browser.newPage({viewport:{width:1280,height:640}})
    await page.goto(url+'?poster')
    await page.locator('.poster').waitFor()
    await page.evaluate(()=>document.fonts.ready)
    await shot(page,'social')
    if (process.env.FILM) {
      await page.setViewportSize({width:1280,height:720})
      await page.goto(url+'?film')
      await page.waitForFunction(()=>window.renderFrame)
      await page.evaluate(()=>document.fonts.ready)
      for (let frame=0;frame<20*12;frame++) {
        await page.evaluate(t=>new Promise(done=>{
          window.renderFrame(t)
          requestAnimationFrame(()=>requestAnimationFrame(()=>done(true)))
        }),frame/12)
        await shot(page,'frame'+String(frame).padStart(3,'0'))
      }
    }
  }
} finally {
  await browser.close()
  server.httpServer.close()
}
