import java.io.File;
import java.security.MessageDigest;
import java.util.*;
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.iface.reference.*;
import com.android.tools.smali.dexlib2.immutable.*;
import com.android.tools.smali.dexlib2.builder.*;
import com.android.tools.smali.dexlib2.writer.pool.DexPool;
import com.android.tools.smali.dexlib2.writer.io.MemoryDataStore;

public final class StandaloneRsiProfile {
    static final String ROOT = "Lcom/neusoft/rsiservice/service/";
    static final String TARGET = ROOT + "IRsiImpl;";
    static final String LOCATION = ROOT + "CnsLocationService;";
    static DexFile read(String path) throws Exception {
        return DexFileFactory.loadDexEntry(new File(path), "classes3.dex", true, Opcodes.forApi(30)).getDexFile();
    }
    static String reference(Instruction instruction) {
        return instruction instanceof ReferenceInstruction ? ((ReferenceInstruction) instruction).getReference().toString() : "";
    }
    static Map<String,String> authentication(DexFile file) throws Exception {
        Map<String,String> hashes = new TreeMap<>();
        Set<String> names = new HashSet<>(Arrays.asList("AppTokenService;", "CnsAccountService;", "VehicleService;", "CnsPermissionService;"));
        for (ClassDef type : file.getClasses()) {
            if (!type.getType().startsWith(ROOT) || !names.contains(type.getType().substring(ROOT.length()))) continue;
            DexPool pool = new DexPool(Opcodes.forApi(30));
            pool.internClass(type);
            MemoryDataStore output = new MemoryDataStore();
            pool.writeTo(output);
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(output.getData());
            StringBuilder hex = new StringBuilder();
            for (byte value : digest) hex.append(String.format("%02x", value & 255));
            hashes.put(type.getType(), hex.toString());
            output.close();
        }
        if (hashes.size() != 4) throw new IllegalStateException("Original authorization classes differ");
        return hashes;
    }
    static int initializers(DexFile file) {
        int count = 0;
        for (ClassDef type : file.getClasses()) if (TARGET.equals(type.getType())) {
            for (Method method : type.getMethods()) if (method.getName().equals("<init>")) {
                for (Instruction instruction : method.getImplementation().getInstructions())
                    if (instruction.getOpcode() == Opcode.NEW_INSTANCE && reference(instruction).equals(LOCATION)) count++;
            }
        }
        return count;
    }
    public static void main(String[] args) throws Exception {
        DexFile original = read(args[1]);
        Map<String,String> authorization = authentication(original);
        if (args[0].equals("check")) {
            int count = initializers(original);
            System.out.println("LOCATION_INITIALIZERS=" + count);
            System.out.println("AUTHORIZATION_CLASS_HASHES=" + authorization);
            System.exit(count == 0 ? 0 : 2);
        }
        if (!args[0].equals("build") || args.length != 3 || initializers(original) != 1)
            throw new IllegalArgumentException("Expected original single location initializer");
        DexPool pool = new DexPool(Opcodes.forApi(30));
        int changed = 0;
        for (ClassDef type : original.getClasses()) {
            if (!TARGET.equals(type.getType())) { pool.internClass(type); continue; }
            List<Method> direct = new ArrayList<>();
            for (Method method : type.getDirectMethods()) {
                if (!method.getName().equals("<init>")) { direct.add(method); continue; }
                MutableMethodImplementation body = new MutableMethodImplementation(method.getImplementation());
                List<BuilderInstruction> instructions = body.getInstructions();
                Set<Integer> remove = new TreeSet<>(Collections.reverseOrder());
                for (int i = 0; i < instructions.size(); i++) {
                    if (instructions.get(i).getOpcode() == Opcode.NEW_INSTANCE && reference(instructions.get(i)).equals(LOCATION)) {
                        if (!reference(instructions.get(i + 1)).startsWith(LOCATION + "-><init>")) throw new IllegalStateException("Location constructor differs");
                        if (!reference(instructions.get(i + 2)).contains("->mCnsLocationService:")) throw new IllegalStateException("Location field differs");
                        remove.add(i); remove.add(i + 1); remove.add(i + 2);
                    }
                    if (instructions.get(i).getOpcode() == Opcode.IGET_OBJECT && reference(instructions.get(i)).contains("->mCnsLocationService:")) {
                        if (!reference(instructions.get(i + 1)).startsWith("Ljava/util/List;->add(")) throw new IllegalStateException("Location list differs");
                        remove.add(i); remove.add(i + 1);
                    }
                }
                if (remove.size() != 5) throw new IllegalStateException("Expected five location initialization/list instructions");
                for (int index : remove) body.removeInstruction(index);
                direct.add(new ImmutableMethod(method.getDefiningClass(), method.getName(), method.getParameters(), method.getReturnType(), method.getAccessFlags(), method.getAnnotations(), method.getHiddenApiRestrictions(), body));
                changed++;
            }
            pool.internClass(new ImmutableClassDef(type.getType(), type.getAccessFlags(), type.getSuperclass(), type.getInterfaces(), type.getSourceFile(), type.getAnnotations(), type.getStaticFields(), type.getInstanceFields(), direct, type.getVirtualMethods()));
        }
        if (changed != 1) throw new IllegalStateException("Original constructor not uniquely bound");
        pool.writeTo(new com.android.tools.smali.dexlib2.writer.io.FileDataStore(new File(args[2])));
        DexFile candidate = DexFileFactory.loadDexFile(args[2], Opcodes.forApi(30));
        if (initializers(candidate) != 0 || !authorization.equals(authentication(candidate))) throw new IllegalStateException("Authorization changed or location remains initialized");
        System.out.println("CHANGED=IRsiImpl.<init>:mCnsLocationService initialization and list membership");
        System.out.println("AUTHORIZATION_CLASS_HASHES_UNCHANGED=" + authorization);
        System.out.println("REMOVED_INSTRUCTIONS=5");
    }
}
