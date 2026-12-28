#!/usr/bin/env node
// Actual shared LuCI modules, using the existing UI test runtime and synthetic
// native replies. No device names enter presentation logic; no device access.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { runtime, settle, Node } = require('../../ui/tests/ui_test.cjs');
const resourceRoot = path.join(__dirname, '../root/www/luci-static/resources');
const prefix = 'status.superconsole-overview-';
const volume = (id, total, free) => ({ id, mount: '/' + id, total_bytes: total,
    free_bytes: free, available_bytes: free, used_bytes: total - free,
    temporary: id === 'tmp', source: 'luci-getMountPoints' });
const MiB = 1048576;
function reply(dataVolume = false) {
    return { resources: { ok: true, provider: 'openwrt-ubus', read_only: true,
        system: { memory: { total: 620 * MiB, available: 420 * MiB },
            storage: [volume('overlay', 25 * MiB, 23 * MiB), volume('tmp', 310 * MiB, 308 * MiB)]
                .concat(dataVolume ? [volume('data', 3 * 1024 * MiB, 2 * 1024 * MiB)] : []),
            mounts: { schema: 1, source: 'proc-mountinfo+luci-getMountPoints', volumes: [
                { id: '0:27', label: 'Settings & apps', device: 'ubi0:rootfs_data', filesystem: 'ubifs', mount: '/overlay', aliases: ['/', '/overlay'], readonly: false, temporary: false, total_bytes: 25 * MiB, used_bytes: 2 * MiB, available_bytes: 23 * MiB },
                { id: '0:21', label: 'Temporary files', device: 'tmpfs', filesystem: 'tmpfs', mount: '/tmp', aliases: ['/tmp', '/mnt/vendor/nvram'], readonly: false, temporary: true, total_bytes: 310 * MiB, used_bytes: 2 * MiB, available_bytes: 308 * MiB }
            ].concat(dataVolume ? [{ id: '179:40', label: 'Data storage', device: '/dev/block/user_data', filesystem: 'ext4', mount: '/data', aliases: ['/data'], readonly: false, temporary: false, total_bytes: 3 * 1024 * MiB, used_bytes: 1024 * MiB, available_bytes: 2 * 1024 * MiB }] : []) },
            storage_notes: dataVolume ? [] : [{ code: 'data_volume_absent' }] },
        services: [], availability: { system: true, services: false, storage: true } } };
}
function fixture({ radios = [], dataVolume = false, missingStorageInclude = false, dslType = null, firmwareCheck } = {}) {
    let nativeRadio = radios, resolveExtra;
    const pending = new Promise((resolve) => { resolveExtra = resolve; });
    const ticks = [], include = (title, text) => ({ title, render: () => Object.assign(new Node('div'), { children: [text] }) });
    const native = {
        'view.status.include.10_system': include('System', 'Native system information'),
        'view.status.include.29_ports': include('Port status', 'Native physical ports'),
        'view.status.include.90_optional': { title: 'Optional pending include', load: () => pending, render: () => null },
        'view.status.include.50_dsl': {title:'DSL',load:()=>dslType instanceof Error?Promise.reject(dslType):Promise.resolve(dslType),render:()=>Object.assign(new Node('div'),{children:['Native DSL statistics']})},
        'view.status.include.60_wifi': { title: 'Wireless', load: () => nativeRadio instanceof Error ? Promise.reject(nativeRadio) : Promise.resolve(nativeRadio),
            render: (r) => r.length ? Object.assign(new Node('div'), { children: r }) : null }
    };
    const names = ['60_wifi.js', '29_ports.js', '10_system.js', '50_dsl.js', '90_optional.js', '30_network.js', '40_dhcp.js'];
    const firmwareCalls = [];
    if (firmwareCheck !== undefined) {
        names.push('11_upgrades.js');
        native['view.status.include.11_upgrades'] = {
            title: '',
            load() {
                firmwareCalls.push('load');
                return firmwareCheck instanceof Error ? Promise.reject(firmwareCheck) : Promise.resolve(firmwareCheck);
            },
            render(data) { firmwareCalls.push(['render', data]); return null; },
            oneshot(data) { firmwareCalls.push(['oneshot', data]); }
        };
    }
    if (!missingStorageInclude) names.push('25_storage.js');
    const rt = runtime({ 'superconsole.overview.get_status': reply(dataVolume) }, { resourceRoot,
        builtins: { ...native,
            fs: { list: () => Promise.resolve(names.map((name) => ({ type: 'file', name }))) },
            dom: { content: (n, children) => n.replaceChildren(children) },
            network: { flushCache: () => Promise.resolve(),getDSLModemType:()=>dslType instanceof Error?Promise.reject(dslType):Promise.resolve(dslType) },
            poll: { add: (fn) => ticks.push(fn) }
        } });
    return { ...rt, ticks, firmwareCalls, setDSL:(type)=>{dslType=type;}, setRadios: (r) => { nativeRadio = r; }, resolveExtra };
}
let checks = 0;
function check(condition, name) { assert.ok(condition, name); checks++; }
const slot = (root, name) => root.find((n) => n.attrs['data-overview-slot'] === name);
const pools = (root) => root.findAll((n) => n.attrs['data-storage-role']);
const filesystems = (root) => root.findAll((n) => n.attrs['data-storage-filesystem']);
async function overview(f) {
    const view = f.load('view.status.superconsole-overview-v0_3_42_2');
    const root = view.render(await view.load());
    await settle();
    return root;
}
async function run() {
    const net = fixture();
    const wan = net.load(prefix + 'wan-v0_3_42_2'), lease = net.load(prefix + 'leases-v0_3_42_2');
    const router = { session: { status: 'up', operating_mode: 'router', address: '203.0.113.5' },
        handoff: { status: 'not_applicable' }, lease: { status: 'not_applicable' } };
    check(wan.render(router).text.includes('Cellular router') && wan.render(router).text.includes('203.0.113.5') &&
        lease.render(router).text.includes('Not in IP passthrough mode'), 'router has no public handoff');
    const oldRouter = { ...router, handoff: { status: 'current', mode: 'router' }, lease: { status: 'current', records: [] } };
    check(wan.render(oldRouter).text.includes('Cellular router') && lease.render(oldRouter).text.includes('Not in IP passthrough mode'),
        'verified legacy router and netifd router render the same mode');
    check(wan.render({session:{status:'up',operating_mode:'passthrough'},handoff:{status:'current',address:'203.0.113.1'}}).text.includes('Public-IP passthrough'),
        'active public handoff identified');
    const network = net.load('status.superconsole-network-v0_3_42_2');
    router.session.dns = ['192.0.2.53'];
    const dns = network.dns(router).text;
    check(dns.includes('192.0.2.53') && !dns.includes('Public passthrough lease'), 'router DNS without a public lease');
    check(!network.dns(oldRouter).text.includes('Public passthrough lease'), 'legacy router mode also hides handoff lease');
    const roles = network.interfaces([router, {interface: [{interface:'wan',proto:'dhcp'},{interface:'mobile',proto:'cellular'}]}]).text;
    check(roles.includes('mobile Cellular WAN') && roles.includes('wan WAN'), 'interface role follows protocol, not its name');
    const share = path.join(__dirname, '../root/usr/share');
    const readJson = file => JSON.parse(fs.readFileSync(path.join(share, file), 'utf8'));
    const overlay = readJson('luci/menu.d/zzz-superconsole-heritage.json');
    assert.deepEqual(Object.keys(overlay).sort(), [
        'admin/status/network', 'admin/status/network/dns',
        'admin/status/network/interfaces', 'admin/status/overview', 'admin/system/admin/terminal',
        'admin/system/display', 'admin/system/leds'
    ], 'shared status and system menu overrides');
    assert.deepEqual(overlay['admin/system/leds'].depends, { acl: ['luci-mod-system-config'], fs: [] },
        'no filesystem alternative enables LED Configuration, including on boards with LEDs');
    check(overlay['admin/system/display'].depends.uci.superconsole_display.main === 'display', 'display requires the display configuration');
    assert.deepEqual(Object.keys(readJson('rpcd/acl.d/superconsole-heritage-stock-groups.json')), ['luci-mod-status-index']);
    const menu=JSON.parse(fs.readFileSync(path.join(__dirname,'../root/usr/share/luci/menu.d/zzzzzzz-ow25-wifi.json'),'utf8'));
    assert.deepEqual(Object.keys(menu), ['admin/status/wifi']);
    check(menu['admin/status/wifi'].depends.fs['/sys/class/ieee80211'] === 'directory', 'Wi-Fi status requires registered hardware');
    const wifi = runtime({ 'iwinfo.info': {}, 'iwinfo.freqlist': [{mhz: 2412}] }, { resourceRoot,
        builtins: { fs: { list: async () => [{name: 'board-radio'}] }, network: { getWifiDevices: async () => [] } } }).load('view.wifi.overview');
    const detected = await wifi.render(await wifi.load());
    check(detected.text.includes('board-radio') && detected.text.includes('2.4 GHz'), 'wireless PHY name need not be phy0');
    const wifiUnavailable = runtime({}, { resourceRoot, builtins: { fs: {list: async () => { throw Error(); }},
        network: {getWifiDevices: async () => { throw Error(); }} } }).load('view.wifi.overview');
    const failed = await wifiUnavailable.render(await wifiUnavailable.load());
    check(failed.text.includes('hardware information is unavailable') && failed.text.includes('configuration is unavailable'), 'failed reads distinct from absent Wi-Fi');
    const cpuOnly = reply();
    cpuOnly.resources.availability.thermal = true;
    cpuOnly.resources.system.thermal = [{id:'cpu_little5',label:'CPU core 6',celsius:42}];
    const sensors = fixture().load(prefix+'resources-v0_3_42_2').render(cpuOnly);
    check(sensors.text.includes('42.0 °C') && sensors.text.includes('CPU core 6') && !sensors.text.includes('Main chip'), 'no SoC assumption or four-core limit');
    const missingUpgradeConfig = fixture({ firmwareCheck: new Error('uci: attendedsysupgrade not found') });
    const noUpgradeCard = await overview(missingUpgradeConfig);
    check(!noUpgradeCard.text.includes('Readings unavailable'), 'missing firmware-check configuration creates no readings warning');
    missingUpgradeConfig.ticks[0](); await settle();
    assert.deepEqual(missingUpgradeConfig.firmwareCalls, ['load'], 'unconfigured firmware check makes one attempt'); checks++;
    const upgrade = fixture({ firmwareCheck: 'native board and settings' });
    await overview(upgrade);
    upgrade.ticks[0](); await settle();
    assert.deepEqual(upgrade.firmwareCalls, ['load', ['render', 'native board and settings'], ['oneshot', 'native board and settings']], 'configured firmware check keeps the native modal and check without polling'); checks++;
    missingUpgradeConfig.resolveExtra(); upgrade.resolveExtra();
    // Representative capabilities: E5 fuller Wi-Fi, ER701 limited 1x1 2.4GHz,
    // Y5 and MC7510 no Wi-Fi. The same loader/view is used for every fixture.
    for (const c of [
        { name: 'E5', radios: ['2.4 GHz radio', '5 GHz radio'] },
        { name: 'ER701', radios: ['1x1 2.4 GHz radio'] },
        { name: 'Y5', radios: [], dataVolume: true },
        { name: 'MC7510', radios: [] }
    ]) {
        const f = fixture(c), root = await overview(f);
        const grid = root.find((n) => n.attrs.class === 'sc-overview-device-grid');
        const columns = grid.children.filter(n => n.attrs.class === 'sc-overview-device-column');
        assert.deepEqual(columns.map(column => column.children.map(n => n.attrs['data-overview-slot'])),
            [['system', 'ports'], ['storage', 'wireless']], c.name + ': ports stack directly below system'); checks++;
        check(root.find(n=>n.attrs['data-overview-slot']==='extra'&&n.text.includes('DSL')).style.display==='none',c.name+': no DSL hardware means no visible DSL panel');
        check(slot(root, 'wireless').style.display === (c.radios.length ? '' : 'none'), c.name + ': native wireless presence');
        c.radios.forEach((radio) => check(slot(root, 'wireless').text.includes(radio), c.name + ': reported capability retained'));
        check(slot(root, 'ports').text.includes('Ports'), c.name + ': common port heading');
        check(filesystems(slot(root, 'storage')).length === (c.dataVolume ? 3 : 2), c.name + ': each usable pool once');
        check(slot(root, 'storage').text.includes('Temporary files'), c.name + ': interpreted storage labels');
        check(slot(root, 'storage').text.includes('Filesystem:') && slot(root, 'storage').text.includes('Mounts:'), c.name + ': detail contains filesystem and mount information');
        const resources = root.find((n) => n.attrs['data-tab'] === 'resources');
        check(pools(resources).length === (c.dataVolume ? 3 : 2) && !filesystems(resources).length, c.name + ': Resources retains its capacity summary');
        check(!pools(slot(root, 'storage')).length && slot(root, 'storage').text !== resources.text, c.name + ': details do not clone the summary');
        check(f.calls.filter((s) => s === 'tabs:2').length === 1, c.name + ': native tabs initialized once');
        f.ticks[0](); await settle();
        check(f.calls.filter((s) => s === 'tabs:2').length === 1, c.name + ': polling preserves tabs');
        check(slot(root, 'storage').text.includes('Settings & apps'), c.name + ': pending optional include does not gate storage');
        if (c.dataVolume) check(slot(root, 'storage').text.includes('3 GiB'), c.name + ': larger volumes have readable units');
        f.resolveExtra();
    }
    const cache={'superconsole-menu-v3':true,menu:{children:{admin:{}}}},cached=runtime({}, {resourceRoot,builtins:{dom:{content:(n,c)=>n.replaceChildren(c)},session:{getLocalData:k=>cache[k],setLocalData:(k,v)=>{cache[k]=v;}},fs:{list:()=>Promise.resolve([])},network:{getDSLModemType:()=>Promise.resolve(null)}}});
    const cachedView=cached.load('view.status.superconsole-overview-v0_3_42_2');await cachedView.load();check(cached.calls.includes('reload'),'existing session refreshes the retired navigation entries');check(cache['superconsole-menu-v4']===true,'menu refresh is bounded per browser session');
    const dsl=await overview(fixture({dslType:'vdsl'}));check(dsl.text.includes('Native DSL statistics'),'DSL-capable platform retains its panel');
    const unknownDSL=fixture({dslType:new Error('native read failed')}),unavailable=await overview(unknownDSL);check(unavailable.text.includes('Readings unavailable'),'failed capability read is not proof of absent DSL');
    unknownDSL.setDSL(null);unknownDSL.ticks[0]();await settle();check(unavailable.find(n=>n.attrs['data-overview-slot']==='extra'&&n.text.includes('DSL')).style.display==='none','confirmed absence hides DSL after transient capability failure');
    const f = fixture({ missingStorageInclude: true });
    const root = await overview(f);
    check(filesystems(slot(root, 'storage')).length === 2, 'missing optional native include still loads common storage');
    f.setRadios(new Error('native wireless read failed')); f.ticks[0](); await settle();
    check(slot(root, 'wireless').style.display === '' && slot(root, 'wireless').text.includes('unavailable'), 'failed wireless read is unavailable, not unsupported');
    f.setRadios(['1x1 2.4 GHz radio']); f.ticks[0](); await settle();
    check(slot(root, 'wireless').text.includes('1x1 2.4 GHz radio'), 'optional read recovers without recreating tabs');
    f.resolveExtra();
    const metrics = f.load('superconsole.system-metrics'), storage = f.load('superconsole.storage-view');
    const sample = reply();
    sample.resources.system.storage.push(volume('tmp', 310 * MiB, 308 * MiB),
        { ...volume('data', MiB, MiB), mount: '/mnt/vendor/nvram' },
        { ...volume('data', MiB, MiB), free_bytes: MiB + 1 });
    let rendered = storage.render(metrics.system({ ok: true, value: sample.resources }));
    check(pools(rendered).length === 2, 'duplicate roles, alias mount and invalid capacity are rejected by existing validator');
    sample.resources.system.storage.push({ ...volume('data', 512 * MiB, 280 * MiB), available_bytes: 262 * MiB, source: 'host-statfs' });
    rendered = storage.render(metrics.system({ ok: true, value: sample.resources }));
    check(pools(rendered).length === 3 && rendered.text.includes('262 MiB'), 'host data capacity is distinct from temporary files and excludes reserves');
    sample.resources.system.storage = [volume('overlay', MiB, 0)];
    rendered = storage.render(metrics.system({ ok: true, value: sample.resources }));
    check(rendered.text.includes('0 MiB') && pools(rendered).length === 1, 'zero available bytes is a real full volume');
    check(storage.render(null).text.includes('unavailable'), 'missing reply never fabricates zero capacity');
    const details = f.load('superconsole.storage-detail'), system = reply().resources;
    let detailData = metrics.system({ok: true, value: system});
    check(filesystems(details.render(detailData)).length === 2, 'detail has one row per validated backing filesystem');
    check(details.render(detailData).text.includes('/mnt/vendor/nvram'), 'aliases retained as mount information within one row');
    system.system.mounts.volumes[0].readonly = true;
    system.system.mounts.volumes[0].total_bytes = null;
    detailData = metrics.system({ok: true, value: system});
    check(details.render(detailData).text.includes('Read-only') && details.render(detailData).text.includes('Capacity unavailable'), 'missing capacity retains read-only filesystem metadata');
    system.system.mounts.volumes.push(system.system.mounts.volumes[0]);
    check(metrics.system({ok: true, value: system}).mounts === null, 'duplicate backing identity rejects malformed detail response');
    check(details.render(null).text.includes('unavailable'), 'unavailable detail does not clone capacity summary');
    console.log(checks + ' common overview checks passed');
}
module.exports = { fixture, overview, reply };
if (require.main === module) run().catch((e) => { console.error(e); process.exitCode = 1; });
