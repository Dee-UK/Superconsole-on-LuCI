#!/usr/bin/env python3
"""Verify DT compatibles against an actual linked ARM64 native OF match table."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import struct

BASE = Path(__file__).resolve().parent
properties = runpy.run_path(str(BASE / 'fdt.py'))['properties']
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def symbol_bytes(raw, name):
    if (len(raw)<64 or raw[:6]!=b'\x7fELF\x02\x01' or
            struct.unpack_from('<HH',raw,16) not in [(2,183),(3,183)]):
        raise ValueError('linked little-endian ARM64 kernel ELF required')
    offset=struct.unpack_from('<Q',raw,40)[0]
    stride,count,names=struct.unpack_from('<HHH',raw,58)
    if stride!=64 or not count or offset+count*stride>len(raw):
        raise ValueError('invalid native ELF sections')
    headers=[struct.unpack_from('<IIQQQQIIQQ',raw,offset+i*stride) for i in range(count)]
    def contents(h):
        if h[1]==8 or h[4]+h[5]>len(raw):raise ValueError('native ELF payload missing')
        return raw[h[4]:h[4]+h[5]]
    tables=[h for h in headers if h[1]==2]
    if len(tables)!=1:raise ValueError('one native symbol table required')
    table=tables[0]
    if table[9]!=24 or table[5]%24 or table[6]>=count or headers[table[6]][1]!=3:
        raise ValueError('invalid native symbol table')
    strings=contents(headers[table[6]]);symbols=contents(table);found=[]
    for p in range(0,len(symbols),24):
        n,info,other,index,value,size=struct.unpack_from('<IBBHQQ',symbols,p)
        if n>=len(strings) or strings.find(b'\0',n)<0:raise ValueError('invalid native symbol name')
        if strings[n:strings.index(b'\0',n)]!=name.encode():continue
        if info&15!=1 or not 0<index<count or not size:raise ValueError('native match table must be a defined object')
        h=headers[index]
        if value<h[3] or value+size>h[3]+h[5] or not h[2]&2:
            raise ValueError('native object outside allocated section')
        section=contents(h);start=value-h[3];found.append((section[start:start+size],value))
    if len(found)!=1:raise ValueError('missing or ambiguous native match table object')
    data,address=found[0]
    return data,headers,address


def relocated_table(raw, data, headers, address):
    result=bytearray(data);seen=set()
    for h in headers:
        if h[1]!=4:continue  # SHT_RELA, used by the native relocatable kernel.
        if h[9]!=24 or h[5]%24 or h[4]+h[5]>len(raw):
            raise ValueError('invalid native relocation section')
        for pos in range(h[4],h[4]+h[5],24):
            offset,info,addend=struct.unpack_from('<QQq',raw,pos)
            if not address<=offset<address+len(data):continue
            relative=offset-address
            if (info!=1027 or relative%200!=192 or relative>=len(data)-200
                    or relative in seen or struct.unpack_from('<Q',data,relative)[0]):
                raise ValueError('unsupported/ambiguous native OF relocation')
            seen.add(relative)
            struct.pack_into('<Q',result,relative,addend&((1<<64)-1))
    return bytes(result),len(seen)


def compatibilities(data, headers, require_data):
    # Native struct of_device_id: name[32], type[32], compatible[128], pointer.
    # This v1 proof deliberately supports compatible-only ARM64 tables.
    if not data or len(data)%200 or data[-200:]!=bytes(200):
        raise ValueError('invalid native OF table size or terminal record')
    result=[]
    for pos in range(0,len(data)-200,200):
        row=data[pos:pos+200]
        if row[:64]!=bytes(64):raise ValueError('name/type matching needs a separate native proof')
        field=row[64:192];end=field.find(b'\0')
        if end<=0 or any(field[end:]):raise ValueError('invalid native compatible field')
        name=field[:end].decode('ascii')
        if not re.fullmatch(r'[A-Za-z0-9_,.+-]+',name) or name.lower() in {v.lower() for v in result}:
            raise ValueError('invalid or duplicate native compatible')
        pointer=struct.unpack_from('<Q',row,192)[0]
        if require_data and (not pointer or not any(h[2]&2 and h[3]<=pointer<h[3]+h[5] for h in headers)):
            raise ValueError('native match data absent or outside linked kernel')
        result.append(name)
    return result


def verify(raw, tree, table, nodes, require_data=True):
    if type(require_data) is not bool or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',table) or not nodes or len(set(nodes))!=len(nodes):
        raise ValueError('invalid native binding request')
    data,headers,address=symbol_bytes(raw,table)
    resolved,relocations=relocated_table(raw,data,headers,address)
    names=compatibilities(resolved,headers,require_data)
    checked=[]
    for node in nodes:
        ancestors=[node]
        while ancestors[-1]!='/':ancestors.append(ancestors[-1].rsplit('/',1)[0] or '/')
        if any(tree.get(n,{}).get('status',b'okay\0') not in [b'okay\0',b'ok\0'] for n in ancestors):
            raise ValueError('native device disabled by DT: '+node)
        value=tree.get(node,{}).get('compatible',b'')
        if not value or not value.endswith(b'\0'):raise ValueError('native device compatible absent')
        candidates=value[:-1].decode('ascii').split('\0')
        matches=[c for c in candidates if c.lower() in {n.lower() for n in names}]
        if not matches:raise ValueError('no compiled native driver match: '+node)
        checked.append({'node':node,'matched-compatible':matches[0]})
    return {'version':1 if require_data else 2,'kernel-elf-sha256':sha(raw),'table':table,'native-table-sha256':sha(data),
        'native-compatible-entries':len(names),'checked-nodes':checked,
        'native-relative-relocations-applied':relocations,
        **({} if require_data else {'match-data-policy':'not-used-by-fixed-driver'}),
        'compiled-compatible-match-proven':True,'runtime-binding-proven':False,'hardware-qualified':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['vmlinux','dtb','out']:p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--table',required=True);p.add_argument('--node',action='append',required=True)
    p.add_argument('--fixed-driver',action='store_true',help='v2 proof for a native fixed driver that consumes no OF match data')
    a=p.parse_args()
    if a.out.exists():raise ValueError('preserve native binding evidence')
    raw=a.dtb.read_bytes();result=verify(a.vmlinux.read_bytes(),properties(raw),a.table,a.node,not a.fixed_driver)
    result['dtb-sha256']=sha(raw);a.out.write_text(json.dumps(result,indent=2)+'\n')
