"""Parity and lifecycle tests for serverless saved-folder imports."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import test_dashboard_ui
from results_analysis import build_data, write_dashboard
from advanced_settings import DEFAULTS


@unittest.skipUnless(test_dashboard_ui.NODE, "Node.js is required for browser tests")
class FolderResultsTests(unittest.TestCase):
    run_js = test_dashboard_ui.DashboardUITests.run_js
    def test_browser_import_matches_python_analysis(self):
        with TemporaryDirectory() as directory:
            folder=Path(directory)
            trials=[]
            for i,(a,b,op,correct) in enumerate([(2,3,'+',True),(4,1,'-',False),(2,3,'*',True),(8,2,'/',True)]*4):
                trials.append(dict(phase='measurement',kind='center' if i%2==0 else 'peripheral',cell=4 if i%2==0 else (i//2)%4,
                                   x=30,y=50,a=a,b=b,operation=op,correct=correct,response_ms=650,actual_exposure_ms=170,zero_symbol='Z',input_source='controller' if i%2 else 'keyboard',controller_name='Test pad' if i%2 else None))
            for name,extra in [('adaptive',dict(sampling='adaptive',statistics_start_index=4)),
                               ('wall',dict(sampling='wall_break',wall_break_version=3,wall_difficulty='medium'))]:
                session=dict(schema_version=1,seed=12,created_at='2026-12-06',player='Tester',width=800,height=600,grid=3,columns=3,rows=3,
                             schedule=[],trials=trials+[dict(trials[0],phase='excluded')],advanced=dict(DEFAULTS,delay_mode='auto'),**extra)
                (folder/(name+'.json')).write_text(json.dumps(session),encoding='utf-8')
            from test_wall_break import session as wall_session,answer
            from wall_break import next_pair
            from pause_menu import PauseMenu
            from types import SimpleNamespace
            resized=wall_session();resized.update(wall_break_version=4,created_at='2026-12-06')
            for _ in range(4):answer(resized,next_pair(resized),True)
            display=SimpleNamespace(font=SimpleNamespace(size=lambda text:(40,24)),key_bindings={},configure=lambda _:None)
            path=folder/'resized.json'
            PauseMenu(display,resized,path).apply_debug_pacing(dict(delay_mode='auto',delay_ms=500,wall_spacing=72))
            answer(resized,next_pair(resized),True)
            from game_core import save_session
            save_session(path,resized)
            exploded=wall_session();exploded.update(wall_break_version=4,created_at='2026-12-06',wall_difficulty='medium')
            from game_core import adaptive_targets
            import random
            middle=exploded['rows']//2*exploded['columns']+exploded['columns']//2
            distant=middle+3
            answer(exploded,adaptive_targets(exploded,distant,'wall_break',random.Random(1),0),True)
            explosion_path=folder/'exploded.json'
            PauseMenu(display,exploded,explosion_path).apply_debug_pacing(dict(delay_mode='auto',delay_ms=500,wall_explode_radius=100))
            answer(exploded,adaptive_targets(exploded,distant,'wall_break',random.Random(2),0),True)
            save_session(explosion_path,exploded)
            expected=build_data(folder)
            fixture=folder/'expected.txt';fixture.write_text(json.dumps(dict(expected=expected,defaults=DEFAULTS)),encoding='utf-8')
            self.run_js(r"""
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=process.argv[1],folder=path.dirname(process.argv[2]),fixture=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
let source=fs.readFileSync(path.join(root,'results_folder.js'),'utf8').replace('__STIMULUS_DEFAULTS__',JSON.stringify(fixture.defaults));
source=source.slice(0,source.indexOf('function renderSavedReport('));
const context={runs:[],location:{href:'file:///results.html'}};vm.createContext(context);vm.runInContext(source,context);
for(const expected of fixture.expected){
    const raw=JSON.parse(fs.readFileSync(path.join(folder,expected.file),'utf8')),actual=context.browserRun(raw,expected.file);
    assert.equal(context.canonical(JSON.parse(actual.group)),context.canonical(JSON.parse(expected.group)));
    const simplify=run=>{run=JSON.parse(JSON.stringify(run));run.trials.forEach(r=>delete r.id);delete run.group;return run};
    assert.deepEqual(simplify(actual),simplify(expected));
    const clone=JSON.parse(JSON.stringify(raw));clone.trials=clone.trials.map(r=>Object.fromEntries(Object.entries(r).reverse()));
    assert.deepEqual(actual.trials.map(r=>r.id),context.browserRun(clone,'copy.json').trials.map(r=>r.id));
}
""",fixture)

    def test_folder_refresh_permissions_fallback_and_embedded_svg(self):
        with TemporaryDirectory() as directory:
            folder=Path(directory)
            raw=dict(schema_version=1,seed=3,player='Test',created_at='2026-12-06',width=800,height=600,grid=3,
                     sampling='adaptive',schedule=[],trials=[])
            (folder/'embedded.json').write_text(json.dumps(raw),encoding='utf-8')
            svg='<svg xmlns="http://www.w3.org/2000/svg"><text>Embedded &amp; portable</text></svg>'
            (folder/'embedded.svg').write_text(svg,encoding='utf-8')
            report=write_dashboard(folder)
            self.assertNotIn('__FOLDER_SCRIPT__',report.read_text(encoding='utf-8'))
            fixture=folder/'fixture.txt';fixture.write_text(json.dumps(dict(defaults=DEFAULTS,raw=raw,embedded=build_data(folder))),encoding='utf-8')
            self.run_js(r"""
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const fixture=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const source=fs.readFileSync(path.join(process.argv[1],'results_folder.js'),'utf8').replace('__STIMULUS_DEFAULTS__',JSON.stringify(fixture.defaults)).replace('__GAME_RESULTS_URL__','http://127.0.0.1:47184/results?token=test');
function element(){return {value:'',checked:false,disabled:false,hidden:false,textContent:'',children:[],replaceChildren(){this.children=[]},append(c){this.children.push(c)},setAttribute(k,v){this[k]=v},getAttribute(k){return this[k]},removeAttribute(k){delete this[k]},click(){this.clicked=true}}}
const elements=new Map(),$=id=>{if(!elements.has(id))elements.set(id,element());return elements.get(id)};
let timer=null,permission='granted',memory=null;
const scope={runs:fixture.embedded,selected:new Set([0]),location:{href:'file:///results.html'},window:{},document:{hidden:false,createElement:element},
    $,render(){scope.renderSavedReport()},runLabel:r=>r.file,generated:'2026-12-06',setInterval:fn=>{timer=fn;return 1},clearInterval(){timer=null}};
