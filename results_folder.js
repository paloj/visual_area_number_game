// Embedded in results_analysis.html: no external scripts, server, or write access.

const stimulusDefaults=__STIMULUS_DEFAULTS__;

const embeddedRuns=runs.slice();

const gameResultsUrl='__GAME_RESULTS_URL__';

let gameConnected=false,gameBusy=false,gameVersion=null;

let folderHandle=null,folderBusy=false,folderEpoch=0,folderTimer=null,folderCache=new Map();

const folderMemoryKey='saves:'+((location.href||'dashboard').split('#')[0].split('?')[0]);

function canonical(value){

    if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';

    if(value&&typeof value==='object')return '{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+canonical(value[k])).join(',')+'}';

    return JSON.stringify(value??null);

}

function browserCompatibility(s){

    const a={...stimulusDefaults,...s.advanced},data={};

    for(const k of ['width','height','grid','columns','rows','spacing','sampling','wall_difficulty','exposure_ms','exposure_plan','timeout_ms','question_pool'])data[k]=s[k]??null;

    data.appearance={};

    for(const k of ['font_size','background_hex','text_hex','fixation_hex','wall_crack_hex','wall_crack_opacity','fit_text_to_square','fit_font_min','fit_font_max','viewing_distance_cm','monitor_width_cm','operations'])data.appearance[k]=a[k];

    if(a.fixation_size_px!==stimulusDefaults.fixation_size_px)data.appearance.fixation_size_px=a.fixation_size_px;

    if(a.delay_mode==='auto')data.question_delay={mode:'auto',exposure_multiplier:2};

    else if(a.delay_ms!==500)data.question_delay={mode:'fixed',ms:a.delay_ms};

    if(s.exposure_changes?.length)data.exposure_changes=s.exposure_changes;
    if(s.timing_changes?.length)data.timing_changes=s.timing_changes;
    if(s.wall_grid_changes?.length)data.wall_grid_changes=s.wall_grid_changes.map(({after_measured_answers,before,after})=>({after_measured_answers,before,after}));

    return canonical(data);

}

function browserCleared(s,records,columns,rows){

    const middle=Math.floor(rows/2)*columns+Math.floor(columns/2);
    const change=s.wall_grid_changes?.at(-1),start=change?.after_measured_answers??0;
    const cleared=new Set(change?change.state.cleared:[middle]);

    let stack=change?[...change.state.stack]:[];
    const damage=new Map(Object.entries(change?.state.damage||{}).map(([k,v])=>[Number(k),v]));
    const mistakes=new Map(Object.entries(change?.state.mistakes||{}).map(([k,v])=>[Number(k),v]));

    const rules=s.wall_rules||({easy:{hits_to_break:1,revival_misses:5},medium:{hits_to_break:2,revival_misses:3},hard:{hits_to_break:5,revival_misses:1}}[s.wall_difficulty||'easy']);

    if(!rules)return null;

    records.slice(start).forEach((r,offset)=>{
        const index=start+offset;

        if(r.kind==='center'){

            if((s.wall_break_version??2)>=2&&index>=(s.wall_undo_after_answers??0)&&!r.correct&&stack.length){const c=stack.pop();cleared.delete(c);damage.delete(c)}

        }else if(r.correct){

            if(!cleared.has(r.cell)){const hits=(damage.get(r.cell)||0)+1;damage.set(r.cell,hits);if(hits>=rules.hits_to_break){cleared.add(r.cell);stack.push(r.cell)}}

        }else{

            const misses=(mistakes.get(r.cell)||0)+1;mistakes.set(r.cell,misses);

            if((s.wall_break_version??2)>=3&&index>=(s.wall_revival_after_answers??0)&&misses%rules.revival_misses===0){

                const y=Math.floor(r.cell/columns),x=r.cell%columns;

                for(let row=Math.max(0,y-1);row<Math.min(rows,y+2);row++)for(let col=Math.max(0,x-1);col<Math.min(columns,x+2);col++){

                    const c=row*columns+col;if(c!==middle&&c!==r.cell){cleared.delete(c);damage.delete(c)}

                }

                stack=stack.filter(c=>cleared.has(c));

            }

        }

    });

    return cleared.size-1;

}

