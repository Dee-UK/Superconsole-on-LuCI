#!/usr/bin/env python3
"""Read positive native ARM64 module export/relocation facts; never load code."""
import re
import runpy
import struct
from pathlib import Path

COMMON=runpy.run_path(str(Path(__file__).with_name('verify-cohort.py')))


def exports(raw):
    COMMON['sections'](raw)  # Native ET_REL/AArch64 and bounded section admission.
    off=struct.unpack_from('<Q',raw,40)[0];stride,count,names_index=struct.unpack_from('<HHH',raw,58)
    headers=[struct.unpack_from('<IIQQQQIIQQ',raw,off+i*stride) for i in range(count)]
    def data(h):
        if h[1]==8 or h[4]+h[5]>len(raw):raise ValueError('module section has no bounded file payload')
        return raw[h[4]:h[4]+h[5]]
    def string(blob,index,namespace=False):
        if not 0<=index<len(blob):raise ValueError('module string outside section')
        end=blob.find(b'\0',index)
        if end<0 or end-index>255:raise ValueError('unterminated/oversized module string')
        value=blob[index:end].decode('ascii')
        if not re.fullmatch(r'[A-Za-z_0-9]*' if namespace else r'[A-Za-z_][A-Za-z_0-9.]*',value):
            raise ValueError('invalid module export string')
        return value
    names=data(headers[names_index])
    def section_name(h):
        end=names.find(b'\0',h[0])
        if end<0:raise ValueError('invalid module section name')
        return names[h[0]:end].decode('ascii')
    tables=[(i,h) for i,h in enumerate(headers) if h[1]==2]
    if len(tables)!=1:raise ValueError('one native module symbol table required')
    symidx,symh=tables[0]
    if symh[9]!=24 or symh[5]%24 or symh[6]>=count or headers[symh[6]][1]!=3:raise ValueError('bad native symbol table')
    symbols=[struct.unpack_from('<IBBHQQ',data(symh),p) for p in range(0,symh[5],24)]
    strings=data(headers[symh[6]])
    def resolved(rel):
        info,addend=rel;idx,kind=info>>32,info&0xffffffff
        if kind!=261 or idx>=len(symbols):raise ValueError('expected native AArch64 PREL32 relocation')
        n,flags,other,index,value,size=symbols[idx]
        if not 0<index<count or not headers[index][2]&2:raise ValueError('module export refers to undefined/nonallocated symbol')
        offset=value+addend
        if not 0<=offset<headers[index][5]:raise ValueError('module relocation target outside section')
        return index,offset
    result={};matched=0
    for idx,h in enumerate(headers):
        label=section_name(h)
        if label not in ['__ksymtab','__ksymtab_gpl']:continue
        matched+=1;table=data(h)
        if not h[2]&2 or not table or len(table)%12 or any(table):raise ValueError('unexpected native module export table')
        rels=[r for r in headers if r[1]==4 and r[7]==idx]
        if len(rels)!=1 or rels[0][6]!=symidx or rels[0][9]!=24 or rels[0][5]%24:
            raise ValueError('one correctly linked native export relocation table required')
        reloc={}
        for p in range(0,rels[0][5],24):
            offset,info,addend=struct.unpack_from('<QQq',data(rels[0]),p)
            if offset>=len(table) or offset%4 or offset in reloc:raise ValueError('invalid/duplicate module export relocation')
            reloc[offset]=(info,addend)
        mandatory={p+d for p in range(0,len(table),12) for d in [0,4]}
        if not mandatory.issubset(reloc):raise ValueError('incomplete native module value/name relocations')
        for pos in range(0,len(table),12):
            value_index,value_offset=resolved(reloc[pos]);name_index,name_offset=resolved(reloc[pos+4])
            name=string(data(headers[name_index]),name_offset);namespace=''
            if pos+8 in reloc:
                ns_index,ns_offset=resolved(reloc[pos+8]);namespace=string(data(headers[ns_index]),ns_offset,True)
            witnesses=[]
            for n,flags,other,index,value,size in symbols:
                # Retained modules may localise their defined symbols after
                # linking. The native export relocation, name and value still
                # provide the witness; STB_LOCAL does not make it an import.
                if (index==value_index and value==value_offset and flags&15 in [1,2]
                        and n and string(strings,n)==name):witnesses.append(n)
            if len(witnesses)!=1 or name in result:raise ValueError('export symbol identity missing/ambiguous')
            result[name]={'section':section_name(headers[value_index]),'section-offset':value_offset,
                'namespace':namespace,'GPL-only':label=='__ksymtab_gpl','native-relocations-checked':3 if pos+8 in reloc else 2}
    if not matched or not result:raise ValueError('native module export table absent')
    return result
