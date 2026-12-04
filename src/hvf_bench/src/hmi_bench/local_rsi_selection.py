from pathlib import Path
import hashlib,io,json,os,subprocess,tempfile,zipfile
from .config import PROJECT

CLASS='de/vw/mib/rsi/framework/viwiaccess/ServiceRegistryMonitor.class'
ORIGINAL_SHA='7d9d2b0d01b90c2a5c6f69c407545e62b5d54b7e91e26e6d0d406fce702dae13'
ASSET_SHA='d52d81029649d549cb437cfc0ebad3bd661afc2047c91296ab99f5f28260d314'
ASSET=PROJECT/'build/local-rsi-selection.jar'
HELPER=r'''package bench.rsi;
import java.util.*;
public final class LocalServiceSelection {
 public static List select(List rows) {
  boolean found=false;
  for(Object item:rows)if(local(item)){found=true;break;}
  if(!found)return rows;
  List selected=new ArrayList();
  for(Object item:rows)if(!(item instanceof Map)||!"hvac".equals(((Map)item).get("name"))||local(item))selected.add(item);
  return selected;
 }
 private static boolean local(Object item) {
  if(!(item instanceof Map))return false;
  Map row=(Map)item;
  return "hvac".equals(row.get("name"))&&Integer.valueOf(7770).equals(row.get("port"))&&"http://[::1]:7770/hvac/".equals(row.get("uri"));
 }
}
'''
PATCHER=r'''import java.nio.file.*;
import jdk.internal.org.objectweb.asm.*;
public final class SelectLocalProvider {
 public static void main(String[] args)throws Exception {
  ClassReader reader=new ClassReader(Files.readAllBytes(Paths.get(args[0])));
  ClassWriter writer=new ClassWriter(reader,ClassWriter.COMPUTE_MAXS);
  final int[] count={0};
  reader.accept(new ClassVisitor(Opcodes.ASM7,writer){
   public MethodVisitor visitMethod(int access,String name,String desc,String signature,String[] exceptions){
    MethodVisitor parent=super.visitMethod(access,name,desc,signature,exceptions);
    if(!name.equals("fillHostPortMaps")||Type.getArgumentTypes(desc).length!=6)return parent;
    count[0]++;
    return new MethodVisitor(Opcodes.ASM7,parent){
     public void visitCode(){
      super.visitCode();super.visitVarInsn(Opcodes.ALOAD,2);
      super.visitMethodInsn(Opcodes.INVOKESTATIC,"bench/rsi/LocalServiceSelection","select","(Ljava/util/List;)Ljava/util/List;",false);
      super.visitVarInsn(Opcodes.ASTORE,2);
     }
    };
   }
  },0);
  if(count[0]!=1)throw new IllegalStateException("Expected one service-list selection site");
  Files.write(Paths.get(args[1]),writer.toByteArray());
 }
}
'''

def build(config):
 with zipfile.ZipFile(config['hmi_jar'])as jar:original=jar.read(CLASS)
 if hashlib.sha256(original).hexdigest()!=ORIGINAL_SHA:raise ValueError('Original registry selector differs')
 jdk=PROJECT.parents[1]/'.local/deps/openjdk-17.0.21.1'
 with tempfile.TemporaryDirectory(prefix='meb-local-rsi-')as d:
  d=Path(d);classes=d/'classes';classes.mkdir();helper=d/'LocalServiceSelection.java';patcher=d/'SelectLocalProvider.java';helper.write_text(HELPER);patcher.write_text(PATCHER);source=d/'original.class';source.write_bytes(original);target=d/'selected.class'
  exports='java.base/jdk.internal.org.objectweb.asm=ALL-UNNAMED'
  commands=[[str(jdk/'bin/javac'),'--release','8','-d',str(classes),str(helper)],[str(jdk/'bin/javac'),'--add-exports',exports,'-d',str(classes),str(patcher)],[str(jdk/'bin/java'),'--add-exports',exports,'-cp',str(classes),'SelectLocalProvider',str(source),str(target)]]
  for command in commands:
   result=subprocess.run(command,capture_output=True,text=True)
   if result.returncode:raise RuntimeError(json.dumps(dict(command=command,stdout=result.stdout,stderr=result.stderr,exit=result.returncode)))
  output=io.BytesIO()
  with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9)as jar:
   for name,raw in [(CLASS,target.read_bytes()),('bench/rsi/LocalServiceSelection.class',(classes/'bench/rsi/LocalServiceSelection.class').read_bytes())]:
    if raw[:4]!=b'\xca\xfe\xba\xbe'or int.from_bytes(raw[6:8],'big')!=52:raise ValueError('Expected Java8 selector classes')
    info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16;jar.writestr(info,raw)
  raw=output.getvalue();ASSET.parent.mkdir(parents=True,exist_ok=True);temporary=ASSET.with_suffix('.installing');temporary.write_bytes(raw);os.replace(temporary,ASSET)
  return dict(path=str(ASSET),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),original_class_sha256=ORIGINAL_SHA)

def assets(config):
 if not ASSET.exists():build(config)
 raw=ASSET.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=ASSET_SHA:raise ValueError('Local RSI selector asset differs')
 return raw
