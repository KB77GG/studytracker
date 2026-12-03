const {chromium}=require('playwright');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../../../..');
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.QA_CHROME});
  const page=await browser.newPage({viewport:{width:390,height:900}});
  const data=JSON.parse(fs.readFileSync(path.join(__dirname,'long-layout-data.json'),'utf8'));
  await page.setContent('<!doctype html><html lang="zh-CN"><meta name="viewport" content="width=device-width,initial-scale=1"><body><div class="pv"><main style="padding:16px"><aside class="pv-card pv-material" id="material"></aside></main></div></body></html>');
  await page.addStyleTag({content:fs.readFileSync(path.join(root,'static/css/practice_vocabulary.css'),'utf8')});
  await page.evaluate(()=>{window.PracticeVocabularyCore={};});
  await page.addScriptTag({content:fs.readFileSync(path.join(root,'static/js/practice_vocabulary_render_details.js'),'utf8')});
  await page.evaluate(data=>document.getElementById('material').append(window.PracticeVocabularyDetails.collocations(data)),data);
  const checks=[];
  for(const width of [320,390,768,1280]){
    await page.setViewportSize({width,height:900});
    assert(await page.evaluate(()=>[document.documentElement,...document.querySelectorAll('.pv-collocations,dt,dd')].every(el=>el.scrollWidth<=el.clientWidth+1)));
    checks.push({width,noOverflow:true});
    if(width===390)await page.locator('#material').screenshot({path:path.join(__dirname,'long-collocations-mobile.png')});
  }
  fs.writeFileSync(path.join(__dirname,'long-layout-check.json'),JSON.stringify({componentOnly:true,word:data.word,checks},null,2)+'\n');
  await browser.close();
  console.log(checks);
})().catch(error=>{console.error(error);process.exit(1);});
