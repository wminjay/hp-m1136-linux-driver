#!/bin/bash
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
GHIDRA="$ROOT/toolchain/ghidra_12.2_PUBLIC"
cd "$GHIDRA/Ghidra/Features/Decompiler/src/decompile/cpp"
/usr/bin/make -j2 ghidra_opt 'CXX=/usr/bin/clang++ -std=c++11' 'ARCH_TYPE=-arch arm64' 'ADDITIONAL_FLAGS=' OSDIR=mac_arm_64
mkdir -p "$GHIDRA/Ghidra/Features/Decompiler/os/mac_arm_64"
cp ghidra_opt "$GHIDRA/Ghidra/Features/Decompiler/os/mac_arm_64/decompile"
file "$GHIDRA/Ghidra/Features/Decompiler/os/mac_arm_64/decompile"
