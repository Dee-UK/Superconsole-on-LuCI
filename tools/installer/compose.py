"""Link pinned device installers into one Go module. Never edit source worktrees."""
import hashlib
import json
import runpy
import sys
from pathlib import Path

base = Path(__file__).resolve().parent
root = base.parents[1]
out = base / 'build' / 'local'
templates = runpy.run_path(str(base/'templates.py'))
e5, y5, mc = (Path(v).resolve() for v in sys.argv[1:])
E = 'devices/e5-250ma/flash-tool'
Y = 'devices/y5-210mu/flash-tool'
M = 'devices/mc7510/flash-tool'
R = 'devices/e5-250ma/install/stock-return'

sources = json.loads((base / 'sources.sha256.json').read_text())

def source(folder, path):
    name = f'{folder}/{path}'
    data = (root / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != sources[name]:
        raise SystemExit(f'Installer source changed, review its pin before packaging: {name}')
    return data.decode()

def put(name, data):
    p = out / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data.encode() if isinstance(data,str) else data)

def pinned(name, src, sha):
    data = src.read_bytes()
    if hashlib.sha256(data).hexdigest()!=sha:
        raise SystemExit(f'Incorrect private input: {name}')
    return data

def sans_cli(text, imports):
    text = text[:text.index('func main()')]
    for name in imports:
        text = text.replace(f'\t"{name}"\n','')
    return text

# Shared SSH client and input. Capture the accepted public key for MC7510
# post-restart verification, without a second login for initial admission.
put('go.mod',source(Y,'go.mod').replace('y5-flash','installer'))
for name in ['go.sum','input.go','internal/crypt/crypt.go','internal/crypt/crypt_test.go']:
    put(name,source(Y,name))
s = source(Y,'ssh.go').replace('func signIn(in *input,','func signIn(in *input, observed *ssh.PublicKey,')
s = s.replace('got := ssh.FingerprintSHA256(key)','*observed = key\n\t\t\tgot := ssh.FingerprintSHA256(key)')
s=s.replace('fingerprint string) (*ssh.Client, error)', 'fingerprint string, onlyEd ...bool) (*ssh.Client, error)')
s=s.replace('if len(keys) > 0 {','if len(onlyEd)>0 && onlyEd[0] { cfg.HostKeyAlgorithms=[]string{ssh.KeyAlgoED25519} }; if len(keys) > 0 {')
put('ssh.go',s)
put('ssh_test.go',source(Y,'ssh_test.go').replace('signIn(answers(""),','signIn(answers(""), new(ssh.PublicKey),')
    .replace('slots + modem, string(app), string(root), string(boot)','probe, modem, string(bundle)'))

# The E5 Go transaction and the existing stock adapter.
put('e5.go',sans_cli(source(E,'main.go'),['os','time','flag']))
for name in ['handoff_test.go','tunnel.go','stock-a.sh']:
    put(name,source(E,name))
for name in ['openwrt','button.js','openwrt-return.init','install.sh']:
    put(name,source(R,name))
e5app=pinned('E5 app', e5/'build/app.ipk','c694c92293df4caf4ed991025e9a11a0eb0bd9d4d084ab2abd6a2474795185fc')
firmware=pinned('E5 firmware',e5/'build/firmware.gz','e9856b7b188d2077809630c1f6f021bf44618b7c8db307241f1ecbe69e28ef46')
ep=templates['make']('e5',firmware,put,e5app)
wired=templates['make']('wired',firmware,put)
early={s['sha'] for s in wired['sources']}
delayed={s['paths'][0] for s in ep['sources'] if s['sha'] not in early}
if delayed!={'usr/bin/atcid','usr/bin/ql_ril_service'} or len(early)!=352:
    raise ValueError('unexpected E5 initial inputs')

def change(s,old,new):
    if s.count(old)!=1: raise ValueError("adapter source changed: "+old[:60])
    return s.replace(old,new)

# Preserve the signed kernel. Only build the app and UBI after the original
# stock preflight, including when A would otherwise prepare B and reboot.
release=source(E,'release.go').replace('superconsole/e5-flash/', 'superconsole/installer/')
release=release[:release.index('const (')]+"""
const bootSHA = "d56da6e8216d3ba846f8c2542c41cd8f7bbee139fb8befcc0bcf107da61b983d"
const filesSHA = "9276fa1e0e972915c449dd9fa6b9db3070d4d5b734c6f5c1f4c2703efbb44d19"
//go:embed boot.img.gz
var bundle []byte
"""+release[release.index('//go:embed modem.sh'):]
release=release[:release.index('raw, err :=')]+"""
 boot,err:=io.ReadAll(io.LimitReader(z,(32<<20)+1))
 if err!=nil || digest(boot)!=bootSHA{return nil,errors.New("damaged E5 boot image")}
 out:=[]file{{"boot_a.img",boot},{"boot.sha256",[]byte(bootSHA+"\\n")}}
 """+release[release.index('sum := sha256.New()'):]
