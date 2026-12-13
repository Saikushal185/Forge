const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'})
 try{
 const page=await browser.newPage({viewport:{width:1380,height:1080}})
 page.on('pageerror',console.error)
 page.setDefaultTimeout(45000)
 const port=Number(process.env.FORGE_PORT)
 assert(port>1024&&port!==8090&&process.env.TEST_KEY)
 const url='http://127.0.0.1:'+port
 const call=async (path,data)=>{
  const response=await page.request.post(url+'/api/'+path,{data})
  assert(response.ok(),await response.text())
  return response.json()
 }
 const r=await call('erp/runs',{delay:5,seed:42})
 await call('erp/runs/'+r.id+'/advance',{days:3,expected_elapsed:0})
 await page.goto(url+'/?run='+r.id+'#incidents')
 const click=name=>page.getByRole('button',{name,exact:true}).click()
 await click('Investigate message')
 await click('View impact')
 await click('Compare recovery plans')
 await page.getByLabel('Decision rationale').fill('Isolated UI test')
 await click('Submit for approval')
 await page.getByLabel('Local reviewer key').fill(process.env.TEST_KEY)
 await page.getByLabel('Reviewer note').fill('Automated test approval')
 await click('Approve plan')
 await page.getByLabel('Execution note').fill('Execute isolated test')
 await click('Execute on copy')
 await page.getByText('Simulated outcomes').waitFor()
 await page.getByRole('status').waitFor({state:'hidden'})
 await page.screenshot({path:'../reports/forge-test-outcomes.png',fullPage:true})
 await click('Inspect factory copy')
 await page.getByText('Simulation complete',{exact:false}).waitFor()
 assert.notEqual(await page.evaluate(()=>localStorage.forgeRun),r.id)
 console.log('Isolated Chrome request, approval, execution and branch inspection passed')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
