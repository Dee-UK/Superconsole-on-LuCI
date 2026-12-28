"""Offline release inspection. No modem profile, unit data or overlay capture required."""
from pathlib import Path
from hashlib import sha256
import gzip
import io
import json
import re
import struct
import subprocess
import tarfile

def check(ok, name):
    if not ok:
        raise ValueError(name)

def inspect(name, data):
    forbidden = rb'-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|\$(?:1|5|6)\$[A-Za-z0-9./]{1,16}\$[A-Za-z0-9./]{20,}|(?:ssh-ed25519|ssh-rsa) AAAA[A-Za-z0-9+/]{40,}'
    check(not re.search(forbidden, data), 'credential in '+name)
    check(not any(x in name for x in ('authorized_keys','_host_key','trial-adb','trial-return','dropbear-y5','etc/init.d/y5-ssh')), name)

def archive(blob):
    with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
        items={}
        for m in tar:
            check(not m.name.startswith('/') and '..' not in Path(m.name).parts, m.name)
            if m.isdir():
                continue
            check(m.isfile() and m.name not in items, m.name)
            items[m.name]=tar.extractfile(m).read()
        return items

def sha(data):
    return sha256(data).hexdigest()

def pin(name):
    return re.search(r'\b'+name+r'\s*=\s*"([0-9a-f]{64})"',Path('release.go').read_text())[1]

stock=Path('payload/app.ipk').read_bytes()
check(sha(stock)==pin('stockSHA'), 'stock IPK')
ipk=archive(stock)
files=archive(ipk['data.tar.gz'])
manifest=files['usr/share/superconsole/FILES.sha256']
check(sha(manifest)==pin('filesSHA'),'stock manifest')
for line in manifest.decode().splitlines():
    digest,name=line.split('  ')
    check(sha(files[name])==digest,name)
for name,data in {**files, **archive(ipk['control.tar.gz'])}.items():
    inspect(name,data)
print('Stock files checked',len(files))

boot=gzip.decompress(Path('payload/boot.img.gz').read_bytes())
check(sha(boot)==pin('bootSHA') and boot[:8]==b'ANDROID!' and len(boot)==32<<20,'boot')
size=struct.unpack_from('<I',boot,8)[0]
check(sha(boot[2048:2048+size])=='9273e7d87f502a9b8cc4081999a64bc09a23fe486ae4246bda0c4bc7652bca1c','770c kernel')
dt=boot[2048+size:8974336]
check(b'mediatek,hw-remap-sync' in dt and b'root=/dev/mmcblk0p32 ' in dt,'DT')
for label in (b'local-mac-address',b'mac-address',b'serial-number',b'y5_trial_return'):
    check(label not in dt,label)
inspect('boot',boot)
root=gzip.decompress(Path('payload/root.img.gz').read_bytes())
check(sha(root)==pin('rootSHA') and len(root)==64<<20, 'root')
at=(struct.unpack_from('<Q',root,40)[0]+65535)&~65535
check(sha(root[:at])==pin('romSHA') and root[at+1080:at+1082]==b'\x53\xef','overlay offset')
check(root.count(b'root:'+b'!'*120+b':')==1,'password template')
inspect('overlay',root[at:])
Path('build').mkdir(exist_ok=True)
img=Path('build/audit.squashfs')
img.write_bytes(root[:at])
def read(name):
    return subprocess.check_output(['unsquashfs','-cat',img,name])
names=[]
for line in subprocess.check_output(['unsquashfs','-ll',img],text=True).splitlines():
    if line.startswith('-'):
        names.append(line.split('squashfs-root/',1)[1])
check(len(names)>900,'incomplete file inventory')
# Read every regular file as one stream. No local extraction of device nodes.
# The pinned musl binary contains its md5crypt self-test vector. Both
# mbedTLS builds contain PEM delimiter strings. All three are identical
# to the non-personalised base. Require those exact binaries here.
base_libs = {
    'lib/libc.so':'df69305a63ff7a94dc870e159f9211b725eec8cafb0c4c7428cfbcb5df99b8b2',
    'usr/lib/libmbedcrypto.so.3.6.7':'4061f681c64ee61ad049d6b513890f27049b01a36cfe7eaefed0c319f05e2ac9',
    'usr/lib/modem-runtime/rg600l/usr/lib/libmbedcrypto.so.2.28.7':'cba34e4afa73a7dd2036c6812a6082825dfbba3cfce0314f8cfbb941c1549095'
}
for name,expected in base_libs.items():
    check(sha(read(name))==expected,name)
inspect('ROM',subprocess.check_output(['unsquashfs','-cat',img,*[n for n in names if n not in base_libs]]))
for name in names:
    inspect(name,b'')
check(read('etc/shadow').startswith(b'root:!:'),'ROM password')
check(read('usr/libexec/y5-install/slots.sh')==Path('firmware/slots.sh').read_bytes(),'selector drift')
for deployed,src in [('usr/libexec/y5-install/start','start'),('etc/init.d/y5-install','y5-install.init'),('etc/uci-defaults/40-y5-radio','capability')]:
    check(read(deployed)==Path('firmware',src).read_bytes(),deployed)
check(sha(read('usr/lib/libqlril.so'))=='273c33c7d869f401be48b5cf386588f7ffa1586cfe2cd8fae7281f30fed89ef9','radio ABI')
mods=[n for n in names if n.endswith('.ko')]
check(len(mods)==8 and all(b'vermagic=6.18.44-sc-mt6890.1' in read(n) for n in mods),'kernel module cohort')
db=dict(re.findall(r'^P:(.+)\nV:(.+)',read('lib/apk/db/installed').decode(),re.M))
check(len(db)==151 and db['luci-base'].startswith('26.') and db['superconsole-radiod']=='0.2.0-r46','installed packages')
check(b"DISTRIB_RELEASE='25.12.6'" in read('etc/openwrt_release'),'OpenWrt')
print('Checked',len(names),'ROM files,',len(mods),'modules,',len(db),'installed packages')
Path('build/packages.json').write_text(json.dumps(db,sort_keys=True,indent=2)+'\n')
