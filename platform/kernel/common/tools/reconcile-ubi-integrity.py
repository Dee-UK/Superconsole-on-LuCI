#!/usr/bin/env python3
"""Expose bounded read-only static-volume integrity status for bootstrap contract v1."""
import argparse
import hashlib
import json
from pathlib import Path
NAME='drivers/mtd/ubi/vmt.c'
BEFORE='a06ebf979b9080a13d513a7ef7f99bf2bd18e8c892f2045baeb05633e56f2423'
HELPER='''static bool volume_crc_checked(struct ubi_volume *vol)
{
	return vol->vol_type == UBI_STATIC_VOLUME &&
		vol->checked && !vol->skip_check &&
		!vol->corrupted && !vol->upd_marker;
}

'''
def transform(raw):
    s=raw.decode();anchor='static ssize_t vol_attribute_show('
    pos=s.index(anchor);s=s[:pos]+HELPER+s[pos:]
    changes=[('static struct device_attribute attr_vol_upd_marker =', 'static struct device_attribute attr_vol_crc_checked =\n\t__ATTR(crc_checked, S_IRUGO, vol_attribute_show, NULL);\nstatic struct device_attribute attr_vol_skip_crc_check =\n\t__ATTR(skip_crc_check, S_IRUGO, vol_attribute_show, NULL);\nstatic struct device_attribute attr_vol_upd_marker ='),
             ('\telse if (attr == &attr_vol_upd_marker)', '\telse if (attr == &attr_vol_crc_checked)\n\t\tret = sprintf(buf, "%d\\n", volume_crc_checked(vol));\n\telse if (attr == &attr_vol_skip_crc_check)\n\t\tret = sprintf(buf, "%d\\n", !!vol->skip_check);\n\telse if (attr == &attr_vol_upd_marker)'),
             ('\t&attr_vol_upd_marker.attr,', '\t&attr_vol_crc_checked.attr,\n\t&attr_vol_skip_crc_check.attr,\n\t&attr_vol_upd_marker.attr,')]
    for old,new in changes:
        if s.count(old)!=1:raise ValueError('UBI integrity anchor differs')
        s=s.replace(old,new)
    return s.encode()
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('tree','receipt'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();q=a.tree/NAME
    if a.receipt.exists() or any(x.is_symlink() for x in [q,*q.parents]):raise ValueError('existing receipt or symlink')
    raw=q.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=BEFORE:raise ValueError('UBI integrity preimage differs')
    new=transform(raw);q.write_bytes(new);a.receipt.write_text(json.dumps({'path':NAME,'before':BEFORE,'after':hashlib.sha256(new).hexdigest(),'interface':'bootstrap-v1: read-only crc_checked and skip_crc_check; no flash/write policy change'},indent=2)+'\n')
