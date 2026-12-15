"""Run the shipped dashboard JavaScript with Node, when available for development."""
from pathlib import Path
import shutil
import subprocess
import unittest
import json
from tempfile import TemporaryDirectory

ROOT=Path(__file__).parent
NODE=shutil.which('node')


@unittest.skipUnless(NODE,'Node.js is required for dashboard JavaScript regression tests')
class DashboardUITests(unittest.TestCase):
    def run_js(self,source,*args):
        result=subprocess.run([NODE,'-e',source,str(ROOT),*map(str,args)],capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_audience_and_overrides_only_change_presentation(self):
        from results_analysis import write_dashboard
        from player_settings import save_preferences
        from advanced_settings import DEFAULTS
        with TemporaryDirectory() as directory:
            path=Path(directory)
            save_preferences(path/'player_settings.json','Test',DEFAULTS,app=dict(live_features='off',streaming_tools=False))
            (path/'run.json').write_text(json.dumps(dict(schema_version=1,player='Test',created_at='2026-12-04',
                grid=3,width=800,height=600,schedule=[],trials=[],sampling='adaptive',status='paused')))
            report=write_dashboard(path)
            self.run_js(r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(process.argv[2],'utf8'),source=html.match(/<script>([\s\S]*)<\/script>/)[1];
function element(){return {dataset:{},value:'',checked:false,innerHTML:'',textContent:'',children:[],
    classList:{toggle(){},add(){},remove(){}},append(...nodes){this.children.push(...nodes)},
    replaceChildren(...nodes){this.children=nodes},setAttribute(k,v){this[k]=v},getAttribute(k){return this[k]},removeAttribute(k){delete this[k]},addEventListener(){}}}
const elements=new Map(),$=id=>{if(!elements.has(id))elements.set(id,element());return elements.get(id)};
$('group').value='operation';$('quality').checked=/\bchecked\b/.test(html.match(/<input id="quality"[^>]*>/)[0]);
const overrides=['play','measurement','analysis','technical'].map(k=>({...element(),dataset:{override:k}}));
const pages=['overview','runs','compare','live','data'].map(k=>({...element(),dataset:{page:k}}));
const nav=pages.map(p=>({...element(),href:'#'+p.dataset.page}));
const liveLinks=['','heatmap','stats'].map(k=>({...element(),dataset:{live:k}}));
const storage=new Map(),context={document:{body:element(),getElementById:$,createElement:element,
    querySelectorAll:s=>({'.page':pages,'nav a':nav,'[data-override]':overrides,'a[data-live]':liveLinks}[s]||[])},
    location:{hash:'#overview'},window:{addEventListener(){}},URLSearchParams,
    localStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)}};
