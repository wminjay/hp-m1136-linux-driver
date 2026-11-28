// Focused static recovery. Use copied projects with -readOnly -noanalysis.
// Never execute imported code; keep originals and first-pass exports unchanged.
// @category HPResearch
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.address.*;
import ghidra.program.model.pcode.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.data.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.io.*;
import java.util.*;

public class RecoverFailures extends GhidraScript {
    // Expose a supported native action-group option not exposed by a Java setter.
    // This disables optional type inference, not instruction/control-flow analysis.
    static class NoTypeRecoveryOptions extends DecompileOptions {
        final String mode;
        final boolean lean;
        NoTypeRecoveryOptions(String mode) { this.mode=mode; this.lean=mode.contains("lean"); }
        @Override public void encode(Encoder encoder,DecompInterface iface) throws IOException {
            Encoder proxy=(Encoder)java.lang.reflect.Proxy.newProxyInstance(Encoder.class.getClassLoader(),new Class<?>[]{Encoder.class},(obj,method,args)->{
                if(method.getName().equals("closeElement") && args[0]==ElementId.ELEM_OPTIONSLIST) {
                    String[] groups=mode.contains("proto-b-only") ? new String[]{"protorecovery_a","protorecovery_b"} : (lean ? new String[]{"typerecovery","protorecovery_a","doubleprecis","splitcopy","splitpointer","constsequence","bitfields","protorecovery_b"} : new String[]{"typerecovery"});
                    for(String group:groups) {
                        encoder.openElement(ElementId.ELEM_CURRENTACTION);
                        encoder.openElement(ElementId.ELEM_PARAM1); encoder.writeString(AttributeId.ATTRIB_CONTENT,"decompile"); encoder.closeElement(ElementId.ELEM_PARAM1);
                        encoder.openElement(ElementId.ELEM_PARAM2); encoder.writeString(AttributeId.ATTRIB_CONTENT,group); encoder.closeElement(ElementId.ELEM_PARAM2);
                        encoder.openElement(ElementId.ELEM_PARAM3); encoder.writeString(AttributeId.ATTRIB_CONTENT,group.equals("protorecovery_b")?"on":"off"); encoder.closeElement(ElementId.ELEM_PARAM3);
                        encoder.closeElement(ElementId.ELEM_CURRENTACTION);
                    }
                }
                try { return method.invoke(encoder,args); }
                catch(java.lang.reflect.InvocationTargetException e) { throw e.getCause(); }
            });
            super.encode(proxy,iface);
        }
    }
    PrintWriter writer(Path p) throws Exception {
        return new PrintWriter(Files.newBufferedWriter(p, StandardCharsets.UTF_8));
    }
    void metadata(PrintWriter w, Function f) {
        w.println("FUNCTION " + f.getEntryPoint()+" "+f.getName());
        w.println("SIGNATURE " + f.getSignature()+" source="+f.getSignatureSource());
        w.println("CC="+f.getCallingConventionName()+" purge="+f.getStackPurgeSize()+" custom="+f.hasCustomVariableStorage()+" noreturn="+f.hasNoReturn());
        w.println("BODY " + f.getBody());
        w.println("RETURN " + f.getReturn().getDataType()+" "+f.getReturn().getVariableStorage());
        for (Variable v : f.getAllVariables()) w.println("VAR "+v.getName()+" "+v.getDataType()+" "+v.getVariableStorage()+" firstUse="+v.getFirstUseOffset()+" source="+v.getSource());
    }
    @Override public void run() throws Exception {
        String[] args=getScriptArgs();
        Path out=Paths.get(args[0]); Files.createDirectories(out);
        String mode=args[1];
        int timeout=Integer.parseInt(args[2]);
        Function f=getFunctionAt(toAddr(args[3]));
        if (f==null) throw new IllegalArgumentException("No function at "+args[3]);
        try(PrintWriter w=writer(out.resolve("metadata.txt"))) {
            w.println("PROGRAM "+currentProgram.getName()+" mode="+mode+" language="+currentProgram.getLanguageID()+" compiler="+currentProgram.getCompilerSpec().getCompilerSpecID());
            metadata(w,f);
            for(Function g:f.getCalledFunctions(monitor)) { w.println("CALLEE"); metadata(w,g); }
            for(Reference r:getReferencesTo(f.getEntryPoint())) w.println("XREF "+r.getFromAddress()+" "+r.getReferenceType());
        }
        try(PrintWriter a=writer(out.resolve("assembly.txt")); PrintWriter p=writer(out.resolve("raw-pcode.txt"))) {
            InstructionIterator it=currentProgram.getListing().getInstructions(f.getBody(),true);
            while(it.hasNext()) {
                Instruction ins=it.next();
                StringBuilder bytes=new StringBuilder();
                for(byte b:ins.getBytes()) bytes.append(String.format("%02x",b & 255));
                a.println(ins.getAddress()+"\t"+bytes+"\t"+ins+"\tflow="+ins.getFlowType()+" targets="+Arrays.toString(ins.getFlows())+" override="+ins.getFlowOverride());
                p.println(ins.getAddress()+" "+ins);
                for(PcodeOp op:ins.getPcode()) p.println("  "+op);
            }
        }
        try(PrintWriter changes=writer(out.resolve("changes.txt"))) {
            if(mode.startsWith("ltwvc-prototypes")) {
                String[] addresses={"100a47f3","100a4818"};
                String[] names={"delay_LoadLibraryW","delay_GetProcAddress"};
                String[] slots={"10209274","10209270"};
                DataType ptr=new PointerDataType(VoidDataType.dataType);
                for(int i=0;i<addresses.length;i++) {
                    Function g=getFunctionAt(toAddr(addresses[i]));
                    g.setName(names[i],SourceType.USER_DEFINED);
                    g.setCallingConvention("__stdcall");
                    g.setReturnType(ptr,SourceType.USER_DEFINED);
                    Parameter[] pars=i==0 ? new Parameter[]{new ParameterImpl("libraryName",new PointerDataType(UnsignedShortDataType.dataType),currentProgram)} : new Parameter[]{new ParameterImpl("module",ptr,currentProgram),new ParameterImpl("symbol",new PointerDataType(CharDataType.dataType),currentProgram)};
                    g.replaceParameters(Function.FunctionUpdateType.DYNAMIC_STORAGE_ALL_PARAMS,true,SourceType.USER_DEFINED,pars);
                    g.setStackPurgeSize(i==0?4:8);
                    metadata(changes,g);
                    FunctionDefinitionDataType def=new FunctionDefinitionDataType(g.getSignature());
                    Address slot=toAddr(slots[i]);
                    clearListing(slot,slot.add(3));
                    createData(slot,new PointerDataType(def));
                    changes.println("Typed pointer slot "+slot+"; original 4 bytes unchanged");
                }
                if(mode.contains("typed-vec")) {
                    for(String a:new String[]{"1020a844","1020a848"}) {
                        Address slot=toAddr(a);
                        changes.println("Old vector callback slot "+slot+" type="+getDataAt(slot).getDataType());
                        FunctionDefinitionDataType def=new FunctionDefinitionDataType(a.equals("1020a844")?"VecInit_stdcall":"VecFree_stdcall");
                        def.setCallingConvention("__stdcall"); def.setReturnType(IntegerDataType.dataType);
                        def.setArguments(new ParameterDefinition[]{new ParameterDefinitionImpl("vector",new PointerDataType(VoidDataType.dataType),null)});
                        clearListing(slot,slot.add(3)); createData(slot,new PointerDataType(def));
                        changes.println("Typed stdcall int callback(void *vector); bytes unchanged");
                    }
                }
                if(mode.contains("unlocked")) {
                    f.replaceParameters(Function.FunctionUpdateType.DYNAMIC_STORAGE_ALL_PARAMS,true,SourceType.DEFAULT,new Parameter[0]);
                    f.setSignatureSource(SourceType.DEFAULT);
                    metadata(changes,f);
                }
            }
            if(mode.startsWith("wdf-prototypes")) {
                f.setCallingConvention("__stdcall");
                f.setReturnType(UnsignedIntegerDataType.dataType,SourceType.USER_DEFINED);
                f.replaceParameters(Function.FunctionUpdateType.DYNAMIC_STORAGE_ALL_PARAMS,true,SourceType.USER_DEFINED,
                    new ParameterImpl("path",new PointerDataType(UnsignedShortDataType.dataType),currentProgram),
                    new ParameterImpl("capacity",UnsignedIntegerDataType.dataType,currentProgram));
                f.setStackPurgeSize(8);
                Function cookie=getFunctionAt(toAddr("0200de5e"));
                cookie.setName("__security_check_cookie",SourceType.USER_DEFINED);
                cookie.setCallingConvention("__fastcall");
                cookie.setReturnType(VoidDataType.dataType,SourceType.USER_DEFINED);
                cookie.replaceParameters(Function.FunctionUpdateType.DYNAMIC_STORAGE_ALL_PARAMS,true,SourceType.USER_DEFINED,
                    new ParameterImpl("cookie",UnsignedIntegerDataType.dataType,currentProgram));
                cookie.setStackPurgeSize(0);
                if(mode.contains("inline-cookie")) cookie.setInline(true);
                // Do not erase the cookie check with an empty call-fixup.
                Function log=getFunctionAt(toAddr("0200a6bc"));
                log.replaceParameters(Function.FunctionUpdateType.DYNAMIC_STORAGE_ALL_PARAMS,true,SourceType.USER_DEFINED,
                    new ParameterImpl("format",new PointerDataType(UnsignedShortDataType.dataType),currentProgram));
                log.setVarArgs(true);
                if(mode.contains("typed-locals")) {
                    for(Variable v:f.getLocalVariables()) f.removeVariable(v);
                    f.addLocalVariable(new LocalVariableImpl("driverName",new ArrayDataType(UnsignedShortDataType.dataType,260,2),-0x230,currentProgram),SourceType.USER_DEFINED);
                    f.addLocalVariable(new LocalVariableImpl("frameworkName",new ArrayDataType(UnsignedShortDataType.dataType,16,2),-0x28,currentProgram),SourceType.USER_DEFINED);
                    f.addLocalVariable(new LocalVariableImpl("savedCookie",UnsignedIntegerDataType.dataType,-8,currentProgram),SourceType.USER_DEFINED);
                    getFunctionAt(toAddr("0200c285")).setReturnType(UnsignedIntegerDataType.dataType,SourceType.USER_DEFINED);
                }
                metadata(changes,f); metadata(changes,cookie); metadata(changes,log);
            }
            if(mode.startsWith("hpmgc-unlocked")) {
                f.replaceParameters(Function.FunctionUpdateType.CUSTOM_STORAGE,true,SourceType.DEFAULT,new Parameter[0]);
                for(Variable v:f.getLocalVariables()) f.removeVariable(v);
                f.setSignatureSource(SourceType.DEFAULT);
                if(mode.contains("inline")) {
                    for(String a:new String[]{"1004aac0","1004aad5","1004ab05","10045402"}) {
                        getFunctionAt(toAddr(a)).setInline(true); changes.println("Inline actual x87 helper "+a);
                    }
                    f.setReturn(Float10DataType.dataType,new VariableStorage(currentProgram,currentProgram.getRegister("ST0")),SourceType.DEFAULT);
                    f.setSignatureSource(SourceType.DEFAULT);
                }
                if(mode.contains("float")) {
                    f.setReturn(Float10DataType.dataType,new VariableStorage(currentProgram,currentProgram.getRegister("ST0")),SourceType.ANALYSIS);
                    f.setSignatureSource(SourceType.ANALYSIS);
                }
                metadata(changes,f);
            }
            if(mode.startsWith("hpmgc-double") || mode.startsWith("hpmgc-custom")) {
                if(mode.startsWith("hpmgc-custom")) {
                    f.updateFunction("__cdecl",new ReturnParameterImpl(Float10DataType.dataType,currentProgram.getRegister("ST0"),currentProgram),
                        Function.FunctionUpdateType.CUSTOM_STORAGE,true,SourceType.USER_DEFINED,
                        new ParameterImpl("base",DoubleDataType.dataType,4,currentProgram),
                        new ParameterImpl("exponent",DoubleDataType.dataType,12,currentProgram));
                } else {
                    f.setCallingConvention("__cdecl");
                    f.setCustomVariableStorage(false);
                    f.setReturnType(Float10DataType.dataType,SourceType.USER_DEFINED);
                    f.replaceParameters(Function.FunctionUpdateType.DYNAMIC_STORAGE_ALL_PARAMS,true,SourceType.USER_DEFINED,
                        new ParameterImpl("base",DoubleDataType.dataType,currentProgram),
                        new ParameterImpl("exponent",DoubleDataType.dataType,currentProgram));
                }
                if(mode.contains("tails")) {
                    AddressSet extra=new AddressSet(toAddr("1004ab5e"),toAddr("1004ab6a"));
                    extra.add(toAddr("1004aba9"),toAddr("1004ac4b"));
                    ArrayList<Function> owners=new ArrayList<>();
                    FunctionIterator fi=currentProgram.getFunctionManager().getFunctions(true);
                    while(fi.hasNext()) {Function g=fi.next(); if(g!=f && g.getBody().intersects(extra)) owners.add(g);}
                    for(Function g:owners) {
                        changes.println("Move shared-tail ownership from "+g.getEntryPoint()+" old="+g.getBody());
                        AddressSet remaining=new AddressSet(g.getBody()); remaining.delete(extra);
                        if(remaining.contains(g.getEntryPoint())) g.setBody(remaining);
                        else currentProgram.getFunctionManager().removeFunction(g.getEntryPoint());
                    }
                    AddressSet body=new AddressSet(f.getBody()); body.add(extra); f.setBody(body);
                    getInstructionAt(toAddr("100452b0")).setFlowOverride(FlowOverride.NONE);
                    changes.println("Restore actual JMP flow at 100452b0; include shared return/error tails; no byte patch");
                }
                if(mode.contains("inline")) {
                    for(String a:new String[]{"1004aac0","1004aad5","1004ab05","10045402"}) {
                        Function g=getFunctionAt(toAddr(a)); g.setInline(true); changes.println("Inline actual x87 helper "+a);
                    }
                }
                metadata(changes,f);
            }
        }
        if(mode.contains("diagnostic")) {
            java.lang.reflect.Field exe=DecompileProcessFactory.class.getDeclaredField("exepath");
            exe.setAccessible(true);
            exe.set(null,out.getParent().resolve("diagnostic/decompile-diagnostic").toString());
        }
        DecompInterface dec=new DecompInterface();
        DecompileOptions options=(mode.contains("no-types") || mode.contains("lean") || mode.contains("proto-b-only")) ? new NoTypeRecoveryOptions(mode) : new DecompileOptions();
        if(mode.contains("no-predicate")) options.setPredicate(false);
        if(mode.contains("no-unreachable")) options.setEliminateUnreachable(false);
        if(mode.contains("no-double")) options.setSimplifyDoublePrecision(false);
        if(mode.contains("large-payload")) options.setMaxPayloadMBytes(256);
        dec.setOptions(options);
        if(mode.contains("normalize")) dec.setSimplificationStyle("normalize");
        dec.toggleCCode(true); dec.toggleSyntaxTree(!mode.contains("no-tree"));
        if(!dec.openProgram(currentProgram)) throw new IOException(dec.getLastMessage());
        if(f.getBody().getNumAddresses()<1000 || mode.contains("debug")) dec.enableDebug(out.resolve("decompiler-input.xml").toFile());
        long start=System.nanoTime();
        DecompileResults r=dec.decompileFunction(f,timeout,monitor);
        try(PrintWriter w=writer(out.resolve("result.txt")); PrintWriter c=writer(out.resolve("pseudocode.c"))) {
            w.println("completed="+r.decompileCompleted());
            w.println("has_c="+(r.getDecompiledFunction()!=null));
            w.println("c_chars="+(r.getDecompiledFunction()==null ? 0 : r.getDecompiledFunction().getC().length()));
            w.println("style="+dec.getSimplificationStyle());
            w.println("timeout="+r.isTimedOut());
            w.println("seconds="+((System.nanoTime()-start)/1e9));
            w.println("error="+r.getErrorMessage());
            c.println("/* Focused static output; not original source. Mode: "+mode+" */");
            if(r.decompileCompleted() && r.getDecompiledFunction()!=null) c.println(r.getDecompiledFunction().getC());
            else c.println("/* FAILED: "+r.getErrorMessage()+" */");
        } finally { dec.dispose(); }
        println("RECOVERY_RESULT "+f.getEntryPoint()+" "+r.decompileCompleted()+" "+r.getErrorMessage());
    }
}
