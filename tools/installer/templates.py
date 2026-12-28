"""Generate redacted installation templates in the ignored build directory.

All inputs are checked by compose.py before parsing. No proprietary file is
a Go source input. Only final-image pins, exact filesystem locations and
blank ranges survive. Never use paths or hashes supplied by the router.
"""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import tarfile
import tempfile
import zlib

MARK = b'# START OF DATA - DO NOT MODIFY\n#\n'
PEB, DATA = 262144, 8192
LEB = PEB - DATA


def sha(b):
    return hashlib.sha256(b).hexdigest()


def must(ok, reason):
    if not ok:
        raise ValueError(reason)


def pseudo(path, work):
    out = work/'tree.pf'
    if out.exists():
        out.unlink()
    subprocess.run(['unsquashfs','-pf',out,path],stdout=subprocess.DEVNULL,check=True)
    return out.read_bytes().split(MARK,1)


def inventory(header, data):
    tree = {}
    for line in header.decode().splitlines():
        if line.startswith('#') or not line:
            continue
        path, kind, *attrs = line.split()
        if kind == 'R':
            length, pos = map(int,attrs[4:6])
            tree[path] = (attrs[:5],sha(data[pos:pos+length]))
        else:
            tree[path] = (kind,attrs)
    return tree


def stock_paths(path):
    if path.startswith('usr/lib/modem-runtime/rg600l/'):
        return [path.split('rg600l/')[1],path]
    if '/e5-modem-compat/' in path:
        rel = path.split('/e5-modem-compat/')[1]
        if rel.startswith(('lib/','bin/')):
            return ['usr/'+rel,rel,path]
    if path.startswith('lib/firmware/mediatek/'):
        return [path,'lib/firmware/'+path.split('/')[-1]]
    return [path]


def remaster(image, model, work, factory):
    src = work/'source.img'
    src.write_bytes(image)
    header, original = pseudo(src,work)
    if factory:
        header,original=factory.customize(header,original)
    if model == 'wired':
        # The initial E5 filesystem deliberately lacks the two radio programs.
        # No placeholders, executable stubs, or stock service edits.
        late = {'usr/lib/e5-modem/e5-modem-compat/bin/'+name for name in ('atcid','ql_ril_service')}
        kept, skipped, data = [], set(), bytearray()
        for line in header.decode().splitlines():
            if ' R ' in line:
                fields = line.split()
                path = fields[0]
                if path in late:
                    skipped.add(path)
                    continue
                length, start = map(int,fields[6:8])
                raw = original[start:start+length]
                if path == 'etc/config/e5radio':
                    must(raw.count(b"option enabled '1'") == 1, 'unexpected radio defaults')
                    raw = raw.replace(b"option enabled '1'", b"option enabled '0'")
                    skipped.add(path)
                fields[7] = str(len(data))
                data.extend(raw)
                line = ' '.join(fields)
            kept.append(line)
        must(skipped == late | {'etc/config/e5radio'}, 'wrong E5 initial file set')
        header, original = ('\n'.join(kept)+'\n').encode(), bytes(data)
    redacted = bytearray(original)
    gaps = {}
    for line in header.decode().splitlines():
        if ' R ' not in line:
            continue
        name,kind,tm,mode,uid,gid,n,start,sparse = line.split()
        # Whole radio islands, not just the most visible libraries.
        if not name.startswith(('lib/firmware/mediatek/', 'vendor/', 'usr/lib/e5-modem/',
                                'usr/lib/e5-radio/', 'usr/lib/modem-runtime/rg600l/',
                                'usr/lib/libql', 'usr/lib/libmipc', 'etc/default_apn.json')):
            continue
        start,n = int(start),int(n)
        raw = original[start:start+n]
        # Our build manifests and launcher scripts are already part of the project.
        if factory and name.endswith(('/e5-modem-compat/MANIFEST.json','/e5-modem-compat/list-libraries')):
            continue
        if raw == b'\n':
            continue
        must(n>=12 and re.fullmatch(r'[A-Za-z0-9_+./-]+',name),name)
        key = sha(raw)
        entry = gaps.setdefault(key,{'sha':key,'size':n,'paths':[], 'data':raw})
        for path in stock_paths(name):
            if path not in entry['paths']:
                entry['paths'].append(path)
        redacted[start:start+n] = hashlib.shake_256(key.encode()).digest(n)
    required = {'libqlril.so','libqlnet.so','libmipc_msg.so','ccci_mdinit','atcid'}
    if model == 'wired': required.remove('atcid')
    must(required <= {p.split('/')[-1] for i in gaps.values() for p in i['paths']},'missing radio inventory')
    # Incompressible placeholders and no fragments give each file a single
    # literal range. Require exact placement, then compare every rebuilt inode.
    pf = work/'safe.pf'
    pf.write_bytes(header+MARK+redacted)
    rompath = work/'new.squashfs'
    subprocess.run(['mksquashfs','-',rompath,'-pf',pf,'-comp','xz','-b','262144',
                    '-no-fragments','-no-xattrs','-noappend','-no-progress',
                    '-mkfs-time','1792273538','-processors','4'],check=True,stdout=subprocess.DEVNULL)
    blank = bytearray(rompath.read_bytes())
    full = bytearray(blank)
    for key,entry in gaps.items():
        marker = hashlib.shake_256(key.encode()).digest(entry['size'])
        start = blank.find(marker)
        must(start>=0 and blank.find(marker,start+1)<0,entry['paths'][0])
        entry['offset']=start
        full[start:start+len(marker)]=entry['data']
        blank[start:start+len(marker)]=bytes(len(marker))
    rompath.write_bytes(full)
    must(inventory(*pseudo(rompath,work))==inventory(header,original),'remastered filesystem differs')
    print(model,len(gaps),'unique owner inputs,',len(full),'bytes remastered, all file contents and modes verified',flush=True)
    return blank,full,list(gaps.values())


