"""Exercise the shipped keypad rendering, event cursors, and share URLs."""
import unittest
import test_dashboard_ui


@unittest.skipUnless(test_dashboard_ui.NODE,'Node.js is required for overlay regression tests')
class KeypadUITests(unittest.TestCase):
    run_js=test_dashboard_ui.DashboardUITests.run_js

    def test_layout_style_color_and_expiring_repeated_presses(self):
        self.run_js(r"""
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(process.argv[1],'live_dashboard.html'),'utf8');
const source=html.slice(html.indexOf('function keypadColor('),html.indexOf('const percent='));
function node(){const classes=new Set();return {style:{values:{},setProperty(k,v){this.values[k]=v}},dataset:{},children:[],
    classList:{add:k=>classes.add(k),remove:k=>classes.delete(k),contains:k=>classes.has(k)},
    append(n){this.children.push(n)},replaceChildren(){this.children=[]}}}
const nodes=new Map(),$=id=>{if(!nodes.has(id))nodes.set(id,node());return nodes.get(id)};
let timerId=0;const timers=new Map();
const scope={params:new URLSearchParams(),view:'keypad',URL,URLSearchParams,streamTools:false,innerWidth:360,innerHeight:480,$,
    document:{createElement:node},setTimeout(fn,ms){timers.set(++timerId,{fn,ms});return timerId},clearTimeout:id=>timers.delete(id)};
vm.createContext(scope);vm.runInContext(source,scope);const read=s=>vm.runInContext(s,scope);
assert.deepEqual($('keypadKeys').children.map(n=>n.textContent),['7','8','9','4','5','6','1','2','3','0']);
for(const layout of ['numpad','horizontal','vertical'])for(const style of ['keys','numbers']){
    read(`keypadConfig={layout:'${layout}',style:'${style}',color:'#ABC123'};renderKeypad()`);
    assert.equal($('keypad').dataset.layout,layout);assert.equal($('keypad').dataset.style,style);
    assert.equal($('keypad').style.values['--highlight'],'#ABC123');
    assert.equal($('keypadKeys').children.length,10);
    if(layout!=='numpad')assert.equal($('keypadKeys').children[0].textContent,'1');
}
assert.equal(read("keypadColor('ff00ab')"),'#FF00AB');assert.equal(read("keypadColor('red;display:none')"),null);
assert.equal(read("keypadOptions(new URLSearchParams('keypad_layout=bad&keypad_style=bad&keypad_color=bad')).color"),'#41D2BE');
read("consumeKeypad({stream:'run1',sequence:10,events:[{sequence:10,number:4,age_ms:0}]})");
assert.equal(timers.size,0); // Attaching doesn't replay an old press.
read("consumeKeypad({stream:'run1',sequence:11,events:[{sequence:11,number:5,age_ms:20}]})");
assert.equal(read("keypadNodes.get(5).classList.contains('pressed')"),true);
assert.equal([...timers.values()][0].ms,280);const originalTimer=[...timers.keys()][0];
read("consumeKeypad({stream:'run1',sequence:11,events:[{sequence:11,number:5,age_ms:20}]})");
assert.equal([...timers.keys()][0],originalTimer); // SSE + polling duplicates don't extend a flash.
read("consumeKeypad({stream:'run1',sequence:12,events:[{sequence:12,number:5,age_ms:0}]})");
assert.equal(timers.size,1);assert.notEqual([...timers.keys()][0],originalTimer);
const expiry=[...timers.values()][0];expiry.fn();assert.equal(read("keypadNodes.get(5).classList.contains('pressed')"),false);
read("consumeKeypad({stream:'run1',sequence:15,events:[{sequence:13,number:2,age_ms:350},{sequence:14,number:11,age_ms:0},{sequence:15,number:3.5,age_ms:0}]})");
assert.equal(read('keypadTimers.size'),0);
read("consumeKeypad({stream:'run1',sequence:16,events:[{sequence:16,number:0,age_ms:0}]})");
assert.equal(read("keypadNodes.get(0).classList.contains('pressed')"),true);
read("consumeKeypad({stream:'run2',sequence:0,events:[]})");
assert.equal(read("keypadNodes.get(0).classList.contains('pressed')"),false);
assert.equal(read('keypadTimers.size'),0);
$('keypadColorHex').value='#FF8844';scope.history={replaceState(_a,_b,url){scope.updatedUrl=url}};
scope.location={href:'http://127.0.0.1:8765/keypad'};scope.URL=URL;
$('keypadLayout').value='numpad';$('keypadStyle').value='keys';
$('keypadColorHex').oninput();assert.equal(read('keypadConfig.color'),'#FF8844');
assert.equal(new URL(scope.updatedUrl).searchParams.get('keypad_color'),'#FF8844');
$('keypadColorHex').value='invalid';$('keypadColorHex').onchange();
assert.match($('keypadError').textContent,/six-digit/);assert.equal(read('keypadConfig.color'),'#FF8844');
""")

    def test_copy_and_open_urls_keep_keypad_settings_and_separate_demo_data(self):
        self.run_js(r"""
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(process.argv[1],'live_dashboard.html'),'utf8');
const source=html.slice(html.indexOf('function widgetUrl('),html.indexOf('function renderPreview('));
for(const current of [true,false])for(const layout of ['numpad','horizontal','vertical'])for(const style of ['keys','numbers']){
    const scope={current,location:{href:'file:///tmp/live.html?name=1&demo=1#setup',origin:'http://127.0.0.1:8765'},URL,pollMs:1000,
        keypadConfig:{layout,style,color:'#FF00AB'},$:id=>({checked:false,value:'square'}),formats:{square:['Square',720,720]}};
    vm.createContext(scope);vm.runInContext(source,scope);
    const url=new URL(scope.widgetUrl('keypad'));
    assert.equal(current?url.searchParams.get('view'):url.pathname,current?'keypad':'/keypad');
    assert.equal(url.searchParams.get('keypad_layout'),layout);assert.equal(url.searchParams.get('keypad_style'),style);
    assert.equal(url.searchParams.get('keypad_color'),'#FF00AB');assert.equal(url.searchParams.has('demo'),false);
    assert.equal(url.searchParams.has('name'),false);assert.equal(url.hash,'');
    assert.equal(new URL(scope.widgetUrl('keypad',true)).searchParams.get('demo'),'1');
    assert.equal(new URL(scope.widgetUrl('heatmap')).searchParams.has('keypad_color'),false);
    const [,w,h]=scope.widgetSize('keypad');assert.ok(layout==='horizontal'?w>h:layout==='vertical'?h>w:h>w);
}
""")

    def test_preview_fits_narrow_and_tall_layouts_without_reloading_on_resize(self):
        self.run_js(r"""
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(process.argv[1],'live_dashboard.html'),'utf8');
const source=html.slice(html.indexOf('function renderPreview('),html.indexOf('function renderLinks('));
for(const size of [[360,480],[1000,100],[100,1000]])for(const available of [200,320,520,1200]){
    let loads=0,src='';const frame={style:{},getAttribute(){return src},set src(value){src=value;loads++}};
    const box={style:{},parentElement:{clientWidth:available}};
    const scope={widgetSize:()=>['Keypad',...size],widgetUrl:()=>'/keypad',
        $:id=>({previewBox:box,previewFrame:frame,previewWidget:{value:'keypad'},demoPreview:{checked:false}}[id])};
    vm.createContext(scope);vm.runInContext(source,scope);scope.renderPreview();
    assert.ok(parseFloat(box.style.width)<=Math.min(520,available));
    assert.ok(parseFloat(box.style.height)<=520);
    scope.renderPreview();assert.equal(loads,1);
}
""")


if __name__=='__main__':unittest.main()
