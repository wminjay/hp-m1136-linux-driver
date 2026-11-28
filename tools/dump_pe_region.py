#!/usr/bin/env python3
"""Static Capstone PE-region disassembly. Never executes the binary."""
import argparse
import capstone
import pefile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file')
    parser.add_argument('address', type=lambda x: int(x, 16))
    parser.add_argument('size', type=lambda x: int(x, 0))
    args = parser.parse_args()
    pe = pefile.PE(args.file)
    base = pe.OPTIONAL_HEADER.ImageBase
    data = pe.get_data(args.address-base, args.size)
    mode = capstone.CS_MODE_64 if pe.FILE_HEADER.Machine == 0x8664 else capstone.CS_MODE_32
    decoder = capstone.Cs(capstone.CS_ARCH_X86, mode)
    decoder.skipdata = True
    for ins in decoder.disasm(data, args.address):
        print(f'{ins.address:08x}\t{ins.bytes.hex()}\t{ins.mnemonic}\t{ins.op_str}')


if __name__ == '__main__':
    main()
