// Optional DOM logic checks. No browser, package installation or network needed.
// Run node tests/viewer.cjs from the repository root.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const html = fs.readFileSync('tarski/view.html','utf-8');
const source = html.split('<script>')[1].split('</script>')[0];
const gallery = fs.readFileSync('examples/tarski.html', 'utf-8');
const saved = JSON.parse(gallery.split("const initial = ")[1].split(";\nconst live")[0]);
const fixtures = [...saved.gallery];
for (const [,formula] of vm.runInNewContext(source.split("const examples = ")[1].split("];")[0] + "]")) {
  const result = require("node:child_process").execFileSync(process.env.PYTHON || "python",
    ["-m","tarski","--json",formula], {encoding:"utf-8"});
  fixtures.push(JSON.parse(result));
}
let activeTimer, calls = 0;
class Mock {
 constructor(tag) {
   this.tag = tag; this.children = []; this.attributes = {}; this.hidden = false;
   this.textContent=''; this.disabled = false; this.classList = {toggle(){}};
 }
 append(...children) { this.children.push(...children); }
 setAttribute(key,val) { this.attributes[key] = String(val); }
 replaceChildren(...children) { this.children = children; }
 click() { if (!this.disabled) return this.onclick(); }
 focus(){}
 showModal() { this.open = true; }
 close() { this.open = false; }
 requestSubmit() { return this.onsubmit({preventDefault(){}}); }
 get rows() { return this.children.flatMap(group => group.children); }
 get cells() { return this.children; }
}
const elements = new Map(Array.from(html.matchAll(/<([a-z0-9]+) [^>]*?id="(\w+)"[^>]*>/g), m => {
 const node = new Mock(m[1]); node.hidden = m[0].includes(' hidden'); return [m[2],node];
}));
const elem = id => elements.get(id);
elem('editor').elements=[elem('formula'),elem('solve')];
const document = {
  getElementById:elem,createElement:t=>new Mock(t),createElementNS:(_,t)=>new Mock(t),
  addEventListener(name,fn){this[name]=fn}
};
const globals = {window:{addEventListener(){}},document,setInterval(fn){activeTimer=fn;return fn},clearInterval(){activeTimer=undefined},
  fetch: async (url,opt) => {
    calls++;assert.equal(url,'/solve');
    let answer = fixtures.find(f=>f.formula===JSON.parse(opt.body).formula);
    return {ok:!!answer,json:()=>answer||{error:'Недопустимый ввод'}};
  }};
function init(live,first=fixtures[0]) {
 const context = vm.createContext({...globals});
 vm.runInContext(source.replace('/*DATA*/null',()=>JSON.stringify(first)).replace('/*LIVE*/false',String(live)),context);
 return context;
}
function verifyFrame(branch, i) {
 const rows=elem('matrix').rows, frame=branch.frames[i], last=i===branch.frames.length-1;
 assert.equal(rows.length,frame.rows.length + 1 + Number(last));
 assert.deepEqual(rows[0].cells.slice(1).map(c=>c.textContent),frame.columns);
 frame.rows.forEach((row,n) => assert.deepEqual(rows[n+1].cells.slice(1).map(c=>c.textContent),row.signs.map(s=>['−','0','+'][s+1])));
 assert.equal(elem('prev').disabled,i===0);
 assert.equal(elem('next').disabled,last);
 assert.equal(elem('verdict').hidden,!last);
 if(last) {
  assert.deepEqual(rows.at(-1).cells.slice(1).map(c=>c.attributes['aria-label']),branch.truth.map(v=>v?'Истина':'Ложь'));
  assert.equal(elem('verdict').children[1].children[0].textContent.split(' ')[0],branch.result?'Истина':'Ложь');
 }
}
(async () => {
 for(const fixture of fixtures){
  const ctx=init(false,fixture);
  assert.equal(elem('work').hidden,!fixture.steps.length);
  assert.equal(elem('empty').hidden,!!fixture.steps.length);
  for(let i=0;i<fixture.steps.length;i++) {
   elem('stepButtons').children[i].click();
   const step=fixture.steps[i];
   for(let j=0;j<step.branches.length;j++){
    elem('branches').children[j].click();
    const b=step.branches[j];
    for(let k=b.frames.length-1;k>=0;k--){
     verifyFrame(b,k);
     elem('prev').click();
    }
    if (b.frames.length>1){
      document.keydown({key:'ArrowRight',target:{closest(){return false}}});
      verifyFrame(b,1);
      elem('progress').oninput({target:{value:b.frames.length-1}});
      elem('play').click();
      verifyFrame(b,0);
      elem('play').click();
      assert.equal(activeTimer,undefined);
      elem('play').click();
      for(let k=1;k<b.frames.length;k++){activeTimer(); verifyFrame(b,k);}
      assert.equal(activeTimer,undefined);
    }
   }
  }
  elem('help').click(); assert.equal(elem('guide').open,true);
  elem('close').click(); assert.equal(elem('guide').open,false);
 }
 const offline = vm.createContext({...globals});
 vm.runInContext(gallery.split("<script>")[1].split("</script>")[0],offline);
 assert.equal(elem("gallery").children.length,7);
 for(const [index,entry] of saved.gallery.entries()){
  elem("gallery").children[index].click();
  assert.equal(elem("original").textContent, entry.formula);
  assert.equal(elem("exact").textContent,entry.result);
  assert.equal(elem("sturm").hidden,index!==1);
  if(index===1)assert.match(elem("sturmCount").textContent,/2 = 1/);
 }
 assert.equal(calls,0);
 init(true);
 for (const button of elem('examples').children) {
   button.click(); await new Promise(resolve=>setImmediate(resolve));
   assert.equal(elem('feedback').hidden,true);
   assert.equal(elem('work').hidden,false);
 }
 assert.equal(calls,4);
 elem('formula').value='oops'; await elem('editor').requestSubmit();
 assert.equal(elem('feedback').hidden,false);
 assert.equal(elem('work').hidden,true);
 assert.equal(elem('result').textContent,'—');
 console.log('ok: static and live; every cell, truth, step, branch, keyboard, slider, autoplay, help, example and error state');
})().catch(err=>{console.error(err);process.exit(1)});
