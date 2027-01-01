import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../docs/index.html', import.meta.url), 'utf8');

// A small DOM double for the builder. Layout and clipboard permissions need a browser.
function load(hash = '') {
  const elements = new Map();
  const element = () => ({
    children: [], attrs: {}, classList: { toggle() {} },
    setAttribute(k,v) { this.attrs[k]=v; },
    append(item) { this.children.push(item); },
    replaceChildren() { this.children=[]; },
    getBoundingClientRect() { return {top:1400}; },
    querySelector(selector) { return this[selector] ??= element(); },
    focus(){}, select(){}, setSelectionRange(start,end){this.range=[start,end];}
  });
  const get = id=>elements.get(id);
  for (const [,id] of source.matchAll(/\bid="([^"]+)"/g)) elements.set(id,element());
  get('profiles').append = b=>elements.set(b.id,b);
  get('catalog').textContent = source.split('id="catalog">')[1].split('</script>')[0];
  const switches = ()=>get('list').children.map(row=>row.input);
  const document = { documentElement:{}, getElementById:get, createElement:element,
    querySelectorAll: selector => selector==='.switch'?switches():[], execCommand:()=>false };
  let copied;
  const navigator = {clipboard:{writeText: async value=>{copied=value;}}};
  const page = {document, navigator, location:{hash}, innerHeight:920, addEventListener(){}, setTimeout(){}, clearTimeout(){}};
  const code = source.split('<script>')[1].split('</script>')[0];
  vm.runInNewContext(code,page);
  return {get, switches, page, copied:()=>copied};
}

test('English is the default and a language switch keeps the chosen rules',()=>{
  const {get,switches,page} = load();
  assert.equal(page.document.documentElement.lang,'en');
  assert.equal(switches().length,10);
  assert.ok(switches().every(t=>t.checked));
  const first = get('result').value.split('\n')[0];
  switches()[0].onchange({target:{checked:false}});
  assert.equal(get('count').textContent,'9 / 10');
  assert.ok(!get('result').value.includes(first));
  get('ru').onclick();
  assert.equal(page.document.documentElement.lang,'ru');
  assert.equal(switches()[0].checked,false);
  assert.equal(get('result').value.split('\n').length,9);
  assert.match(get('result').value,/Оценивай/);
  assert.equal(get('local').href,'imagelock.html#ru');
});

test('All 1024 combinations in each language match their selected lines',()=>{
  for(const lang of ['en','ru']){
    const {get,switches} = load('#'+lang);
    const lines=get('result').value.split('\n');
    assert.equal(lines.length,10);
    assert.ok(lines.join('\n').length<=1500);
    const controls=switches();
    let prev=1023;
    for(let n=0;n<1024;n++){
      const mask=n^(n>>1);
      controls.forEach((c,i)=>{
        if((prev^mask)&(1<<i))c.onchange({target:{checked:!!(mask&(1<<i))}});
      });
      const expected=lines.filter((_,i)=>mask&(1<<i)).join('\n');
      assert.equal(get('result').value,expected);
      assert.equal(get('copy').disabled,mask===0);
      assert.equal(get('save').disabled,mask===0);
      prev=mask;
    }
  }
});

test('Presets, clipboard and manual fallback',async()=>{
  const {get,page,copied}=load();
  for(const [name,count] of Object.entries({daily:5,project:7,writing:4,none:0,all:10})){
    get('profile-'+name).onclick();
    assert.equal(get('count').textContent,count+' / 10');
  }
  await get('copy').onclick();
  assert.equal(copied(),get('result').value);
  page.navigator.clipboard=null;
  await get('quick').onclick();
  assert.deepEqual(get('result').range,[0,get('result').value.length]);
  assert.match(get('alert').textContent,/selected/);
});
