#!/usr/bin/env python3
"""Exercise the actual MED owner with native bitfields and modeled owner/MMIO APIs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[1]
MODEL = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <pthread.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;typedef uint64_t u64;
#define U64_MAX UINT64_MAX
#define __iomem
#define IS_ENABLED(x) 1
#define READ_ONCE(x) (x)
#define BIT(n) (1U<<(n))
#define GENMASK(h,l) ((UINT32_MAX>>(31-(h)))& (UINT32_MAX<<(l)))
#define EXPORT_SYMBOL_GPL(x)
#define EINVAL 22
#define ENODEV 19
#define ERANGE 34
#define ETIMEDOUT 110
#define NOTIFY_DONE 0
#define NOTIFY_OK 1
struct mutex{pthread_mutex_t lock;};
#define DEFINE_MUTEX(n) struct mutex n={PTHREAD_MUTEX_INITIALIZER}
static void mutex_lock(struct mutex *m){assert(!pthread_mutex_lock(&m->lock));}
static void mutex_unlock(struct mutex *m){assert(!pthread_mutex_unlock(&m->lock));}
struct spinlock{pthread_mutex_t lock;bool held;};
#define DEFINE_SPINLOCK(n) struct spinlock n={PTHREAD_MUTEX_INITIALIZER,false}
#define spin_lock_irqsave(l,f) do{(f)=0;assert(!pthread_mutex_lock(&(l)->lock));assert(!(l)->held);(l)->held=true;}while(0)
#define spin_unlock_irqrestore(l,f) do{(void)(f);assert((l)->held);(l)->held=false;assert(!pthread_mutex_unlock(&(l)->lock));}while(0)
struct notifier_block{int(*notifier_call)(struct notifier_block*,unsigned long,void*);int priority;struct notifier_block *next;};
struct notifier_head{struct notifier_block *first;};
#define BLOCKING_NOTIFIER_HEAD(n) struct notifier_head n={NULL}
static int blocking_notifier_chain_register(struct notifier_head *h,struct notifier_block *n){for(struct notifier_block *p=h->first;p;p=p->next)if(p==n)return -EINVAL;n->next=h->first;h->first=n;return 0;}
static int blocking_notifier_chain_unregister(struct notifier_head *h,struct notifier_block *n){struct notifier_block **p=&h->first;while(*p&&*p!=n)p=&(*p)->next;if(!*p)return -EINVAL;*p=n->next;n->next=NULL;return 0;}
static int blocking_notifier_call_chain(struct notifier_head *h,unsigned long event,void *data){for(struct notifier_block *n=h->first;n;n=n->next)n->notifier_call(n,event,data);return 0;}
struct work_struct{void(*fn)(struct work_struct*);bool pending;};
#define DECLARE_WORK(n,f) struct work_struct n={f,false}
static unsigned scheduled;
static void schedule_work(struct work_struct *w){w->pending=true;scheduled++;}
enum{HNAT_INFO_HOST=3,SCP_A_HNAT_INFO_HOST_MEM_ID=3};
enum{SCP_EVENT_READY,SCP_EVENT_STOP,SCP_EVENT_STOP_ACK,SCP_EVENT_STOP_BY_WDT};
struct owner_desc{void *base_virt;u64 sz,phy_base;};
#define medmcu_desc_info_t owner_desc
static struct{void *medhw_base;struct owner_desc desc[4];}g_medmcu;
static struct{u64 start_phys,start_virt,size;}scp_reserve_mblock[4];
static bool driver_init_done=true;
static struct notifier_block *scp_notifier;
static void scp_A_register_notify(struct notifier_block *n){assert(!scp_notifier&&n->priority==100);scp_notifier=n;}
static u8 register_space[TEST_MEDHW_RANGE],ring[TEST_SLOTS * 8];
static unsigned ridx,widx,pop_writes,reads,copies,acks;
static bool pre_ack_busy,ack_timeout,producer_ordered,snapshot_read,snapshot_ordered;
static u32 readl(const void *address){uintptr_t off=(const u8*)address-register_space;assert(off>=TEST_HOST_OFFSET&&off+4<=TEST_MEDHW_RANGE);reads++;switch(off-TEST_HOST_OFFSET){case 0x94:return ridx;case 0x90:return widx;case 0xb4:if(pre_ack_busy||(ack_timeout&&pop_writes))return BIT(31);acks++;return 0;default:assert(!"unexpected MED read");return 0;}}
static void rmb(void){producer_ordered=true;}
static void memcpy_fromio(void *dst,const void *src,size_t count){assert(producer_ordered&&count==8);assert((const u8*)src>=ring&&(const u8*)src+count<=ring+sizeof(ring));memcpy(dst,src,count);copies++;snapshot_read=true;}
static void mb(void){assert(snapshot_read);snapshot_ordered=true;}
static bool slot_return;
static void writel(u32 value,void *address){assert((u8*)address-register_space==TEST_HOST_OFFSET+0xb4&&value==(BIT(31)|1)&&(snapshot_ordered||(slot_return&&!producer_ordered&&!snapshot_read)));pop_writes++;if(!ack_timeout)ridx=(ridx+1)%TEST_SLOTS;producer_ordered=snapshot_read=snapshot_ordered=false;}
static u32 get_unaligned_le32(const void *p){const u8 *b=p;return b[0]|(u32)b[1]<<8|(u32)b[2]<<16|(u32)b[3]<<24;}
#define readl_poll_timeout_atomic(addr,val,condition,delay,timeout) ({int _ret=-ETIMEDOUT;(void)(delay);for(unsigned _i=0;_i<(timeout);_i++){(val)=readl(addr);if(condition){_ret=0;break;}}_ret;})
'''
BODY = r'''
static unsigned cases,events[3];
static int listener(struct notifier_block *n,unsigned long event,void *data){(void)n;(void)data;assert(!native_med_ring_lock.held&&event<3);events[event]++;return NOTIFY_OK;}
static struct notifier_block notify={.notifier_call=listener};
static void setup(void){
 assert(!native_med_ring_lock.held);native_med_state=(struct mtk_ppe_med_status){.generation=1};native_med_initialized=true;driver_init_done=true;native_med_fault_work.pending=false;
 g_medmcu.medhw_base=register_space;g_medmcu.desc[3]=(struct owner_desc){ring,sizeof(ring),0x40000000};scp_reserve_mblock[3].start_phys=0x40000000;scp_reserve_mblock[3].start_virt=(uintptr_t)ring;scp_reserve_mblock[3].size=sizeof(ring);
 ridx=0;widx=1;pop_writes=reads=copies=acks=0;slot_return=false;pre_ack_busy=ack_timeout=producer_ordered=snapshot_read=snapshot_ordered=false;native_med_state.ready=true;
}
static void run_work(void){if(native_med_fault_work.pending){native_med_fault_work.pending=false;native_med_fault_work.fn(&native_med_fault_work);}}
static void assert_cleared(struct mtk_ppe_med_hint *hint){const struct mtk_ppe_med_hint zero={0};assert(!memcmp(hint,&zero,sizeof(zero)));}
static void *consume_thread(void *p){assert(!mtk_ppe_med_consume(false,p));return NULL;}
int main(void){
 assert(sizeof(struct MED_HNAT_INFO_HOST)==8);setup();native_med_initialized=false;native_med_owner_init();assert(scp_notifier);cases++;
 assert(!mtk_ppe_med_register_notifier(&notify)&&events[MTK_PPE_MED_READY]==1);cases++;
 for(unsigned i=0;i<32768;i++){
  struct MED_HNAT_INFO_HOST actual={0};actual.dmad_info1.PPE_ENTRY=i;actual.dmad_info1.HOST=i&1;actual.dmad_info1.CRSN=(i>>1)&31;actual.dmad_info1.LAST=(i>>6)&1;actual.dmad_info1.PIT_CNT=(i>>7)&31;actual.dmad_info1.PIT_IDX_L=(i>>12)&31;actual.dmad_info2.HOST_CNT=(i>>3)&63;actual.dmad_info2.BID=(i*13)&0xffff;
  memcpy(ring+ridx*8,&actual,8);widx=(ridx+1)%TEST_SLOTS;struct mtk_ppe_med_hint hint;memset(&hint,0xa5,sizeof(hint));bool drop=!(i%16);assert(!mtk_ppe_med_consume(drop,&hint));
  if(drop)assert_cleared(&hint);else assert(hint.entry==actual.dmad_info1.PPE_ENTRY&&hint.host==actual.dmad_info1.HOST&&hint.reason==actual.dmad_info1.CRSN&&hint.last==actual.dmad_info1.LAST&&hint.pit_count==actual.dmad_info1.PIT_CNT&&hint.pit_index_low==actual.dmad_info1.PIT_IDX_L&&hint.host_count==actual.dmad_info2.HOST_CNT&&hint.buffer_id==actual.dmad_info2.BID&&hint.generation==1);
  cases++;
 }
 assert(ridx==32768%TEST_SLOTS);
 struct mtk_ppe_med_status status;mtk_ppe_med_status(&status);assert(status.consumed==32768&&status.dropped==2048&&pop_writes==32768&&copies==32768);cases++;
 for(unsigned kind=0;kind<10;kind++){
  setup();switch(kind){case 0:g_medmcu.desc[3].base_virt=NULL;break;case 1:g_medmcu.desc[3].sz=0;break;case 2:g_medmcu.desc[3].sz=7;break;case 3:g_medmcu.desc[3].sz=((u64)1<<18)*8+8;break;case 4:g_medmcu.desc[3].phy_base=UINT64_MAX-4;break;case 5:scp_reserve_mblock[3].start_phys++;break;case 6:scp_reserve_mblock[3].start_virt++;break;case 7:scp_reserve_mblock[3].size++;break;case 8:g_medmcu.desc[3].phy_base++;scp_reserve_mblock[3].start_phys++;break;case 9:g_medmcu.desc[3].base_virt=ring+1;scp_reserve_mblock[3].start_virt++;break;}
  struct mtk_ppe_med_hint hint;memset(&hint,0xa5,sizeof(hint));assert(mtk_ppe_med_consume(false,&hint)==-EINVAL);assert_cleared(&hint);assert(!pop_writes&&!copies&&!reads&&!mtk_ppe_med_ready()&&native_med_state.faulted);run_work();cases++;
 }
 for(unsigned kind=0;kind<3;kind++){
  setup();if(kind==0)ridx=TEST_SLOTS;else if(kind==1)widx=TEST_SLOTS+1;else widx=ridx;
  struct mtk_ppe_med_hint hint;assert(mtk_ppe_med_consume(false,&hint)<0&&!pop_writes&&!copies&&native_med_state.faulted);assert_cleared(&hint);run_work();cases++;
 }
 setup();pre_ack_busy=true;struct mtk_ppe_med_hint hint;assert(mtk_ppe_med_consume(false,&hint)==-ETIMEDOUT&&!pop_writes&&!copies&&native_med_state.faulted);assert_cleared(&hint);run_work();cases++;
 setup();ack_timeout=true;memset(&hint,0xa5,sizeof(hint));assert(mtk_ppe_med_consume(false,&hint)==-ETIMEDOUT&&pop_writes==1&&copies==1&&native_med_state.faulted);assert_cleared(&hint);ack_timeout=false;slot_return=true;assert(mtk_ppe_med_consume(false,&hint)==-ENODEV&&pop_writes==2&&copies==1);assert_cleared(&hint);slot_return=false;unsigned before=events[MTK_PPE_MED_FAULT];assert(native_med_fault_work.pending);run_work();assert(events[MTK_PPE_MED_FAULT]==before+1);cases++;
 scp_notifier->notifier_call(scp_notifier,SCP_EVENT_READY,NULL);assert(!mtk_ppe_med_ready()&&native_med_state.faulted);cases++;
 const unsigned stops[]={SCP_EVENT_STOP,SCP_EVENT_STOP_ACK,SCP_EVENT_STOP_BY_WDT};
 for(unsigned i=0;i<sizeof(stops)/sizeof(stops[0]);i++){
  setup();
  u64 generation=native_med_state.generation;
  scp_notifier->notifier_call(scp_notifier,stops[i],NULL);
  assert(!mtk_ppe_med_ready()&&native_med_state.generation>generation);
  slot_return=true;
  assert(mtk_ppe_med_consume(false,&hint)==-ENODEV&&pop_writes==1&&!copies&&!native_med_state.consumed);
  assert_cleared(&hint);
  widx=ridx;
  assert(mtk_ppe_med_consume(false,&hint)==-ENODEV&&pop_writes==1);
  driver_init_done=false;
  widx=(ridx+1)%TEST_SLOTS;
  assert(mtk_ppe_med_consume(false,&hint)==-ENODEV&&pop_writes==1);
  driver_init_done=true;
  slot_return=false;
  generation=native_med_state.generation;
  struct MED_HNAT_INFO_HOST fresh={0};
  fresh.dmad_info1.PPE_ENTRY=42;
  memcpy(ring+ridx*8,&fresh,8);
  scp_notifier->notifier_call(scp_notifier,SCP_EVENT_READY,NULL);
  assert(mtk_ppe_med_ready()&&!mtk_ppe_med_consume(false,&hint));
  assert(hint.generation>generation&&hint.generation==native_med_state.generation);
  assert(hint.entry==42&&pop_writes==2&&copies==1);
  cases++;
 }
 native_med_state.generation=U64_MAX;scp_notifier->notifier_call(scp_notifier,SCP_EVENT_READY,NULL);assert(!mtk_ppe_med_ready()&&native_med_state.faulted&&native_med_state.generation==U64_MAX);cases++;
 for(unsigned i=0;i<64;i++){
  setup();widx=2;struct MED_HNAT_INFO_HOST one={0},two={0};one.dmad_info1.PPE_ENTRY=1;two.dmad_info1.PPE_ENTRY=2;memcpy(ring,&one,8);memcpy(ring+8,&two,8);
  struct mtk_ppe_med_hint a={0},b={0};pthread_t x,y;assert(!pthread_create(&x,NULL,consume_thread,&a)&&!pthread_create(&y,NULL,consume_thread,&b));pthread_join(x,NULL);pthread_join(y,NULL);assert(pop_writes==2&&copies==2&&((a.entry==1&&b.entry==2)||(a.entry==2&&b.entry==1)));cases++;
 }
 assert(!mtk_ppe_med_unregister_notifier(&notify));cases++;
 printf("PASS: %u actual MED-owner/native-bitfield scenarios; range/order/ACK/fault/epoch/drop and concurrent once-only consumption; modeled MMIO/notifiers, no hardware\n",cases);
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--soc', choices=('mt6890', 'mt6990'), required=True)
    args = parser.parse_args()
    lock = json.loads((BASE / 'mdma/med-owner-source.lock.json').read_text())
    name = 'drivers/misc/mediatek/ccmni/ccmni.h'
    raw = (args.reference / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != lock['native'][args.soc]['read-only'][name]:
        raise ValueError('native MED host-info declaration differs')
    # Derive the MMIO oracle from the actual independently pinned owner mapping
    # and existing host-ring consumer, rather than assuming both bases coincide.
    header = 'drivers/misc/mediatek/medmcu/rv33/medmcu_helper.h'
    mapped = (args.reference / header).read_bytes()
    if hashlib.sha256(mapped).hexdigest() != lock['native'][args.soc]['read-only'][header]:
        raise ValueError('native MED mapping declaration differs')
    consumer = 'drivers/misc/mediatek/ccmni/ccmni.c'
    legacy = (args.reference / consumer).read_bytes()
    allowed = {v['files'][consumer][phase] for v in lock['native'][args.soc]['variants'] for phase in ('before','after')}
    path_lock = json.loads((BASE / 'ccmni/source.lock.json').read_text())
    allowed.update(v[phase] for v in path_lock['sources'][args.soc]['files'][consumer]['origins']
                   for phase in ('before','after'))
    if hashlib.sha256(legacy).hexdigest() not in allowed:
        raise ValueError('host-ring reference consumer differs')
    def constant(text, name):
        values = re.findall(rb'^#define\s+' + name.encode() + rb'\s+\(?(0x[0-9a-fA-F]+)\)?', text, re.M)
        if len(values) != 1:
            raise ValueError('ambiguous native register declaration: ' + name)
        return int(values[0], 16)
    base, span = constant(mapped, 'MTK_MEDHW_BASE'), constant(mapped, 'MTK_MEDHW_RANGE')
    host = constant(legacy, 'MTK_MED_BASE')
    offset = host - base
    if offset < 0 or offset + 0xb8 > span:
        raise ValueError('host ring is outside the existing owner mapping')
    text = raw.decode(); start = text.index('struct MED_HOST_INFO1_T {')
    end = text.index('\n};', text.index('struct MED_HNAT_INFO_HOST {', start)) + 3
    oracle = text[start:end]
    owned = lambda n: re.sub(r'^#include .*\n', '', (BASE / 'mdma' / n).read_text(), flags=re.M)
    # MT6890 RV33 reserves 0xb4a0 bytes for 8-byte HNAT host hints.
    slots = 0xb4a0 // 8 if args.soc == 'mt6890' else 4
    mapping = f'#define TEST_SLOTS {slots}\n#define TEST_MEDHW_RANGE {span}\n#define TEST_HOST_OFFSET {offset}\n'
    program = mapping + MODEL + oracle + owned('mtk_ppe_med.h') + owned('native-med-owner.inc') + BODY
    flags = ['-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror', '-Wno-misleading-indentation', '-Wno-unused-function',
             '-fsanitize=address,undefined', '-fno-omit-frame-pointer', '-pthread']
    env = dict(os.environ, ASAN_OPTIONS='detect_leaks=0:abort_on_error=1', UBSAN_OPTIONS='halt_on_error=1')
    with tempfile.TemporaryDirectory(prefix='sc-med-owner-') as directory:
        root = Path(directory); src = root / 'test.c'; exe = root / 'test'
        src.write_text(program)
        subprocess.run([os.environ.get('CC', 'cc'), *flags, str(src), '-o', str(exe)], check=True)
        subprocess.run([str(exe)], env=env, check=True, timeout=30)
        for label, before, after in (
                ('wrong-register-bank', '#define SC_MED_HOST_RING_OFFSET 0x28000', '#define SC_MED_HOST_RING_OFFSET 0'),
                ('descriptor-bounds', 'write_index >= desc->sz / SC_MED_HOST_ENTRY_BYTES', 'write_index == UINT32_MAX'),
                ('snapshot-before-ack', ' mb();', ' /* missing snapshot barrier */'),
                ('fault-latch', ' native_med_advance_generation();\n native_med_state.ready = event', ' native_med_advance_generation();\n native_med_state.faulted = false;\n native_med_state.ready = event'),
                ('withheld-slot', '   native_med_return_slot_locked(base);', '   /* slot withheld */'),
                ('empty-ring-return', '          (value & SC_MED_HOST_INDEX_MASK) != read_index, 1, SC_MED_HOST_POLL_US))\n  return;\n writel', '          (value & SC_MED_HOST_INDEX_MASK) != read_index || true, 1, SC_MED_HOST_POLL_US))\n  return;\n writel'),
                ('drop-clearing', ' if (drop)\n  native_med_state.dropped++;\n else\n  *hint = observed;', ' if (drop) native_med_state.dropped++;\n *hint = observed;')):
            if before not in program:
                raise ValueError('MED mutation context differs: ' + label)
            src.write_text(program.replace(before, after, 1))
            subprocess.run([os.environ.get('CC', 'cc'), *flags, str(src), '-o', str(exe)], check=True)
            result = subprocess.run([str(exe)], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
            if not result.returncode:
                raise ValueError('MED mutation survived: ' + label)
        print(f'PASS: actual owner mapping {base:#x}+{offset:#x} targets host ring {host:#x} within {span:#x} bytes')
        print('PASS: wrong register bank, omitted bounds, snapshot ordering, permanent fault latch, withheld/empty-ring slot return and drop clearing mutations rejected')


if __name__ == '__main__':
    main()
