"""Verify live publication evidence without treating it as a complete driver."""
from pathlib import Path
import hashlib, json, zipfile
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

def read(p): return json.loads(p.read_bytes())
def pin(raw): return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
def passed(p, count):
    raw = p.read_bytes()
    assert ('Ran ' + str(count) + ' tests').encode() in raw and b'\nOK\n' in raw, p

def main():
    assert not (HERE / 'evidence-pins.json').exists(), 'sealed evidence is immutable'
    baseline = read(HERE / 'baseline.json')['sources']
    assert len(baseline) == 753
    repair = read(HERE / 'baseline-repair.json')
    assert len(repair['repaired']) == 1
    for row in repair['repaired']:
        assert row['path'] == 'driver_reimplementation/native/twain_core.h' and row['expected'] == baseline[row['path']]
        assert pin((HERE / 'baseline-initial-race' / row['path']).read_bytes())['sha256'] == row['actual']
    assert pin((ROOT / repair['source_archive']).read_bytes())['sha256'] == repair['source_archive_sha256']
    for n, v in baseline.items(): assert pin((HERE / 'before' / n).read_bytes())['sha256'] == v, n
    prior = HERE.parent / 'scan-stream-receiver'
    old = read(prior / 'evidence-pins.json')
    assert len(old) == 3973
    for n, v in old.items(): assert pin((prior / n).read_bytes()) == v, n
    passed(HERE / 'host.stderr', 38)
    passed(HERE / 'live-current.stderr', 2)
    assert not (HERE / 'host.stdout').read_bytes() and not (HERE / 'live-current.stdout').read_bytes()
    assert (HERE / 'tsan-current.stdout').read_bytes() == b'PASS all 29 live cases with ThreadSanitizer\n'
    assert not (HERE / 'tsan-current.stderr').read_bytes()
    windows = read(HERE / 'windows-checkpoint.json')
    builds = read(HERE / 'windows-results.json')
    assert len(builds) == 16 and windows['PE_files'] == 18 and len(windows['changed']) == 4
    for row in builds:
        folder = HERE / 'windows' / (row['kind'] + '-' + row['arch'])
        b = read(folder / 'build-result.json')
        assert all(not c['returncode'] for c in b['commands'])
        for n, v in b['sources'].items():
            path = ROOT / n
            if not path.is_file(): path = ROOT / 'driver_reimplementation/native' / n
            assert pin(path.read_bytes())['sha256'] == v, n
        for n, v in row['artifacts'].items(): assert pin((folder / n).read_bytes()) == {k: v[k] for k in ('bytes', 'sha256')}
    pe_path = sorted(HERE.glob('PE-*/result.json'))[-1]
    pe = read(pe_path)
    assert pe['calls'] == 3372 and len(pe['rows']) == 4 and sum(r['flows'] for r in pe['rows']) == 160
    assert all(r['current_and_queued_release_failure_quarantined'] and not r['OS_imports_executed'] for r in pe['rows'])
    for n, v in pe['source_pins'].items(): assert pin((ROOT / n).read_bytes())['sha256'] == v, n
    pi_paths = [p for p in HERE.glob('pi-20*/result.json') if read(p)['result'] == 'PASS-ARMv6-live-TWAIN-publication']
    assert len(pi_paths) == 1
    pi_path = pi_paths[0]
    pi = read(pi_path)
    ssh = read(pi_path.parent / 'ssh-result.json')
    assert ssh['ssh_wait'] == 0 and not (pi_path.parent / 'ssh.stderr').read_bytes()
    assert len(pi['commands']) == 74 and len(pi['artifacts']) == 3 and len(pi['live_cases']) == 29
    assert all(not r['wait'] and not r['stderr']['bytes'] for r in pi['commands'])
    for n, v in pi['source_pins'].items():
        assert pin((ROOT / n).read_bytes())['sha256'] == v == pin((pi_path.parent / 'sources' / n).read_bytes())['sha256'], n
    for n, v in pi['artifacts'].items(): assert pin((pi_path.parent / 'binaries' / n).read_bytes()) == v, n
    assert read(HERE / 'terminal-Pi-observation.json')['own_live_processes'] == []
    first_pi = sorted(HERE.glob('pi-20*/ssh-result.json'))[0]
    assert read(first_pi)['ssh_wait'] == 1 and b'misleading-indentation' in (first_pi.parent / 'ssh.stderr').read_bytes()
    manifests = sorted(HERE.glob('source-20*/source-rebuild-result.json'))
    assert len(manifests) == 1
    d = read(manifests[0])
    assert d['isolated_tests'] == 137 and d['files'] == 317 and len(d['builds']) == 16
    archive = ROOT / d['path']
    run = ROOT / d['run_directory']
    assert pin(archive.read_bytes()) == d['archive']
    passed(run / 'source-tests.stderr', 137)
    for r in d['builds']:
        assert r['PE_byte_identical'] and r['source_pins_match'] and not r['wait']
        label = r['kind'] + '-' + r['arch']
        for n, v in r['artifacts'].items():
            assert pin((run / 'source-rebuild-builds' / label / n).read_bytes()) == v == pin((HERE / 'windows' / label / n).read_bytes())
    with zipfile.ZipFile(archive) as z:
        pins = json.loads(z.read('SOURCE-PINS.json'))
        assert len(pins) == 316 and len(z.namelist()) == 317
        for n, v in pins.items():
            assert pin(z.read(n)) == v == pin((run / 'source-only-rebuild' / n).read_bytes()), n
            if n not in ('COPYING', 'BUILD.md', 'README.md'): assert pin((ROOT / n).read_bytes()) == v, n
    # Actual production registration remains a separate, explicit requirement.
    assert 'tw_source_enable_stream(' not in (ROOT / 'driver_reimplementation/native/twain_capture_win32.c').read_text()
    assert 'ac_begin_stream(' not in (ROOT / 'driver_reimplementation/native/scanner_capture_win32.c').read_text()
    (HERE / 'source-rebuild-result.json').write_text(json.dumps(d, indent=2) + '\n')
    c = dict(result='PASS-live-TWAIN-publication-core-NOT-full-driver', previous_goal_turn_classification='progress',
        current_goal_turn_classification='progress', host_methods=38, current_live_methods=2,
        live_flows_per_optimization=48, channel_groups_per_optimization=4, ownership_failure_cases_per_optimization=19,
        lifecycle_cases_per_optimization=8, ThreadSanitizer_cases=29, Windows_builds=16, Windows_PE_files=18,
        Windows_changed_PE_files=4, PE_calls=3372, PE_normal_flows=160, PE_quarantine_groups=8,
        PE_result=str(pe_path.relative_to(HERE)), Pi_result=str(pi_path.relative_to(HERE)),
        Pi_commands=74, Pi_ELFs=3, Pi_seconds=ssh['seconds'], Pi_ssh_wait=0, Pi_first_compile_failed_and_preserved=True,
        initial_baseline_header_race_recovered_from_previous_sealed_archive=True,
        source_archive=dict(path=d['path'], **d['archive'], entries=317, isolated_methods=137, byte_identical_PE_rebuilds=18),
        completed_page_channel_implemented=True, Source_consumes_pages_while_worker_live=True,
        active_ENDXFER_preserves_worker_and_module=True, protocol_EndJob_separate_from_thread_join=True,
        source_and_channel_pixel_budgets_separate=True, registered_NoUI_and_Accept_stream_supported=True,
        Preview_keeps_settled_snapshot_path=True, actual_Win32_capture_stream_registered=False,
        actual_Win32_async_stream_registered=False, per_page_physical_transform_pipeline=False,
        full_multi_image_UI=False, original_full_SDK_callback_ABI=False,
        Windows_execution=False, USB_opened=False, scanner_START=False, VM_mutations=False, driver_complete=False)
    (HERE / 'checkpoint.json').write_text(json.dumps(c, indent=2) + '\n')
    remaining = read(prior / 'remaining-gates.json')
    remaining.update(status='OPEN-production-stream-provider-and-whole-driver',
        completed_page_channel_implemented=True, live_Source_transfer_core_implemented=True,
        physical_stream_provider_connected=False, driver_complete=False)
    remaining['remaining'][0]['detail'] = (
        'The synchronized completed-page channel, independent lease/palette receipt and application-thread Source '
        'transfers/ENDXFER while a synthetic worker is live are implemented. The real Win32 capture still calls '
        'ac_begin with one retained page; its async backend and Source frontend do not register the stream interface. '
        'Connect per-page production transforms and independent leases, cancellation/progress and queue backpressure '
        'under a retained module/device owner, then finish complete multi-image selection/UI/per-image editing. '
        'No physical ADF capability has been added.')
    (HERE / 'remaining-gates.json').write_text(json.dumps(remaining, indent=2) + '\n')
    report = f'''# TWAIN 活跃多页发布：阶段结果

整个驱动仍未完成。新增同步整页发布通道，以及可明确注册的 Source 接收接口；已能在工作线程仍存活时传走当前页并继续下一页。实体 Win32 采集器、异步后端和前端尚未注册此接口，仍走原单页路径。

## 行为与所有权

`tp_channel` 使用调用者提供的锁和有限环形存储。成功 publish 交付独立像素 lease 和内联调色板；拒绝时仍归生产者。receive 转交适合预算的 FIFO 页并提供一致的会话、作业、序号、等待页数、后续页和 EndJob 元数据。通道像素与 Source 像素各有64MiB预算；总生产缓冲仍须由实体后端另行约束。

应用线程是 Source 的唯一修改者。工作线程不再借用应用线程的有限待传槽位；async.collect 的流式完成快照不得夹带图像。协议 EndJob 与线程 join 分开，并在 join 后重新读取元数据，以覆盖先收页后发生 EndJob 的时序。NoUI 和 Accept 可通过注册接口逐页发布，Preview 保留整次完成后发布的旧路径。每页传输使用自己的像素/色表，MEMORY、NATIVE 和 FILE 均支持此核心路径。

ENDXFER 在后续页/已排队页存在时只退休当前页，保留 worker、后续队列和模块；NewPage 标志仍活动时返回ffff，否则返回实际剩余数。GET 的未知数量标志和 EOJ 保留原有限队列行为。RESET、Disable、Close、设置取消和 MEMORY 中途取消先合作结算线程，再退休各自所有的页和模块。已知超时保留活动作业；未知释放、重复 lease、过期标识和异常快照隔离对应所有权，不重试释放或卸载。

## 验证

- 本机38项定向/完整绑定方法通过。当前新测试的优化及 ASan/UBSan 两方法各覆盖48条正常流程、4组通道、19项所有权/标识错误、8项生命周期；29个入口场景也通过 ThreadSanitizer。正常流程使用真实 pthread、实际 raw 解析器和合成帧，覆盖四格式/三传输、逐页与预排队、活动及已结束作业、Accept；另有受控 EndJob 交接和连续两作业。黑白/索引生产及 FILE 接收器是合成边界，不能当成实体转换或文件系统验收。
- Windows16构建/18 PE通过，相对前一阶段4个产物变化。x86/x64私有测试 PE 和当前绑定核心共3372次受控调用、160条正常流程及8组释放隔离检查通过。应用/lease/像素/队列使用完整宽度指针；检查栈、非易失整数/XMM/FP状态和缓冲保护。绑定测试为实际 tw_source_entry 配置合成通道，不是实体前端注册，也没有执行 Windows 导入。
- Pi当前源码74条命令、3个ARMv6 ELF通过，普通uid1000；O0/O2分别运行全部29个新场景，并回归13个有限队列场景。首次尝试在GCC把测试文件排版警告视作错误时停止，失败记录保留；修正后重新编译/运行，SSH终态0且stderr为空。最后确认这两次作业目录内无存活进程。
- 最终317项源码包以137个隔离方法通过，18个PE从最终包重建逐字节一致。SHA256 `{d['archive']['sha256']}`，{d['archive']['bytes']}字节。首次源码快照的单独构建和测试也保留，最终清单只指向修正后的快照。
- 最初保存基线与早期头文件改动发生交叠，封存检查发现一个副本不符合已记录哈希。已从上一阶段不可变源码包恢复该副本，基线哈希未改；混入副本和恢复记录保存在baseline-initial-race及baseline-repair.json，全部753份基线副本重新核对通过。

## 后续

下一步是将实体 Win32 raw 接收、每页原转换/编辑、独立 lease 与此通道连接，并使异步模块/设备拥有者同时约束 worker、未取走队列和应用持有页，处理背压、取消和进度。当前真实采集仍为单页，不能宣称已经完成实体多页发布。

完整多图界面/每图编辑、Native/FILE失败时原出队时机、原入口异常状态、SDK分配器/对象/回调ABI、完整错误恢复及动态资源限制继续开放。现有合成结果不证明原SDK或Windows运行等价。Windows/DSM/GDI、非敏感实扫、打印剩余模式、WIA/内核、安装卸载/回滚及GOAL.md的完整目标仍开放；扫描床内容和暂停VM边界不变。

构建方法见BUILD.md。checkpoint.json记录本阶段事实，remaining-gates.json保留完整目标；本地封存以evidence-pins.json为准。
'''
    (HERE / 'REPORT.md').write_text(report)
    names = set(baseline) | {'driver_reimplementation/native/twain_publication.c',
        'driver_reimplementation/native/twain_publication.h', 'test_twain_live.c', 'test_twain_live.py'}
    current = {n: pin((ROOT / n).read_bytes())['sha256'] for n in sorted(names)}
    assert len(current) == 757
    (HERE / 'current-source-pins.json').write_text(json.dumps(current, indent=2) + '\n')
    for n, v in current.items():
        if baseline.get(n) == v: continue
        saved = HERE / 'tested-revision' / n
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_bytes((ROOT / n).read_bytes())
    print(json.dumps(c, indent=2))

if __name__ == '__main__': main()
