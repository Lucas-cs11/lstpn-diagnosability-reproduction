"""Retrieve the cited public dataset archive, or validate an existing copy."""
import argparse,hashlib,urllib.request
from pathlib import Path
NAME='s04_variations-in-assembly-conditions-2.zip'
URL='https://zenodo.org/api/records/16031381/files/'+NAME+'/content'
SHA='a85bb4593c8732159cf0e7b5c239594e06d86dcf68e7ee744641ee16cd025a77'
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--destination',type=Path,default=Path('source')/NAME);a=parser.parse_args();p=a.destination;p.parent.mkdir(parents=True,exist_ok=True)
 if not p.exists():
  tmp=p.with_suffix(p.suffix+'.part')
  with urllib.request.urlopen(URL,timeout=120) as response,tmp.open('wb') as f:
   while True:
    b=response.read(1024*1024)
    if not b:break
    f.write(b)
  if hashlib.sha256(tmp.read_bytes()).hexdigest()!=SHA:raise ValueError('Dataset archive SHA-256 mismatch')
  tmp.replace(p)
 if hashlib.sha256(p.read_bytes()).hexdigest()!=SHA:raise ValueError('Dataset archive SHA-256 mismatch')
 print('Dataset archive matches the published source used for the experiments:',p)
if __name__=='__main__':main()
