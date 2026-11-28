#!/usr/bin/env python3
"""Pinned Linux source evidence only, not runtime proof or a release oracle."""
import base64
import hashlib
import json
from pathlib import Path
from inspect_usbmon_reader import inspect as previous
ROOT=Path(__file__).resolve().parents[1]
REF=ROOT/'analysis/reference-source/linux-6.1-monitor-lifetime'


def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def inspect():
    old=previous(); path=REF/'manifest.json'; manifest=json.loads(path.read_text())
    assert manifest['commit']==old['reference_commit']
    for name,h in manifest['sha256'].items(): assert digest(ROOT/name)==h,name
    for name in ('mon_main.c','usb_mon.h','file_table.c','mmap.c'):
        info=json.loads((REF/(name+'.response.json')).read_text()); data=(REF/name).read_bytes()
        assert len(data)==info['size'] and data==base64.b64decode(info['content'].replace('\n',''),validate=True)
        assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==info['sha']
    checks={}
    def check(label,path,start,end,needles):
        text=path.read_text(); a=text.index(start); b=text.index(end,a+len(start)); body=text[a:b]
        entries=[]; positions=[]
        for needle in needles:
            assert needle in body,(label,needle); position=a+body.index(needle); positions.append(position)
            entries.append({'path':str(path.relative_to(ROOT)),'line':text[:position].count('\n')+1,'text':needle})
        assert positions==sorted(positions),label
        checks[label]=entries
    main=REF/'mon_main.c'; binary=ROOT/'analysis/reference-source/linux-6.1-usbmon/mon_bin.c'
    check('unlink-serialized-by-same-bus-lock',main,'void mon_reader_del(','static void mon_bus_submit(',
          ['spin_lock_irqsave(&mbus->lock, flags);','list_del(&r->r_link);','spin_unlock_irqrestore(&mbus->lock, flags);'])
    for function,next_function,callback in [('mon_bus_submit','mon_submit','rnf_submit'),('mon_bus_submit_error','mon_submit_error','rnf_error'),('mon_bus_complete','mon_complete','rnf_complete')]:
        check(function+'-callback-under-lock',main,'static void '+function+'(','static void '+next_function+'(',
              ['spin_lock_irqsave(&mbus->lock, flags);','r->'+callback+'(','spin_unlock_irqrestore(&mbus->lock, flags);'])
    check('release-unlinks-before-free',binary,'static int mon_bin_release(','static ssize_t mon_bin_read(',
          ['mon_reader_del(mbus, &rp->r);','mon_free_buff(rp->b_vec, rp->b_size/CHUNK_SIZE);','kfree(rp);'])
    check('vma-close-only-decrements-mapping-count',binary,'static void mon_bin_vma_close(','static vm_fault_t mon_bin_vma_fault(',['rp->mmap_active--;'])
    source=(REF/'mmap.c').read_text(); assert 'vma->vm_file = get_file(file);' in source
    checks['mapping-holds-file-reference']={'path':str((REF/'mmap.c').relative_to(ROOT)),
        'line':source[:source.index('vma->vm_file = get_file(file);')].count('\n')+1,'text':'vma->vm_file = get_file(file);'}
    check('vma-close-then-fput',REF/'mmap.c','static void remove_vma(','static int check_brk_limits(',
          ['vma->vm_ops->close(vma);','fput(vma->vm_file);'])
    check('last-fput-may-be-deferred',REF/'file_table.c','void fput(struct file *file)','void __fput_sync(',
          ['atomic_long_dec_and_test(&file->f_count)','task_work_add(task, &file->f_rcuhead, TWA_RESUME)',
           'llist_add(&file->f_llist, &delayed_fput_list)','schedule_delayed_work(&delayed_fput_work, 1);'])
    check('release-callback-in-final-fput',REF/'file_table.c','static void __fput(struct file *file)','static LLIST_HEAD(',
          ['if (file->f_op->release)','file->f_op->release(inode, file);'])
    refs={**old['reference_hashes'],**manifest['sha256'],str(path.relative_to(ROOT)):digest(path)}
    return {'checks':checks,'reference_hashes':refs,'reference_commit':old['reference_commit'],
            'installed_kernel_verified':False,'linux_code_executed':False,'kernel_release_receipt_available_to_user':False,
            'decision':'Supervisor never maps source; only bounded copies cross IPC. Child exit is not a kernel usbmon/USB completion proof.'}


if __name__=='__main__': print(json.dumps(inspect(),indent=2))
