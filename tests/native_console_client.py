from pathlib import Path
import ast,json,subprocess,sys

root=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
tree=ast.parse((root/'tools/hvf_dashboard.py').read_text())
page=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='PAGE' for t in n.targets))
script=page.split('<script>',1)[1].split('let vehicleBusy=',1)[0]
harness=r'''
const vm=require('node:vm'),assert=require('node:assert/strict');
async function check(guest){
 const button={disabled:false},field={value:'id && uname -r'},out={textContent:''},calls=[];
 let handler,posts=0,refreshes=0,executed=0;
 const form={dataset:{guest},querySelector(s){return s==='button'?button:field},addEventListener(_,f){handler=f}};
 const context={document:{querySelectorAll(){return[form]},getElementById(){return out}},crypto:{randomUUID(){return'12345678-1234-1234-1234-123456789abc'}},setTimeout(f){f()},Promise,Error,JSON,RegExp};
 context.fetch=async(url,options)=>{
  if(url==='/'){refreshes++;return{ok:true,text:async()=>"let token='fresh';"}}
  assert.equal(url,'/api/command');const body=JSON.parse(options.body);calls.push({body,token:options.headers['X-Console-Token']});
  assert.match(body.request_id??'',/^[a-f0-9]{32}$/);assert.equal(body.guest,guest);assert.equal(body.command,field.value);
  posts++;if(posts===1)return{status:403,ok:false,text:async()=>'Local session required'};
  assert.equal(options.headers['X-Console-Token'],'fresh');
  if(posts===2)return{status:503,ok:false,text:async()=>JSON.stringify({error:'Original command is still completing; owner and nonce retained'})};
  if(posts===3)throw Error('connection closed after response');
  executed++;return{status:200,ok:true,text:async()=>JSON.stringify({stdout:'fixture-output\n',exit:0,uid:guest==='linux'?65534:2000,qemu_pid:17,kernel:'original-fixture'})};
 };
 vm.createContext(context);vm.runInContext(SCRIPT+"\nlet qnxEpoch='same-epoch',androidEpoch='same-hvf-epoch';",context);await handler({preventDefault(){}});
 assert.equal(posts,4,out.textContent);assert.equal(refreshes,1);assert.equal(executed,1);assert.equal(new Set(calls.map(c=>c.body.request_id)).size,1);assert.equal(button.disabled,false);assert.match(out.textContent,/fixture-output/);assert.match(out.textContent,/exit=0/);
}
(async()=>{await check('linux');await check('android');console.log('NATIVE_CONSOLE_CLIENT_PASS guests=linux,android stale-token=refreshed request-id=stable pending=continued network=same-request exit=0')})().catch(e=>{console.error('NATIVE_CONSOLE_CLIENT_FAIL '+e.message);process.exitCode=2});
'''.replace('SCRIPT',json.dumps(script))
result=subprocess.run(['node','-e',harness],capture_output=True,text=True)
print(result.stdout,end='');print(result.stderr,end='',file=sys.stderr)
raise SystemExit(result.returncode)