vm.createContext(scope);vm.runInContext(source,scope);
const read=s=>vm.runInContext(s,scope);
const file=(name,value,modified=1)=>({name,lastModified:modified,size:JSON.stringify(value).length,text:async()=>typeof value==='string'?value:JSON.stringify(value)});
let files=[file('run.json',fixture.raw)];
const handle={name:'saves',queryPermission:async()=>permission,requestPermission:async()=>permission,
    async *values(){for(const f of files)yield {kind:'file',name:f.name,getFile:async()=>f}}};
(async()=>{
    await Promise.resolve();
    scope.renderSavedReport();assert.equal($('savedReport').hidden,false);
    assert.ok(decodeURIComponent($('savedReport').src).includes('Embedded &amp; portable'));
    scope.window.showDirectoryPicker=async()=>{throw Object.assign(Error('Cancelled'),{name:'AbortError'})};
    await $('chooseFolder').onclick();assert.equal(read('runs[0].file'),'embedded.json');
    scope.folderMemory=async(mode,h)=>mode==='get'?memory:(memory=h);
    scope.window.showDirectoryPicker=async()=>handle;
    await $('chooseFolder').onclick();assert.equal(memory,handle);assert.equal(read('runs[0].file'),'run.json');
    assert.equal($('autoFolder').disabled,false);assert.equal($('savedReport').hidden,true);
    files.push(file('run.svg','<svg xmlns="http://www.w3.org/2000/svg"/>'));
    await scope.refreshFolder(true);assert.equal($('savedReport').hidden,false);
    const updated={...fixture.raw,trials:[{phase:'measurement',kind:'peripheral',cell:1,x:10,y:20,a:2,b:3,correct:true}]};
    files[0]=file('run.json',updated,2);
    await $('refreshFolder').onclick();assert.equal(read('runs[0].trials.length'),1);
    files.unshift(file('new.json',fixture.raw,3));
    await scope.refreshFolder(false);assert.equal(read('runs[[...selected][0]].file'),'run.json');
    $('autoFolder').checked=true;$('autoFolder').onchange();assert.ok(timer);
    await new Promise(resolve=>setImmediate(resolve));
    permission='denied';await scope.refreshFolder(false);assert.equal(timer,null);assert.equal(read('runs.length'),2);
    assert.match($('folderStatus').textContent,/permission/);
    $('useEmbedded').onclick();assert.equal(read('runs[0].file'),'embedded.json');
    await scope.restoreFolder();assert.equal(read('runs[0].file'),'embedded.json');assert.equal($('refreshFolder').disabled,false);
    permission='granted';await $('refreshFolder').onclick();assert.equal(read('runs.length'),2);
    files[1]=file('run.json','{broken',4);await scope.refreshFolder(false);assert.equal(read('runs.length'),2);
    assert.match($('folderStatus').textContent,/unreadable/);
    scope.window.showDirectoryPicker=undefined;await $('chooseFolder').onclick();assert.equal($('folderFiles').clicked,true);
    await $('folderFiles').onchange({target:{files:[file('fallback.json',fixture.raw)]}});
    assert.equal(read('runs[0].file'),'fallback.json');assert.equal($('autoFolder').disabled,true);
    $('useEmbedded').onclick();assert.equal(read('runs[0].file'),'embedded.json');assert.equal($('savedReport').hidden,false);
    let folderPrompts=0;
    scope.URL=URL;scope.AbortSignal=AbortSignal;
    scope.window.showDirectoryPicker=async()=>{folderPrompts++;throw Error('Must not request folder access')};
    scope.fetch=async()=>({ok:true,json:async()=>({version:'game-v1',runs:[{...fixture.embedded[0],file:'game.json'}]})});
    await $('refreshFolder').onclick();assert.equal(read('runs[0].file'),'game.json');assert.equal(folderPrompts,0);
    await $('chooseFolder').onclick();assert.equal(folderPrompts,0);
    assert.equal($('autoFolder').disabled,false);
    scope.fetch=async()=>{throw Error('Game closed')};$('autoFolder').checked=true;
    await scope.refreshResults(false);assert.equal($('autoFolder').disabled,false);assert.equal(read('runs[0].file'),'game.json');assert.equal(folderPrompts,0);
})().catch(error=>{console.error(error);process.exitCode=1});
""",fixture)