put('release.go',release)
handoff=source(E,'handoff.go').replace('"time"','"time"\n "superconsole/installer/internal/owner"')
handoff=change(handoff,'files []file, bhost string','files []file, bhost, directory string')
handoff=change(handoff,'switch out {',"""
 if out!="READY b" && out!="PREPARE b" {return errors.New("unrecognised E5 preflight response")}
 root,app,e:=owner.Assemble(run,"e5",directory,check)
 if e!=nil{return e}
 if !check{files=append(files,file{"rootfs_a.ubi",root},file{"app.ipk",app})}
 switch out {""")
handoff=handoff.replace('func connectB(', 'func connectPinned(').replace('authenticate stock B at','authenticate router at').replace('stock B unreachable','router unreachable')
handoff+='\nfunc connectB(addr string,key ssh.Signer,pin ssh.PublicKey,until time.Time)(*ssh.Client,error){return connectPinned(addr,key,pin,until)}\n'
put('handoff.go',handoff)
modem=source(E,'modem.sh')
oldrom='2b9318a789a078dc77c1a441fc2f03be5e366d00a5cac01c7f3160a77e256b4b'
modem=change(modem,oldrom,ep['romSHA'])
# Continue to recognise the former pinned ROM for status and switching only.
modem=change(modem,'match /dev/ubi0_0 "$rom"',f'''actual=$(sha256sum /dev/ubi0_0 | cut -d" " -f1)
        [ "$actual" = "$rom" ] || [ "$actual" = "{oldrom}" ] || [ "$actual" = "688270631d489d3dfaea7258a890abebc9446520642b1ee5730a48a1f91a7d36" ] || fail "unrecognised OpenWrt root"''')
modem=change(modem,'data_bytes 12394496','data_bytes '+str(ep['romSize']))
# Share the admission code and the A-only portion of the qualified NAND writer.
# Keep all of the stock installer and its return adapter out of this path.
guard=modem[:modem.index("app_ok() {")]
guard=change(guard, 'rom='+ep['romSHA'], 'rom='+wired['romSHA'])
guard=change(guard, '        [ "$actual" = "$rom" ] ||', '        [ "$actual" = "$rom" ] || [ "$actual" = "' + ep['romSHA'] + '" ] ||')
modem=change(modem, '        [ "$actual" = "$rom" ] ||', '        [ "$actual" = "$rom" ] || [ "$actual" = "' + wired['romSHA'] + '" ] ||')
put('modem.sh',change(modem,'space /tmp 65536','space /tmp 73728'))
cleanup=modem[modem.index('cleanup() {'):modem.index('install_a() {')]
writer=modem[modem.index('    idle\n    ubiformat /dev/mtd29'):modem.index('    sh install.sh')]
writer=change(writer, 'data_bytes '+str(ep['romSize']),'data_bytes '+str(wired['romSize']))
runpy.run_path(str(base/'e5local/build.py'))['build'](base,out,ep)
put('factory.sh',guard+'identify\n'+(base/'factory.sh').read_text())
put('finish.sh',guard+'identify\n'+(base/'finish.sh').read_text())
put('wired.sh',guard+cleanup+'install_a() {\n'+writer+'}\n'+(base/'wired.sh').read_text())
etests=source(E,'main_test.go').replace('[][]byte{app, bundle}', '[][]byte{bundle}')
etests=etests.replace('"os"', '"os"\n "path/filepath"\n "superconsole/installer/internal/owner"')
etests=change(etests,'files, e := payload()',"""
 files,e:=payload()
 if e!=nil{t.Fatal(e)}
 image,app,e:=owner.Assemble(nil,"e5",filepath.Join(os.Getenv("SC_TEST_INPUTS"),"e5"),false)
 files=append(files,file{"rootfs_a.ubi",image},file{"app.ipk",app})""")
put('main_test.go',etests)

# Keep adapter package namespaces separate and use the common console reader.
prompt = 'type input struct { line, secret func(string)(string,error) }\n'
y = source(Y,'main.go')
yt = sans_cli(y,['os','time','flag']).replace('package main','package y5').replace('"fmt"','"fmt"\n "io"')
status = y[y.index('if *status {'):y.index('mode := "install"')].replace('if *status {','if mode=="status" {')
for name, sha in {
    'app.ipk':'4ce4961a6feb47c29e2e4122b5a2880c7255fc1506eb6517f2052aa3918cb2ff',
    'boot.img.gz':'9a8473564dcc0ee5ccff7fe5cf5723b4aeca5fee4df9fcfa39771e1d09888260',
}.items():
    put('internal/y5/payload/'+name,pinned(name,y5/'payload'/name,sha))
