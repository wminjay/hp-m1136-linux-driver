# SPDX-License-Identifier: GPL-2.0-or-later
# Test-only caller protection for the acquired GC64's clobbered RBX.
# ref_call(fn, a1, a2, a3, a4); Windows x64 ABI, fifth arg on stack.
.text
.def ref_call; .scl 2; .type 32; .endef
.globl ref_call
.p2align 4
.seh_proc ref_call
ref_call:
    pushq %rbx
    .seh_pushreg %rbx
    subq $32, %rsp
    .seh_stackalloc 32
    .seh_endprologue
    movq %rcx, %rax
    movq %rdx, %rcx
    movq %r8, %rdx
    movq %r9, %r8
    movq 80(%rsp), %r9
    movabsq $0x1136133611361336, %rbx
    callq *%rax
    movq %rbx, ref_rbx_after(%rip)
    addq $32, %rsp
    popq %rbx
    retq
.seh_endproc
