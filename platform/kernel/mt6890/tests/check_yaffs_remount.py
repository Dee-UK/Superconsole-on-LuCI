#!/usr/bin/env python3
"""Exercise the actual remount implementation with native MTD error semantics."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);a=p.parse_args()
s=(a.tree/'fs/yaffs2/yaffs_vfs.c').read_text()
actual=re.search(r'static int yaffs_remount_fs\([^;]*?\n\{.*?\n\}',s,re.S)[0]
source=r'''
#include <assert.h>
#include <stdint.h>
#include <errno.h>
#include <stddef.h>
#define MS_RDONLY 1
#define MTD_NANDFLASH 4
#define MTD_WRITEABLE 0x400
#define KERN_INFO ""
#define MINOR(x) (x)
#define yaffs_trace(...) ((void)0)
#define printk(...) ((void)0)
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define PTR_ERR(p) ((long)(p))
struct mtd_info { int type,flags; };
struct yaffs_dev { int read_only; };
struct super_block { int s_dev;struct yaffs_dev *s_fs_info; };
static struct mtd_info mtd;
static int error,refs;
static struct mtd_info *get_mtd_device(void *unused,int index) {
 assert(!unused&&index==3);if(error)return (void *)(intptr_t)error;refs++;return &mtd;
}
static void put_mtd_device(struct mtd_info *p) { assert(p==&mtd&&refs==1);refs--; }
''' + actual + r'''
int main(void) {
 struct yaffs_dev dev={1};struct super_block sb={3,&dev};int flags=0;
 error=-ENODEV;assert(yaffs_remount_fs(&sb,&flags,NULL)==-ENODEV&&refs==0&&dev.read_only==1);
 error=-EBUSY;assert(yaffs_remount_fs(&sb,&flags,NULL)==-EBUSY&&refs==0);
 error=0;mtd.type=0;assert(yaffs_remount_fs(&sb,&flags,NULL)==-EINVAL&&refs==0&&dev.read_only==1);
 mtd.type=MTD_NANDFLASH;mtd.flags=MTD_WRITEABLE;
 for(int i=0;i<100;i++) {
  flags=0;assert(yaffs_remount_fs(&sb,&flags,NULL)==0&&refs==0&&!dev.read_only&&flags==0);
  flags=MS_RDONLY;assert(yaffs_remount_fs(&sb,&flags,NULL)==0&&refs==0&&dev.read_only);
 }
 mtd.flags=0;flags=0;assert(yaffs_remount_fs(&sb,&flags,NULL)==0&&refs==0&&dev.read_only&&(flags&MS_RDONLY));
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
 f=Path(tmp)/'remount.c';f.write_text(source);exe=Path(tmp)/'remount'
 subprocess.run(['cc','-std=c11','-Wall','-Werror','-fsanitize=address,undefined',str(f),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
print('PASS: unavailable/busy/non-NAND, 200 balanced remounts and enforced read-only MTD')