yp=templates['make']('y5',pinned('Y5 root',y5/'payload/root.img.gz',
    '5be7439e23ce00c4b46a31efd6ff9eaadb2127415b6e131837f61c3a92652635'),put)
yr=source(Y,'release.go').replace('package main','package y5').replace('superconsole/y5-flash/','superconsole/installer/')
yr=change(yr,'7798784',str(yp['romSize']))
yr=change(yr,'3c1ce66ccbba59c874625da75b9bccd7d0f1a3043b6ae35e168010bf207fb7f6',yp['romSHA'])
yr=change(yr,'0c80e12081f7dc3e47bca1405d3f79f80ee4b9d5f6a1f3e464e70ce18aedcaa7',yp['final'])
yr=yr[:yr.index('//go:embed payload/root')]+yr[yr.index('//go:embed firmware/slots'):]
yr=change(yr,'func checkedRoot()', 'func checkedRoot(image []byte)')
yr=yr[:yr.index('image, err := expand(root')]+'''if len(image)!=64<<20 || digest(image)!=rootSHA{return nil, errors.New("assembled root integrity check failed")}
 '''+yr[yr.index('if digest(image[:romSize])'):]
put('internal/y5/release.go',yr)
yt=yt.replace('"fmt"', '"fmt"\n "superconsole/installer/internal/owner"')
yt=change(yt,'Y5-210MU checks passed.', 'Y5-210MU firmware and slot checks passed.')
yt=change(yt,'check bool, image []byte','check bool, directory string')
yt=change(yt,'confirm := "INSTALL"',"""
 var image []byte
 if mode=="install"{
  image,_,err=owner.Assemble(run,"y5",directory,check)
  if err!=nil{return err}
  if !check {if _,err=checkedRoot(image);err!=nil{return err}}
 }
 confirm := "INSTALL" """)
put('internal/y5/adapter.go',yt+prompt+"""
type runFunc = func(string,io.Reader)(string,error)
func Verify()error{
 if digest(app)!=stockSHA{return errors.New("stock app integrity check failed")}
 if _,err:=expand(boot,32<<20,bootSHA);err!=nil{return err}
 return owner.Verify("y5")
}
func Run(run runFunc,line,secret func(string)(string,error),mode string,check bool,directory string)error{
 if err:=Verify();err!=nil{return err}
 """+status+"""
 return install(run,&input{line,secret},mode,check,directory)
}
""")
for name in ['modem.sh','firmware/slots.sh','firmware/capability']:
    data=source(Y,name)
    if name=='modem.sh':
        data=change(data,'prefix "$2" "$ow_size" "$ow_rom"', '''v=$(head -c "$ow_size" "/dev/mmcblk0p$2" | sha256sum)
    [ "${v%% *}" = "$ow_rom" ] || prefix "$2" 7798784 3c1ce66ccbba59c874625da75b9bccd7d0f1a3043b6ae35e168010bf207fb7f6''')
    put('internal/y5/'+name,data)
for name in ['owner.go','owner_test.go']:
    put('internal/owner/'+name,(base/name).read_bytes())
pins={n:hashlib.sha256((out/'internal/owner'/n).read_bytes()).hexdigest()
      for n in ('e5.json','e5.gz','wired.json','wired.gz','y5.json','y5.gz','app.gz','control.tar.gz')}
put('internal/owner/pins.go','package owner\nvar pins = map[string]string'+json.dumps(pins)+'\n')

# MC7510 retains its ZTE-specific password format and post-reboot observer.
for name in ['crypt/crypt.go','crypt/crypt_test.go','modem/facts.go','modem/facts_test.go','modem/connect.go']:
    put('internal/zte/internal/'+name,source(M,'internal/'+name))
