/* SPDX-License-Identifier: GPL-2.0-or-later. No real handles. */
#define main old_transport_fixture
#include "test_scanner_win32.c"
#undef main
int main(void) {
    assert(old_transport_fixture()==0);unsigned groups=0;struct sw_context *s=NULL;struct sw_result r;unsigned char bytes[16]={0};
    fresh();assert(sw_borrow(NULL,(void *)30,&s,&r)==SW_BADARG && !s && !f.allocated);
    assert(sw_borrow((void *)20,(void *)(intptr_t)-1,&s,&r)==SW_BADARG && !s);
    assert(sw_borrow((void *)20,(void *)20,&s,&r)==SW_BADARG && !s);
    f.alloc_ok=0;assert(sw_borrow((void *)20,(void *)30,&s,&r)==SW_FAILED && !s && !f.closed && !f.open_calls);groups++;
    fresh();assert(sw_borrow((void *)20,(void *)30,&s,&r)==SW_OK && s && !f.open_calls && !f.closed);
    assert(sw_borrow((void *)20,(void *)30,&s,&r)==SW_BADARG && f.allocated==1);
    assert(sw_start(s,SW_WRITE,bytes,sizeof(bytes),&r)==SW_PENDING);assert(sw_close(&s,&r)==SW_BUSY && !f.closed);
    success(sizeof(bytes));assert(sw_poll(s,0,&r)==SW_OK && sw_acknowledge(s)==SW_OK);
    assert(sw_close(&s,&r)==SW_OK && !s && !f.closed && f.allocated==f.freed);groups++;
    fresh();assert(sw_borrow((void *)20,(void *)30,&s,&r)==SW_OK);f.heap_free_ok=0;
    assert(sw_close(&s,&r)==SW_FAILED && s && !f.closed && !f.freed);
    f.heap_free_ok=1;assert(sw_close(&s,&r)==SW_TAINTED && !f.closed && !f.freed);
    free(f.allocation);f.allocation=NULL;s=NULL;groups++;
    assert(groups==3);printf("3 borrowed scanner transport groups passed; synthetic API only\n");return 0;
}
