// Self-contained loopback browser fixture; never a deployed Gateway.
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE ?? '../../frontend/node_modules/@playwright/test/index.mjs');
const directory=new URL('./vassilflow_extension_workflows/static/',import.meta.url);
const server=createServer(async(req,res)=>{
  if(req.url==='/index.mjs'||req.url==='/style.css'){
    res.setHeader('Content-Type',req.url.endsWith('.mjs')?'text/javascript':'text/css');
    res.end(await readFile(new URL(req.url.slice(1),directory)));return;
  }
  res.setHeader('Content-Type','text/html');
  res.end(`<!doctype html><html><head><title>Workflow test</title></head><body><main></main><script type="module">
    import plugin from '/index.mjs';
    window.calls=[];window.opened=[];window.state='running';window.hidden=false;window.failList=0;window.failGet=0;window.loseLaunch=0;window.identities=new Set();window.savedDefinitions=[];window.definitionScript='';
    let saved, second;
    async function respond(action,value){
      if(window.holdAction===action){
        window.holdAction=null;
        await new Promise(resolve=>{window.releaseAction=resolve;});
      }
      return value;
    }
    window.view=plugin.surfaces[0].mount(document.querySelector('main'),{locale:'en',signal:new AbortController().signal,
      openConversation:async id=>window.opened.push(id),
      callBackend:async(action,payload)=>{
        calls.push({action,payload});
        if(action==='definitions')return {definitions:window.savedDefinitions};
        if(action==='save_definition'){const item={name:payload.name,version:'saved-version'};window.savedDefinitions=[item];window.definitionScript=payload.script;return item;}
        if(action==='get_definition'&&window.failDefinition)throw Error('Definition lookup failed');
        if(action==='get_definition')return {...payload,script:window.definitionScript};
        const bytes=new TextEncoder().encode('Exact <img src=x onerror=alert(1)> file');
        const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
        if(action==='get_artifact')return {version:'artifact-v1',sha256:hash,offset:0,next_offset:null,content_base64:btoa(new TextDecoder().decode(bytes))};
        if(action==='get_step'&&window.fileReview)return {kind:'file',name:'report.txt',size:bytes.length,sha256:window.badHash?'bad':hash,artifact_version:'artifact-v1'};
        if(action==='get_step')return {output:{report:'Retained <img src=x onerror=alert(1)> report'},artifact_version:'artifact-v1'};
        if(action==='decide'){window.state='completed';return {status:'approved'};}
        if(action==='recover'){window.state='paused';return {status:'queued'};}
        if(action==='resume'){window.state='completed';return {status:'resumed'};}
        if(action==='launch' && window.secondId){
          second={...payload,run_id:window.secondId,status:'completed',steps:[],checkpoints:[],logs:[],result:42};
          return respond(action,{run_id:second.run_id,status:'queued'});
        }
        if(second && payload.run_id===second.run_id){
          if(action==='get')return respond(action,second);
          if(action==='delete'){second=null;return respond(action,{deleted:true});}
        }
        if(action==='launch'){saved=payload;identities.add(payload.request_id);if(window.loseLaunch-- > 0)throw Error('Launch response lost');return {run_id:'fixture-run',status:'queued'};}
        if(action==='list' && window.failList-- > 0)throw Error('List refresh failed');
        if(action==='get' && window.failGet-- > 0)throw Error('Inspection refresh failed');
        if(action==='list'){
          const runs=saved&&!window.hidden?[{run_id:'fixture-run',status:window.state}]:[];
          if(second)runs.unshift({run_id:second.run_id,status:second.status});
          return respond(action,{runs});
        }
        if(action==='cancel'){window.state='cancelled';return {status:'cancelling'};}
        if(action==='delete'){window.hidden=true;return {deleted:true};}
        if(action==='get'){
          const snapshot={fingerprint:'fingerprint',checkpoints:(window.state==='waiting_approval'||(window.fileReview&&window.state==='completed'))?[{step_id:'confirm',attempt:1,kind:'humanCheckpoint',status:window.state==='completed'?'approved':'pending',source_step_id:'check',artifact_version:'artifact-v1'}]:window.state==='paused'?[{step_id:'p',attempt:1,kind:'pause',status:'pending'}]:[],run_id:'fixture-run',status:window.state,script:saved.script,args:saved.args,script_hash:'script-version',args_hash:'args-version',limits:{concurrency:2,max_calls:8},steps:[{step_id:'check',agent_ref:'lead_agent',status:window.state,thread_id:'child-thread',run_id:'child-run'}],logs:['Checking'],result:'<img src=x onerror=alert(1)>'};
          if(window.holdGet){
            window.holdGet=false;
            await new Promise(resolve=>{window.releaseGet=resolve;});
          }
          return snapshot;
        }
      }});
  </script></body></html>`);
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const browser=await chromium.launch({headless:true,...(process.env.PLAYWRIGHT_CHANNEL?{channel:process.env.PLAYWRIGHT_CHANNEL}:{})});
try{
  const page=await browser.newPage({viewport:{width:1280,height:1000}});
  const errors=[];page.on('pageerror',e=>{errors.push(e.message);console.error(e.message);});
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  await page.getByRole('button',{name:'Launch workflow',exact:true}).click();
  await page.getByRole('heading',{name:'fixture-run · running',exact:true}).waitFor();
  const launch=await page.evaluate(()=>calls.find(c=>c.action==='launch'));
  // A normal detail poll updates the existing navigation button without a list request.
  const recent=page.locator('nav button').first();
  const listCalls=()=>page.evaluate(()=>calls.filter(c=>c.action==='list').length);
  const initialLists=await listCalls();
  await page.evaluate(()=>window.state='paused');
  await page.getByRole('heading',{name:'fixture-run · paused',exact:true}).waitFor();
  assert.equal(await recent.textContent(),'fixture- · paused');
  assert.equal(await listCalls(),initialLists);
  // A slow checkpoint refresh must not undo the newer response from Resume.
  const refresh=page.getByRole('button',{name:'Refresh checkpoint',exact:true});
  await refresh.evaluate(b=>{window.heldButton=b;window.holdGet=true;});
  await refresh.click();
  await page.waitForFunction(()=>typeof window.releaseGet==='function');
  await page.getByRole('button',{name:'Resume this checkpoint',exact:true}).click();
  await page.getByRole('heading',{name:'fixture-run · completed',exact:true}).waitFor();
  await page.evaluate(()=>window.releaseGet());
  await page.waitForFunction(()=>!window.heldButton.disabled);
  assert.equal(await recent.textContent(),'fixture- · completed');
  assert.equal(await page.getByRole('heading',{name:'fixture-run · completed',exact:true}).count(),1);
  assert.equal(await page.getByRole('button',{name:'Resume this checkpoint',exact:true}).count(),0);
  assert.equal(await listCalls(),initialLists);
  await page.evaluate(()=>window.state='recoverable');
  // Refresh the selected run through the existing list action.
  await page.locator('nav button').first().click();
  await page.getByRole('button',{name:'Recover workflow',exact:true}).click();
  assert.equal(await page.evaluate(()=>calls.filter(c=>c.action==='recover').length),1);
  await page.getByRole('button',{name:'Resume this checkpoint',exact:true}).waitFor();
  assert.equal(await recent.textContent(),'fixture- · paused');
  await page.evaluate(()=>window.state='running');
  await page.locator('nav button').first().click();

  assert.equal(launch.payload.request_id.length,32);
  assert.match(launch.payload.script,/await agent/);
  await page.getByRole('button',{name:'Open child conversation',exact:true}).click();
  assert.deepEqual(await page.evaluate(()=>opened),['child-thread']);
  assert.equal(await page.locator('img').count(),0);
  await page.getByRole('button',{name:'Cancel workflow',exact:true}).click();
  await page.getByRole('heading',{name:'fixture-run · cancelled',exact:true}).waitFor();
  assert.equal(await recent.textContent(),'fixture- · cancelled');
  await page.getByRole('button',{name:'Delete retained record',exact:true}).click();
  await page.waitForFunction(()=>window.hidden);
  // Switching runs during launch or a list refresh keeps the user's choice.
  const secondId='97e5fc222d8c448284429ffd366158bc';
  const launchButton=page.getByRole('button',{name:'Launch workflow',exact:true});
  const firstRun=page.getByRole('button',{name:'fixture- · waiting_approval',exact:true});
  const firstDetail=page.getByRole('heading',{name:'fixture-run · waiting_approval',exact:true});
  const secondRun=page.getByRole('button',{name:'97e5fc22 · completed',exact:true});
  const secondDetail=page.getByRole('heading',{name:secondId+' · completed',exact:true});
  async function hold(action,button){
    await page.evaluate(key=>{window.holdAction=key;window.releaseAction=null;},action);
    await button.click();
    await page.waitForFunction(()=>typeof window.releaseAction==='function');
  }
  for(const delayed of ['launch','list']){
    await page.reload();
    await page.evaluate(()=>window.state='paused');
    await launchButton.click();
    await page.getByRole('heading',{name:'fixture-run · paused',exact:true}).waitFor();
    await page.evaluate(id=>window.secondId=id,secondId);
    await page.getByLabel('Script',{exact:true}).fill('return 42;');
    await hold(delayed,launchButton);
    await page.getByLabel('Script',{exact:true}).fill('return 43;');
    assert.equal(await launchButton.isDisabled(),true);
    await page.evaluate(()=>window.state='waiting_approval');
    await page.getByRole('button',{name:'fixture- · paused',exact:true}).click();
    await firstDetail.waitFor();
    await page.evaluate(()=>window.releaseAction());
    await page.waitForFunction(()=>!document.querySelector('button[type=submit]').disabled);
    assert.equal(await firstDetail.count(),1);
    assert.equal(await firstRun.count(),1);
    assert.equal(await secondRun.count(),1);
  }
  // Old controls disappear immediately. A late detail or delete cannot replace the active run.
  await secondRun.evaluate(b=>window.heldButton=b);
  await hold('get',secondRun);
  assert.equal(await page.getByRole('button',{name:'Review exact output',exact:true}).count(),0);
  await firstRun.click();
  await firstDetail.waitFor();
  await page.evaluate(()=>window.releaseAction());
  await page.waitForFunction(()=>!window.heldButton.disabled);
  assert.equal(await firstDetail.count(),1);
  await secondRun.click();
  await secondDetail.waitFor();
  const desktop=page.viewportSize();
  await page.setViewportSize({width:320,height:740});
  const panelFits=()=>page.locator('.script-workflows').evaluate(panel=>panel.scrollWidth<=panel.clientWidth);
  assert.ok(await secondDetail.evaluate(h=>h.scrollWidth<=h.clientWidth),'The full run ID should wrap');
  assert.ok(await panelFits(),'The run details should fit a narrow panel');
  await page.setViewportSize(desktop);
  await hold('delete',page.getByRole('button',{name:'Delete retained record',exact:true}));
  await firstRun.click();
  await firstDetail.waitFor();
  await page.evaluate(()=>window.releaseAction());
  await secondRun.waitFor({state:'detached'});
  assert.equal(await firstDetail.count(),1);
  for(const failure of ['failList','failGet','loseLaunch']){
    await page.reload();
    await page.waitForFunction(()=>calls.some(c=>c.action==='list'));
    await page.evaluate(key=>window[key]=1,failure);
    await page.getByRole('button',{name:'Launch workflow',exact:true}).click();
    await page.waitForFunction(()=>!document.querySelector('button[type=submit]').disabled);
    if(failure!=='loseLaunch'){
      assert.match(await page.getByRole('status').textContent(),/fixture-run/);
      await page.getByRole('button',{name:'Retry inspection',exact:true}).click();
    }else{
      await page.getByRole('button',{name:'Launch workflow',exact:true}).click();
    }
    await page.getByRole('heading',{name:'fixture-run · running',exact:true}).waitFor();
    // Resubmitting unchanged accepted input also keeps its launch identity.
    await page.getByRole('button',{name:'Launch workflow',exact:true}).click();
    await page.waitForFunction(()=>!document.querySelector('button[type=submit]').disabled);
    assert.equal(await page.evaluate(()=>identities.size),1,failure);
    await page.getByLabel('Script',{exact:true}).fill('return 43;');
    await page.getByRole('button',{name:'Launch workflow',exact:true}).click();
    await page.waitForFunction(()=>!document.querySelector('button[type=submit]').disabled);
    assert.equal(await page.evaluate(()=>identities.size),2,failure);
  }
  await page.evaluate(()=>window.state='waiting_approval');
  await page.getByRole('button',{name:'Launch workflow',exact:true}).click();
  await page.getByRole('button',{name:'Review exact output',exact:true}).click();
  assert.equal(await recent.textContent(),'fixture- · waiting_approval');
  await page.getByRole('button',{name:'Approve this version',exact:true}).click();
  await page.getByRole('heading',{name:'fixture-run · completed',exact:true}).waitFor();
  const decision=await page.evaluate(()=>calls.find(c=>c.action==='decide').payload);
  assert.equal(decision.artifact_version,'artifact-v1');assert.equal(decision.attempt,1);
  await page.evaluate(()=>{window.state='waiting_approval';window.fileReview=true;window.badHash=true;});
  await page.getByRole('button',{name:'Launch workflow',exact:true}).click();
  await page.getByRole('button',{name:'Review exact output',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('[role=status]').textContent.includes('mismatch'));
  assert.equal(await page.getByRole('button',{name:'Approve this version',exact:true}).count(),0);
  await page.evaluate(()=>window.badHash=false);
  await page.getByRole('button',{name:'Review exact output',exact:true}).click();
  await page.getByRole('link',{name:'Download this exact version',exact:true}).waitFor();
  assert.equal(await page.locator('img').count(),0);
  await page.getByRole('button',{name:'Approve this version',exact:true}).click();
  await page.getByRole('heading',{name:'fixture-run · completed',exact:true}).waitFor();
  await page.getByRole('button',{name:'Review exact output',exact:true}).click();
  const retainedDownload=page.getByRole('link',{name:'Download this exact version',exact:true});
  await retainedDownload.waitFor();
  assert.equal(await retainedDownload.evaluate(async a=>await (await fetch(a.href)).text()),'Exact <img src=x onerror=alert(1)> file');
  assert.equal(await page.getByRole('button',{name:'Approve this version',exact:true}).count(),0);
  await page.getByRole('button',{name:'fixture- · completed',exact:true}).click();
  await page.getByRole('button',{name:'Review exact output',exact:true}).click();
  await retainedDownload.waitFor();
  assert.equal(await retainedDownload.evaluate(async a=>await (await fetch(a.href)).text()),'Exact <img src=x onerror=alert(1)> file');
  await page.evaluate(()=>window.state='paused');
  await page.getByRole('button',{name:'Launch workflow',exact:true}).click();
  await page.getByRole('button',{name:'Resume this checkpoint',exact:true}).click();
  await page.getByRole('heading',{name:'fixture-run · completed',exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>calls.find(c=>c.action==='resume').payload.step_id),'p');
  const workflowName=page.getByLabel('Workflow name',{exact:true});
  const hint=page.locator('#workflow-name-hint');
  const save=page.getByRole('button',{name:'Save workflow version',exact:true});
  assert.match(await hint.textContent(),/1–80.*A–Z.*a–z.*0–9/);
  for(const invalid of ['', 'Đốichiếu42', 'contains space', 'x'.repeat(81)]){
    await workflowName.fill(invalid);
    await save.click();
    assert.equal(await workflowName.getAttribute('aria-invalid'),'true');
    assert.match(await hint.textContent(),/Invalid workflow name.*kiem-tra-42/);
  }
  assert.equal(await page.evaluate(()=>calls.filter(c=>c.action==='save_definition').length),0);
  const validName='kiem-tra-42_'.padEnd(80,'A');
  await workflowName.fill(validName);
  assert.equal(await workflowName.getAttribute('aria-invalid'),null);
  await save.click();
  await page.waitForFunction(name=>window.savedDefinitions[0]?.name===name,validName);
  await page.getByRole('status').filter({hasText:validName}).waitFor();
  await page.setViewportSize({width:320,height:740});
  assert.ok(await panelFits(),'An 80-character name and its version must fit a narrow panel');
  await page.setViewportSize(desktop);
  await workflowName.fill('inspection');
  await page.getByRole('button',{name:'Save workflow version',exact:true}).click();
  await page.getByRole('option',{name:'inspection · saved-versio',exact:true}).waitFor({state:'attached'});
  await page.getByLabel('Saved workflow version',{exact:true}).selectOption(JSON.stringify({name:'inspection',version:'saved-version'}));
  await page.getByRole('button',{name:'Launch workflow',exact:true}).click();
  await page.waitForFunction(()=>calls.some(c=>c.action==='launch'&&c.payload.definition?.version==='saved-version'));
  assert.equal(await page.evaluate(()=>calls.filter(c=>c.action==='launch').at(-1).payload.script),undefined);
  await page.getByLabel('Script',{exact:true}).fill('return "previous editor";');
  await page.evaluate(()=>window.failDefinition=true);
  await page.getByLabel('Saved workflow version',{exact:true}).selectOption(JSON.stringify({name:'inspection',version:'saved-version'}));
  await page.waitForFunction(()=>document.querySelector('[role=status]').textContent.includes('Definition lookup failed'));
  assert.equal(await page.getByRole('button',{name:'Launch workflow',exact:true}).isDisabled(),true);
  const beforeFailedSubmit=await page.evaluate(()=>calls.filter(c=>c.action==='launch').length);
  await page.locator('form').evaluate(form=>form.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true})));
  assert.equal(await page.evaluate(()=>calls.filter(c=>c.action==='launch').length),beforeFailedSubmit);
  await page.getByLabel('Saved workflow version',{exact:true}).selectOption('');
  assert.equal(await page.getByRole('button',{name:'Launch workflow',exact:true}).isDisabled(),false);
  await page.getByLabel('Saved workflow version',{exact:true}).selectOption(JSON.stringify({name:'inspection',version:'saved-version'}));
  await page.waitForFunction(()=>document.querySelector('button[type=submit]').disabled);
  await page.getByLabel('Script',{exact:true}).fill('return "explicit edit";');
  await page.getByRole('button',{name:'Launch workflow',exact:true}).click();
  await page.waitForFunction(()=>calls.filter(c=>c.action==='launch').at(-1).payload.script==='return "explicit edit";');
  await page.evaluate(()=>view.dispose());
  assert.equal(await page.locator('.script-workflows').count(),0);
  assert.deepEqual(errors,[]);
  console.log('Browser checks passed for workflow names, recent status, stale reads, launch retries, saved versions, exact-output review, approval, resume, child navigation, cancellation, escaped output, deletion and disposal.');
}finally{
  await browser.close();await new Promise(resolve=>server.close(resolve));
}
