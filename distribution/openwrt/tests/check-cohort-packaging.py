#!/usr/bin/env python3
"""Apply common compatibility patches to a declared OpenWrt source and evaluate real make definitions."""
import argparse,json,re,shutil,shlex,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);p.add_argument('--patches',type=Path,required=True);p.add_argument('--report',type=Path,required=True);a=p.parse_args()
paths=['include/kernel.mk','package/kernel/linux/modules/crypto.mk','package/kernel/linux/modules/lib.mk','toolchain/kernel-headers/Makefile']
cases=[]
def make(text,expected,name,valid=True):
 r=subprocess.run(['make','--no-print-directory','-f','-','check'],input=text+'\ncheck:\n\t@printf "%s\\n" "$(FILES)|$(AUTOLOAD)|$(MODULES_SUBDIR)|$(LINUX_VERSION)|$(LINUX_SOURCE)|$(LINUX_KERNEL_HASH)|$(LINUX_DIR)"\n',text=True,capture_output=True)
 assert (r.returncode==0)==valid,(name,r.stderr)
 if valid: assert r.stdout.strip()==expected,(name,r.stdout,expected)
 cases.append(name)
with tempfile.TemporaryDirectory() as d:
 root=Path(d)
 for rel in paths:
  target=root/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(a.tree/rel,target)
 patches=sorted((a.patches/'kernel').glob('*.patch'))+sorted((a.patches/'toolchain').glob('*.patch'))
 assert len(patches)==3, patches
 for patch in patches:
  subprocess.run(['patch','--batch','--fuzz=0','-d',str(root),'-p1','-i',str(patch.resolve())],check=True,capture_output=True)
 k=(root/paths[0]).read_text();lines=[x for x in k.splitlines() if re.match(r'\s*(LINUX_UNAME_VERSION:=\$\(if \$\(SC_KERNEL_UNAME_VERSION\)|MODULES_SUBDIR:=)',x)]
 assert len(lines)==2,lines
 for version,release in [('6.12.112',''),('6.18.44','6.18.44-sc-mt6890.1'),('6.18.44','6.18.44-sc-mt6990.5')]:
  actual=release or version
  make(f'LINUX_VERSION:={version}\nLINUX_UNAME_VERSION:={version}\nSC_KERNEL_UNAME_VERSION:={release}\n'+'\n'.join(lines),f'||lib/modules/{actual}|{version}|||','module release '+actual)
 for pkg,rel in [('crypto-crc32c',paths[1]),('lib-crc32c',paths[2])]+[('lib-'+c,paths[2]) for c in ['crc-ccitt','crc-itu-t','crc7','crc8','crc16']]:
  s=(root/rel).read_text();body=re.search(r'^define KernelPackage/'+re.escape(pkg)+r'\n(.*?)^endef',s,re.M|re.S).group(1)
  for version in ['6.12.112','6.18.44']:
   new=version.startswith('6.18');name=pkg.removeprefix('lib-')
   if pkg=='crypto-crc32c': file='crypto/'+('crc32c-cryptoapi' if new else 'crc32c_generic')+'.ko';auto='' if new else 'crc32c_generic'
   elif pkg=='lib-crc32c': file='lib/crc/crc32.ko' if new else 'lib/libcrc32c.ko';auto='' if new else 'libcrc32c'
   else:file='lib/'+('crc/' if new else '')+name+'.ko';auto=name
   make(f'LINUX_VERSION:={version}\nLINUX_DIR:=/cohort\nAutoLoad=$(2)\nAutoProbe=$(1)\n'+body,f'/cohort/{file}|{auto}||{version}|||/cohort',pkg+' '+version)
 s=(root/paths[3]).read_text();start=s.index('ifneq ($(SC_TOOLCHAIN_HEADERS_VERSION),)');end=s.index('\nPKG_NAME:=linux',start);body=s[start:end]
 defaults='LINUX_VERSION:=6.18.44\nLINUX_SOURCE:=linux-6.18.44.tar.xz\nLINUX_KERNEL_HASH:=original\nKERNEL_BUILD_DIR:=/kernel\nLINUX_DIR:=/kernel/linux-6.18.44\n'
 make(defaults+body,'|||6.18.44|linux-6.18.44.tar.xz|original|/kernel/linux-6.18.44','default header source unchanged')
 make(defaults+'SC_TOOLCHAIN_HEADERS_VERSION:=6.12.112\nSC_TOOLCHAIN_HEADERS_HASH:=declared\n'+body,'|||6.12.112|linux-6.12.112.tar.xz|declared|/kernel/linux-6.12.112','declared header source')
 make(defaults+'SC_TOOLCHAIN_HEADERS_VERSION:=6.12.112\n'+body,'','missing header hash refused',False)
# Evaluate the real common prebuilt stage macro, without executing its copy command.
with tempfile.TemporaryDirectory() as d:
 root=Path(d);common=root/'target/linux/superconsole-common';common.mkdir(parents=True)
 source=Path(__file__).resolve().parents[1]/'targets/common'
 shutil.copyfile(source/'cohort-kmod-packaging.mk',common/'cohort-kmod-packaging.mk')
 text=f'TOPDIR:={root}\nSC_KERNEL_COHORT:=/admitted\nLINUX_DIR:=/stage\nLINUX_VERSION:=6.18.44\nLINUX_UNAME_VERSION:=6.18.44-sc-mt6990.5\nLINUX_KARCH:=arm64\ninclude {source / "prebuilt-kernel.mk"}\n$(info $(Kernel/Prepare))\ncheck:;@:\n'
 r=subprocess.run(['make','--no-print-directory','-f','-','check'],input=text,text=True,capture_output=True,check=True)
 assert shlex.split(r.stdout)[1:]==['/admitted','/stage','6.18.44-sc-mt6990.5','arm64'],r.stdout
 cases.append('actual prebuilt stage receives full cohort release')
a.report.write_text(json.dumps({'passed':True,'cases':cases,'kernel_compilation':False,'device_access':False},indent=2)+'\n');print('PASS',len(cases),'actual make packaging cases; source patches apply without fuzz')
