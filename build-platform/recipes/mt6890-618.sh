#!/bin/bash
# Build-only MT6890 port. Use the same 6.18 source input as MT6990 and the
# product BSP preparation from the last hardware-tested 6.12 source capsule.
set -euo pipefail
umask 022
A=${SCBUILD_ARTIFACTS:?}
mkdir -p "$A" /work/output /work/upstream
cd /work
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=mt6890
export KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' KBUILD_BUILD_VERSION=1 SOURCE_DATE_EPOCH=0
# Both boards require CPU miss delivery before any firewall flow is admitted.
export SC_KERNEL_NATIVE_PPE=1 SC_KERNEL_NATIVE_PPE_SOFTWARE_RX=1
case "${SC_KERNEL_VARIANT:?}" in
    y5-210mu)
        export SC_KERNEL_SWITCHING_IMPL=none SC_KERNEL_NATIVE_DT_MACS=1 SC_KERNEL_TM1646=1
        export SC_KERNEL_NATIVE_MMC=1 SC_KERNEL_MMC_RUNTIME_VCORE=1 SC_KERNEL_DOMAIN_RETENTION=1 ;;
    e5-250ma)
        export SC_KERNEL_SWITCHING_IMPL=dsa-mt7530 SC_KERNEL_SPI_RGB_CHAIN=1
        export SC_KERNEL_NATIVE_THERMAL_POLICY=1 SC_KERNEL_GPIO_PHASE_STEPPER=1
        export SC_KERNEL_CELLULAR_SOFTWARE_FALLBACK=1 SC_KERNEL_BOOT_CONTROL_NANDX=1 ;;
    *) exit 2 ;;
esac
test "$(gcc -dumpfullversion)" = 15.2.0
tar -xJf inputs/linux.tar.xz -C upstream
cp -a source/linux-6.12.112 generic

# The 6.12 compiler and post-build checks belong to the frozen release.
# Reuse only the source preparation stages from those pinned recipes.
python3 -I - <<'PY'
from pathlib import Path
import os
recipes = Path('/work/recipe/src/build-platform/recipes')
variant = (recipes/'mt6890-variant-kernel.sh').read_text()
prepare, finish = variant.split('\nbash /work/compiler/e5-kernel.sh\n')
if os.environ['SC_KERNEL_VARIANT']=='y5-210mu':
    memory = (recipes/'mt6890-memory-hardened-kernel.sh').read_text()
    stages = memory.split("<<'WRAPPER'\n")[1].split('\nexec bash /work/compiler/e5-kernel-original.sh\n')[0]
    prepare += '\n'+stages
Path('prepare.sh').write_text(prepare+'\n')
PY
bash prepare.sh
python3 -I - <<'PORT'
from pathlib import Path
import difflib, json, re

# Preserve upstream changes in shared files. Only accept uniquely located
# changes, including both sides of an insertion, or explicit append operations.
def once(src, key, replacement):
    if src.count(key) != 1:
        raise ValueError(('expected single anchor', key))
    return src.replace(key, replacement)

def mmc(src, donor):
    # 6.18 already maps the required TOP resource. Share only the profile
    # and verified regulator lifecycle with the current native driver.
    def block(start, end):
        i = donor.index(start)
        return donor[i:donor.index(end, i)]
    def prepend(anchor, data):
        nonlocal src
        src = once(src, anchor, data + anchor)
    prepend(b'\tbool needs_top_base;', b'\tbool runtime_vcore;\n')
    prepend(b'\tconst struct mtk_mmc_compatible *dev_comp;',
            block(b'\tstruct regulator *runtime_vcore;', b'\tconst struct mtk_mmc_compatible *dev_comp;'))
    ids = b'static const struct of_device_id msdc_of_ids[] = {'
    src = once(src, ids, block(b'static const struct mtk_mmc_compatible mt6880_compat', b'\n\t{ .compatible = "mediatek,mt2701-mmc"'))
    prepend(b'static int msdc_drv_probe(', block(b'static void msdc_release_vcore(', b'static int msdc_map_top('))
    prepend(b'\tret = msdc_of_clock_parse(pdev, host);',
            block(b'\tret = msdc_request_vcore(', b'\tret = msdc_of_clock_parse(pdev, host);'))
    start=src.index(b'static int msdc_runtime_suspend(')
    end=src.index(b'static int msdc_runtime_resume(',start)
    shutdown=once(src[start:end], b'\tmsdc_gate_clock(host);',
                  b'\tmsdc_gate_clock(host);\n\tif (host->runtime_vcore)\n\t\tmsdc_release_vcore(host->runtime_vcore);')
    key=b'\tret = msdc_ungate_clock(host);'
    resume=once(src[end:],key,block(b'\tif (host->runtime_vcore) {',key)+key)
    return src[:start]+shutdown+resume

