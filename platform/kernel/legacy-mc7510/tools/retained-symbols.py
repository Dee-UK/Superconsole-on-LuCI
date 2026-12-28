"""Pinned retained UKL kernel config, kallsyms and positive PREL32 export facts."""
import array,gzip,hashlib,re,struct
SHA = '7887dc8ee7d423085672f55d349c0b698462b4224be31620e5d0b819e1fa50f7'

def inspect(b):
    if hashlib.sha256(b).hexdigest() != SHA:
        raise ValueError('retained UKL kernel differs')
    a=b.index(b'IKCFG_ST');z=b.index(b'IKCFG_ED',a+8)
    text=gzip.decompress(b[a+8:z]).decode()
    config=dict(re.findall(r'^(CONFIG_\w+)=(.*)$',text,re.M))|{n:'n'for n in re.findall(r'^# (CONFIG_\w+) is not set$',text,re.M)}
    start=b.index(b'Tdo_undefinstr')-1
    count=struct.unpack_from('<Q',b,start-8)[0]
    if count != 47726:
        raise ValueError('symbol count differs')
    offsets=struct.unpack_from('<'+'I'*count,b,start-16-count*4)
    if any(x>y for x,y in zip(offsets,offsets[1:])):
        raise ValueError('symbol order differs')
    symbols={};pos=start;markers=[]
    for i,off in enumerate(offsets):
        if i%256==0:markers.append(pos-start)
        length=b[pos];pos+=1;name=b[pos:pos+length].decode('ascii');pos+=length
        if not re.fullmatch(r'[a-zA-Z_.$][a-zA-Z0-9_.$]+',name):
            raise ValueError('invalid symbol')
        symbols[name[1:]]=off
    if list(struct.unpack_from('<'+'I'*len(markers),b,(pos+7)&~7)) != markers:
        raise ValueError('symbol markers differ')
    return config,symbols,offsets

def exported(b,symbols,names):
    wanted={}
    for name in names:
        pos=0
        while (pos:=b.find(name.encode()+b'\0',pos))>=0:
            if not pos or b[pos-1]==0:wanted.setdefault(pos,[]).append(name)
            pos+=1
    words=array.array('i',b[:len(b)//4*4])
    if struct.pack('=I',1)!=struct.pack('<I',1):words.byteswap()
    found={}
    for i,rel in enumerate(words):
        if not i:continue
        for name in wanted.get(i*4+rel,[]):
            if (i-1)*4+words[i-1]==symbols.get(name):found[name]=(i-1)*4
    return found
