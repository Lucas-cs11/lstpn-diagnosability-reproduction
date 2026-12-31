"""Actual isolated certified verification child. Uses the serialized certified-verification result."""
import sys
from pathlib import Path
from core.r4.entry import solve_subject_vnext
from core.r4.transport import compressed
def main():
    p=Path(sys.argv[1]);d=Path(sys.argv[2]);raw=p.read_bytes()
    result=solve_subject_vnext(raw)
    d.write_bytes(compressed(result))
    print(result.status.value,result.reason,flush=True)
if __name__=='__main__':main()
