from pathlib import Path
import hashlib,json,os,subprocess,sys,tempfile,zipfile

ROOT=Path(__file__).resolve().parents[1]
target=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else ROOT
jdk=Path(os.environ.get('JAVA_HOME')or ROOT/'.local/deps/openjdk-17.0.21.1')
original=ROOT/'src/hvf_bench/local/compile/hmi.jar'
candidate=target/'var/inputs/derived/hmi/android-launch-recovery.jar'
sources={
'de/vw/mib/asl/androidcontrolcommons/services/LoggerFacade.java':'''package de.vw.mib.asl.androidcontrolcommons.services;
public class LoggerFacade {
 public void trace(String a,String b){} public void warn(String a,String b){}
 public void info(String a,String b){} public void error(String a,String b,Throwable c){}
}''',
'de/vw/mib/asl/baseservice/androidcontrol/AndroidControlBaseServiceAPI.java':'''package de.vw.mib.asl.baseservice.androidcontrol;
public interface AndroidControlBaseServiceAPI { interface Response {
 void statusChangedResponse(int value); void request_finished_ok(); void request_finished_error();
}}''',
'de/vw/mib/asl/internal/androidcontrol/service/impl/AndroidControlClientApiRequestService.java':'''package de.vw.mib.asl.internal.androidcontrol.service.impl;
public class AndroidControlClientApiRequestService {
 public boolean loading=true; public int changes;
 public void updateLoadingViewState(boolean value){loading=value;changes++;}
}''',
'de/vw/mib/timer/Invoker.java':'''package de.vw.mib.timer; public interface Invoker {}''',
'de/vw/mib/genericevents/ThreadSwitchingTarget.java':'''package de.vw.mib.genericevents;
public class ThreadSwitchingTarget implements de.vw.mib.timer.Invoker {}''',
'de/vw/mib/timer/Timer.java':'''package de.vw.mib.timer;
public interface Timer {void setDelay(long value);void setRepeat(boolean value);boolean isRunning();void stop();void setRunnable(Runnable value,Invoker invoker);void start();}''',
'de/vw/mib/timer/TimerManager.java':'''package de.vw.mib.timer;
public interface TimerManager {Timer createTimer(String name);}''',
'LaunchRecoveryCheck.java':'''import java.util.List;import java.util.ArrayList;import java.util.Arrays;
import de.vw.mib.asl.internal.androidcontrol.service.impl.*;
import de.vw.mib.asl.androidcontrolcommons.services.LoggerFacade;
import de.vw.mib.asl.baseservice.androidcontrol.AndroidControlBaseServiceAPI;
import de.vw.mib.genericevents.ThreadSwitchingTarget;
import de.vw.mib.timer.*;
public class LaunchRecoveryCheck {
 static class Reply implements AndroidControlBaseServiceAPI.Response {
  final List<Integer> states=new ArrayList<Integer>();int ok,error;
  public void statusChangedResponse(int value){states.add(value);}
  public void request_finished_ok(){ok++;}public void request_finished_error(){error++;}
 }
 static class Clock implements Timer,TimerManager {
  long delay;boolean repeat,running;Runnable action;
  public Timer createTimer(String name){return this;}
  public void setDelay(long value){delay=value;}public void setRepeat(boolean value){repeat=value;}
  public boolean isRunning(){return running;}public void stop(){running=false;}
  public void setRunnable(Runnable value,Invoker invoker){action=value;}public void start(){running=true;}
  void fire(){if(running){running=false;action.run();}}
 }
 static class Run {
  final Reply reply=new Reply();final Clock clock=new Clock();final StatusChangedTimeoutableResponseImpl response;
  Run(AndroidControlClientApiRequestService client){response=new StatusChangedTimeoutableResponseImpl(reply,new LoggerFacade(),client,clock,new ThreadSwitchingTarget());check(clock.delay==15000&&!clock.repeat,"original-one-shot-15s");}
 }
 static void check(boolean value,String message){if(!value)throw new AssertionError(message);}
 static int failed;
 static void test(String name,Runnable task){try{task.run();System.out.println("PASS "+name);}catch(Throwable error){failed++;System.out.println("FAIL "+name+" "+error);}}
 public static void main(String[] args){
  System.out.println("CLASS_SOURCE "+StatusChangedTimeoutableResponseImpl.class.getProtectionDomain().getCodeSource().getLocation());
  test("normal-original-success",()->{AndroidControlClientApiRequestService c=new AndroidControlClientApiRequestService();Run r=new Run(c);r.response.statusChanged("pending");r.response.statusChanged("success");r.clock.fire();check(!c.loading&&r.reply.ok==1&&r.reply.error==0&&r.reply.states.equals(Arrays.asList(2,0)),r.reply.states.toString());});
  test("timeout-then-original-success",()->{AndroidControlClientApiRequestService c=new AndroidControlClientApiRequestService();Run r=new Run(c);r.response.statusChanged("pending");r.clock.fire();System.out.println("TIMEOUT loading="+c.loading+" states="+r.reply.states+" finished="+r.reply.ok);r.response.statusChanged("success");System.out.println("LATE_SUCCESS loading="+c.loading+" states="+r.reply.states+" finished="+r.reply.ok);check(!c.loading&&r.reply.ok==1&&r.reply.states.equals(Arrays.asList(2,0)),"timeout sent a terminal model state or late success was lost");});
  test("timeout-is-not-fabricated-success",()->{AndroidControlClientApiRequestService c=new AndroidControlClientApiRequestService();Run r=new Run(c);r.response.statusChanged("pending");r.clock.fire();check(c.loading&&!r.reply.states.contains(0)&&!r.reply.states.contains(1)&&!r.reply.states.contains(3)&&r.reply.ok==0,"timeout completed the original transaction");r.response.failed();check(r.reply.error==1,"transport error not terminal");});
  test("original-failed-stays-failed",()->{AndroidControlClientApiRequestService c=new AndroidControlClientApiRequestService();Run r=new Run(c);r.response.statusChanged("failed");r.response.statusChanged("success");r.clock.fire();check(c.loading&&r.reply.ok==1&&r.reply.states.equals(Arrays.asList(1)),"failed changed to success");});
  test("obsolete-request-does-not-unhide-next-app",()->{AndroidControlClientApiRequestService c=new AndroidControlClientApiRequestService();Run old=new Run(c);old.response.statusChanged("pending");Run next=new Run(c);next.response.statusChanged("pending");old.response.statusChanged("success");old.clock.fire();check(c.loading&&old.reply.error==1&&old.reply.ok==0,"old transaction changed current app");next.response.statusChanged("success");check(!c.loading&&next.reply.ok==1,"current success lost");});
  test("retry-after-timeout-has-new-owner",()->{AndroidControlClientApiRequestService c=new AndroidControlClientApiRequestService();Run old=new Run(c);old.response.statusChanged("pending");old.clock.fire();Run next=new Run(c);next.response.statusChanged("pending");old.response.statusChanged("success");check(c.loading&&old.reply.error==1,"old timed-out request completed retry");next.response.statusChanged("success");check(!c.loading&&next.reply.ok==1,"retry did not complete");});
  test("separate-requesters-remain-independent",()->{AndroidControlClientApiRequestService a=new AndroidControlClientApiRequestService(),b=new AndroidControlClientApiRequestService();Run first=new Run(a),second=new Run(b);first.clock.fire();second.response.statusChanged("success");first.response.statusChanged("success");check(!a.loading&&!b.loading&&first.reply.ok==1&&second.reply.ok==1,"requesters interfered");});
  System.out.println("RESULT failures="+failed);System.exit(failed==0?0:2);
 }
}'''}
with zipfile.ZipFile(original)as jar:
    assert hashlib.sha256(jar.read('de/vw/mib/asl/internal/androidcontrol/service/impl/StatusChangedTimeoutableResponseImpl.class')).hexdigest()=='41b158f69c5fa46c2d2cabb8a579f4c78071211adbcc259151969e6b32b184ca'
with tempfile.TemporaryDirectory(prefix='meb-launch-real-bytecode-')as directory:
    directory=Path(directory);classes=directory/'classes';classes.mkdir();files=[]
    for name,text in sources.items():
        p=directory/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text);files.append(str(p))
    jars=([str(candidate)]if candidate.exists()else[])+[str(original)]
    command=[str(jdk/'bin/javac'),'--release','8','-proc:none','-cp',os.pathsep.join(jars),'-d',str(classes),*files]
    compiled=subprocess.run(command,capture_output=True,text=True)
    if compiled.returncode:print(compiled.stdout,compiled.stderr);raise SystemExit(compiled.returncode)
    command=[str(jdk/'bin/java'),'-Xverify:all','-cp',os.pathsep.join([str(classes),*jars]),'LaunchRecoveryCheck']
    observed=subprocess.run(command,capture_output=True,text=True)
    print(observed.stdout,end='');print(observed.stderr,end='',file=sys.stderr)
    print(json.dumps(dict(command=command,exit=observed.returncode,stdout=observed.stdout,stderr=observed.stderr,scope='actual original or replacement Java 8 response bytecode; timer, RPC and view sinks are local fixtures'),ensure_ascii=False))
    raise SystemExit(observed.returncode)
