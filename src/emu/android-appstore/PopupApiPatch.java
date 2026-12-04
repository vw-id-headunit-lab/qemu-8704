import java.io.File;
import java.security.MessageDigest;
import java.util.*;
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.immutable.*;
import com.android.tools.smali.dexlib2.immutable.reference.*;
import com.android.tools.smali.dexlib2.builder.*;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.writer.pool.DexPool;
import com.android.tools.smali.dexlib2.writer.io.*;

public final class PopupApiPatch {
    static final String TARGET = "Landroid/app/NotificationManager;";
    static byte[] canonical(ClassDef type) throws Exception {
        DexPool pool = new DexPool(Opcodes.forApi(30));
        pool.internClass(ImmutableClassDef.of(type));
        MemoryDataStore store = new MemoryDataStore();
        pool.writeTo(store);
        return MessageDigest.getInstance("SHA-256").digest(store.getData());
    }
    static ClassDef withMethods(ClassDef type, Iterable<? extends Method> virtual) {
        return new ImmutableClassDef(type.getType(), type.getAccessFlags(), type.getSuperclass(), type.getInterfaces(), type.getSourceFile(), type.getAnnotations(), type.getStaticFields(), type.getInstanceFields(), type.getDirectMethods(), virtual);
    }
    public static void main(String[] args) throws Exception {
        if (args[0].equals("check")) {
            MultiDexContainer<? extends DexFile> archive = DexFileFactory.loadDexContainer(new File(args[1]), Opcodes.forApi(30));
            int count = 0;
            for (String entry : archive.getDexEntryNames()) for (ClassDef type : archive.getEntry(entry).getDexFile().getClasses()) {
                if (!type.getType().equals(TARGET)) continue;
                for (Method method : type.getVirtualMethods()) if (method.getName().equals("addPopup") && method.getParameterTypes().toString().equals("[I, Landroid/app/Popup;]") && method.getReturnType().equals("V")) count++;
            }
            System.out.println("NOTIFICATION_POPUP_API=" + count);
            System.exit(count == 1 ? 0 : 2);
        }
        if (args[0].equals("merge")) {
            DexPool pool = new DexPool(Opcodes.forApi(30));
            Set<String> names = new HashSet<>();
            for (int i = 1; i < args.length - 1; i++) {
                DexFile file = args[i].endsWith(".dex") ? DexFileFactory.loadDexFile(args[i], Opcodes.forApi(30)) : DexFileFactory.loadDexEntry(new File(args[i]), "classes.dex", true, Opcodes.forApi(30)).getDexFile();
                for (ClassDef type : file.getClasses()) {
                    if (!names.add(type.getType())) throw new IllegalStateException("Duplicate runtime class " + type.getType());
                    pool.internClass(type);
                }
            }
            pool.writeTo(new FileDataStore(new File(args[args.length - 1])));
            System.out.println("MERGED_CLASSES=" + names.size());
            return;
        }
        DexFile source = DexFileFactory.loadDexFile(args[1], Opcodes.forApi(30));
        DexPool pool = new DexPool(Opcodes.forApi(30));
        ClassDef original = null;
        for (ClassDef type : source.getClasses()) {
            if (!type.getType().equals(TARGET)) { pool.internClass(type); continue; }
            original = type;
            boolean context = false;
            for (Field field : type.getFields()) if (field.getName().equals("mContext") && field.getType().equals("Landroid/content/Context;")) context = true;
            if (!context) throw new IllegalStateException("Original notification context differs");
            List<Method> methods = new ArrayList<>();
            for (Method method : type.getVirtualMethods()) {
                if (method.getName().equals("addPopup")) throw new IllegalStateException("Popup API already present");
                methods.add(method);
            }
            MutableMethodImplementation body = new MutableMethodImplementation(4);
            body.addInstruction(new BuilderInstruction22c(Opcode.IGET_OBJECT, 0, 1, new ImmutableFieldReference(TARGET, "mContext", "Landroid/content/Context;")));
            body.addInstruction(new BuilderInstruction35c(Opcode.INVOKE_STATIC, 3, 0, 2, 3, 0, 0, new ImmutableMethodReference("Lmeb/standalone/PopupBridge;", "add", Arrays.asList("Landroid/content/Context;", "I", "Ljava/lang/Object;"), "V")));
            body.addInstruction(new BuilderInstruction10x(Opcode.RETURN_VOID));
            methods.add(new ImmutableMethod(TARGET, "addPopup", Arrays.asList(new ImmutableMethodParameter("I", Collections.emptySet(), null), new ImmutableMethodParameter("Landroid/app/Popup;", Collections.emptySet(), null)), "V", 1, Collections.emptySet(), Collections.emptySet(), body));
            pool.internClass(withMethods(type, methods));
        }
        if (original == null) throw new IllegalStateException("Original NotificationManager not uniquely bound");
        pool.writeTo(new FileDataStore(new File(args[2])));
        DexFile result = DexFileFactory.loadDexFile(args[2], Opcodes.forApi(30));
        for (ClassDef type : result.getClasses()) if (type.getType().equals(TARGET)) {
            List<Method> methods = new ArrayList<>();
            int added = 0;
            for (Method method : type.getVirtualMethods()) {
                if (method.getName().equals("addPopup")) added++; else methods.add(method);
            }
            if (added != 1 || !Arrays.equals(canonical(original), canonical(withMethods(type, methods)))) throw new IllegalStateException("Existing platform notification code changed");
        }
        System.out.println("ADDED=NotificationManager.addPopup(int,android.app.Popup)");
        System.out.println("EXISTING_NOTIFICATION_CODE_UNCHANGED=true");
    }
}
