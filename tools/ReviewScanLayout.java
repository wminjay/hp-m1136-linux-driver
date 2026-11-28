// Supplement a missed entry and review scan layout, only in a read-only copy.
// @category HPResearch
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.data.*;
import ghidra.program.model.symbol.SourceType;
import java.nio.file.*;

public class ReviewScanLayout extends GhidraScript {
    @Override public void run() throws Exception {
        String out = getScriptArgs()[0];
        Path dir = Paths.get(out); Files.createDirectories(dir);
        Function f = getFunctionAt(toAddr("10001000"));
        boolean added = f == null;
        if (added) {
            disassemble(toAddr("10001000"));
            f = createFunction(toAddr("10001000"), "scan_job_worker_10001000");
        }
        if (f == null) throw new IllegalStateException("Cannot create scan worker");
        f.setCallingConvention("__stdcall");
        f.setReturnType(UnsignedIntegerDataType.dataType, SourceType.USER_DEFINED);
        f.replaceParameters(Function.FunctionUpdateType.DYNAMIC_STORAGE_ALL_PARAMS, true, SourceType.USER_DEFINED,
            new ParameterImpl("context", PointerDataType.dataType, currentProgram));
        f.setStackPurgeSize(4);
        Files.writeString(dir.resolve("supplement.txt"), "new_function="+added+"\nentry="+f.getEntryPoint()+
            "\nbody="+f.getBody()+"\nsignature="+f.getSignature()+"\nread_only=true\n");
        runScript("ReviewFocus.java", new String[]{out,"scan","10001000","100029b0","100036e0","10003810","10001410"});
    }
}
