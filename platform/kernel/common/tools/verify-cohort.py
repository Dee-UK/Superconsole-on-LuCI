#!/usr/bin/env python3
"""Read-only ARM64 module cohort verification; never load modules or rewrite CRCs."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import struct


def sections(data):
    if len(data)<64 or data[:6]!=b'\x7fELF\x02\x01' or struct.unpack_from('<HH',data,16)!=(1,183):
        raise ValueError('expected little-endian ARM64 ELF64')
    offset=struct.unpack_from('<Q',data,40)[0]
    stride,count,names_index=struct.unpack_from('<HHH',data,58)
    if stride!=64 or not count or names_index>=count or offset+count*stride>len(data):
        raise ValueError('invalid ELF section table')
    headers=[struct.unpack_from('<IIQQQQIIQQ',data,offset+i*stride) for i in range(count)]
    def contents(h):
        start,size=h[4:6]
        if start+size>len(data):raise ValueError('truncated ELF section')
        return data[start:start+size]
    names=contents(headers[names_index]);result={}
    for h in headers:
        if h[0]>=len(names):raise ValueError('invalid section name')
        end=names.find(b'\0',h[0])
        if end<0:raise ValueError('unterminated section name')
        name=names[h[0]:end].decode()
        if not name:continue
        if name in result:raise ValueError('duplicate section: '+name)
        if h[1]==8:continue  # SHT_NOBITS has no file payload.
        result[name]=contents(h)
    return result


def module(data):
    blobs=sections(data)
    if '__versions' not in blobs or '.modinfo' not in blobs:raise ValueError('missing module versions or metadata')
    versions=blobs['__versions']
    if not versions or len(versions)%64:raise ValueError('invalid version records')
    imports={}
    for i in range(0,len(versions),64):
        name=versions[i+8:i+64]
        if b'\0' not in name:raise ValueError('unterminated import')
        name=name.split(b'\0',1)[0].decode()
        if not name or name in imports:raise ValueError('empty or duplicate import')
        imports[name]=struct.unpack_from('<Q',versions,i)[0]
    return imports,metadata(blobs)


def metadata(blobs):
    if '.modinfo' not in blobs:raise ValueError('missing module metadata')
    info={}
    for raw in blobs['.modinfo'].split(b'\0'):
        if not raw:continue
        key,sep,value=raw.partition(b'=')
        if not sep:raise ValueError('invalid module metadata')
        info.setdefault(key.decode(),[]).append(value.decode())
    if len(info.get('vermagic',[]))!=1 or len(info.get('name',[]))!=1:raise ValueError('ambiguous module identity')
    return info


def symbol_imports(data):
    """Read ELF import facts independently of the module admission/version mode."""
    blobs=sections(data)
    offset=struct.unpack_from('<Q',data,40)[0]
    stride,count=struct.unpack_from('<HH',data,58)
    headers=[struct.unpack_from('<IIQQQQIIQQ',data,offset+i*stride) for i in range(count)]
    tables=[h for h in headers if h[1]==2]  # SHT_SYMTAB, followed through sh_link.
    if len(tables)!=1:raise ValueError('ambiguous or missing symbol table')
    table=tables[0]
    if table[9]!=24 or table[6]>=count or headers[table[6]][1]!=3:raise ValueError('invalid symbol table link or entry size')
    strings_header=headers[table[6]]
    symbols=data[table[4]:table[4]+table[5]]
    strings=data[strings_header[4]:strings_header[4]+strings_header[5]]
    if not symbols or len(symbols)%24 or not strings:raise ValueError('missing or invalid symbol table')
    strong=set();weak=set()
    for pos in range(0,len(symbols),24):
        name,info,other,index,value,size=struct.unpack_from('<IBBHQQ',symbols,pos)
        if index or info>>4 not in (1,2):continue
        if name>=len(strings):raise ValueError('invalid import name offset')
        end=strings.find(b'\0',name)
        if end<0:raise ValueError('unterminated import name')
        symbol=strings[name:end].decode()
        if not symbol:raise ValueError('empty external import')
        if symbol in strong or symbol in weak:raise ValueError('duplicate external import')
        (strong if info>>4==1 else weak).add(symbol)
    return strong,weak,metadata(blobs)


def unversioned_module(data):
    if '__versions' in sections(data):raise ValueError('versioned module in unversioned cohort')
    return symbol_imports(data)


def origin_inputs(config,origin,kernel_image,symvers,paths,modules):
    if config is None:
        if origin is not None or kernel_image is not None:raise ValueError('origin requires effective config')
        return True,None
    settings=[line for line in config.read_text().splitlines() if line.startswith('CONFIG_MODVERSIONS=') or line=='# CONFIG_MODVERSIONS is not set']
    if len(settings)!=1 or settings[0] not in ('CONFIG_MODVERSIONS=y','CONFIG_MODVERSIONS=n','# CONFIG_MODVERSIONS is not set'):
        raise ValueError('explicit unambiguous MODVERSIONS setting required')
    enabled=settings[0]=='CONFIG_MODVERSIONS=y'
    if enabled:
        if origin is not None or kernel_image is not None:raise ValueError('unversioned origin supplied for versioned config')
        return True,None
    if origin is None or kernel_image is None:raise ValueError('unversioned cohort requires exact build origin and kernel image')
    raw=origin.read_bytes();record=json.loads(raw)
    fields={'schema','build-id','source-commit','archive-manifest-sha256','kernel-config-sha256','symvers-sha256','kernel-image-sha256','modules'}
    if set(record)!=fields or type(record['schema']) is not int or record['schema']!=1:raise ValueError('invalid exact build origin')
    if not isinstance(record['build-id'],str) or not re.fullmatch('[a-z0-9][a-z0-9._-]+',record['build-id']):raise ValueError('invalid origin build identity')
    if not isinstance(record['source-commit'],str) or not re.fullmatch('[0-9a-f]{40}',record['source-commit']):raise ValueError('invalid origin source identity')
    if not isinstance(record['archive-manifest-sha256'],str) or not re.fullmatch('[0-9a-f]{64}',record['archive-manifest-sha256']):raise ValueError('invalid origin archive identity')
    digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    for key,path in [('kernel-config-sha256',config),('symvers-sha256',symvers),('kernel-image-sha256',kernel_image)]:
        if record[key]!=digest(path):raise ValueError('exact build origin differs: '+key)
    inventory={p.relative_to(modules).as_posix():digest(p) for p in paths}
    if not inventory or record['modules']!=inventory:raise ValueError('exact build module inventory differs')
    return False,{'artifact':origin.name,'kernel_image_artifact':kernel_image.name,'sha256':hashlib.sha256(raw).hexdigest(),'build_id':record['build-id'],'source_commit':record['source-commit'],'archive_manifest_sha256':record['archive-manifest-sha256'],'kernel_config_sha256':record['kernel-config-sha256'],'kernel_image_sha256':record['kernel-image-sha256']}


def verify(symvers,modules,release,*,config=None,origin=None,kernel_image=None):
    exports={}
    for line in symvers.read_text().splitlines():
        row=line.split()
        if len(row)<4:raise ValueError('invalid export record')
        if row[1] in exports:raise ValueError('duplicate export owner: '+row[1])
        exports[row[1]]=(int(row[0],16),row[2])
    rows=[];names=set();magic=set();owners=set()
    paths=sorted(modules.rglob('*.ko'))
    if not paths:raise ValueError('empty module cohort')
    versioned,provenance=origin_inputs(config,origin,kernel_image,symvers,paths,modules)
    for p in paths:
        if p.is_symlink():raise ValueError('module symlink')
        data=p.read_bytes()
        if versioned:
            imports,info=module(data);unresolved_weak=[]
        else:
            strong,weak,info=unversioned_module(data)
            missing=strong-exports.keys()
            if missing:raise ValueError('unresolved strong imports: '+str(sorted(missing)))
            imports={n:None for n in strong | (weak & exports.keys())}
            unresolved_weak=sorted(weak-exports.keys())
        name=info['name'][0]
        if versioned != ('modversions' in info['vermagic'][0].split()):raise ValueError('module version mode differs')
        if name in names:raise ValueError('duplicate module: '+name)
        names.add(name);magic.add(info['vermagic'][0]);owners.add(p.stem.replace('-','_'))
        if info['vermagic'][0].split()[0]!=release:raise ValueError('kernel release differs: '+name)
        bad=[n for n,v in imports.items() if n not in exports or (versioned and exports[n][0]!=v)]
        if bad:raise ValueError('CRC or export mismatch in '+name+': '+str(bad))
        rows.append({'path':p.relative_to(modules).as_posix(),'name':name,'sha256':hashlib.sha256(data).hexdigest(),
            'versioned_imports':len(imports) if versioned else 0,'vermagic':info['vermagic'][0],
            'depends':[n for v in info.get('depends',[]) for n in v.split(',') if n],
            'firmware':sorted(set(info.get('firmware',[]))),
            'import_owners':sorted(set(exports[n][1] for n in imports))})
        if not versioned:rows[-1].update({'unversioned_imports_resolved':len(imports),'unresolved_weak_imports':unresolved_weak})
    if len(magic)!=1:raise ValueError('mixed vermagic cohort')
    for row in rows:
        missing=set(n.replace('-','_') for n in row['depends'])-names
        missing|={Path(o).name.replace('-','_') for o in row['import_owners'] if o!='vmlinux'}-owners
        if missing:raise ValueError('missing module providers for '+row['name']+': '+str(sorted(missing)))
    result={'scope':'native module CRC, identity and dependency closure','kernel_release':release,
        'symvers_sha256':hashlib.sha256(symvers.read_bytes()).hexdigest(),'module_count':len(rows),
        'versioned_imports_matching':sum(r['versioned_imports'] for r in rows),'modules':rows,
        'firmware_requirements':sorted({f for r in rows for f in r['firmware']}),
        'firmware_requirements_complete':False,
        'firmware_requirement_scope':'ELF .modinfo only; dynamic requests require source/profile review',
        'firmware_installed':False,'hardware_qualified':False}
    if not versioned:
        result.update({'module-verification-version':2,'scope':'exact archived build origin, export resolution and dependency closure; symbol CRCs unavailable','verification_mode':'unversioned-exact-build-origin','origin':provenance,'unversioned_imports_resolved':sum(r['unversioned_imports_resolved'] for r in rows)})
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--symvers',type=Path,required=True);p.add_argument('--modules',type=Path,required=True)
    p.add_argument('--kernel-release',required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--config',type=Path);p.add_argument('--origin',type=Path);p.add_argument('--kernel-image',type=Path)
    a=p.parse_args()
    if a.output.exists():raise ValueError('output already exists')
    result=verify(a.symvers,a.modules,a.kernel_release,config=a.config,origin=a.origin,kernel_image=a.kernel_image)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('module_count','versioned_imports_matching','firmware_requirements')}))


if __name__=='__main__':main()