def crc(data):
    return struct.pack('>I',zlib.crc32(data)^0xffffffff)


def ubi(base,rom):
    # Match the accepted static root / dynamic overlay layout. Preserve 172
    # total reserved LEBs, leaving the original bad-block and free reserve.
    count=(len(rom)+LEB-1)//LEB
    must(0<count<=96 and len(rom)%4096==0,'E5 volume budget exceeded')
    result=bytearray(base[:2*PEB])
    for off in (DATA,PEB+DATA):
        for idx,blocks in enumerate((count,172-count)):
            p=off+idx*172
            struct.pack_into('>I',result,p,blocks)
            result[p+168:p+172]=crc(result[p:p+168])
    for index in range(count):
        chunk=rom[index*LEB:(index+1)*LEB]
        block=bytearray(base[2*PEB:3*PEB])
        struct.pack_into('>I',block,4108,index)
        struct.pack_into('>II',block,4116,len(chunk),count)
        block[4128:4132]=crc(chunk)
        block[4156:4160]=crc(block[4096:4156])
        block[DATA:]=chunk.ljust(LEB,b'\xff')
        result.extend(block)
    return result


def e5_image(raw):
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        boot=t.extractfile('sysupgrade-e5-250ma/boot_a.img').read()
        base=t.extractfile('sysupgrade-e5-250ma/rootfs_a.ubi').read()
    must(sha(boot)=='d56da6e8216d3ba846f8c2542c41cd8f7bbee139fb8befcc0bcf107da61b983d','E5 boot')
    old=b''.join(base[i+DATA:i+PEB] for i in range(2*PEB,len(base),PEB))[:12394496]
    must(sha(old)=='2b9318a789a078dc77c1a441fc2f03be5e366d00a5cac01c7f3160a77e256b4b','E5 ROM')
    must(ubi(base,old)==base,'UBI writer does not reproduce the original image')
    return boot,base,old


