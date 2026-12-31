"""Solve one exact, explicitly declared probability-diagnosis request.
Apply CPU, wall-clock and memory limits in the enclosing isolated process."""
import argparse
from pathlib import Path
from canonical_adapter import load
from core.r4.entry import solve_subject_vnext
from core.r4.transport import compressed

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("request",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();raw=a.request.read_bytes()
    if load(raw).get("wire")!="p1-explicit-policy/v1":
        p.error("an explicit mathematical observation-policy wrapper is required")
    result=solve_subject_vnext(raw)
    a.output.write_bytes(compressed(result))
    print(result.status.value,result.reason)
if __name__=="__main__":main()
