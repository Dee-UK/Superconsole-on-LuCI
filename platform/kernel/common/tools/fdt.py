"""Read FDT properties for semantic preservation checks; no device I/O."""
import struct

def properties(raw):
    if len(raw)<40 or raw[:4]!=bytes.fromhex('d00dfeed'):raise ValueError('invalid FDT')
    total,off,strings=struct.unpack_from('>III',raw,4)
    if total!=len(raw):raise ValueError('invalid FDT size')
    string_size,struct_size=struct.unpack_from('>II',raw,32)
    if strings+string_size>total or off+struct_size>total:raise ValueError('FDT range')
    end=off+struct_size;names=raw[strings:strings+string_size];stack=[];result={}
    while off+4<=end:
        tag=struct.unpack_from('>I',raw,off)[0];off+=4
        if tag==1:
            stop=raw.index(b'\0',off,end);stack.append(raw[off:stop].decode());off=(stop+4)&~3
            path='/'.join(stack) or '/'
            if path in result:raise ValueError('duplicate DT path')
            result[path]={}
        elif tag==2:
            if not stack:raise ValueError('DT nesting')
            stack.pop()
        elif tag==3:
            size,name=struct.unpack_from('>II',raw,off);off+=8
            if name>=len(names) or off+size>end:raise ValueError('DT property range')
            key=names[name:names.index(b'\0',name)].decode();path='/'.join(stack) or '/'
            if key in result[path]:raise ValueError('duplicate DT property')
            result[path][key]=raw[off:off+size];off=(off+size+3)&~3
        elif tag==4:continue
        elif tag==9:
            if stack:raise ValueError('unbalanced DT')
            return result
        else:raise ValueError('unknown DT token')
    raise ValueError('missing DT end')

