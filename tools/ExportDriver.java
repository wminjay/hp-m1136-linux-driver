// Export recovered functions, C-like pseudocode, call edges and relevant string xrefs.
// Static analysis only: no execution of the imported Windows program.
// @category HPResearch
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.Reference;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.regex.Pattern;

public class ExportDriver extends GhidraScript {
    private String clean(Object obj) {
        return String.valueOf(obj).replace("\t", " ").replace("\r", "\\r").replace("\n", "\\n");
    }
    private PrintWriter writer(Path path) throws IOException {
        return new PrintWriter(Files.newBufferedWriter(path, StandardCharsets.UTF_8));
    }
    @Override public void run() throws Exception {
        Path out = Paths.get(getScriptArgs()[0]);
        Files.createDirectories(out);
        DecompInterface dec = new DecompInterface();
        dec.toggleCCode(true);
        dec.toggleSyntaxTree(false);
        if (!dec.openProgram(currentProgram)) throw new IOException(dec.getLastMessage());
        long deadline = System.nanoTime() + 240L * 1000000000L;
        int total = 0, ok = 0, failed = 0, skipped = 0, thunks = 0;
        try (PrintWriter c = writer(out.resolve("pseudocode.c"));
             PrintWriter fs = writer(out.resolve("functions.tsv"));
             PrintWriter calls = writer(out.resolve("calls.tsv"));
             PrintWriter refs = writer(out.resolve("protocol-string-xrefs.tsv"))) {
            c.println("/* Automatically recovered C-like pseudocode, NOT original or compilable source. */");
            c.println("/* Program: " + clean(currentProgram.getName()) + " */");
            fs.println("address\tname\tbytes\tstatus\tsignature");
            calls.println("caller_address\tcaller\tcallee_address\tcallee");
            refs.println("string_address\tstring\treference_from\tfunction_address\tfunction");
            FunctionIterator it = currentProgram.getFunctionManager().getFunctions(true);
            while (it.hasNext()) {
                monitor.checkCancelled();
                Function f = it.next();
                total++;
                String status;
                c.println("\n/* Address: " + f.getEntryPoint() + " Name: " + clean(f.getName()) + " */");
                if (f.isThunk() || f.isExternal()) {
                    thunks++;
                    status = "thunk-or-external";
                    c.println("/* " + clean(f.getSignature()) + " */");
                } else if (System.nanoTime() > deadline) {
                    skipped++;
                    status = "module-time-budget";
                    c.println("/* Not decompiled: per-module time budget reached. */");
                } else {
                    DecompileResults result = dec.decompileFunction(f, 5, monitor);
                    if (result.decompileCompleted() && result.getDecompiledFunction() != null) {
                        c.println(result.getDecompiledFunction().getC());
                        ok++;
                        status = "decompiled";
                    } else {
                        failed++;
                        status = "failed: " + clean(result.getErrorMessage());
                        c.println("/* Decompilation failed; see functions.tsv. */");
                    }
                }
                fs.println(f.getEntryPoint()+"\t"+clean(f.getName())+"\t"+f.getBody().getNumAddresses()+"\t"+status+"\t"+clean(f.getSignature()));
                for (Function callee : f.getCalledFunctions(monitor)) {
                    calls.println(f.getEntryPoint()+"\t"+clean(f.getName())+"\t"+callee.getEntryPoint()+"\t"+clean(callee.getName()));
                }
                if (total % 100 == 0) { c.flush(); fs.flush(); calls.flush(); }
            }
            Pattern interest = Pattern.compile("(?i)(@PJL|powersave|inactiveoff|sleep|powerdown|toner|cartridge|density|resolution|duplex|economode|cleaning|scan|twain|wia|usb|deviceiocontrol|firmware|pagecount|serviceid)");
            DataIterator data = currentProgram.getListing().getDefinedData(true);
            while (data.hasNext()) {
                monitor.checkCancelled();
                Data d = data.next();
                Object value = d.getValue();
                if (!(value instanceof String) || !interest.matcher((String)value).find()) continue;
                for (Reference ref : getReferencesTo(d.getAddress())) {
                    Function f = getFunctionContaining(ref.getFromAddress());
                    refs.println(d.getAddress()+"\t"+clean(value)+"\t"+ref.getFromAddress()+"\t"+(f == null ? "" : f.getEntryPoint())+"\t"+(f == null ? "" : clean(f.getName())));
                }
            }
        } finally { dec.dispose(); }
        try (PrintWriter summary = writer(out.resolve("summary.json"))) {
            summary.printf("{\"identified_functions\":%d,\"decompiled\":%d,\"failed\":%d,\"budget_skipped\":%d,\"thunks_or_external\":%d}%n", total, ok, failed, skipped, thunks);
        }
        println("EXPORT_DONE: functions="+total+" decompiled="+ok+" failed="+failed+" skipped="+skipped);
    }
}