def rebase(name, old, port, target):
    if name == 'drivers/misc/Kconfig':
        anchor = b'\nendmenu\n'
        prefix = old.removesuffix(anchor)
        if not port.startswith(prefix) or not old.endswith(anchor):
            raise ValueError('unexpected misc menu changes')
        return once(target, anchor, port[len(prefix):])
    if name == 'net/dsa/tag_mtk.c':
        # 6.18 no longer pads here, so there is no local pad error to handle.
        if b'eth_skb_pad(' in target:
            raise ValueError('review DSA tag padding')
        return target
    if name == 'drivers/net/dsa/mt7530.c':
        anchor=b'static int\nmt7530_setup(struct dsa_switch *ds)'
        helper=port[port.index(b'static int mt7530_external_reset('):port.index(anchor)]
        site=b'\t\tgpiod_set_value_cansleep(priv->reset, 0);\n\t\tusleep_range(5000, 5100);\n\t\tgpiod_set_value_cansleep(priv->reset, 1);'
        if target.count(site) != 2:
            raise ValueError('MT7530/31 reset paths changed')
        return once(target,anchor,helper+anchor).replace(site,
            b'\t\tret = mt7530_external_reset(priv);\n\t\tif (ret)\n\t\t\treturn ret;')
    if name == 'net/netfilter/nf_flow_table_core.c':
        anchor=b'static bool nf_flow_custom_gc('
        helper=(common.parent/'mt6890/drivers/bridge-egress.inc').read_bytes()
        if helper not in port:
            raise ValueError('bridge egress check missing')
        target=once(target,anchor,helper+b'\n'+anchor)
        # 6.18 caches teardown on entry to its GC callback.
        return once(target,b'nf_flow_custom_gc(flow_table, flow)) {',
                    b'nf_flow_custom_gc(flow_table, flow) ||\n'
                    b'\t    (IS_ENABLED(CONFIG_MTK_ETHERNET_DSA) && !teardown && nf_flow_bridge_moved(flow))) {')
    if name == 'drivers/pwm/pwm-mediatek.c':
        # The existing seven-channel 6.18 descriptor has exactly the
        # MT6890 v1 offsets, no clock-select write and no PWM4/5 quirk.
        layout = (b'static const struct pwm_mediatek_of_data mt6795_pwm_data = {\n'
                  b'\t.num_pwms = 7,\n\t.pwm45_fixup = false,\n'
                  b'\t.chanreg_base = 0x10,\n\t.chanreg_width = 0x40,\n};')
        if layout not in target:
            raise ValueError('PWM channel layout differs')
        anchor = b'static const struct of_device_id pwm_mediatek_of_match[] = {\n'
        aliases = b''.join(row for row in port.splitlines(True) if b'.data = &mt6890_pwm_data' in row)
        if aliases.count(b'.compatible') != 2:
            raise ValueError('missing PWM aliases')
        return once(target, anchor, anchor + aliases.replace(b'&mt6890_pwm_data', b'&mt6795_pwm_data'))
    if name == 'drivers/mmc/host/mtk-sd.c':
        return mmc(target, port)
    if name == 'drivers/soc/mediatek/Makefile':
        target=once(target,b'obj-$(CONFIG_MTK_DVFSRC) += mtk-dvfsrc.o\n',b'')
    if name == 'drivers/soc/mediatek/Kconfig':
        # Use a single DVFSRC provider with MT6890 dependencies.
        begin=target.index(b'config MTK_DVFSRC\n')
        target=target[:begin]+target[target.index(b'config MTK_INFRACFG\n',begin):]
    if old == target or name.startswith('drivers/clk/mediatek/clk-') or name in {
        'drivers/input/keyboard/mtk-pmic-keys.c', 'drivers/regulator/mtk-dvfsrc-regulator.c',
        'drivers/spmi/spmi-mtk-pmif.c', 'drivers/soc/mediatek/mtk-dvfsrc.c'}:
        return port
    if name.endswith(('Makefile','Kconfig')) and port.startswith(old):
        return target + port[len(old):]
    a,b,c = (s.splitlines(True) for s in (old,port,target))
    edits=[]
    for op,i,j,k,l in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
        if op == 'equal' or not b''.join(a[i:j]+b[k:l]).strip():
            continue
        for width in range(5,-1,-1):
            lo,hi=max(i-width,0),j+width
            context=a[lo:hi]
            if not context or not b''.join(context).strip():continue
            positions=[n for n,line in enumerate(c) if line==context[0] and c[n:n+len(context)]==context]
            if len(positions)==1:break
        else:
            raise ValueError((name,i+1,j,k+1,l))
        start=positions[0]+i-lo
        if edits and edits[-1][1]>start:raise ValueError(('overlap',name))
        edits.append((start,start+j-i,b[k:l]))
    for begin,end,lines in reversed(edits):
        c[begin:end]=lines
    return b''.join(c)

