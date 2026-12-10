const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../viewer/wf_navmesh_bridge.js'),'utf8');
function setup(){
 let url='/mesh-v1.navmesh';const enabled=[],loaded=[],requests=[];
 const router={load:async(u)=>loaded.push(u),setElevatorsEnabled:v=>enabled.push(v),getElevatorLinks:()=>[{from:{y:0},to:{y:3}}],dispose(){},route:()=>({ok:true,length_m:10})};
 const window={NavMeshRT:{},WF_CONFIG:{apiBase:'/api/'},WFNavmeshRoute:{...router,createRouter:()=>({...router})}};
 vm.runInNewContext(source,{window,URL,document:{baseURI:'https://example.test/wayfinding/'},fetch:async(u,opts)=>{requests.push(opts);return {ok:true,json:async()=>({url})}}});
 return {nav:window.WFNav,enabled,loaded,requests,replace:()=>url='/mesh-v2.navmesh'};
}
test('GCU normal routes exclude elevators; accessible routes enable them',async()=>{
 const f=setup();await f.nav.initNavmesh('gcu',{profile:'default'});await f.nav.initNavmesh('gcu',{profile:'step_free'});
 assert.deepEqual(f.enabled,[false,true]);
});
test('new route and ETA resolve a replacement upload without stale HTTP metadata',async()=>{
 const f=setup();await f.nav.initNavmesh('gcu',{});await f.nav.estimateProfile('gcu',{}, {},'default');
 f.replace();await f.nav.initNavmesh('gcu',{});await f.nav.estimateProfile('gcu',{}, {},'default');
 assert.ok(f.loaded[2].endsWith('mesh-v2.navmesh'));assert.ok(f.loaded[3].endsWith('mesh-v2.navmesh'));
 assert.ok(f.requests.every(o=>o.cache==='no-store'));assert.deepEqual(f.enabled,[false,false,false,false]);
});
test('subdivided brush follows stair heights and leaves unsupported holes empty',async()=>{
 const {surfaceBrush}=await import('../../dashboard/src/ui/navmesh-brush.mjs');
 const brush=[{x:0,y:0,z:0},{x:1,y:0,z:0},{x:1,y:1,z:2},{x:0,y:1,z:2}];
 const triangles=surfaceBrush(brush,p=>p.x>.4&&p.x<.6?null:{...p,y:Math.floor(p.z*4)*.2});
 assert.ok(triangles.length>20);
 const points=triangles.flat();assert.ok(Math.max(...points.map(p=>p.y))>=1.4);
 assert.ok(points.every(p=>p.y===Math.floor(p.z*4)*.2));
 assert.ok(points.every(p=>p.x<=.4||p.x>=.6));
});
