'use strict';
const assert = require('node:assert/strict');
module.exports=async({read,run,click,node,see,inspect,wait,focus,key,wc,result,mark})=>{
  const entry=read?'#spReadDeep':'.sp-pairs-open';
  const close=read?'#spReadClose':'.sp-pairs [data-pair=close]';
  const dialog=read?'#spReadDialog[open]':'dialog.sp-pairs[open]';
  const open=async()=>{
    await focus(entry);
    await click(entry);
    await see(dialog);
    await see(close);
  };
  const active=sel=>run('document.activeElement==='+node(sel));
  const visible=async(child,parent)=>{
    const inside=await run(`(()=>{
      const x=${node(child)}.getBoundingClientRect(),p=${node(parent)}.getBoundingClientRect();
      return x.top>=p.top-1 && x.bottom<=p.bottom+1;
    })()`);
    assert(inside);
  };
  await open();
  await inspect('detail',close);
  const states=result.interactions=[];
  if(read){
    const selected='#spReadContext button[aria-current=true]';
    const position=async n=>{
      assert.equal(await run(node(selected)+'.dataset.line'),String(n));
      assert.equal(await run(`document.querySelectorAll('#spReadContext [tabindex="0"]').length`),1);
      await visible(selected,'#spReadContext');
      states.push('sentence-'+n);
    };
    await position(2);
    await focus('#spReadDraft');
    await wc.insertText('雨水收集在铜碗里。');
    await key('ArrowUp');
    await position(2);
    await focus(selected);
    await key('ArrowDown');
    await position(3);
    assert(await active(selected));
    assert(await run(node('#spReadDraft')+".value==='' && "+node('#spReadNext')+'.disabled'));
    await inspect('next',selected);
    await key('Home');
    await position(1);
    assert(await run(node('#spReadPrev')+'.disabled'));
    await click('#spReadEvidence');
    await position(2);
    assert(await run(node('#spReadDraft')+".value==='雨水收集在铜碗里。'"));
    await focus('#spReadCheck');
    await click('#spReadCheck');
    assert(await active('#spReadReference'));
    assert(await run(node('#spReadReference')+".textContent.includes('他们用铜碗收集雨水。')"));
    await visible('#spReadReference p','.sr-scroll');
    await inspect('compare','#spReadReference p');
    await click('#spReadCheck');
    assert(await run(node('#spReadReference')+'.hidden'));
    await focus('#spReadNext');
    await click('#spReadNext');
    await position(3);
    assert(await active(selected));
    await click('#spReadPrev');
    await position(2);
    states.push('draft-restored','compare-visible','boundary-focus');
  } else {
    const cue='.pp-prompt', lines='.pp-lines', search='[data-pair=search]';
    const check='[data-pair=check]',clear='[data-pair=clear]';
    const count=async n=>{
      assert.equal(await run(node('.dr-count')+'.textContent'),'已选 '+n+' / 2');
      states.push('selected-'+n);
    };
    const word=async(area,value)=>{
      const css=await run(`(()=>{
        const area=${node(area)};
        const el=[...area.querySelectorAll('p:not([hidden]) button')].find(b=>b.textContent===${JSON.stringify(value)});
        return el?${JSON.stringify(area)}+' p:nth-child('+([...area.children].indexOf(el.parentNode)+1)+') [data-word="'+el.dataset.word+'"]':null;
      })()`);
      assert(css);
      await focus(css);
      await click(css);
      assert(await run(node(css)+".getAttribute('aria-pressed')==='true'"));
      assert.equal(await run('document.querySelectorAll('+JSON.stringify(area+' button[tabindex="0"]')+').length'),1);
    };
    await count(0);
    await click(check);
    assert(await active('.pp-feedback'));
    await see('[data-comparison=incomplete]');
    await word(cue,'catch');
    await count(1);
    await key('ArrowRight');
    assert.equal(await run('document.activeElement.textContent'),'the');
    await inspect('cue','.pp-picked');
    await focus(search);
    await wc.insertText('missing');
    await see('.pp-empty');
    await run(node(search)+'.select()');
    await wc.insertText('harbour');
    assert.equal(await run(node('.dr-results')+'.textContent'),'1 / 3 行');
    await word(lines,'Board');
    await count(2);
    await inspect('paired',check);
    await click(check);
    assert(await active('.pp-feedback'));
    await see('[data-comparison=manual]');
    await visible('.pp-feedback b','.pp-left');
    assert(!await run(node('.pp-feedback')+'.textContent.match(/得分|判分|正确率/) !== null'));
    await inspect('compare','.pp-feedback b');
    await click(clear);
    await count(0);
    assert(await run('document.activeElement.closest(".pp-prompt")!==null'));
    await word(cue,'free');
    await word(cue,'shuttle');
    await word(lines,'shuttle');
    await word(lines,'free');
    await click(check);
    await see('[data-comparison=same]');
    assert.equal(await run("document.querySelectorAll('.pp-picked').length"),4);
    await inspect('same','.pp-feedback b');
    states.push('filter-empty','filter-one','incomplete','manual','same','range-reversed','reset-focus');
  }
  mark('closing');
  await click(close);
  await wait('!'+node(dialog)+' && document.activeElement==='+node(entry));
  await open();
  assert(await run(read ? node('#spReadDraft')+".value==='' && "+node('#spReadReference')+'.hidden'
    : "!document.querySelector('.pp-picked') && document.querySelector('[data-pair=search]').value==='' && document.querySelector('.pp-feedback').hidden"));
  await run(node(dialog)+'.close()');
  await wait('!'+node(dialog)+' && document.activeElement==='+node(entry));
  states.push('return-focus','reopen-clean');
};