def yaffs(data):
    # Only the NAND board mounts factory YAFFS. Retain its option parser
    # and MTD reference handling under the new mount and folio interfaces.
    data = once(data, b'#include <linux/fs.h>', b'''#include <linux/fs.h>
#include <linux/fs_context.h>
#include <linux/writeback.h>''')
    data = once(data, b'test_bit(PG_uptodate, &(page)->flags)',
                b'folio_test_uptodate(page_folio(page))')
    data = data.replace(b'page->index', b'page_folio(page)->index')
    data = data.replace(b'pg->index', b'page_folio(pg)->index')
    data = once(data, b'yaffs_write_begin(struct file *filp,', b'yaffs_write_begin(const struct kiocb *iocb,')
    data = once(data, b'struct page *pg = NULL;', b'''struct file *filp = iocb->ki_filp;
	struct folio *folio;
	struct page *pg = NULL;''')
    data = once(data, b'pg = grab_cache_page_write_begin(mapping, index);', b'''folio = write_begin_get_folio(iocb, mapping, index, len);
	if (IS_ERR(folio))
		return PTR_ERR(folio);
	pg = folio_page(folio, 0);''')
    for op in (b'begin', b'end'):
        key = b'yaffs_write_'+op+b'_folio('
        data = once(data, key+b'struct file *file,', key+b'const struct kiocb *iocb,')
    data = once(data, b'yaffs_write_begin(file,', b'yaffs_write_begin(iocb,')
    data = once(data, b'yaffs_release_space(file);', b'yaffs_release_space(iocb->ki_filp);')
    data = once(data, b'yaffs_write_end(file,', b'yaffs_write_end(iocb->ki_filp,')
    anchor = b'static struct address_space_operations yaffs_file_address_operations ='
    data = once(data, anchor, b'''static int yaffs_writepages(struct address_space *mapping,
			    struct writeback_control *wbc)
{
	struct folio *folio = NULL;
	int error = 0;

	while ((folio = writeback_iter(mapping, wbc, folio, &error))) {
		if (unlikely(folio_nr_pages(folio) != 1)) {
			folio_redirty_for_writepage(wbc, folio);
			folio_unlock(folio);
			error = -EOPNOTSUPP;
		} else {
			error = yaffs_writepage(folio_page(folio, 0), wbc);
		}
		if (error)
			mapping_set_error(mapping, error);
	}
	return error;
}

''' + anchor)
    data = once(data, b'.writepage = yaffs_writepage,', b'.writepages = yaffs_writepages,')
    data = data.replace(b'static int yaffs_mkdir(', b'static struct dentry *yaffs_mkdir(')
    key = b'yaffs_mknod(idmap, dir, dentry, mode | S_IFDIR, 0);\n\treturn ret_val;'
    data = once(data, key, key.replace(b'return ret_val;', b'return ERR_PTR(ret_val);'))
    data = once(data, b'char *data_str = (char *)data;', b'')
    begin = data.index(b'\tif (!data_str)')
    end = data.index(b'\tsb->s_blocksize = PAGE_CACHE_SIZE;', begin)
    data = data[:begin] + b'\toptions = *(struct yaffs_options *)data;\n\n' + data[end:]
    begin = data.index(b'static int yaffs_internal_read_super_mtd(')
    end = data.index(b'static struct proc_dir_entry *my_proc_entry;', begin)
    return data[:begin] + b'''static int yaffs_parse_param(struct fs_context *fc, struct fs_parameter *param)
{
	int ret = vfs_parse_fs_param_source(fc, param);
	if (ret != -ENOPARAM)
		return ret;
	if (param->type != fs_value_is_flag || strchr(param->key, ',') ||
	    strlen(param->key) > MAX_OPT_LEN)
		return -EINVAL;
	return yaffs_parse_options(fc->fs_private, param->key) ? -EINVAL : 0;
}

static int yaffs_fill_super(struct super_block *sb, struct fs_context *fc)
{
	int version = !strcmp(fc->fs_type->name, "yaffs2") ? 2 : 1;
	return yaffs_internal_read_super(version, sb, fc->fs_private,
					 fc->sb_flags & SB_SILENT) ? 0 : -EINVAL;
}

static int yaffs_get_tree(struct fs_context *fc)
{
	return get_tree_bdev(fc, yaffs_fill_super);
}

static int yaffs_reconfigure(struct fs_context *fc)
{
	int flags = fc->sb_flags;
	int err = yaffs_remount_fs(fc->root->d_sb, &flags, NULL);
	if (!err)
		fc->sb_flags = flags;
	return err;
}

static void yaffs_free_context(struct fs_context *fc)
{
	kfree(fc->fs_private);
}

static const struct fs_context_operations yaffs_context_ops = {
	.parse_param = yaffs_parse_param,
	.get_tree = yaffs_get_tree,
	.reconfigure = yaffs_reconfigure,
	.free = yaffs_free_context,
};

static int yaffs_init_fs_context(struct fs_context *fc)
{
	fc->fs_private = kzalloc(sizeof(struct yaffs_options), GFP_KERNEL);
	if (!fc->fs_private)
		return -ENOMEM;
	fc->ops = &yaffs_context_ops;
	return 0;
}

static struct file_system_type yaffs_fs_type = {
	.owner = THIS_MODULE,
	.name = "yaffs",
	.init_fs_context = yaffs_init_fs_context,
	.kill_sb = kill_block_super,
	.fs_flags = FS_REQUIRES_DEV,
};
static struct file_system_type yaffs2_fs_type = {
	.owner = THIS_MODULE,
	.name = "yaffs2",
	.init_fs_context = yaffs_init_fs_context,
	.kill_sb = kill_block_super,
	.fs_flags = FS_REQUIRES_DEV,
};
#endif

''' + data[end:]