function browserRun(s,file){

    if(!s||s.schema_version!==1||!Array.isArray(s.trials)||!Array.isArray(s.schedule))return null;

    const columns=s.columns??s.grid??9,rows=s.rows??s.grid??9,width=s.width??1,height=s.height??1;

    if(!Number.isInteger(columns)||!Number.isInteger(rows)||columns<1||rows<1||columns*rows>200000||

       !Number.isFinite(width)||!Number.isFinite(height)||width<=0||height<=0)throw Error('Invalid geometry in '+file);

    if(s.spacing!=null&&(!Number.isFinite(s.spacing)||s.spacing<=0))throw Error('Invalid spacing in '+file);

    const records=s.trials.filter(r=>r.phase==='measurement'),trials=[];
    const reported=s.trials.map((r,index)=>({r,index})).filter(({r,index})=>index>=(s.statistics_start_index??0)&&r.phase==='measurement');

    for(const {r,index} of reported){

        const op=r.operation??'+';

        if(!['center','peripheral'].includes(r.kind)||!Number.isInteger(r.cell)||r.cell<0||
           (!s.wall_grid_changes?.length&&r.cell>=columns*rows)||

           !Number.isFinite(r.a)||!Number.isFinite(r.b)||!Number.isFinite(r.x)||!Number.isFinite(r.y)||!['+','-','*','/'].includes(op)||(op==='/'&&r.b===0))continue;

        const answer=op==='+'?r.a+r.b:op==='-'?r.a-r.b:op==='*'?r.a*r.b:Math.floor(r.a/r.b);

        const operand=n=>n===0?(r.zero_symbol??'0'):String(n);

        const origin=(s.starting_point?.history_origins??[]).find(segment=>index<segment.end)?.created_at??s.created_at??null;
        let cell=r.cell;
        if(s.sampling==='wall_break'&&s.wall_grid_changes?.length){
            const middle=Math.floor(rows/2)*columns+Math.floor(columns/2);
            const col=Math.floor((r.x-(s.grid_left??(width-columns*s.spacing)/2))/s.spacing);
            const row=Math.floor((r.y-(s.grid_top??(height-rows*s.spacing)/2))/s.spacing);
            cell=r.kind==='center'?middle:(col>=0&&col<columns&&row>=0&&row<rows?row*columns+col:null);
            if(r.kind==='peripheral'&&cell===middle)cell=null;
        }
        trials.push({id:canonical([s.seed??null,origin,r]),kind:r.kind,cell,x:r.x,y:r.y,correct:!!r.correct,

            rt:r.response_ms??null,exposure:r.actual_exposure_ms??null,reliable:r.timing_reliable??null,operation:op,

            question:operand(r.a)+({'+':'+','-':'\u2212','*':'\u00d7','/':'÷'}[op])+operand(r.b),answer,response:r.response??null,
            input_source:Object.hasOwn(r,'input_source')?r.input_source:'unknown',controller_name:r.controller_name??null,

            zero:r.a===0||r.b===0,one:r.a===1||r.b===1});

    }

    return {file,svg:null,svg_content:null,player:s.player??'player',date:s.created_at??'',mode:s.sampling??'legacy',status:s.status??'unknown',

        width,height,columns,rows,spacing:s.spacing??null,exposure:s.exposure_ms??null,

        cleared:s.sampling==='wall_break'?browserCleared(s,records,columns,rows):null,

        seconds:s.wall_active_play_seconds??null,pauses:s.wall_pause_count??null,time_complete:s.wall_play_time_complete===true,

        group:browserCompatibility(s),timing_changes:s.timing_changes??[],grid_changed:!!s.wall_grid_changes?.length,trials};

}

function renderSavedReport(){

    const run=selected.size===1?runs[[...selected][0]]:null,img=$('savedReport'),link=$('openSvg');

    if(run?.game_source)loadGameSvg(run);

    const content=run?.svg_content;

    link.hidden=!content;

    if(content){

        const src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(content);

        if(img.getAttribute('src')!==src)img.setAttribute('src',src);

        img.hidden=false;$('reportNotice').textContent=runLabel(run)+' — '+run.player;

    }else{

        img.hidden=true;img.removeAttribute('src');

        $('reportNotice').textContent=run?'No saved SVG for this run. The Overview map uses its loaded answers.':'Select one run to view its saved heatmap report.';

    }

}

function installRuns(next){

    const names=new Set([...selected].map(i=>runs[i]?.file)),hadSelection=selected.size>0,wasEmpty=runs.length===0;

    runs=next;selected.clear();runs.forEach((r,i)=>{if(names.has(r.file))selected.add(i)});

    if(!selected.size&&runs.length&&(hadSelection||wasEmpty))selected.add(0);

    const filter=$('player'),previous=filter.value;filter.replaceChildren();

    for(const p of ['',...new Set(runs.map(r=>r.player))]){const option=document.createElement('option');option.value=p;option.textContent=p||'All players';filter.append(option)}

    filter.value=runs.some(r=>r.player===previous)?previous:'';

    render();

}

