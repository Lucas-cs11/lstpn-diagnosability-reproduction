"""Run one identified mathematical configuration and save its new result."""
from pathlib import Path
import argparse,subprocess,sys,csv,os
root=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser()
    p.add_argument("case")
    p.add_argument("output",type=Path)
    a=p.parse_args()
    if not a.case or any(x in a.case for x in ("/","\\","..")):raise ValueError("Invalid configuration identifier")
    request=root/"requests"/(a.case+".json")
    if not request.is_file():raise ValueError("Unknown configuration identifier")
    if a.output.exists():raise ValueError("Output already exists")
    subprocess.run([sys.executable,"-B",str(root/"solver"/"r4_tests"/"run_one.py"),str(request),str(a.output.resolve())],cwd=root/"solver",env={**os.environ,"PYTHONPATH":str(root/"solver"),"PYTHONDONTWRITEBYTECODE":"1","OMP_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1"},check=True,timeout=120)
    from verify_records import read,verify_result,ck
    result=read(a.output.resolve())
    verify_result(request.read_bytes(),result)
    with (root/"formal_results.csv").open() as f: rows=[r for r in csv.DictReader(f) if r["configuration_id"]==a.case]
    if rows:
        c=result.c6
        ck(c is not None,"Missing mathematical result")
        row=rows[0]
        for value,key in ((c.q0,"q0"),(c.q1,"q1"),(c.pe,"error"),(c.gamma,"coverage")):
            bounds=[str(value.lo),str(value.hi)] if value is not None else ["",""]
            ck(bounds==[row["certified_"+key+"_lower"],row["certified_"+key+"_upper"]],"Stored and reproduced numerical bounds differ")
        for value,key in ((c.a_p,"applicability"),(c.v_c,"completion"),(c.v_p,"diagnostic_verdict")):
            ck((value.value if value is not None else "")==row[key],"Stored and reproduced verdicts differ")
    print("New source-bound mathematical certificate verified; archive comparison",bool(rows))
if __name__=="__main__":main()