def adapt_api(name, data):
    if name == 'drivers/input/keyboard/gpio-button-hotplug.c':
        # Named descriptor and DT lookups already convey polarity. For old
        # numbered platform data the removed flag is now a descriptor op.
        data = once(data, b'''GPIOF_IN | (
					button->active_low ? GPIOF_ACTIVE_LOW :
					0)''', b'GPIOF_IN')
        anchor = b'bdata->gpiod = gpio_to_desc(button->gpio);'
        data = once(data, anchor, anchor + b'''
				if (!IS_ERR_OR_NULL(bdata->gpiod) &&
				    !!button->active_low != gpiod_is_active_low(bdata->gpiod))
					gpiod_toggle_active_low(bdata->gpiod);''')
    if name == 'drivers/mtd/nandx/driver/kernel/driver.c':
        if b'.of_match_table = ic_of_match,' not in data:
            raise ValueError('NANDX match table changed')
        data = once(data, b'MODULE_DEVICE_TABLE(of, mtk_nfc_id_table);',
                    b'MODULE_DEVICE_TABLE(of, ic_of_match);')
    if boot_write:
        data = boot_write(name, data)
    if name == 'fs/yaffs2/yaffs_vfs.c':
        data = yaffs(data)
    if not name.endswith(('.c','.h','.inc')):
        return data
    for old, new in [(b'del_timer_sync', b'timer_delete_sync'),
                     (b'del_timer', b'timer_delete'), (b'from_timer', b'timer_container_of')]:
        data = re.sub(rb'\b'+old+rb'(?=\s*\()', new, data)
    data = re.sub(rb'\.remove_new(?=\s*=)', b'.remove', data)
    # hrtimer_setup takes the callback at initialisation. Match the same
    # receiver and keep any intervening CPU assignment in the idle driver.
    data = re.sub(rb'\bhrtimer_init\((&?)([^,\n]+),\s*(CLOCK_MONOTONIC),\s*(HRTIMER_MODE_\w+)\);'
                  rb'(\s*mtk_idle->cpu = cpu;)?\s*\2(?:\.|->)function = (\w+);',
                  rb'hrtimer_setup(\1\2, \6, \3, \4);\5', data)
    if re.search(rb'\bhrtimer_init\(',data):
        raise ValueError(('unconverted timer',name))
    if name == 'drivers/pmdomain/mediatek/mtk-scpsys.c':
        # 6.18 holds initially powered domains until provider sync_state.
        # CCCI must drop the bootloader's MD1 reference and cycle the
        # domain before releasing the modem. Keep all other domains held.
        anchor = b'\t\t\tgenpd->power_off = scpsys_md_power_off;'
        data = once(data, anchor,
                    b'\t\t\tgenpd->flags |= GENPD_FLAG_NO_STAY_ON;\n' + anchor)
    if name == 'drivers/misc/mediatek/eccci/platform/md_sys1_platform.c':
        # The existing log prints the earlier sequencer result. Sample
        # the actual runtime-PM return and domain state on the first cycle.
        header = b'#include <linux/pm_runtime.h>'
        data = once(data, header, header + b'\n#include <linux/pm_domain.h>')
        for op in (b'put_sync', b'get_sync'):
            call = b'pm_runtime_' + op + b'(&md->plat_dev->dev)'
            data = once(data, b'\t\t' + call + b';', b"""\t\t{
\t\t\tint pm_ret = """ + call + b""";

\t\t\tdev_info_once(&md->plat_dev->dev,
\t\t\t\t      "MD1 """ + op + b""" ret=%d domain_on=%d\\n",
\t\t\t\t      pm_ret, dev_pm_genpd_is_on(&md->plat_dev->dev));
\t\t}""")
    if name == 'drivers/misc/mediatek/ccmni/ccmni.c':
        data = once(data, b'#include <linux/netdevice.h>', b'#include <linux/netdevice.h>\n#include <net/gro.h>')
        data = once(data, b'''\tnapi_gro_flush(napi, false);
\tif (napi->rx_count) {
\t\tnetif_receive_skb_list(&napi->rx_list);
\t\tINIT_LIST_HEAD(&napi->rx_list);
\t\tnapi->rx_count = 0;
\t}''', b'\tgro_flush_normal(&napi->gro, false);')
    if name in {'drivers/misc/mediatek/mcupm/v2/mcupm_timesync.c',
                'drivers/misc/mediatek/sspm/v2/sspm_timesync.c'}:
        data = once(data, b'const struct cyclecounter *cc', b'struct cyclecounter *cc')
    if name in {'drivers/memory/mediatek/emi-isu.c',
                'drivers/misc/mediatek/medmcu/rv33/medmcu_excep.c'}:
        data = once(data, b'struct bin_attribute *', b'const struct bin_attribute *')
    if name == 'drivers/misc/mediatek/typec/tcpc/tcpci_timer.c':
        data = once(data, b'static enum alarmtimer_restart', b'static void')
        data = once(data, b'\treturn ALARMTIMER_NORESTART;\n', b'')
    if name == 'drivers/misc/mediatek/extcon/extcon-mtk-usb.c':
        data = once(data, b'devm_power_supply_get_by_phandle(', b'devm_power_supply_get_by_reference(')
    if name == 'drivers/thermal/mediatek/md_cooling_mutt.c':
        # Reuse the thermal instance owner retained by the 6.18 preparation.
        data = data.replace(b'instance->tz', b'instance->sc_fault_zone')
    if name == 'drivers/misc/mediatek/ethernet/mtk_eth_soc.h':
        data = once(data, b'struct net_device\t\tdummy_dev;', b'struct net_device\t\t*dummy_dev;')
    if name == 'drivers/misc/mediatek/ethernet/e5-ethernet-pcs.inc':
        # The MAC callback still receives MLO_AN_*. The PCS now receives
        # PHYLINK_PCS_NEG_* unconditionally. Keep the MAC mode staged by
        # mac_config for programming the direct PHY and fixed DSA link.
        data = once(data, b'e5_pcs_get_state(struct phylink_pcs *pcs,',
                    b'e5_pcs_get_state(struct phylink_pcs *pcs, unsigned int neg_mode,')
        data = once(data, b'e5_pcs_config(struct phylink_pcs *pcs, unsigned int mode,',
                    b'e5_pcs_config(struct phylink_pcs *pcs, unsigned int neg_mode,')
        data = once(data, b' || mode != mac->e5_config_mode ||', b' ||')
        data = once(data, b'return mtk_mac_config(&mac->phylink_config, mode, &state);',
                    b'return mtk_mac_config(&mac->phylink_config, mac->e5_config_mode, &state);')
    if name == 'drivers/misc/mediatek/ethernet/mtk_eth_soc.c':
        data = once(data, b'\tmac->e5_pcs.neg_mode = false; /* Original MLO_AN_* mode, not a new encoding. */\n', b'')
        # Both ring setup and RX refill use this allocator. In 6.18 the
        # page-frag cache refuses an oversized fragment when its tail is
        # too small, even if a fresh compound page would be available.
        alloc = b'\treturn page_frag_alloc(&nc->page, fragszz, GFP_ATOMIC | GFP_DMA32);'
        data = once(data, alloc, b'''\t/* HW LRO needs a contiguous, page-backed buffer for build_skb()
\t * and skb_free_frag(). Keep ordinary RX on the per-CPU cache.
\t */
\tif (fragszz > PAGE_SIZE) {
\t\tstruct page *page = alloc_pages(GFP_ATOMIC | GFP_DMA32 | __GFP_COMP,
\t\t\t\t\t       get_order(fragszz));

\t\treturn page ? page_address(page) : NULL;
\t}

'''+alloc)
        # 6.18 removed init_dummy_netdev. Allocate before registration,
        # release after NAPI teardown or on any subsequent probe failure.
        probe = b'static int mtk_probe(struct platform_device *pdev)'
        data = once(data, probe, b'''static void mtk_free_dummy(void *data)
{
    free_netdev(data);
}

'''+probe)
        data = once(data, b'\teth->dev = &pdev->dev;', b'''\teth->dev = &pdev->dev;
\teth->dummy_dev = alloc_netdev_dummy(0);
\tif (!eth->dummy_dev)
\t\treturn -ENOMEM;
\terr = devm_add_action_or_reset(eth->dev, mtk_free_dummy, eth->dummy_dev);
\tif (err)
\t\treturn err;''')
        data = once(data,b'\tinit_dummy_netdev(&eth->dummy_dev);\n',b'')
        for direction in (b'rx', b'tx'):
            call = b'net_dim(&eth->' + direction + b'_dim, '
            data = once(data, call+b'dim_sample);', call+b'&dim_sample);')
    if name in {'drivers/misc/mediatek/ethernet/mtk_eth_soc.c',
                'drivers/misc/mediatek/ethernet/mtk_edma.c'}:
        data = data.replace(b'&eth->dummy_dev,',b'eth->dummy_dev,')
    return data