def y5_overlay(original,length,work):
    tail=work/'overlay.ext4'
    tail.write_bytes(original[7798784:])
    def tool(name,*args):
        program=shutil.which(name) or '/opt/homebrew/opt/e2fsprogs/sbin/'+name
        # Match the ext4 superblock and inode timestamps of Y5 kit 0.5.2.
        env = dict(os.environ, E2FSPROGS_FAKE_TIME='1798413482') if name == 'resize2fs' else None
        subprocess.run([program,*args],check=True,stdout=subprocess.DEVNULL,env=env)
    tool('e2fsck','-fn',tail)
    tool('resize2fs',tail,str(((64<<20)-length)//4096))
    tool('e2fsck','-fn',tail)
    overlay=tail.read_bytes()
    must(len(overlay)==(64<<20)-length and overlay[1080:1082]==b'\x53\xef','overlay geometry')
    return overlay


def app_template(ipk,entries):
    with tarfile.open(fileobj=io.BytesIO(ipk)) as t:
        control=t.extractfile('control.tar.gz').read()
        data=gzip.decompress(t.extractfile('data.tar.gz').read())
        must(t.extractfile('debian-binary').read()==b'2.0\n','opkg version')
    clean=bytearray(data)
    changed=0
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        for member in t:
            if member.name.endswith(('/libqlril.so','/libqlnet.so')):
                item=next(v for v in entries if member.name in v['paths'])
                must(t.extractfile(member).read()==item['data'],'E5 stock library mismatch')
                item['app']=member.offset_data
                clean[member.offset_data:member.offset_data+member.size]=bytes(member.size)
                changed+=1
    must(changed==2,'expected both E5 libraries')
    return clean,control,sha(data)


def make(model, firmware, put, ipk=None):
    e=model in ('e5','wired')
    if e:
        boot,base,src=e5_image(firmware)
        put('boot.img.gz',gzip.compress(boot,mtime=0))
    else:
        src=gzip.decompress(firmware)
        must(len(src)==64<<20 and sha(src[:7798784])=='3c1ce66ccbba59c874625da75b9bccd7d0f1a3043b6ae35e168010bf207fb7f6','original Y5 ROM')
    with tempfile.TemporaryDirectory() as folder:
        work=Path(folder)
        factory=runpy.run_path(str(Path(__file__).with_name('e5_stock.py')))['Factory'](pseudo,work) if e else None
        blank,full,inputs=remaster(src,model,work,factory)
        plan={'model':model,'inputs':inputs}
        if e:
            plan['sources']=factory.sources(inputs, wired=model=='wired')
            complete=ubi(base,full)
            safe=bytearray(complete)
            for start in range(2*PEB,len(safe),PEB):
                i=(start//PEB-2)*LEB
                segment=blank[i:i+LEB]
                safe[start+DATA:start+DATA+len(segment)]=segment
            app = b''
            if model == 'e5':
                app,control,app_pin=app_template(ipk,inputs)
                plan.update(appSHA=app_pin,appSize=len(app))
                put('internal/owner/app.gz',gzip.compress(app,mtime=0))
                put('internal/owner/control.tar.gz',control)
        else:
            size=(len(full)+65535)&~65535
            tail=y5_overlay(src,size,work)
            full=full.ljust(size,b'\0')
            complete=full+tail
            safe=blank.ljust(size,b'\0')+tail
        plan.update(size=len(complete),final=sha(complete),romSize=len(full),romSHA=sha(full))
        for item in inputs+plan.get('sources',[]):
            data=item.pop('data')
            if len(data)>1024:
                must(data not in safe and (not e or data not in app),'unredacted input')
            # Temporary fixtures are for the local build tests only.
            if os.environ.get('SC_TEST_INPUTS') and 'source' not in item:
                p=Path(os.environ['SC_TEST_INPUTS'])/model/item['sha']
                p.parent.mkdir(exist_ok=True,parents=True)
                p.write_bytes(data)
        put('internal/owner/'+model+'.json',json.dumps(plan,sort_keys=True,separators=(',',':')))
        put('internal/owner/'+model+'.gz',gzip.compress(safe,compresslevel=6,mtime=0))
        return plan
