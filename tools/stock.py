"""Reconstruct stock V2.3 hiby_player from the R12 one by undoing R11's declared patches."""
import sys,json,struct
from pathlib import Path
r12=Path(sys.argv[1]).read_bytes();patches=json.loads(Path(sys.argv[2]).read_text());out=Path(sys.argv[3])
b=bytearray(r12)
# program headers: 11 entries at 52; R11 inserted the addon LOAD at index 5 and dropped the trailing PT_NULL.
heads=[bytes(b[52+i*32:84+i*32]) for i in range(11)]
add=heads[5];typ,off,va=struct.unpack_from('<III',add)
assert typ==1 and va==0x900000,(typ,hex(va))
heads=heads[:5]+heads[6:]+[b'\0'*32]
for i,h in enumerate(heads):b[52+i*32:84+i*32]=h
assert struct.unpack_from('<I',b,0x37384)[0]==0x3c060090;struct.pack_into('<I',b,0x37384,0x8f86869c)
del b[off:]
from elftools.elf.elffile import ELFFile as _E
import io as _io
_e=_E(_io.BytesIO(bytes(b)));end=_e['e_shoff']+_e['e_shentsize']*_e['e_shnum']
for _s in _e.iter_sections():
  if _s['sh_type']!='SHT_NOBITS':end=max(end,_s['sh_offset']+_s['sh_size'])
assert all(c==0 for c in b[end:]),'nonzero padding';del b[end:]
from elftools.elf.elffile import ELFFile
import io
e=ELFFile(io.BytesIO(bytes(b)))
def foff(va):
  s=next(s for s in e.iter_segments() if s['p_type']=='PT_LOAD' and s['p_vaddr']<=va<s['p_vaddr']+s['p_filesz']);return s['p_offset']+va-s['p_vaddr']
for va,old,new in patches['buttons']:
  va,old,new=int(va,16),int(old,16),int(new,16);o=foff(va)
  assert struct.unpack_from('<I',b,o)[0]==new,hex(va);struct.pack_into('<I',b,o,old)
out.write_bytes(b);print('stock size',len(b))