import os, runpy
base=Path('/work/generic')
prepared=Path('/work/source/linux')
tree=Path('/work/upstream/linux-6.18.44')
common=Path('/work/recipe/src/platform/kernel/common')
helpers=runpy.run_path(str(common/'source/compose.py'))
boot_write=None
if os.environ['SC_KERNEL_VARIANT']=='e5-250ma':
    boot_write=runpy.run_path(str(common.parent/'mt6890/tools/e5_boot_write.py'))['transform']
inventory=helpers['inventory']
safe=helpers['safe_file']
before, after=inventory(base),inventory(prepared)
# The original K1 input already contains the five MT6890 EMI drivers.
# Include even byte-identical ones, independent of the generic kernel.
lock=json.loads((common.parent/'mt6890/source.lock.json').read_text())
memory={row['path'] for row in lock['memory']['files']}
# Keep the same 6.18 thermal implementation as MT6990. The feature
# configuration (including whether the fan is present) remains per profile.
thermal=common/'cooling/failsafe'
seal=json.loads((thermal/'source-mt6990.lock.json').read_text())
runpy.run_path(str(thermal/'prepare.py'))['prepare'](tree,seal)
changes={k:v['after'] for k,v in seal['files'].items()}
changes.update(seal['owned'])
thermal_paths=set(changes)
# Preserve the OpenWrt button module ABI from generic patches 910/911.
# Take only the two exports and their prototypes from the pinned K1 tree.
def button_uevents(name, upstream, donor):
    if b'broadcast_uevent(' in upstream or b'uevent_next_seqnum(' in upstream:
        raise ValueError('review upstream uevent support')
    if name == 'include/linux/kobject.h':
        anchor = b'#endif /* _KOBJECT_H_ */'
        prototypes = donor[donor.index(b'u64 uevent_next_seqnum(void);'):donor.index(anchor)]
        return once(upstream, anchor, b'struct sk_buff;\n'+prototypes+anchor)
    start = donor.index(b'u64 uevent_next_seqnum(void)\n')
    seq = donor[start:donor.index(b'EXPORT_SYMBOL_GPL(uevent_next_seqnum);', start)] + b'EXPORT_SYMBOL_GPL(uevent_next_seqnum);\n\n'
    start = donor.index(b'#if defined(CONFIG_NET)\nint broadcast_uevent(')
    anchor = b'#if defined(CONFIG_NET)\nstatic int uevent_net_broadcast('
    return once(upstream, anchor, seq+donor[start:donor.index(anchor, start)]+anchor)

