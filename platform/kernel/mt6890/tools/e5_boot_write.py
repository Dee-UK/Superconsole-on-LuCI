#!/usr/bin/env python3
"""Let a network upgrade write boot_a on the E5, in the 6.18 source.

The NAND driver admits writes only to rootfs_a, once armed. This adds one second window,
exactly boot_a, with its own arm. It is closed at every boot and only the upgrade opens it.
Every other partition, including boot_b and misc, is still refused at all three levels.
"""
ROOT = (0x13600000, 0x17600000)
BOOT = (0x11500000, 0x13500000)
DIR = 'drivers/mtd/nandx/'


def once(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError(('E5 NAND source changed', old))
    return text.replace(old, new)


def core(text):
    text = once(text, '#include "lk-ab0-scope.h"\n', f'''/* boot_a, for a network kernel upgrade. Closed at every boot; only the upgrade arms it. */
static atomic_t e5_boot_a_armed = ATOMIC_INIT(0);
int nandx_e5_boot_a_arm(void);
int nandx_e5_boot_a_arm(void)
{{
	return atomic_cmpxchg(&e5_boot_a_armed, 0, 1) ? -EALREADY : 0;
}}

/* One armed partition must contain the whole range. */
int nandx_e5_writable(u64 offset, u64 len);
int nandx_e5_writable(u64 offset, u64 len)
{{
	if (offset >= {ROOT[0]:#x}ULL && offset < {ROOT[1]:#x}ULL &&
	    len <= {ROOT[1]:#x}ULL - offset)
		return atomic_read(&e5_ubi_a_armed) ? 0 : -EPERM;
	if (offset >= {BOOT[0]:#x}ULL && offset < {BOOT[1]:#x}ULL &&
	    len <= {BOOT[1]:#x}ULL - offset)
		return atomic_read(&e5_boot_a_armed) ? 0 : -EPERM;
	return -EROFS;
}}

#include "lk-ab0-scope.h"
''')
    return once(text, '''		if (offset < 0x13600000ULL || offset >= 0x17600000ULL ||
		    len > 0x17600000ULL - offset)
			return -EROFS;
		if (!atomic_read(&e5_ubi_a_armed))
			return -EPERM;
''', '''		ret = nandx_e5_writable(offset, len);
		if (ret)
			return ret;
''', 2)


def engine(text, size):
    # Each row is checked below; this only rejects early when nothing at all is armed.
    text = once(text, 'if (!atomic_read(&e5_ubi_a_armed) && !nandx_ab0_session())',
                'if (!atomic_read(&e5_ubi_a_armed) && !atomic_read(&e5_boot_a_armed) &&\n'
                '\t    !nandx_ab0_session())')
    return once(text, '''		if (!((ops[i].row >= E5_SAFE_FIRST_ROW && ops[i].row < E5_SAFE_END_ROW) &&
		      atomic_read(&e5_ubi_a_armed)) &&
''', f'''		if (nandx_e5_writable((u64)ops[i].row * 4096, {size}) &&
''')


def mtd(text):
    text = once(text, 'int nandx_e5_ubi_a_arm(void);\n',
                'int nandx_e5_ubi_a_arm(void);\nint nandx_e5_boot_a_arm(void);\n'
                'int nandx_e5_writable(u64 offset, u64 len);\n')
    text = once(text, '''	return offset >= 0x13600000ULL && offset < 0x17600000ULL &&
	       len && len <= 0x17600000ULL - offset;
''', '''	return len && nandx_e5_writable(offset, len) != -EROFS;
''')
    for args in ('to, ops->len', 'instr->addr, instr->len'):
        text = text.replace('if (!nandx_e5_ubi_a_is_armed())', f'if (nandx_e5_writable({args}))', 1)
    if 'if (!nandx_e5_ubi_a_is_armed())' in text:
        raise ValueError('E5 NAND source changed')
    for old, new in (
            ('static ssize_t e5_ubi_arm_write(struct file *file, const char __user *user,\n'
             '\t\t\t      size_t count, loff_t *pos)\n',
             'static ssize_t e5_arm(const char __user *user, size_t count, loff_t *pos,\n'
             '\t\t      const char *command, const char *name, u64 base, u64 size,\n'
             '\t\t      int (*arm)(void))\n'),
            ('\tstatic const char command[] = "RUN-E5-UBI-A\\n";\n'
             '\tchar supplied[sizeof(command) - 1];\n', '\tchar supplied[16];\n'),
            ('if (count != sizeof(supplied) || *pos)',
             'if (count != strlen(command) || count > sizeof(supplied) || *pos)'),
            ('get_mtd_device_nm("rootfs_a")', 'get_mtd_device_nm(name)'),
            ('target->size != 0x04000000ULL', 'target->size != size'),
            ('mtd_get_master_ofs(target, 0) != 0x13600000ULL', 'mtd_get_master_ofs(target, 0) != base'),
            ('ret = nandx_e5_ubi_a_arm();', 'ret = arm();')):
        text = once(text, old, new)
    return once(text, '''static const struct file_operations e5_ubi_arm_fops = {
	.owner = THIS_MODULE,
	.open = nonseekable_open,
	.write = e5_ubi_arm_write,
};
''', f'''static ssize_t e5_ubi_arm_write(struct file *file, const char __user *user,
			      size_t count, loff_t *pos)
{{
	return e5_arm(user, count, pos, "RUN-E5-UBI-A\\n", "rootfs_a",
		      {ROOT[0]:#x}ULL, {ROOT[1] - ROOT[0]:#x}ULL, nandx_e5_ubi_a_arm);
}}

static const struct file_operations e5_ubi_arm_fops = {{
	.owner = THIS_MODULE,
	.open = nonseekable_open,
	.write = e5_ubi_arm_write,
}};

static ssize_t e5_boot_arm_write(struct file *file, const char __user *user,
			       size_t count, loff_t *pos)
{{
	return e5_arm(user, count, pos, "RUN-E5-BOOT-A\\n", "boot_a",
		      {BOOT[0]:#x}ULL, {BOOT[1] - BOOT[0]:#x}ULL, nandx_e5_boot_a_arm);
}}

static const struct file_operations e5_boot_arm_fops = {{
	.owner = THIS_MODULE,
	.open = nonseekable_open,
	.write = e5_boot_arm_write,
}};
''')


def driver(text):
    line = '\tdebugfs_create_file("e5_ubi_a_arm", 0200, NULL, NULL, &e5_ubi_arm_fops);\n'
    text = once(text, line, line + line.replace('e5_ubi_a_arm', 'e5_boot_a_arm').replace('e5_ubi_arm', 'e5_boot_arm'))
    return once(text, 'rootfs_A only, explicit arm required', 'rootfs_A and boot_A only, each explicitly armed')


FILES = {
    DIR + 'core/core_io.c': core,
    DIR + 'core/e5-nand-safe-core.inc': lambda t: engine(t, 4096),
    DIR + 'core/e5-nand-ubi-erase.inc': lambda t: engine(t, 262144),
    DIR + 'driver/kernel/e5-nand-ubi-mtd.inc': mtd,
    DIR + 'driver/kernel/driver.c': driver,
}


def transform(name, data):
    return FILES[name](data.decode()).encode() if name in FILES else data
