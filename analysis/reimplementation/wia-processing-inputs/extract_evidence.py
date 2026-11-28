"""Read acquired binaries/INF as data; preserve the processing-layer evidence."""
from pathlib import Path
import hashlib
import json
import capstone
import pefile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    prior = json.loads((HERE.parent/'wia-output/original-contract.json').read_text())
    copies = []
    regions = [('x86', 0x6ea6, 0x6f18, 'esp', [0x80, 0x90, 0xa0, 0xb0, 0xc0, 0xd0, 0xe0], [0xf0, 0x100]),
               ('x64', 0x8645, 0x86ba, 'rsp', [0x108, 0x120, 0x138, 0x150, 0x168, 0x180, 0x198], [0x1b0, 0x1c8])]
    for arch, left, right, stack, expected, unused in regions:
        original = prior['originals'][arch]
        data = (ROOT/original['path']).read_bytes()
        assert sha(data) == original['sha256']
        pe = pefile.PE(data=data)
        function = original['functions'][0]
        start, size = int(function['rva'], 16), function['bytes']
        code = pe.get_data(start, size)
        assert sha(code) == function['code_sha256']
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64 if arch == 'x64' else capstone.CS_MODE_32)
        md.detail = True
        instructions, reads = [], []
        for ins in md.disasm(code, pe.OPTIONAL_HEADER.ImageBase+start):
            rva = ins.address-pe.OPTIONAL_HEADER.ImageBase
            if not left <= rva < right:
                continue
            instructions.append(dict(rva=hex(rva), bytes=ins.bytes.hex(), mnemonic=ins.mnemonic, operands=ins.op_str))
            if ins.mnemonic == 'mov' and len(ins.operands) == 2 and ins.operands[1].type == capstone.x86.X86_OP_MEM:
                mem = ins.operands[1].mem
                if ins.reg_name(mem.base) == stack:
                    reads.append(mem.disp)
        variants = [n for n in reads if expected[0] <= n <= unused[-1]]
        assert sorted(variants) == expected
        copies.append(dict(arch=arch, path=original['path'], sha256=sha(data), acquire_rva=hex(start),
                           acquire_bytes=size, acquire_code_sha256=sha(code), copy_region=[hex(left), hex(right)],
                           copied_variant_indices=list(range(7)), copied_value_offsets=[hex(n) for n in sorted(variants)],
                           other_stack_reads=[hex(n) for n in reads if n not in variants],
                           brightness_contrast_value_offsets=[hex(n) for n in unused],
                           copy_instructions=instructions, original_executed=False))
    (HERE/'original-copy-evidence.json').write_text(json.dumps(copies, indent=2)+'\n')
    path = ROOT/'extracted/catalog/HP1210FS.INF'
    data = path.read_bytes()
    assert sha(data) == '9cf3cb0f14101cbd70ac74cb4bc64ccc44d7bcb52937f5df4e3e1f5e8c390e2d'
    sections = {}
    section = ''
    for number, line in enumerate(data.decode('cp1252').splitlines(), 1):
        if line.startswith('[') and line.endswith(']'):
            section = line[1:-1]
        if section in ('M1130_WIA2.DeviceData', 'M1130_WIA2.AddReg', 'M1130_WIA2.CopyFiles',
                       'M1130Install_XP2', 'M1130Install_amd642') and line.strip():
            sections.setdefault(section, []).append(dict(line=number, text=line.strip()))
    reg = '\n'.join(r['text'] for r in sections['M1130_WIA2.AddReg'])
    assert '{73611158-2EB8-42cc-9F6D-32E27F15F5C9}' in reg
    assert '{4BA9AC30-F4D7-43bb-B9D2-AA3BD8588135}\\shellex\\ImageProcessingFilter\\{AE169625-6478-4a84-A425-71521609EC5B}' in reg
    assert '%11%\\HPImgFlt.dll' in reg
    registration = dict(path=str(path.relative_to(ROOT)), sha256=sha(data), encoding='cp1252', sections=sections,
                        minidriver_clsid='73611158-2eb8-42cc-9f6d-32e27f15f5c9',
                        ui_clsid='4ba9ac30-f4d7-43bb-b9d2-aa3bd8588135',
                        filter_clsid='ae169625-6478-4a84-a425-71521609ec5b', filter_dll='HPImgFlt.dll',
                        registration_executed=False)
    (HERE/'filter-registration.json').write_text(json.dumps(registration, indent=2)+'\n')
    # These remain unsupported in the original too; do not invent behavior.
    pe = pefile.PE(str(ROOT/prior['originals']['x86']['path']))
    methods = []
    for rva, names, pop in [(0x58d0, ['IStiUSD::Escape'], 28),
                            (0x7d50, ['IStiUSD::RawReadData', 'IStiUSD::RawWriteData', 'IStiUSD::RawReadCommand',
                                      'IStiUSD::RawWriteCommand', 'IWiaMiniDrv::drvAnalyzeItem'], 16),
                            (0x5900, ['IStiUSD::SetNotificationHandle', 'IStiUSD::GetNotificationData'], 8),
                            (0x7d60, ['IWiaMiniDrv::drvGetDeviceErrorStr'], 20)]:
        raw = pe.get_data(rva, 8)
        assert raw == b'\xb8\x01\x40\x00\x80\xc2'+pop.to_bytes(2, 'little')
        methods.append(dict(arch='x86', rva=hex(rva), bytes=raw.hex(), methods=names, result='E_NOTIMPL'))
    (HERE/'original-unsupported-methods.json').write_text(json.dumps(methods, indent=2)+'\n')
    print(json.dumps(dict(originals=len(copies), copied_values_per_arch=7,
                          separate_filter_registered=True, unsupported_method_groups=len(methods), original_executions=0)))


if __name__ == '__main__':
    main()