for name in ('include/linux/kobject.h','lib/kobject_uevent.c'):
    dest=safe(tree,name)
    data=button_uevents(name,dest.read_bytes(),safe(base,name).read_bytes())
    dest.write_bytes(data)
    changes[name]=helpers['digest'](data)
conflicts=[]
for name in sorted(before.keys() | after.keys()):
    if name in thermal_paths:
        continue
    if name == 'net/netfilter/nft_flow_offload.c':
        # Linux moved device path walking out of nft_flow_offload.c.
        # Use the same CCMNI transform and byte identity as MT6990.
        paths=common/'ppe/ccmni'
        flow=runpy.run_path(str(paths/'prepare-native-path.py'))
        profiles=json.loads((paths/'source.lock.json').read_text())['sources']
        if helpers['digest'](safe(prepared,name).read_bytes()) != profiles['mt6890']['files'][name]['origins'][0]['after']:
            raise ValueError('unexpected changes to 6.12 flow offload')
        dest_name=profiles['mt6990']['nft-path-source']
        dest=safe(tree,dest_name)
        data=flow['transform'](dest_name,dest.read_bytes(),dest_name)
        if helpers['digest'](data) != profiles['mt6990']['files'][dest_name]['origins'][0]['after']:
            raise ValueError('unexpected 6.18 flow path implementation')
        dest.write_bytes(data)
        changes[dest_name]=helpers['digest'](data)
        continue
    if name == 'include/linux/sc_ppe_path_before.private.h':
        continue
    if name not in memory and before.get(name)==after.get(name):
        continue
    if name not in after or after[name]['type']!='file':
        raise ValueError(('unsupported changed input',name))
    dest=safe(tree,name)
    data=safe(prepared,name).read_bytes()
    if name in before and name not in memory:
        if name.startswith('Documentation/'):
            # Never replace current upstream schemas with earlier bindings.
            continue
        try:
            data=rebase(name,safe(base,name).read_bytes(),data,dest.read_bytes())
        except (ValueError,FileNotFoundError) as exc:
            conflicts.append((name,str(exc)))
            continue
    elif dest.exists() and name!='drivers/soc/mediatek/mtk-dvfsrc.c':
        conflicts.append((name,'unreviewed upstream collision'))
        continue
    data=adapt_api(name,data)
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(data)
    dest.chmod(after[name]['mode'])
    changes[name]=helpers['digest'](data)
if conflicts:
    for item in conflicts: print('6.18 conflict',item)
    raise ValueError('unresolved BSP changes')
# Keep each board's original BSP capsule and stage the same CCCI correction.
overlay=json.loads((common.parent/'mt6890/bsp-overlay.lock.json').read_text())
changes.update(runpy.run_path('/work/ccci/ccci-control.py')['prepare'](tree,helpers,overlay))
# Vendor MCF volumes use JFFS2 compression type 8. This generic OpenWrt
# patch is already present on both sides of the 6.12 BSP comparison.
codec=Path('/work/codec/jffs2-lzma.patch')
if codec.is_file():
    import subprocess
    subprocess.run(['patch','-p1','--batch','-F0','-i',str(codec)], cwd=tree, check=True)
    # Kbuild uses a separate output tree. Use kernel headers as in e5-kernel.sh.
    for name in re.findall(r'^\+\+\+ b/(\S+)', codec.read_text(), re.M):
        dest=safe(tree,name)
        data=dest.read_bytes()
        if name=='include/linux/lzma/Types.h':
            data=once(data,b'#include <stddef.h>',b'#include <linux/types.h>\n#include <linux/stddef.h>')
        elif name.startswith('lib/lzma/') and name.endswith('.c'):
            data=once(data,b'#include <string.h>',b'#include <linux/string.h>')
            data=re.sub(rb'#include "(Lz(?:maEnc|maDec|Find|Hash)\.h)"',rb'#include <linux/lzma/\1>',data)
        elif name in ('lib/lzma/Makefile','fs/jffs2/Makefile'):
            data=re.sub(rb'^(?:EXTRA_CFLAGS|CFLAGS_compr_lzma\.o) \+= -Iinclude/linux .*\n?', b'', data, flags=re.M)
        dest.write_bytes(data)
        changes[name]=helpers['digest'](data)
receipt=Path(os.environ['SCBUILD_ARTIFACTS'])/'mt6890-618.json'
receipt.write_text(json.dumps(dict(files=changes, hardware_qualified=False),indent=2)+'\n')
print('MT6890 source changes applied:',len(changes))
PORT

L=/work/upstream/linux-6.18.44
O=/work/output
C=/work/recipe/src/platform/kernel/common
localversion=${SC_KERNEL_LOCALVERSION:--sc-mt6890.1}
cp /work/reference/reference/kernel.config "$O/.config"
"$L/scripts/config" --file "$O/.config" --disable COMMON_CLK_MT8196 --disable RELR --disable GCC_PLUGINS \
    --disable LOCALVERSION_AUTO --set-str LOCALVERSION "$localversion" \
    --set-str INITRAMFS_SOURCE /work/product-bootstrap.cpio