vm.createContext(context);vm.runInContext(source,context);
const read=s=>vm.runInContext(s,context),original=read('JSON.stringify(runs)'),selection=read('JSON.stringify([...selected])');
assert.equal($('quality').checked,false);
assert.equal(read('clean([{reliable:false},{reliable:true},{reliable:null}]).length'),3);
$('quality').checked=true;
assert.equal(read('clean([{reliable:false},{reliable:true},{reliable:null}]).length'),2);
assert.equal($('audience').value,'standard');
for(const name of ['gamer','science','share','standard']){
    $('audience').value=name;$('audience').onchange();
    assert.equal(context.document.body.dataset.audience,name);
    assert.equal(read('JSON.stringify(runs)'),original);
    assert.equal(read('JSON.stringify([...selected])'),selection);
    assert.equal(read('liveOn'),false);
    assert.equal(read('ui.tools'),false);
    assert.equal($('quality').checked,true);
    if(name==='gamer')assert.equal(context.document.body.dataset.analysis,'false');
    if(name==='science')assert.equal(context.document.body.dataset.technical,'true');
}
$('audience').value='share';$('audience').onchange();$('tools').checked=true;$('tools').onchange();
assert.equal(read('ui.tools'),true);assert.equal(read('liveOn'),false);
assert.ok(liveLinks[0].href.includes('audience=share'));
const analysis=overrides.find(e=>e.dataset.override==='analysis');analysis.checked=false;analysis.onchange();
assert.equal(context.document.body.dataset.analysis,'false');
$('showAll').onclick();for(const key of ['play','measurement','analysis','technical'])assert.equal(context.document.body.dataset[key],'true');
$('resetView').onclick();assert.equal(context.document.body.dataset.technical,'false');
assert.equal(read('JSON.stringify(runs)'),original);assert.equal(read('JSON.stringify([...selected])'),selection);
assert.ok([...storage.values()].some(s=>JSON.parse(s).audience==='share'));
""",report)

    def test_small_heatmap_overlays_keep_measured_and_unmeasured_cells(self):
        self.run_js(r"""
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(process.argv[1],'live_dashboard.html'),'utf8');
const source=html.slice(html.indexOf('function drawMap('),html.indexOf("window.addEventListener('resize'"));
for(const [width,height] of [[360,1280],[1280,360],[720,720],[1280,720]])for(const dpr of [1,2]){
    const fills=[];
    const context={save(){},restore(){},rect(){},clip(){},setTransform(){},clearRect(){fills.length=0},fillRect(...rect){fills.push({color:this.fillStyle,rect})},beginPath(){},moveTo(){},lineTo(){},stroke(){}};
    const canvas={width:0,height:0,getContext(){return context}};
    const scope={view:'heatmap',window:{devicePixelRatio:dpr},innerWidth:width,innerHeight:height,$:()=>canvas};
    vm.createContext(scope);vm.runInContext(source,scope);
    scope.data={width:3440,height:1440,spacing:55,columns:61,rows:23,cells:{1:{correct:5,n:5},2:{correct:0,n:5}}};
    vm.runInContext('drawMap(data)',scope);
    assert.equal(fills.length,61*23,`${width}x${height}, DPR ${dpr}: map disappeared`);
    assert.equal(fills[1].color,'hsl(120 60% 40%)');
    assert.equal(fills[2].color,'hsl(0 60% 40%)');
    assert.equal(fills[3].color,'#293545');
    assert.equal(canvas.width,width*dpr);
    assert.equal(canvas.height,height*dpr);
}
""")

    def test_live_heatmap_hover_matches_results_tooltip(self):
        self.run_js(r"""
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(process.argv[1],'live_dashboard.html'),'utf8');
const source=html.slice(html.indexOf('function drawMap('),html.indexOf('let demoTick'));
const context={setTransform(){},clearRect(){},fillRect(){},beginPath(){},moveTo(){},lineTo(){},stroke(){},save(){},restore(){},clip(){},rect(){}};
const canvas={width:0,height:0,getContext:()=>context,addEventListener(){},getBoundingClientRect:()=>({left:10,top:20,width:900,height:900})};
const scope={view:'full',last:null,window:{devicePixelRatio:1,addEventListener(){}},innerWidth:900,innerHeight:900,$:id=>id==='map'?canvas:{checked:false}};
vm.createContext(scope);vm.runInContext(source,scope);
const d={width:900,height:900,spacing:100,columns:9,rows:9,cells:{39:{n:4,correct:3}}};
scope.drawMap(d);
// Cell 39 is row 4, column 3: centre (350,450) in a 900-wide layout, plus the 10/20 canvas offset.
assert.equal(scope.cellAt(canvas,10+350,20+450),39);
assert.equal(scope.cellTitle(d,39),'Cell 39: 4 trials, 75.0% correct');
assert.equal(scope.cellTitle(d,40),'Cell 40: 0 trials, —% correct');
assert.equal(scope.cellAt(canvas,5,5),null);
""")

    def test_live_auto_zoom_fits_tested_cells_and_expands_without_distortion(self):
        self.run_js(r"""
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(process.argv[1],'live_dashboard.html'),'utf8');
const source=html.slice(html.indexOf('function drawMap('),html.indexOf("window.addEventListener('resize'"));
for(const view of ['full','heatmap'])for(const spacing of [32,null]){
    let transform,bounds;
    const context={setTransform(...v){transform=v},clearRect(){},fillRect(){},beginPath(){},moveTo(){},lineTo(){},stroke(){},save(){},restore(){},clip(){},rect(...v){bounds=v}};
    const canvas={width:0,height:0,getContext:()=>context},checkbox={checked:false};
    const scope={view,window:{devicePixelRatio:2},innerWidth:360,innerHeight:1280,$:id=>id==='map'?canvas:checkbox};
    vm.createContext(scope);vm.runInContext(source,scope);
    const d={width:3840,height:2160,spacing,columns:119,rows:65,cells:{}};
    const draw=()=>scope.drawMap(d),full=()=>assert.deepEqual(bounds,[0,0,3840,2160]);
    draw();full();const baseScale=transform[0];
    checkbox.checked=true;draw();full(); // No peripheral data: keep the full screen.
    const center=32*119+59;
    d.cells[center+1]={n:2,correct:0};draw(); // Misses also establish the tested area.
    assert.ok(transform[0]>baseScale*5);assert.equal(transform[0],transform[3]);
    const nearScale=transform[0];
    d.cells[center+15]={n:1,correct:1};draw();assert.ok(transform[0]<nearScale);
    assert.ok(bounds[0]<=1920&&bounds[0]+bounds[2]>=1920);
    assert.ok(bounds[1]<=1080&&bounds[1]+bounds[3]>=1080);
    d.cells[0]={n:1,correct:0};draw();assert.equal(bounds[0],Math.max(0,spacing?1920-59*spacing-spacing*1.5:0));
    assert.ok(bounds[1]>=0);assert.ok(bounds[0]+bounds[2]<=3840);assert.ok(bounds[1]+bounds[3]<=2160);
    checkbox.checked=false;draw();full();assert.equal(transform[0],baseScale);
    checkbox.checked=true;d.cells={};draw();full(); // A new run resets the crop.
}
const widgetSource=html.slice(html.indexOf('function widgetUrl('),html.indexOf('function renderPreview('));
for(const current of [true,false]){
    const scope={current,location:{href:'file:///tmp/live.html',origin:'http://localhost:8765'},URL,pollMs:1000,$:id=>({checked:id==='autoZoom'})};
    vm.createContext(scope);vm.runInContext(widgetSource,scope);
    const url=new URL(scope.widgetUrl('heatmap'));
    assert.equal(url.searchParams.get('zoom'),'1');assert.equal(url.searchParams.has('demo'),false);
}
""")

    def test_best_clear_rejects_partial_unknown_and_uncleared_runs(self):
        self.run_js(r"""
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(process.argv[1],'results_dashboard.html'),'utf8');
const source=html.slice(html.indexOf('function bestClear('),html.indexOf('function render('));
const valid={mode:'wall_break',status:'complete',player:'Test',group:'same',seconds:1200,columns:3,rows:3,cleared:8,time_complete:true};
const invalid=[
    {...valid,seconds:10,time_complete:false},
    {...valid,seconds:10,time_complete:undefined},
    {...valid,seconds:10,cleared:7},
    {...valid,seconds:10,status:'paused'},
    {...valid,seconds:10,player:'Other'},
    {...valid,seconds:10,group:'Other settings'},
    {...valid,seconds:0},
    {...valid,seconds:NaN},
];
const scope={runs:invalid,valid};vm.createContext(scope);vm.runInContext(source,scope);
assert.equal(vm.runInContext('bestClear(valid)',scope),null);
scope.runs=[...invalid,valid,{...valid,seconds:900}];
assert.equal(vm.runInContext('bestClear(valid)',scope),900);
""")


if __name__=='__main__':unittest.main()
