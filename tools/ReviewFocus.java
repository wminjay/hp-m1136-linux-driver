// Review calling conventions; export corrected focused pseudocode without saving the project.
// Run with -process -noanalysis -readOnly to preserve the first-pass evidence.
// @category HPResearch
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.data.*;
import ghidra.program.model.symbol.SourceType;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.io.*;

public class ReviewFocus extends GhidraScript {
    @Override public void run() throws Exception {
        String[] args = getScriptArgs();
        Path out = Paths.get(args[0]); Files.createDirectories(out);
        String mode = args[1];
        try (PrintWriter meta = new PrintWriter(Files.newBufferedWriter(out.resolve("prototype-review.txt"), StandardCharsets.UTF_8))) {
            FunctionIterator fi = currentProgram.getFunctionManager().getFunctions(true);
            while (fi.hasNext()) {
                Function f = fi.next();
                String n = f.getName();
                if (mode.equals("scan") && (n.equals("Ordinal_8") || n.equals("Ordinal_14"))) {
                    meta.println("BEFORE " + f.getEntryPoint()+" "+f.getSignature()+" purge="+f.getStackPurgeSize());
                    Function target = f.isThunk() ? f.getThunkedFunction(true) : f;
                    target.setName(n.equals("Ordinal_8") ? "htonl" : "ntohl", SourceType.USER_DEFINED);
                    target.setCallingConvention("__stdcall");
                    target.setReturnType(UnsignedIntegerDataType.dataType, SourceType.USER_DEFINED);
                    target.replaceParameters(Function.FunctionUpdateType.DYNAMIC_STORAGE_ALL_PARAMS, true, SourceType.USER_DEFINED,
                        new ParameterImpl("value", UnsignedIntegerDataType.dataType, currentProgram));
                    target.setVarArgs(false); target.setStackPurgeSize(4);
                    meta.println("AFTER "+target.getEntryPoint()+" "+target.getSignature()+" purge="+target.getStackPurgeSize());
                }
                if (mode.equals("monitor") && (n.contains("sprintf") || n.contains("sscanf") || n.contains("PrinterData") || n.equals("FUN_10004570") || n.equals("FUN_10004610"))) {
                    meta.println("REVIEW " + f.getEntryPoint()+" "+f.getSignature()+" convention="+f.getCallingConventionName()+" purge="+f.getStackPurgeSize());
                    if (n.equals("FUN_10004570") || n.equals("FUN_10004610") || n.equals("_sprintf") || n.contains("sscanf")) {
                        f.setCallingConvention("__cdecl"); f.setStackPurgeSize(0);
                        meta.println("NORMALIZED cdecl purge=0");
                    } else if (n.equals("GetPrinterDataA") || n.equals("SetPrinterDataA")) {
                        Function target = f.isThunk() ? f.getThunkedFunction(true) : f;
                        meta.println("EXTERNAL " + target.getSignature()+" purge="+target.getStackPurgeSize());
                    }
                }
            }
        }
        DecompInterface dec = new DecompInterface();
        dec.openProgram(currentProgram);
        try (PrintWriter c = new PrintWriter(Files.newBufferedWriter(out.resolve("reviewed-pseudocode.c"), StandardCharsets.UTF_8))) {
            c.println("/* Focused automatic output after explicit prototype/stack-purge corrections. Still requires assembly review. */");
            for (int i=2; i<args.length; i++) {
                Function f = getFunctionAt(toAddr(args[i]));
                if (f == null) { c.println("/* No function at "+args[i]+" */"); continue; }
                c.println("\n/* Address: "+f.getEntryPoint()+" Name: "+f.getName()+" */");
                DecompileResults r = dec.decompileFunction(f, 60, monitor);
                if (r.decompileCompleted() && r.getDecompiledFunction()!=null) c.println(r.getDecompiledFunction().getC());
                else c.println("/* FAILED: "+r.getErrorMessage()+" */");
            }
        } finally { dec.dispose(); }
    }
}
