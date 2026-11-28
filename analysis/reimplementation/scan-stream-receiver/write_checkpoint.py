"""Verify current raw stream artifacts and retain complete-driver requirements."""
from pathlib import Path
import hashlib,json,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    assert not (HERE/'evidence-pins.json').exists(),'sealed evidence is immutable'
    baseline=read(HERE/'baseline.json');assert len(baseline['sources'])==751
    for name,count in (('final-targeted',11),('bound-first',12)):
        raw=(HERE/(name+'.stderr')).read_bytes();assert ('Ran '+str(count)+' tests').encode() in raw and b'\nOK\n' in raw and not (HERE/(name+'.stdout')).read_bytes()
    windows=read(HERE/'windows-checkpoint.json');assert windows['PE_files']==18
    for row in read(HERE/'windows-results.json'):
        folder=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(folder/'build-result.json');assert all(not c['returncode'] for c in built['commands'])
        for n,v in built['sources'].items():
            p=ROOT/n
            if not p.is_file():p=ROOT/'driver_reimplementation/native'/n
            assert pin(p.read_bytes())['sha256']==v,n
        for n,v in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:v[k] for k in ('bytes','sha256')}
    pe_path=sorted(HERE.glob('PE-*/result.json'))[-1];pe=read(pe_path);assert pe['calls']==1418 and len(pe['rows'])==4
    assert sum(len(r['flows']) for r in pe['rows'])==46 and sum(r['injected_counter_crosses_4GiB'] for r in pe['rows'])==2
    for n,v in pe['source_pins'].items():assert pin((ROOT/n).read_bytes())['sha256']==v,n
    for r in pe['rows']:assert r['full_width_context_and_storage_pointers'] and r['stack_nonvolatile_integer_XMM_FP_and_buffer_guards'] and not r['OS_imports_executed']
    pi_rows=[]
    for p in HERE.glob('pi-*/result.json'):
        r=read(p);ssh=read(p.parent/'ssh-result.json');assert r['result']=='PASS-ARMv6-raw-stream-receiver-and-bound-frame-boundaries' and ssh['ssh_wait']==0 and not (p.parent/'ssh.stderr').read_bytes()
        assert len(r['commands'])==94 and len(r['artifacts'])==4 and all(not c['wait'] and not c['stderr']['bytes'] for c in r['commands'])
        for n,v in r['source_pins'].items():
            assert pin((p.parent/'sources'/n).read_bytes())['sha256']==v,n
            if n.startswith(('driver_reimplementation/','test_')):assert pin((ROOT/n).read_bytes())['sha256']==v,n
        for n,v in r['artifacts'].items():assert pin((p.parent/'binaries'/n).read_bytes())==v,n
        pi_rows.append(dict(path=str(p.relative_to(HERE)),commands=94,ELFs=4,seconds=ssh['seconds'],ssh_wait=0,bound_cases=r['bound_cases']))
    delivery=read(HERE/'source-rebuild-result.json');assert (delivery['files'],delivery['isolated_tests'])==(313,135)
    assert pin((ROOT/delivery['path']).read_bytes())==delivery['archive'] and len(delivery['builds'])==16 and sum(len(r['artifacts']) for r in delivery['builds'])==18 and all(r['PE_byte_identical'] for r in delivery['builds'])
    log=(HERE/'source-tests.stderr').read_bytes();assert b'Ran 135 tests' in log and b'\nOK\n' in log
    with zipfile.ZipFile(ROOT/delivery['path']) as z:
        pins=json.loads(z.read('SOURCE-PINS.json'));assert len(pins)==312 and len(z.namelist())==313
        for n,v in pins.items():
            assert pin(z.read(n))==v==pin((HERE/'source-only-rebuild'/n).read_bytes()),n
            if n not in ('COPYING','BUILD.md','README.md'):assert pin((ROOT/n).read_bytes())==v,n
    import sys
    sys.path.insert(0,str(ROOT));from test_capture_win32 import CASES,UI_CASES
    assert (len(CASES),len(UI_CASES))==(2450,974)
    result=dict(result='PASS-current-raw-stream-components' if pi_rows else 'PROGRESS-current-raw-stream-Pi-running',previous_goal_turn_classification='progress',current_goal_turn_classification='progress',native_stream_flows_per_optimization=216,failure_counter_empty_groups_per_optimization=15,original_reference_rows_per_optimization=36,original_unique_page_sheet_sequences=18,host_targeted_methods=11,host_bound_methods=12,bound_cases_per_build=2450,UI_cases=974,new_bound_cases=3,Windows_builds=16,Windows_PE_files=18,Windows_changed_PE_files=len(windows['changed']),PE_calls=1418,PE_flows=46,PE_result=str(pe_path.relative_to(HERE)),Pi=pi_rows,source_archive=dict(path=delivery['path'],**delivery['archive'],entries=313,isolated_methods=135,byte_identical_PE_rebuilds=18),raw_completed_page_delivery_before_EndJob_implemented=True,raw_page_sheet_and_NewPage_loops_implemented=True,receiver_failure_and_page_limit_cancel_and_release_before_terminal_result=True,unsettled_timeout_facts_retained=True,callback_active_mutator_reentry_rejected=True,bound_capture_retains_unconsumed_USB_frame_tail=True,bound_physical_capture_uses_single_retained_page=True,TWAIN_live_multi_image_publication_connected=False,original_full_SDK_callback_ABI=False,Windows_execution=False,USB_opened=False,scanner_START=False,VM_mutations=False,driver_complete=False)
    (HERE/'checkpoint.json').write_text(json.dumps(result,indent=2)+'\n')
    old=read(HERE.parent/'scan-pending-transfers/remaining-gates.json');old['raw_stream_page_delivery_implemented']=True;old['status']='OPEN-whole-driver-and-live-TWAIN-page-publication'
    old['remaining'][0]['detail']='Raw parser now supports page/sheet loops, opcode24 and implicit NewPage, with borrowed complete-page callbacks before EndJob, explicit budgets and cooperative receiver/page-limit cancellation. The actual bound adapter uses the new parser and preserves frame tails, but still calls the single-retained-page entry. Per-page independent transformed leases, a synchronized worker-to-application ready-page channel, publication while worker remains active and full multi-image UI/per-image editing are still unconnected. No ADF hardware capability is added.'
    old['remaining'].insert(1,dict(task='Finish raw receiver errors, resource limits and SDK compatibility',detail='The36 normal original loop references use memory transport, receiver callback and WinSock byte-swap fixtures. The independent receiver has borrowed-view/cancel/error semantics distinct from the original SDK callbacks, whose return values were ignored in these references. Strict malformed-event rejection, configured empty-page behavior, formats beyond Gray6/BRG10, original buffer allocation/callback ABI and dynamic limits remain open. The injected4GiB counter tests do not represent transferring4GiB to a device.'))
    (HERE/'remaining-gates.json').write_text(json.dumps(old,indent=2)+'\n')
    pi_text=('Pi当前源码已通过94命令/4个ARMv6 ELF：O0/O2各216流、15异常/空输入/计数组、36原参考，旧12组及15绑定场景（含3个新边界）。' if pi_rows else 'Pi当前源码的单个顺序作业仍在运行，尚未计为通过。')
    report=f'''# 扫描流整页接收：阶段结果

整个驱动仍未完成。当前原生接收器已支持原正常页/纸循环及整页交付；TWAIN实体采集仍保留单页，工作线程活跃时的多页发布尚未接线。

## 当前行为

`ac_begin_stream`接收有明确页数/帧数/64位总回复字节预算的接收端。9/10/11/5/14/13/24/12采用原解析状态0..8，EndSheet之后还触发隐式NewPage。完整页在EndJob之前同步交付，包含原带填充/平面字节和紧排Gray8/RGB24、DPI及页/纸索引；下一StartPage复用缓冲，接收方在回调内复制保留结果。已完成与已接受页分别计数。

接收方取消/失败或页数上限会请求CANCEL，并在已知CANCEL/ABORT与RELEASE后返回终态。通信/超时仍保留未结算的所有权事实。活动回调内feed/write/tick/cancel/transport等重入被拒绝。私有状态的wire_bytes改为64位。默认入口保留单页及原64MiB/10000帧预算，不会把额外页覆盖到已有结果。

实际绑定采集器已采用新状态机并保留同一次USB读取的未消费尾部：发送取消/释放后继续喂入，再开始下一次读取。新增0x18、合并读取及单页容量超限三个绑定场景；超限作业经确认取消/释放后归还缓冲及模块，不再直接因读取含尾部而隔离未知所有权。

## 验证

- 对照此前原驱动完整扫描循环的36份参考（18种页/纸/显式NewPage序列，原回调返回0/1），比较事件顺序与灰度页数据。原参考的transport、receiver及WinSock字节序为替身，未执行SDK位图或设备；私有新接收端的取消/错误返回语义与原SDK回调不同。
- 本机相关11方法、绑定12方法通过；新核心每优化216组分块/布局/多页/多纸/延迟START ACK流及15组取消、交付失败、额度、超时、空输入、计数边界通过。当前源码包又以135个隔离方法测试当前文件。绑定每构建2450个合成场景；974个UI流程保留。
- Windows16构建/18 PE通过，{len(windows['changed'])}个产物相对上一阶段变化；当前x86/x64私有和实际绑定raw核心合计1418次调用、46条流程通过。完整指针宽度、回调参数、栈/非易失寄存器/FP及缓冲保护均检查，含两架构注入的跨4GiB计数边界。没有物理4GiB传输、OS导入或原生Windows执行。
- {pi_text}
- 阶段源码包313项，18份PE源码重建逐字节相同，135隔离方法通过；归档SHA256为`{delivery['archive']['sha256']}`，大小{delivery['archive']['bytes']}字节。包含必要的独立Python参考模型及合成原参考，不包含原商业驱动。

## 后续与范围

下一步要把整页接收接到独立像素/色表lease、工作线程到应用线程的同步发布队列、活动页ENDXFER和EndJob标志；当前有限批次只能在worker结束后发布，实体适配器没有注册流式page回调。完整多图导航/每图编辑、Native/FILE异常出队时机、216项原入口异常状态、原动态分配器/SDK ABI、完整原错误恢复和资源限制继续开放。

M1136硬件没有因此新增ADF能力。真实Windows/DSM/GDI、非敏感实扫、打印纸面与剩余模式、WIA/内核、安装卸载/回滚及GOAL.md全范围仍开放；当前源码包是阶段交付。扫描床内容及原暂停VM边界不变。

运行方法见BUILD.md。checkpoint.json记录当前事实，remaining-gates.json保留完整范围；封存以evidence-pins.json为准。
'''
    (HERE/'REPORT.md').write_text(report)
    goal=ROOT/'GOAL.md';raw=goal.read_text();marker='**2026-11-28 扫描流整页接收：**'
    if marker not in raw:
        title,rest=raw.split('\n',1);goal.write_text(title+'\n\n'+marker+' [原页/纸循环、NewPage及整页交付](analysis/reimplementation/scan-stream-receiver/REPORT.md)已实现，绑定采集器保留命令之间的帧尾；当前原参考、本机、双架构、Pi与源码隔离状态见报告。实体TWAIN仍单页，活跃发布通道、独立每页lease、多图UI/编辑及整个驱动继续开放。\n'+rest)
    names=set(baseline['sources'])|{'test_scanner_stream.c','test_scanner_stream.py'};current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(names)};assert len(current)==753
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    for n,v in current.items():
        if baseline['sources'].get(n)==v:continue
        p=HERE/'tested-revision'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/n).read_bytes())
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
