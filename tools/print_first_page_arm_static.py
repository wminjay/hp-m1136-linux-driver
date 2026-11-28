"""Static DATA checks for a relocatable ARM first-page backend, never run it."""
import re

USB = frozenset('libusb_'+n for n in ('get_version init exit get_device_list free_device_list get_bus_number '
    'get_device_address get_port_numbers get_device_descriptor get_active_config_descriptor '
    'free_config_descriptor open close set_auto_detach_kernel_driver kernel_driver_active '
    'claim_interface release_interface get_configuration control_transfer bulk_transfer').split())
CORE={'pfp_first_page_transaction','pfp_check_handoff','pfp_check_inputs','pu_send_checked','puj_create','puj_record','puj_finish','puj_close'}
GATE='pfp_require_first_page_admission'
LIBS={'libusb-1.0.so.0','libc.so.6','ld-linux-armhf.so.3','libarmmem-v6l.so','libudev.so.1','libpthread.so.0',
      'libgcc_s.so.1','libcap.so.2','libdl.so.2','librt.so.1','libm.so.6','libatomic.so.1'}

def need(ok,msg):
    if not ok: raise ValueError(msg)

def object_facts(header, attributes, symbols):
    need(re.search(r'^\s*Type:\s+REL\b',header,re.M) and re.search(r'^\s*Machine:\s+ARM$',header,re.M) and
         'ELF32' in header and 'little endian' in header and 'Version5 EABI' in header and
         re.search(r'Tag_CPU_arch:\s+v6$',attributes,re.M) and
         re.search(r'Tag_ABI_VFP_args:\s+VFP registers$',attributes,re.M),'not expected ARMv6 hard-float REL')
    defined=set(); imported=set(); strong=set()
    for line in symbols.splitlines():
        m=re.fullmatch(r'(?:[a-fA-F0-9]+|\s+)\s+([A-Za-z])\s+(\S+)',line); need(m,'unknown nm row')
        kind,name=m.groups()
        if kind=='U': imported.add(name)
        else:
            defined.add(name)
            if kind=='T':strong.add(name)
    need(CORE<=strong and GATE in imported and GATE not in defined and 'main' not in defined and
         not any(n.startswith(('pu_fake','pu_test_','libusb_')) for n in defined) and
         {n for n in imported if n.startswith('libusb_')}==USB,'wrong linkage boundary')
    return dict(elf_kind='ET_REL',real_core_defined=True,missing_gate=GATE,usb_imports=sorted(USB),product_executions=0)

def needed_edges(text):
    need(text.startswith('\nDynamic section at offset ') and len(text)<32768 and '(NULL)' in text,'no bounded dynamic section')
    need(not re.search(r'\((?:RPATH|RUNPATH|FILTER|AUXILIARY|AUDIT|DEPAUDIT|TEXTREL)\)',text),'unsupported loader modifier')
    edges=[]
    for line in text.splitlines():
        if '(NEEDED)' not in line:continue
        m=re.fullmatch(r'\s*0x[0-9a-fA-F]+\s+\(NEEDED\)\s+Shared library: \[([a-zA-Z0-9_.-]+)\]',line)
        need(m and m[1] in LIBS and m[1] not in edges,'unreviewed/duplicate dependency');edges.append(m[1])
    return edges