function stopFolderAuto(){if(folderTimer!==null)clearInterval(folderTimer);folderTimer=null;$('autoFolder').checked=false}

function folderControls(){

    $('refreshFolder').disabled=false;

    $('autoFolder').disabled=!folderHandle&&!gameConnected&&!$('autoFolder').checked;

}

async function loadGameSvg(run){

    if(!gameConnected||!run.svg_version||run.svg_loading||run.game_svg_loaded_version===run.svg_version)return;

    run.svg_loading=true;

    try{

        const url=new URL(gameResultsUrl);url.pathname='/result-svg';url.searchParams.set('file',run.file);

        const response=await fetch(url.href,{cache:'no-store',signal:AbortSignal.timeout(3000)});

        if(!response.ok)return;

        const content=await response.text();

        if(!runs.includes(run))return;

        run.svg_content=content;run.game_svg_loaded_version=run.svg_version;renderSavedReport();

    }catch(e){/* The already loaded report stays visible after disconnect. */}

    finally{run.svg_loading=false}

}

async function refreshGame(){

    if(typeof fetch!=='function'||!gameResultsUrl.startsWith('http'))return false;

    if(gameBusy)return true;

    gameBusy=true;const epoch=folderEpoch;

    try{

        const url=new URL(gameResultsUrl);if(gameVersion)url.searchParams.set('since',gameVersion);

        const response=await fetch(url.href,{cache:'no-store',signal:AbortSignal.timeout(1200)});

        if(!response.ok)throw Error('Game unavailable');

        const data=await response.json();if(epoch!==folderEpoch)return true;

        if(!data.unchanged&&!Array.isArray(data.runs))throw Error('Invalid game results');

        gameConnected=true;gameVersion=data.version;

        if(!data.unchanged){

            const previous=new Map(runs.map(r=>[r.file,r]));

            for(const r of data.runs){const old=previous.get(r.file);r.game_source=true;

                if(old?.svg_content&&r.svg_version){r.svg_content=old.svg_content;r.game_svg_loaded_version=old.game_svg_loaded_version}}

            installRuns(data.runs);

        }

        folderControls();$('pill').textContent='Game connected · '+new Date().toLocaleTimeString();

        $('folderStatus').textContent='Reading saved results through the game. No folder permission needed.';

        return true;

    }catch(e){gameConnected=false;gameVersion=null;folderControls();return false}

    finally{gameBusy=false}

}

async function refreshResults(interactive=false){

    if(await refreshGame())return;

    if(folderHandle)await refreshFolder(interactive);

    else if(interactive)await chooseDiskFolder();

    else $('folderStatus').textContent='Game is not connected. Current results are kept; use Open saves folder for newer offline results.';

}

async function folderMemory(mode,handle){

    if(typeof indexedDB==='undefined')return null;

    return new Promise((resolve,reject)=>{

        const opening=indexedDB.open('visual-area-results-folders',1);

        opening.onupgradeneeded=()=>opening.result.createObjectStore('folders');

        opening.onerror=()=>reject(opening.error);

        opening.onsuccess=()=>{

            const db=opening.result,tx=db.transaction('folders',mode==='get'?'readonly':'readwrite'),store=tx.objectStore('folders');

            const req=mode==='get'?store.get(folderMemoryKey):store.put(handle,folderMemoryKey);

            tx.oncomplete=()=>{db.close();resolve(req.result)};

            tx.onerror=()=>{db.close();reject(tx.error)};tx.onabort=()=>{db.close();reject(tx.error)};

        };

    });

}

async function readFolderFiles(files){

    const byName=new Map(files.map(f=>[f.name,f])),next=[],cache=new Map();let skipped=0;

    for(const file of files.filter(f=>f.name.endsWith('.json')&&f.name!=='player_settings.json').sort((a,b)=>b.lastModified-a.lastModified||a.name.localeCompare(b.name))){

        const svg=byName.get(file.name.replace(/\.json$/,'.svg')),stamp=[file.lastModified,file.size,svg?.lastModified,svg?.size].join(':');

        const old=folderCache.get(file.name);

        if(old?.stamp===stamp){next.push(old.run);cache.set(file.name,old);continue}

        let session;

        try{session=JSON.parse(await file.text())}catch(e){

            // Never replace a previously visible run with a partially-written save.

            if(runs.some(r=>r.file===file.name))throw Error(file.name+' is unreadable; keeping the last results.');

            skipped++;continue;

        }

        const run=browserRun(session,file.name);if(!run)continue;

        if(svg)run.svg_content=await svg.text();

        next.push(run);cache.set(file.name,{stamp,run});

    }

    if(!next.length)throw Error('No supported runs found. Keeping the current results.');

    return {next,cache,skipped};

}