put('internal/zte/internal/modem/session.go','''package modem
import "golang.org/x/crypto/ssh"
func(t *Target) Adopt(c *ssh.Client,key ssh.PublicKey)*Modem{
 t.hostKey=key
 return &Modem{client:c}
}
''')
m = source(M,'cmd/install/main.go')
mt = sans_cli(m,['os','flag','runtime']).replace('package main','package zte')
mt = mt.replace('"embed"', '"embed"\n "crypto/sha256"\n "golang.org/x/crypto/ssh"')
mt = mt.replace('superconsole/mc7510-flash/', 'superconsole/installer/internal/zte/')
mt += prompt + m[m.index('func say('):]
mt = mt.replace('func install(target *modem.Target,','func install(m *modem.Modem,target *modem.Target,')
mt = mt[:mt.index('m, err := target.Connect()')] + mt[mt.index('defer m.Close()'):]
pins = {
    'scripts.tar.gz':'45e64c3a53c737a5f9f0199334f28ea3ad5c03345353c6a17b79ebe724c6aa42',
    'system.tar.gz':'6167d8ad36670a404f5642423f019de76da4186e31fb6a614e263d5f7bdb5cd1',
    'release.json':'509fa822888640f86ca7323b5d4aa3332d0d0b45fdbd3fdf3dac94b10e5ae84e'
}
mt += '''
func Verify()error{
 for name,pin:=range map[string]string{
'''
for name,sha in pins.items():
    put('internal/zte/payload/'+name,pinned(name,mc/'cmd/install/payload'/name,sha))
    mt += f'"{name}":"{sha}",\n'
mt += '''}{
 data,err:=payload.ReadFile("payload/"+name)
 if err!=nil||fmt.Sprintf("%x",sha256.Sum256(data))!=pin{return errors.New("MC7510 payload damaged")}
 }
 return nil
}
func Run(c *ssh.Client,key ssh.PublicKey,host,port,user,path string,line,secret func(string)(string,error),check bool)error{
 if err:=Verify();err!=nil{return err}
 target:=&modem.Target{Host:host,Port:port,User:user,KeyFile:path}
 data,err:=payload.ReadFile("payload/release.json");if err!=nil{return err}
 var r release
 if err=json.Unmarshal(data,&r);err!=nil{return err}
 return install(target.Adopt(c,key),target,r,&input{line,secret},check)
}
'''
put('internal/zte/adapter.go',mt)
for name in ['wired.go','wired_test.go','installer.go','installer_test.go','detect.sh','er701.sh','er701_test.go']:
    put(name,(base/name).read_bytes())
# Preserve the Y5 negative and password tests under the shared prompt API.
tests = source(Y,'main_test.go').replace('package main','package y5')
tests = tests.replace('return &input{lines: bufio.NewReader(strings.NewReader(s))}', '''
 reader:=bufio.NewReader(strings.NewReader(s))
 next:=func(string)(string,error){v,e:=reader.ReadString('\\n');return strings.TrimSpace(v),e}
 return &input{next,next}''')
tests=tests.replace('"os"', '"os"\n "path/filepath"\n "superconsole/installer/internal/owner"')
tests=tests.replace('image, e := checkedRoot()', 'image,_,e:=owner.Assemble(nil,"y5",fixtures(t),false)')
tests=change(tests,'tc.check, nil)', 'tc.check, fixtures(t))')
tests=change(tests,'false, image)', 'false, fixtures(t))')
tests=change(tests,'clean := false','if _,e=checkedRoot(image);e!=nil{t.Fatal(e)};clean := false')
tests+='\nfunc fixtures(t *testing.T)string{t.Helper();d:=os.Getenv("SC_TEST_INPUTS");if d==""{t.Skip("run pack.sh for private fixtures")};return filepath.Join(d,"y5")}\n'
put('internal/y5/main_test.go',tests)

for rev, model, exe in [(E,'E5-250MA','e5-installer'), (Y,'Y5-210MU','y5-installer'), (M,'MC7510','mc7510-installer')]:
    guide = source(rev,'OWNER-README.txt').replace(exe, 'superconsole-installer')
    if rev == M:
        guide = guide[:guide.index('  Windows   Open')] + '  Follow START-HERE.txt for your computer.\n\n' + guide[guide.index('It asks for the modem'):]
    if rev==E:
        guide=guide[guide.index('Start here'):]
    if rev==Y:
        guide=guide[guide.index('Start with --check.'):]
    if rev==E:
        guide=(base/'E5-KEEP-STOCK.txt').read_text()+'\n\nLEGACY MODE ONLY (without --e5-keep-stock, modifies B)\n\n'+guide
    if rev==Y:
        guide=f"""SuperConsole Installer | {model} | Private test build

Read START-HERE.txt before continuing. Run --check on stock first.
After the firmware checks, the installer checks 36 radio and APN inputs.
If no candidate matches, it lists each path and the reason it failed.
Missing means the path was absent. Inaccessible means the path could
not be inspected or read. A different SHA-256 means the contents differ.
Stop on a failure. Keep the report for support. No file contents are
downloaded by --check. Installation uses binary SSH and needs no base64.
A matching local source is optional. If used, include --runtime-dir PATH
in both --check and installation.

"""+guide
    put('guides/'+model+'.txt',guide)
