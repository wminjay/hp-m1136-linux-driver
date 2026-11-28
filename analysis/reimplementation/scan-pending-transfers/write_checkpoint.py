"""Record verified current facts while keeping whole-driver gates open."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    assert not (HERE/'evidence-pins.json').exists(),'sealed evidence is immutable'
    baseline=read(HERE/'baseline.json');assert len(baseline['sources'])==749
    original=read(HERE/'original-reference.json');entry=read(HERE/'original-entry-observation.json')
    assert (original['consumer_cases'],original['GET_cases'],entry['cases'])==(288,144,216)
    for name,count in (('final-targeted',12),('final-bound',12)):
        raw=(HERE/(name+'.stderr')).read_bytes();assert ('Ran '+str(count)+' tests').encode() in raw and b'\nOK\n' in raw
        assert not (HERE/(name+'.stdout')).read_bytes()
    windows=read(HERE/'windows-checkpoint.json');assert windows['PE_files']==18
    for row in read(HERE/'windows-results.json'):
        folder=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(folder/'build-result.json')
        assert all(not c['returncode'] for c in built['commands'])
        for n,v in built['sources'].items():
            p=ROOT/n
            if not p.is_file():p=ROOT/'driver_reimplementation/native'/n
            assert pin(p.read_bytes())['sha256']==v,n
        for n,v in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:v[k] for k in ('bytes','sha256')}
    pe_path=sorted(HERE.glob('PE-*/result.json'))[-1];pe=read(pe_path);assert pe['calls']==1266 and len(pe['rows'])==4
    for n,v in pe['source_pins'].items():assert pin((ROOT/n).read_bytes())['sha256']==v,n
    final_pi=[]
    for p in HERE.glob('pi-final-*/result.json'):
        result=read(p);assert result['result']=='PASS-current-ARMv6-pending-preview-flag-and-worker-lifecycle'
        ssh=read(p.parent/'ssh-result.json');assert ssh['ssh_wait']==0 and not (p.parent/'ssh.stderr').read_bytes()
        assert len(result['artifacts'])==6 and all(not c['wait'] and not c['stderr']['bytes'] for c in result['commands'])
        for n,v in result['source_pins'].items():
            assert pin((p.parent/'sources'/n).read_bytes())['sha256']==v,n
            if n.startswith(('driver_reimplementation/','test_')):assert pin((ROOT/n).read_bytes())['sha256']==v,n
        for n,v in result['artifacts'].items():assert pin((p.parent/'binaries'/n).read_bytes())==v,n
        final_pi.append(dict(path=str(p.relative_to(HERE)),commands=len(result['commands']),ELFs=6,ssh_wait=0,seconds=ssh['seconds'],settings_cases=result['settings_cases_per_optimization'],async_cases=result['async_cases']))
    progress=read(HERE/'pi-progress-all.json') if (HERE/'pi-progress-all.json').exists() else []
    terminal=read(HERE/'terminal-Pi-observation.json') if (HERE/'terminal-Pi-observation.json').exists() else None
    if terminal:assert len(terminal['jobs'])==3 and all(not j['own_live_processes'] for j in terminal['jobs'])
    stream=read(HERE/'original-scan-stream.json');assert stream['cases']==36 and stream['WinSock_byte_swaps_are_fixtures']
    delivery=None
    if (HERE/'source-rebuild-result.json').exists():
        delivery=read(HERE/'source-rebuild-result.json');assert (delivery['files'],delivery['isolated_tests'])==(299,128)
        assert pin((ROOT/delivery['path']).read_bytes())==delivery['archive']
        assert len(delivery['builds'])==16 and sum(len(r['artifacts']) for r in delivery['builds'])==18 and all(r['PE_byte_identical'] for r in delivery['builds'])
        log=(HERE/'source-tests.stderr').read_bytes();assert b'Ran 128 tests' in log and b'\nOK\n' in log
    result=dict(result='PASS-current-finite-pending-queue-components' if final_pi else 'PROGRESS-current-finite-pending-queue-Pi-running',previous_goal_turn_classification='progress',current_goal_turn_classification='progress',original_consumers=288,original_GET=144,original_export_dispatch=216,original_scan_loop_references_for_next_integration=36,native_original_comparisons_per_optimization=42,pending_transfer_flows_per_optimization=96,additional_pending_cases_per_optimization=12,current_host_methods=24,prior_pre_preview_flag_host_methods=84,Windows_PE_files=18,Windows_cross_builds=16,Windows_changed_PE_files=len(windows['changed']),current_PE_wrapper_calls=1266,current_PE_result=str(pe_path.relative_to(HERE)),current_Pi=final_pi,Pi_terminal_observation=terminal,Pi_last_authoritative_progress=progress,finite_provider_owned_storage_and_per_page_palette_implemented=True,ENDXFER_preserves_remaining_finite_pages=True,EOJ_preserved=True,Preview_to_Accept_unknown_count_preserved=True,queued_pixel_output_alias_rejected=True,release_failure_quarantined_without_retry=True,live_receiver_and_original_exception_state_contract_complete=False,current_source_archive_rebuilt=bool(delivery),source_archive=dict(path=delivery['path'],**delivery['archive'],entries=299,isolated_methods=128,byte_identical_PE_rebuilds=18) if delivery else None,Windows_execution=False,USB_opened=False,scanner_START=False,VM_mutations=False,driver_complete=False)
    (HERE/'checkpoint.json').write_text(json.dumps(result,indent=2)+'\n')
    old=read(HERE.parent/'scan-image-list/remaining-gates.json');old['status']='OPEN-whole-driver-and-complete-live-multi-image-consumers'
    old['finite_pending_transfer_queue_implemented']=True
    old['remaining'][0]['detail']='Finite completed batches now transfer with independent page/palette ownership, pending counts, partial transfer, remaining-page ENDXFER and ordered retirement. Current physical capture still produces one flatbed page. Actual original scan loop36 memory-transport references cover multiple pages/sheets and opcode24 but are not yet integrated. In-progress receiver publication/HandleNewPage flag1007e000, full multi-image navigation/per-image edits and original Native/FILE failure-time dequeue behavior remain open; no ADF is advertised.'
    old['remaining'].insert(1,dict(task='Match the complete original pending export contract',detail='Actual original DS_Entry216 fixtures confirm GET flag1 bypasses helper state checks and ENDXFER at states3/4/5/8 with caller Count1 can succeed into state6. The current core retains its ordinary public state checks. Original RESET helper retains active pointer in the resident fixture, whereas the independent source continues retiring all known leases immediately. These are remaining compatibility differences; the42 native comparisons cover the explicitly selected ordinary finite subset.'))
    (HERE/'remaining-gates.json').write_text(json.dumps(old,indent=2)+'\n')
    pi_text=('当前最终源码已在 Pi 通过 '+str(final_pi[-1]['commands'])+' 条命令、6 个 ARMv6 ELF；设置生命周期每优化 '+str(final_pi[-1]['settings_cases'])+' 场景、实际异步适配器 '+str(final_pi[-1]['async_cases'])+' 场景。' if final_pi else '当前最终源码的 Pi 验证仍在运行，尚未计为通过。')
    delivery_text=('当前阶段源码包299项、128个隔离方法和18份PE逐字节重建已通过，SHA256：`'+delivery['archive']['sha256']+'`。包仅包含阶段独立源码与必要合成参考，不是完整驱动发行包。' if delivery else '源码隔离发行包尚未刷新；此前封存的源码包仍只代表此前修订版。')
    report=f'''# TWAIN 有限多页待传队列：阶段结果

整个驱动仍未完成。本阶段把已完成采集后的有限多页结果接入核心，未把 M1136 平板设备声明为 ADF，也未完成边扫描边交付或多图界面。

## 当前实现

`tw_source_enable_page_queue` 接受调用方提供的额外页槽；采集回调先填写首张页，再通过 `tw_source_enqueue_page` 逐页交付。页像素和独立色表在工作线程结束后发布，整个批次共享64MiB像素预算。失败追加仍由生产者持有，重复 lease、重叠像素、元数据别名及不匹配的格式/DPI被拒绝。

首张待传页计入队列；开始 MEMORY 传输进入state7后，活动页不再计入 Pending GET。ENDXFER 只归还当前页，并把下一页及其色表交给下一次传输；尚有页时保留工作模块。最后一页、RESET、取消、关闭或禁用清理全部已知页；释放失败立即保留失败页和后续页，不重试或卸载。输出内存不能覆盖后续页或队列存储。公共 tw_page 布局保持不变，私有 Source 增加队列元数据。

Pending GET 现在允许普通state4/5查询；GET/ENDXFER/RESET只写Count，保留EOJ。成功NoUI/Preview的未知计数标记与是否安装异步适配器分开；Preview之后Accept的清理保留原标记。ENDXFER回到state6，RESET回到state5。

## 已核对证据

- 原驱动SHA256：`{original['DS_sha256']}`。原消费者288项、GET144项和实际DS_Entry入口216项均执行原指令。MFC模块状态、日志、UI、扫描器设置、线程结束及SDK/CRT对象边界有明确替身，没有Windows/USB执行。
- 当前原生对照每优化42项，比较返回值、条件、Count、状态、EOJ及释放次数；范围为选择出的普通有限状态，不能外推至全部216项入口观察。
- 当前专项12方法、绑定回归12方法通过；专项包括每优化96组四格式/三传输/1..4页同步及真实pthread发布流程，另12组容量、真实64MiB拒绝、别名、失败所有权、取消及关闭等场景。绑定每构建2447个合成场景。两组均含优化版与ASan/UBSan。Preview标记修正前的84方法记录单独保留，未冒充当前84方法。
- 当前Windows16构建/18 PE通过；{len(windows['changed'])}个产物相对上一阶段变化。当前私有/实际绑定PE × x86/x64共1266次包装调用通过，覆盖64组批次及4组释放失败、完整指针宽度、像素/缓冲区保护、栈和非易失寄存器。绑定运行调用实际tw_source_entry，合成采集回调由私有测试PE提供。没有执行OS导入或原生Windows。
- {pi_text} 本Pi任务未重建完整绑定UI。两份旧快照分别早于无CRT复制修正和Preview标记修正，第一份编译900秒超时，第二份已主动停止；已完成命令、退出结果、遗留编译器的pidfd清理记录保留，终态观察确认三个专用工作目录均无活进程。旧快照不能作为最终源码通过的依据。
- 为下一步取得36份原完整扫描循环参考，覆盖多页/多张纸/0x18 NewPage及图像分块读取。transport、receiver callbacks和WinSock字节序为替身；尚未接入当前采集核心，详见NEXT-RECEIVER.md。

## 明确未完成

原HandleNewPage的1007e000活跃接收标记、扫描进行中的逐页发布/等待、完整多图导航及每图编辑、Native/FILE分配失败时的原出队时机、动态分配/异常ABI仍开放。原DS_Entry观察还证实异常状态的GET及调用者非零Count影响ENDXFER；当前普通状态检查尚未复现这些分支。原RESET helper在本驻留替身环境保留活动指针，独立实现沿用立即归还全部已知页的清理约定，不能声称两者完全等价。

{delivery_text} 真实Windows/DSM/GDI、非敏感实扫、打印剩余模式/纸面核验、WIA/SDK/内核、安装卸载/回滚及GOAL.md完整矩阵仍开放。扫描床内容与原暂停VM的确认边界继续保持。

## 复现与记录

运行 `.venv/bin/python -m unittest test_twain_pending test_twain_settings_ui`；原参考JSON是显式纳入Git的合成驻留观察数据。重新生成原观察另需本地原商业驱动材料，原包不纳入Git。Windows、PE与Pi脚本及原始收据均在本目录。`checkpoint.json`记录当前事实，`remaining-gates.json`记录完整范围；封存以`evidence-pins.json`为准。
'''
    (HERE/'REPORT.md').write_text(report)
    goal=ROOT/'GOAL.md';raw=goal.read_text();marker='**2026-11-28 有限多页待传队列：**'
    if marker not in raw:
        title,rest=raw.split('\n',1);goal.write_text(title+'\n\n'+marker+' [逐页传输、EOJ保留及批次所有权](analysis/reimplementation/scan-pending-transfers/REPORT.md)已接入核心，Preview到Accept保留未知页数。当前普通有限状态原版对照、本机与双架构结果见报告；Pi最终验证与完整发行状态以报告为准。活跃接收、多图界面/每图编辑、原异常状态、Windows/实扫及整个驱动继续开放。\n'+rest)
    names=set(baseline['sources'])|{'test_twain_pending.c','test_twain_pending.py'}
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(names)};assert len(current)==751
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    for n in current:
        if baseline['sources'].get(n)==current[n]:continue
        target=HERE/'tested-revision'/n;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes((ROOT/n).read_bytes())
    print(json.dumps({k:v for k,v in result.items() if k!='Pi_last_authoritative_progress'},indent=2))
if __name__=='__main__':main()
