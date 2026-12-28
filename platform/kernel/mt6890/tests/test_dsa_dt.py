import copy
import importlib.util
from pathlib import Path
import struct
import unittest
p=Path(__file__).resolve().parents[1]/'tools/prepare-dsa-dt.py'
s=importlib.util.spec_from_file_location('dsa_dt',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def fdt(nodes):
    names=bytearray();body=bytearray();pack=lambda n:struct.pack('>I',n)
    def aligned(raw):return raw+b'\0'*((-len(raw))%4)
    def visit(path):
        nonlocal body
        body+=pack(1)+aligned((path.rsplit('/',1)[-1] if path!='/' else '').encode()+b'\0')
        for k,v in nodes[path].items():
            off=len(names);names.extend(k.encode()+b'\0');body+=pack(3)+pack(len(v))+pack(off)+aligned(v)
        for child in nodes:
            if child!='/' and (child.rsplit('/',1)[0] or '/')==path:visit(child)
        body+=pack(2)
    visit('/');body+=pack(9);offset=56;total=offset+len(body)+len(names)
    return struct.pack('>10I',0xd00dfeed,total,offset,offset+len(body),40,17,16,0,len(names),len(body))+b'\0'*16+body+names
class DsaDT(unittest.TestCase):
    def setUp(self):
        i=m.pack;root=m.ROOT
        self.before={'/':{},'/pinctrl@10005000':{'phandle':i(2)},'/gsw@0':{'mediatek,cpuport':i(5),'reset-gpios':i(2)+i(66)+i(0),'status':b'okay\0'},root:{},root+'/mac@1':{'phy-mode':b'2500base-x\0'},root+'/mac@1/fixed-link':{'speed':i(2500)},root+'/mdio-bus':{}}
        self.after=copy.deepcopy(self.before);self.after['/gsw@0']['status']=b'disabled\0';self.after[root+'/mac@1']['phandle']=i(77)
        self.after[m.SWITCH]={'compatible':b'mediatek,mt7531\0','reg':i(31),'reset-gpios':i(2)+i(66)+i(0),'reset-assert-us':i(30000),'reset-deassert-us':i(500000)}
        self.after[m.PORTS]={'#address-cells':i(1),'#size-cells':i(0)}
        for n in range(7):self.after[m.PORTS+'/port@'+str(n)]={'reg':i(n),'status':b'disabled\0'}
        self.after[m.PORTS+'/port@0']={'reg':i(0),'label':b'lan1\0'}
        self.after[m.PORTS+'/port@5']={'reg':i(5),'ethernet':i(77),'phy-mode':b'2500base-x\0'}
        self.after[m.PORTS+'/port@5/fixed-link']={'speed':i(2500),'full-duplex':b'','pause':b''}
    def check(self):return m.validate(fdt(self.before),fdt(self.after))
    def test_exact_topology(self):self.assertEqual(self.check()['conduit-mac'],1)
    def test_ownership_and_physical_mapping(self):
        for path,key,value in [('/gsw@0','status',b'okay\0'),(m.PORTS+'/port@5','ethernet',m.pack(99)),(m.SWITCH,'reg',m.pack(1)),(m.SWITCH,'reset-gpios',m.pack(2)+m.pack(66)+m.pack(1)),(m.PORTS+'/port@5/fixed-link','speed',m.pack(1000)),(m.PORTS+'/port@1','status',b'okay\0')]:
            with self.subTest(path=path,key=key):
                original=self.after[path][key];self.after[path][key]=value
                with self.assertRaises(ValueError):self.check()
                self.after[path][key]=original
    def test_unrelated_change_refused(self):
        self.after[m.ROOT]['unrelated']=b'change'
        with self.assertRaises(ValueError):self.check()
    def test_extra_node_refused(self):
        self.after['/unexpected']={}
        with self.assertRaises(ValueError):self.check()
if __name__=='__main__':unittest.main()