(cd "$O"; "$L/scripts/kconfig/merge_config.sh" -m -O "$O" .config /work/native-features.config)
build_kernel() { make -C "$L" O="$O" -j"$SCBUILD_JOBS" "$@"; }
if [ "$SC_KERNEL_VARIANT" = y5-210mu ]; then
    "$L/scripts/config" --file "$O/.config" --disable YAFFS_FS
fi
if [ -f /work/codec/jffs2-lzma.patch ]; then
    "$L/scripts/config" --file "$O/.config" -e JFFS2_FS -e JFFS2_COMPRESSION_OPTIONS -e JFFS2_LZMA
fi
build_kernel olddefconfig
release=$(make -s -C "$L" O="$O" kernelrelease)
test "$release" = "6.18.44$localversion"
cp "$O/.config" "$A/kernel.config"
printf '%s\n' "$release" > "$A/kernel.release"
variant_args=()
if [ "$SC_KERNEL_SWITCHING_IMPL" = dsa-mt7530 ]; then
    variant_args=(--switching dsa-mt7530)
fi
python3 -I "$C/../mt6890/tools/variant-config.py" "$SC_KERNEL_VARIANT" "${variant_args[@]}" \
    --check "$A/kernel.config" | tee "$A/variant-config-check.txt"
for cfg in MTK_PPE_NATIVE_SOFTWARE_RX MTK_DVFSRC MTK_ETHERNET_SOC COMMON_CLK_MT6890 MTK_ECCCI_DRIVER REALTEK_PHY; do
    grep -qx "CONFIG_${cfg}=y" "$O/.config" || { echo "Missing $cfg"; exit 1; }
done
if [ "$SC_KERNEL_VARIANT" = y5-210mu ]; then
    # Reuse only the verified board description. Its native PHY binding,
    # reservations and storage layout are independent of the module ABI.
    mkdir /work/board-input
    python3 -I - /work/board-input "$C/../mt6890/cohorts/y5-product-rx-2.json" <<'BOARD'
from pathlib import Path
import hashlib, json, sys, tarfile
out, manifest = map(Path, sys.argv[1:])
baseline = json.loads(manifest.read_text())
if baseline['cohort-id'] != 'y5-6.12.112-sc-product-rx.2':
    raise ValueError('unexpected board source')
with tarfile.open('/work/board/baseline.tar', 'r:') as archive:
    for name in ('kernel-native-board.dtb', 'kernel-native-board.dtimg'):
        blob = archive.extractfile('cohort/'+name).read()
        if hashlib.sha256(blob).hexdigest() != baseline['artifacts'][name]:
            raise ValueError('board input differs: '+name)
        (out/name).write_bytes(blob)