async function refreshFolder(interactive=false){

    if(!folderHandle||folderBusy)return;

    const epoch=folderEpoch,handle=folderHandle;folderBusy=true;

    try{

        let permission=await handle.queryPermission({mode:'read'});

        if(permission!=='granted'&&interactive)permission=await handle.requestPermission({mode:'read'});

        if(permission!=='granted')throw Error('Folder permission is needed. Click Refresh results to reconnect; current results are kept.');

        const files=[];

        for await(const entry of handle.values())if(entry.kind==='file'&&/\.(json|svg)$/i.test(entry.name))files.push(await entry.getFile());

        const loaded=await readFolderFiles(files);

        if(epoch!==folderEpoch)return;

        folderCache=loaded.cache;installRuns(loaded.next);

        $('pill').textContent='Folder results · '+new Date().toLocaleTimeString();

        $('pill').title='Read directly from your selected folder. No files are modified.';

        $('folderStatus').textContent=handle.name+' · '+runs.length+' runs · Refreshed '+new Date().toLocaleTimeString()+(loaded.skipped?' · '+loaded.skipped+' unreadable files skipped.':'');

    }catch(error){if(epoch===folderEpoch){stopFolderAuto();$('folderStatus').textContent=error.message||'Folder unavailable. Current results are kept.'}}

    finally{folderBusy=false;if(epoch!==folderEpoch&&folderHandle)refreshFolder(false)}

}

async function chooseDiskFolder(){

    if(!window.showDirectoryPicker){stopFolderAuto();$('folderFiles').value='';$('folderFiles').click();return}

    try{

        const handle=await window.showDirectoryPicker({id:'visual-area-saves',mode:'read'});

        stopFolderAuto();folderEpoch++;folderHandle=handle;folderCache=new Map();folderControls();

        try{await folderMemory('put',handle)}catch(e){/* Storage may be disabled; reading still works. */}

        await refreshFolder(true);

    }catch(error){

        if(error.name!=='AbortError'){

            $('folderStatus').textContent='Folder access unavailable here. Select files from your saves folder instead; current results are kept.';

            $('folderFiles').value='';$('folderFiles').click();

        }

    }

};

$('chooseFolder').onclick=async()=>{if(!await refreshGame())await chooseDiskFolder()};

$('folderFiles').onchange=async event=>{

    const files=[...event.target.files].filter(f=>!f.webkitRelativePath||f.webkitRelativePath.split('/').length===2);

    if(!files.length)return;

    stopFolderAuto();folderEpoch++;const epoch=folderEpoch;folderHandle=null;folderControls();folderCache=new Map();

    try{

        const loaded=await readFolderFiles(files);if(epoch!==folderEpoch)return;

        folderCache=loaded.cache;installRuns(loaded.next);

        $('pill').textContent='Selected folder snapshot · '+new Date().toLocaleTimeString();

        $('folderStatus').textContent='Loaded '+runs.length+' runs. This browser requires Open saves folder again for updates; automatic refresh is unavailable.';

    }catch(error){if(epoch===folderEpoch)$('folderStatus').textContent=error.message}

};

$('refreshFolder').onclick=()=>refreshResults(true);

$('autoFolder').onchange=()=>{

    if(folderTimer!==null)clearInterval(folderTimer);folderTimer=null;

    if($('autoFolder').checked&&(folderHandle||gameConnected)){folderTimer=setInterval(()=>{if(!document.hidden)refreshResults(false)},3000);refreshResults(true)}

};

$('useEmbedded').onclick=()=>{

    stopFolderAuto();folderEpoch++;folderHandle=null;gameConnected=false;gameVersion=null;folderControls();folderCache=new Map();installRuns(embeddedRuns.slice());

    $('pill').textContent='Embedded snapshot · '+new Date(generated).toLocaleString();

    $('folderStatus').textContent='Using embedded results. Your remembered folder is available again when this page is reopened.';

};

async function restoreFolder(){

    const epoch=folderEpoch;

    try{

        const handle=await folderMemory('get');if(!handle||epoch!==folderEpoch)return;

        folderHandle=handle;folderControls();

        if(await handle.queryPermission({mode:'read'})==='granted')await refreshFolder(false);

        else $('folderStatus').textContent='Remembered '+handle.name+'. Click Refresh results to grant read access. Embedded results remain available.';

    }catch(e){/* Embedded results remain usable without browser storage or permissions. */}

}

async function connectResults(){if(!await refreshGame())await restoreFolder();folderControls()}

connectResults();

