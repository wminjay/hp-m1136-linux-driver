/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_reply.h"
static int done(struct lmp_state *s,int result) {s->busy=0;return result;}
int LM_CALL lmp_run(struct lmp_state *s,const struct lmp_input *io,uint32_t seconds,uint32_t poll,uint32_t *error) {
    if(!error||!s||s->magic!=LMP_MAGIC||s->busy||s->blocked||!io||!io->read||!io->error||!io->tick||!io->sleep||!io->stopping)return 0;
    *error=0;s->run_reason=0;s->busy=1;if(!poll)poll=50;uint32_t timeout=0;
    for(;;) {
        uint32_t start=io->tick(io->context),count=0;
        for(;;) {
            if(io->stopping(io->context)) {s->run_reason=LMP_STOP_REQUESTED;return done(s,1);}
            uint32_t before=io->tick(io->context);int ok=io->read(io->context,s->raw,LMP_CAPACITY-1,&count);
            if(!ok&&io->error(io->context)==995) {ok=1;count=0;}
            if(!ok) {s->run_reason=LMP_READ_FAILURE;goto failed;}
            uint32_t after=io->tick(io->context);
            if(count>LMP_CAPACITY-1) {s->blocked=1;s->run_reason=LMP_OVERCOUNT;s->last_error=*error=1117;return done(s,0);}
            if(count)break;
            if(timeout&&io->tick(io->context)-start>timeout) {s->run_reason=LMP_READ_TIMEOUT;goto failed;}
            if(after<before+poll)io->sleep(io->context,poll+(before-after));
        }
        if(!lmp_batch_locked(s,s->raw,count)) {s->run_reason=LMP_CALLBACK_FAILURE;s->last_error=*error=io->error(io->context);return done(s,0);}
        if(s->exit_requested) {s->run_reason=LMP_MESSAGE_EXIT;return done(s,1);}
        timeout=seconds*1000u;
    }
failed:
    s->last_error=*error=io->error(io->context);int result=s->effects.events(s->effects.context,LMP_DONE|LMP_SYNC);if(result<0)s->blocked=1;else if(!result)s->ordinary_failures++;return done(s,0);
}
