"""Qualify current bound stream producer/owner; preserve the complete-driver goal."""
from pathlib import Path
import hashlib,json,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def passed(p,count):
    raw=p.read_bytes();assert ('Ran '+str(count)+' tests').encode() in raw and b'\nOK\n' in raw,p
def main():
    assert not (HERE/'evidence-pins.json').exists(),'sealed evidence is immutable'
    baseline=read(HERE/'baseline.json')['sources'];assert len(baseline)==757
    for n,v in baseline.items():assert pin((HERE/'before'/n).read_bytes())['sha256']==v,n
    previous=HERE.parent/'twain-live-publication';old=read(previous/'evidence-pins.json');assert len(old)==4662
    for n,v in old.items():assert pin((previous/n).read_bytes())==v,n
    gold=read(HERE/'legacy-provider-references.json');assert len(gold['rows'])==48 and not gold['original_commercial_driver_executed']
    data=(HERE/'legacy-provider-references.bin').read_bytes();assert pin(data)==gold['data']
    for row in gold['rows']:assert pin(data[row['offset']:row['offset']+row['bytes']])=={k:row[k] for k in ('bytes','sha256')}
    for n,v in gold['source_pins'].items():assert pin((HERE/'before'/n).read_bytes())['sha256']==v,n
    for n,v in gold['fixture_pins'].items():assert pin((HERE/'legacy-oracle/fixtures'/n).read_bytes())['sha256']==v,n
    passed(HERE/'host-current.stderr',42);passed(HERE/'native-errors.stderr',2);passed(HERE/'cache-current.stderr',6)
    for n in ('host-current.stdout','native-errors.stdout','cache-current.stdout','native-errors-tsan.stderr','provider-tsan.stderr','delegated.stderr'):assert not (HERE/n).read_bytes(),n
    assert (HERE/'native-errors-tsan.stdout').read_bytes()==b'PASS native stream ThreadSanitizer cases 25\n'
    assert (HERE/'provider-tsan.stdout').read_bytes()==b'PASS provider retained reference, live threaded and failure cases with ThreadSanitizer\n'
    assert (HERE/'delegated.stdout').read_bytes()==b'PASS20 delegated actual bound frontend cases\n'
    windows=read(HERE/'windows-results.json');assert len(windows)==16 and sum(len(r['artifacts']) for r in windows)==18
    for row in windows:
        folder=HERE/'windows'/(row['kind']+'-'+row['arch']);b=read(folder/'build-result.json');assert all(not c['returncode'] for c in b['commands'])
        for n,v in b['sources'].items():
            p=ROOT/n
            if not p.is_file():p=ROOT/'driver_reimplementation/native'/n
            assert pin(p.read_bytes())['sha256']==v,n
        for n,v in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:v[k] for k in ('bytes','sha256')}
    pe_path=next(HERE.glob('PE-*/result.json'));pe=read(pe_path)
    assert pe['calls']==936 and sum(r['flows'] for r in pe['rows'])==64 and sum(r['quarantine_groups'] for r in pe['rows'])==8
    for n,v in pe['source_pins'].items():assert pin((ROOT/n).read_bytes())['sha256']==v,n
    assert sum(r['bound_capture_calls_replaced_by_borrowed_producer'] for r in pe['rows'])==36
    assert all(not r['Windows_API_implementations_executed'] and r['critical_section_storage_size']>=r['critical_section_native_size'] for r in pe['rows'])
    pi_path=next(HERE.glob('pi-20*/result.json'));pi=read(pi_path);ssh=read(pi_path.parent/'ssh-result.json')
    assert ssh['ssh_wait']==0 and not (pi_path.parent/'ssh.stderr').read_bytes()
    assert len(pi['commands'])==332 and len(pi['artifacts'])==5 and len(pi['native_cases'])==25 and len(pi['generic_cases'])==33 and len(pi['bound_cases'])==20
    assert all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
    for n,v in pi['source_pins'].items():assert pin((ROOT/n).read_bytes())['sha256']==v==pin((pi_path.parent/'sources'/n).read_bytes())['sha256'],n
    for n,v in pi['artifacts'].items():assert pin((pi_path.parent/'binaries'/n).read_bytes())==v,n
    assert read(HERE/'terminal-Pi-observation.json')['own_live_processes']==[]
    manifest=next(HERE.glob('source-20*/source-rebuild-result.json'));delivery=read(manifest);run=ROOT/delivery['run_directory']
    assert (delivery['files'],delivery['isolated_tests'])==(325,141) and len(delivery['builds'])==16
    assert pin((ROOT/delivery['path']).read_bytes())==delivery['archive'];passed(run/'source-tests.stderr',141)
    for row in delivery['builds']:
        assert row['PE_byte_identical'] and row['source_pins_match'] and not row['wait']
        folder=row['kind']+'-'+row['arch']
        for n,v in row['artifacts'].items():assert pin((run/'source-rebuild-builds'/folder/n).read_bytes())==v==pin((HERE/'windows'/folder/n).read_bytes())
    with zipfile.ZipFile(ROOT/delivery['path']) as z:
        pins=json.loads(z.read('SOURCE-PINS.json'));assert len(pins)==324 and len(z.namelist())==325
        for n,v in pins.items():
            assert pin(z.read(n))==v==pin((run/'source-only-rebuild'/n).read_bytes()),n
            if n not in ('COPYING','BUILD.md','README.md'):assert pin((ROOT/n).read_bytes())==v,n
    (HERE/'source-rebuild-result.json').write_text(json.dumps(delivery,indent=2)+'\n')
    from_sys=__import__('sys');from_sys.path.insert(0,str(ROOT));from test_capture_win32 import CASES,UI_CASES
    assert len(CASES)==2450 and len(UI_CASES)==974
    c=dict(result='PASS-bound-live-capture-and-owner-NOT-full-driver',previous_goal_turn_classification='progress',current_goal_turn_classification='progress',
        host_methods=42,retained_before_provider_references=48,provider_reference_comparisons_per_optimization=96,provider_threaded_cases_per_optimization=8,
        provider_failure_empty_cases_per_optimization=8,native_owner_flows_per_optimization=24,native_owner_other_cases_per_optimization=24,
        native_owner_ThreadSanitizer_cases=25,provider_ThreadSanitizer=True,generic_stream_cases=33,bound_cases_per_build=2450,UI_cases=974,
        Windows_builds=16,Windows_PE_files=18,Windows_changed_PE_files=len(read(HERE/'windows-checkpoint.json')['changed']),
        PE_calls=936,PE_normal_flows=64,PE_quarantine_groups=8,PE_result=str(pe_path.relative_to(HERE)),
        Pi_result=str(pi_path.relative_to(HERE)),Pi_commands=332,Pi_ELFs=5,Pi_ssh_wait=0,Pi_seconds=ssh['seconds'],
        source_archive=dict(path=delivery['path'],**delivery['archive'],entries=325,isolated_methods=141,byte_identical_PE_rebuilds=18),
        bound_NoUI_and_Accept_stream_registered=True,actual_raw_page_production_transforms_connected=True,
        independent_compact_pixel_and_palette_ownership=True,module_reference_spans_worker_queue_and_application_pages=True,
        raw_and_page_work_buffers_separate=True,global_image_pool_budget_bytes=64*1024*1024,ready_slots=8,application_pending_slots=7,
        active_global_ColorRes_cache_published_separately_from_final_page_palette=True,joined_error_snapshot_preserves_newer_unpublished_cache=True,
        Preview_keeps_retained_legacy_path=True,full_multi_image_UI=False,original_full_SDK_callback_ABI=False,
        Windows_execution=False,USB_opened=False,scanner_START=False,VM_mutations=False,driver_complete=False)
    (HERE/'checkpoint.json').write_text(json.dumps(c,indent=2)+'\n')
    remaining=read(previous/'remaining-gates.json');remaining.update(status='OPEN-full-multi-image-UI-and-whole-driver',physical_stream_provider_connected=True,
        Win32_stream_source_registered=True,per_page_production_transforms_connected=True,driver_complete=False)
    remaining['remaining'][0]['detail']='Actual bound Win32 NoUI/Accept now connects raw completed pages, per-page transforms, compact independent pixel/palette leases, synchronized publication, active global ColorRes caches, cooperative backpressure/cancellation and module ownership through worker/queue/application retirement. Preview retains the previous single-page path. Full multi-image navigation/selection/UI and per-image edits are still missing; no physical ADF capability is advertised. Windows and real scanning are not executed.'
    (HERE/'remaining-gates.json').write_text(json.dumps(remaining,indent=2)+'\n')
    report=f'''# Win32 活跃多页采集、转换与发布

整个驱动仍未完成。当前已将实际Win32采集生产代码、NoUI/Accept前端和异步拥有者接到活跃多页路径；以下运行验证全部使用合成设备或API，没有执行Windows或真实扫描。

## 当前行为

完成页在EndJob之前进入既有四格式生产转换链，保留高DPI、缩放、方向、亮度、颜色/空间编辑及每页实际调色板。raw缓冲与每页转换工作区分开；接收器交付借用视图后，异步拥有者复制到紧凑、独立的像素lease。Snapshot终态不夹带图像，队列和应用各自拥有已交接页，raw/转换工作区在已知设备结算后退出。空协议页不生成假图像。

新拥有者使用两个进程内锁及独立的页变化/空间事件。8槽ready队列、7槽应用待传和全部独立页共用64MiB像素预算；raw/转换/编辑工作区另计。背压在持有完成页期间合作等待/取消，仍受180秒作业及65535页/10000帧/64MiB回复预算限制。解析失败/超时和未知堆、句柄、事件或模块结果保留各自事实，隔离未知资源，不重试释放或卸载。每页可在worker活动时传输、ENDXFER及退休；模块的计数引用覆盖worker、ready队列与应用持有页。

全局ColorRes缓存随成功页发布，序号代表最近发布图像；它与当前传输页的最终色表分别保留。接收方不读取仍在变化的worker Snapshot。join后若错误路径产生了更新、尚未发布的转换缓存，重复的旧cache序号不会覆盖已结算Snapshot。已知失败的生产者清除后续页标志，EndJob标志仍只来自协议。Preview保留原等待整次完成的路径。

锁对象仅作不透明存储使用，初始化失败回滚、删除后才复用。[Microsoft API说明](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-initializecriticalsectionandspincount)和[SDK布局](https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/um/winnt.h#L23308-L23321)用于核对接口；双架构布局检查为x86实际24/分配24字节、x64实际40/分配48字节，不表示已经通过Windows运行验收。

## 验证

- 改动前本项目的单页生产代码生成48份独立基线，当前legacy和stream各逐字节比较一次；四格式/三传输、4种编辑组合、不同页宽高及系统调色板均覆盖。每构建另有8个实际采集链pthread交接和8组取消/分配/未知释放/超时/页额度/空页检查。该基线不是新执行的原商业驱动；其生产源码和当时fixture副本均保留。
- 实际异步/队列/lease/模块代码通过真实pthread的24条正常流程及24个其他入口，含12页背压、两张32MiB页被持有时的第三页阻塞、活跃和错误后缓存、启动/系统API/释放/模块失败及不重试。25个入口通过ThreadSanitizer；实际生产链参考、交接和错误组也通过线程检测。
- 本机42项定向/完整绑定方法通过，绑定每构建2450场景及974个UI流程。新增双页场景替代原默认单页限制检查。最终源码包以141个隔离方法测试当前文件。
- Windows16构建/18 PE通过；x86/x64私有及当前实际绑定异步/lease代码共936次受控调用、64条正常流程及8组隔离检查通过，包含完整宽度指针、调用栈、非易失整数/XMM/FP状态和缓冲保护。绑定PE的IAT显式转到本项目内存API，36次实际采集入口被借用页生产者替身接管；没有运行Windows API实现或据此验收真实线程/设备。
- Pi当前源码332条命令/5个ARMv6 ELF通过，SSH终态0、stderr为空；O0/O2均运行生产链48份基线的96次比较、8个线程交接、8组错误/空页及25个原生拥有者入口，另有20个实际前端场景和33个通用流式入口。普通uid1000；随后确认本轮作业目录无存活进程。
- 最终325项源码包的18个PE重建逐字节一致，141隔离方法通过。SHA256 `{delivery['archive']['sha256']}`，{delivery['archive']['bytes']}字节。归档包含源码和合成参考，不包含商业驱动、真实图像或预编译PE。

## 后续

完整多图界面、导航/选中及每图编辑继续开放；当前Preview仍为单图。原异常入口、Native/FILE失败时的原出队时机、SDK对象/分配器/回调ABI、原动态资源及大区域/高DPI限制尚未全部等价。现有有限预算和拒绝路径不能替代原完整设备能力验收。

Windows/DSM/GDI、非敏感实扫、打印纸面及剩余模式、WIA/内核、安装卸载/回滚和GOAL.md其余范围继续开放。M1136没有因此新增ADF能力；扫描床和暂停VM边界保留。构建见BUILD.md，当前事实见checkpoint.json，完整门槛见remaining-gates.json；封存以本地evidence-pins.json为准。
'''
    (HERE/'REPORT.md').write_text(report)
    names=set(baseline)|{'driver_reimplementation/native/twain_stream_win32.c','driver_reimplementation/native/twain_stream_win32.h',
        'test_scan_live_provider.c','test_scan_live_provider.py','test_twain_stream_win32.c','test_twain_stream_win32.py',
        'analysis/reimplementation/scan-live-provider/legacy-provider-references.json','analysis/reimplementation/scan-live-provider/legacy-provider-references.bin'}
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(names)};assert len(current)==765
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    for n,v in current.items():
        if baseline.get(n)==v:continue
        p=HERE/'tested-revision'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/n).read_bytes())
    print(json.dumps(c,indent=2))
if __name__=='__main__':main()