BOARD
    # Without this the modem coprocessor hit its watchdog as 5G was added.
    # Request the existing CCCI remap sync at each modem start, as on E5.
    # The pinned source capsule predates this selection, so declare it here.
    cat > /work/y5-618-board.contract.json <<'CONTRACT'
{
  "version": 1,
  "input-sha256": "7763d9b6d9837046d27d28a0eaafef76690bc57b73f3ee7ad0739a1cc0326869",
  "require": [
    {"node": "/mddriver", "property": "compatible", "value-hex": "6d6564696174656b2c6d6464726976657200"},
    {"node": "/mddriver", "property": "mediatek,md_generation", "value-hex": "00001899"}
  ],
  "delete": [],
  "set": [
    {"node": "/mddriver", "property": "mediatek,hw-remap-sync", "value-hex": ""}
  ],
  "forbid-embedded-unit-identity": true
}
CONTRACT
    build_kernel scripts_dtc
    python3 -I "$C/tools/prepare-board-dt.py" --board /work/board-input/kernel-native-board.dtb \
        --contract /work/y5-618-board.contract.json --dtc "$O/scripts/dtc/dtc" --output /work/board-dt
    cp /work/board-dt/* /work/y5-618-board.contract.json "$A/"
    python3 -I "$C/tools/dt-table.py" --dtb "$A/kernel-native-board.dtb" \
        --output "$A/kernel-native-board.dtimg" --receipt "$A/native-board-table.json"
    grep -qx CONFIG_MMC_MTK=y "$O/.config"
    grep -qx CONFIG_MTK_PPE_NATIVE_SOFTWARE_RX=y "$O/.config"
fi
# Exercise the board-sensitive parts first, before building the full image.
# Only request NAND objects for the board that selects them.
early=(lib/kobject_uevent.o drivers/input/keyboard/)
if [ "$SC_KERNEL_VARIANT" = e5-250ma ]; then
    SC_NO_SANITIZE=1 python3 -I "$C/../mt6890/tests/check_e5_boot_write.py" --tree "$L" --transformed \
        | tee "$A/e5-boot-write.txt"
    grep -qx CONFIG_YAFFS_YAFFS2=y "$O/.config"
    grep -qx CONFIG_JFFS2_LZMA=y "$O/.config"
    early+=(lib/lzma/ fs/jffs2/ drivers/mtd/ fs/yaffs2/ net/dsa/)
fi
build_kernel -k "${early[@]}" drivers/net/mediatek-ppe/ drivers/pinctrl/mediatek/ \
    drivers/spmi/ drivers/memory/mediatek/ drivers/phy/mediatek/ drivers/regulator/ \
    drivers/interconnect/mediatek/ drivers/nvmem/ drivers/watchdog/ net/core/skbuff.o \
    drivers/mmc/host/mtk-sd.o drivers/soc/mediatek/
build_kernel -k drivers/clk/mediatek/ \
    drivers/pmdomain/mediatek/ drivers/net/phy/realtek/ drivers/misc/mediatek/ \
    drivers/thermal/ drivers/net/dsa/ net/netfilter/ drivers/usb/mtu3/
build_kernel -k Image.gz modules
cp "$O"/{Module.symvers,System.map,modules.builtin,modules.builtin.modinfo,modules.order,arch/arm64/boot/Image.gz} "$A/"
python3 -I "$C/tools/verify-cohort.py" --symvers "$O/Module.symvers" --modules "$O" \
    --kernel-release "$release" --config "$A/kernel.config" --output "$A/module-cohort.json"
python3 -I "$C/ppe/host/check-linked.py" --output "$O" --artifacts "$A"
python3 -I "$C/tools/describe-kernel-identity.py" --vmlinux "$O/vmlinux" \
    --image "$A/Image.gz" --system-map "$A/System.map" --bootstrap /work/product-bootstrap.cpio \
    --embedded "$O/usr/initramfs_inc_data" --notes "$A/kernel.notes" --output "$A/kernel-identity.json"
(
    cd "$O"
    find . -type f -name '*.ko' -print0 | sort -z |
        tar --null -T - --mtime=@0 --owner=0 --group=0 --numeric-owner -czf "$A/modules.tar.gz"
)
if grep -Eq '^CONFIG_CFG80211=[ym]$' "$A/kernel.config"; then
    python3 -I "$C/tools/export-regdb-certs.py" --tree "$L" --config "$A/kernel.config" --output /work/certs
    cp /work/certs/* "$A/"
fi
printf '%s\n' "$SC_KERNEL_VARIANT $release build only. Hardware qualification pending." > "$A/BUILD-STATUS.txt"

# The E5 release record also needs its board table and consumer receipts.
if [ "$SC_KERNEL_VARIANT" = e5-250ma ]; then
    K=/work/recipe/src/platform/kernel
    profile=/work/e5-profile.json
    python3 -I - "$K/common/features/profiles/e5-618-1.json" "$profile" "$release" <<'PROFILE'
import json, os, sys
from pathlib import Path
template, dest, release = sys.argv[1:]
profile = json.loads(Path(template).read_text())
freeze = profile['board-contracts']['alpha-freeze']
freeze.update({'kernel-release': release, 'cohort-id': 'e5-'+release,
               'scope': 'E5 6.18 with native PPE and OpenWrt JFFS2 LZMA for vendor MCF data.',
               'binary-source-cohort': os.environ['SCBUILD_JOB_ID']})
Path(dest).write_text(json.dumps(profile, indent=2)+'\n')
PROFILE
    tar -xOf /work/board/baseline.tar cohort/kernel-runtime-calibration.dtb > /work/board.dtb
    # The contract pins the hash of this input table.
    python3 -I "$K/common/tools/prepare-board-dt.py" --board /work/board.dtb \
        --contract "$K/mt6890/dts/e5-618-board.contract.json" \
        --dtc "$O/scripts/dtc/dtc" --output /work/board-dt
    cp /work/board-dt/kernel-native-board.dtb "$A/kernel-runtime-calibration.dtb"
    python3 -I "$K/common/tools/dt-table.py" --dtb "$A/kernel-runtime-calibration.dtb" \
        --output "$A/kernel-runtime-calibration.dtimg" --receipt "$A/native-board-table.json"
    python3 -I "$K/common/wireless/prepare-calibration-dt.py" --verify-final \
        --dtb "$A/kernel-runtime-calibration.dtb" --dtimg "$A/kernel-runtime-calibration.dtimg" \
        --profile "$profile" --output /work/calibration-dt
    cp /work/calibration-dt/wireless-calibration-dt.json "$A/"
    cp /work/product-bootstrap.cpio "$A/bootstrap.cpio"
    cp "$O/usr/initramfs_inc_data" "$A/bootstrap.embedded.zst"
    cp "$profile" "$A/profile.json"
    python3 -I "$K/common/tools/feature-manifest.py" --profile "$profile" \
        --config "$A/kernel.config" --cohort "$A/module-cohort.json" --output "$A/features.json"
    cp "$K/mt6890/e5-618-firmware-inventory.lock.json" "$A/firmware-inventory.lock.json"
    python3 -I "$K/common/tools/qualify-firmware-inventory.py" --tree "$L" --profile "$profile" \
        --lock "$A/firmware-inventory.lock.json" --artifacts "$A" \
        --output "$A/feature-firmware-inventory.json"
    python3 -I "$K/common/reserved-memory/tests/check_sspm.py" --no-sanitize \
        --reference /work/reference/linux/drivers/misc/mediatek/sspm/v2 > "$A/sspm-regression-tests.txt" 2>&1
    python3 -I "$K/common/reserved-memory/qualify.py" --artifacts "$A" --output "$A/boot-memory.json"
fi
