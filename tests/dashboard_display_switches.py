from pathlib import Path
from html.parser import HTMLParser
import ast,json,subprocess,sys

class Elements(HTMLParser):
 def __init__(self):super().__init__();self.ids={}
 def handle_starttag(self,tag,attrs):
  attrs=dict(attrs)
  if 'id'in attrs:self.ids[attrs['id']]=(tag,attrs)

root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
try:
 source=(root/'tools/hvf_dashboard.py').read_text();tree=ast.parse(source)
 page=next(ast.literal_eval(n.value)for n in tree.body if isinstance(n,ast.Assign)and any(isinstance(x,ast.Name)and x.id=='PAGE'for x in n.targets));html=Elements();html.feed(page)
 for role in ['center','ic','hud','android']:
  enabled=role in('center','android');assert ('checked'in html.ids['toggle-'+role][1])==enabled;assert ('hidden'in html.ids['panel-'+role][1])!=enabled
 assert html.ids['center-frame'][0]=='img' and html.ids['android-frame'][0]=='img'
 assert 'hidden'in html.ids['qnx-displays'][1]
 assert all('data-guest="'+role+'"'in page for role in ['linux','android'])
 assert "setDisplay('android',true);"in page
 script='const displayEnabled='+page.split('const displayEnabled=',1)[1].split('let androidTouchBusy=',1)[0]
 script=script.replace('__NATIVE_ANDROID_CLIENT__','')
 harness=r'''
const vm=require('node:vm'),assert=require('node:assert/strict');
const nodes=new Map(),timers=new Map(),requests=[],transport=[];let timer=0;
function node(id){if(!nodes.has(id))nodes.set(id,{hidden:id.startsWith('panel-')&&!['panel-center','panel-android'].includes(id),listeners:{},textContent:'',addEventListener(t,h){this.listeners[t]=h},removeAttribute(){}});return nodes.get(id)}
let dual=false;
const context={AbortController,Date,Number,Error,Math,URL:{revokeObjectURL(){}},document:{getElementById:node,querySelector(s){assert.equal(s,'main');return{classList:{toggle(_,value){dual=value}}}}},setInterval(fn){const id=++timer;timers.set(id,fn);return id},clearInterval(id){timers.delete(id)},setCenterDisplay(v){transport.push(['center',v])},stopAndroidLive(){transport.push(['android',false])},clearAndroidFrame(){},refreshFrame(){transport.push(['android',true])},fetch:async(url)=>{requests.push(url);return url==='/api/status'?{json:async()=>({qnx:{live:true,session:'/fixture',qemu_pid:1},android:{live:true,session:'/fixture',qemu_pid:2}})}:{ok:false}}};
vm.createContext(context);vm.runInContext('let androidGeneration=0;'+SCRIPT+"setDisplay('android',true);",context);
async function settle(){for(let i=0;i<20;i++)await Promise.resolve()}
function toggle(role,on){node('toggle-'+role).listeners.change({target:{checked:on}})}
(async()=>{await settle();assert.equal(requests.filter(x=>x.startsWith('/api/qnx-frame/')).length,0);assert.equal(dual,true);
for(const role of ['ic','hud']){const count=()=>requests.filter(x=>x.startsWith('/api/qnx-frame/'+role)).length;toggle(role,true);await settle();assert.equal(count(),1);assert.equal(node('panel-'+role).hidden,false);toggle(role,false);await settle();const before=count();for(const fn of [...timers.values()])fn();await settle();assert.equal(count(),before);assert.equal(node('panel-'+role).hidden,true)}
for(const role of ['center','android']){toggle(role,false);assert.equal(node('panel-'+role).hidden,true);assert.equal(transport.at(-1)[1],false);toggle(role,true);assert.equal(node('panel-'+role).hidden,false);assert.equal(transport.at(-1)[1],true)}
assert.equal(node('qnx-displays').hidden,true);assert.equal(dual,true);assert.equal(timers.size,1);console.log('DISPLAY_SWITCHES_JS_PASS defaults=center+android ic/hud=on-demand disable=transport-stopped reenable=transport-started consoles=preserved');})().catch(e=>{console.error(e);process.exitCode=2});
'''.replace('SCRIPT',json.dumps(script))
 q=subprocess.run(['node','-e',harness],capture_output=True,text=True);print(q.stdout,end='');assert q.returncode==0,q.stderr
 print('DASHBOARD_DISPLAY_SWITCHES_PASS');raise SystemExit(0)
except Exception as e:print('DASHBOARD_DISPLAY_SWITCHES_FAIL '+repr(e));raise SystemExit(2)
