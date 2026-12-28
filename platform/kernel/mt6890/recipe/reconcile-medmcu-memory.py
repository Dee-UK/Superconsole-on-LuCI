#!/usr/bin/env python3
"""Add opt-in native LK memory and MED-v1 resource features for common MT6890."""
import argparse
import hashlib
import json
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]
HELPER='drivers/misc/mediatek/medmcu/rv33/medmcu_helper.c'
KCONFIG='drivers/misc/mediatek/medmcu/Kconfig'
HEADER='drivers/misc/mediatek/medmcu/rv33/mt6890-medmcu-lk-memory.h'


def sha(raw):return hashlib.sha256(raw).hexdigest()
def once(s,old,new):
    if s.count(old)!=1:raise ValueError('MED memory context differs: '+old[:60])
    return s.replace(old,new,1)


def transform(data):
    s=data[HELPER].decode()
    s=once(s,'static int __init medmcu_init(void)', '''#if IS_ENABLED(CONFIG_MTK_MEDMCU_LK_RESERVED) && SCP_RESERVED_MEM && !defined(MED_V2)
#include "mt6890-medmcu-lk-memory.h"
#endif

static int __init medmcu_init(void)''')
    old='\tif (scp_mem_size == 0) {\n\t\tpr_err("[MEDMCU]Reserving memory by of_device for SCP failed.\\n");'
    new='''	if (scp_mem_size == 0
#if IS_ENABLED(CONFIG_MTK_MEDMCU_LK_RESERVED)
	    && mt6890_medmcu_lk_memory(&scp_mem_base_phys, &scp_mem_size)
#endif
	   ) {
		pr_err("[MEDMCU]Reserving memory by of_device for SCP failed.\\n");'''
    s=once(s,old,new)
    old='!res && of_machine_is_compatible("mediatek,evb6890v1_64_cpe")'
    new='!res && IS_ENABLED(CONFIG_MTK_MEDMCU_V1_SHORT_RESOURCES) &&\n\t    of_property_read_bool(dev->of_node, "mediatek,short-resource-map")'
    s=once(s,old,new)
    s=once(s, 'Stock E5 MED-v1 maps 0..7', 'Declared MED-v1 map has resources 0..7')
    s=once(s, '[MEDMCU] E5 stock MED-v1 resource map', '[MEDMCU] MED-v1 short resource map')
    k=data[KCONFIG].decode()+'''
config MTK_MEDMCU_LK_RESERVED
	bool "Validated LK MED-v1 memory descriptor"
	depends on MTK_TINYSYS_MEDMCU_SUPPORT && OF_RESERVED_MEM && ARM64
	default n
	help
	  Accept a MED-v1 LK descriptor only when it exactly matches native
	  reserved memory within the MT6890 firmware remap aperture. This does
	  not select MED_V2 or replace an existing native reserved-memory binding.

config MTK_MEDMCU_V1_SHORT_RESOURCES
	bool "MED-v1 resource map without unused infra_clk resource 28"
	depends on MTK_TINYSYS_MEDMCU_SUPPORT
	default n
	help
	  Require mediatek,short-resource-map on the MED provider as well.
	  Select only for a declared MED-v1 resource map with no infra_clk
	  consumer. All present-resource failures and MED_V2 behaviour remain.
'''
    return {HELPER:s.encode(),KCONFIG:k.encode(),HEADER:(BASE/'drivers/mt6890-medmcu-lk-memory.h').read_bytes()}


def reconcile(tree):
    lock=json.loads((BASE/'medmcu-memory.lock.json').read_text());data={}
    for name,digest in lock['inputs'].items():
        p=tree/name
        if any(q.is_symlink() for q in (p,*p.parents)):raise ValueError('symlink MED memory source')
        raw=p.read_bytes()
        if sha(raw)!=digest:raise ValueError('MED memory preimage differs: '+name)
        data[name]=raw
    if (tree/HEADER).exists():raise ValueError('MED memory header already exists')
    result=transform(data)
    if {n:sha(v) for n,v in result.items()}!=lock['outputs']:raise ValueError('MED memory output identities differ')
    for n,raw in result.items():(tree/n).write_bytes(raw)
    return [{'path':n,'before':sha(data[n]) if n in data else None,'after':sha(v)} for n,v in result.items()]


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('tree','receipt'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if a.receipt.exists():raise ValueError('receipt exists')
    changes=reconcile(a.tree)
    a.receipt.write_text(json.dumps({'work-packet':'B-KRN-02','changes':changes,'selection':'opt-in native Kconfig plus provider DT properties; missing binding is not selected','hardware-qualified':False},indent=2)+'\n')
