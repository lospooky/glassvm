#!/usr/bin/env python3
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if p.name == "experiments")))
import paths as _paths
"""F8-F: block the finalized recorder receipt using an isolated filesystem collision."""
import argparse,hashlib,importlib.metadata,importlib.util,json,platform,subprocess,sys,tempfile,tomllib
from pathlib import Path
ROOT=_paths.REPOSITORY;MACHINES=ROOT.parent/'glassvm-machines';HELPER=MACHINES/'conformance/paper/ce1/run_ce1.py';OUT=ROOT/'paper/results/e1-f8f-local-repair'
class Collision:
 def __init__(self,root):self.root=root;self.triggered=False
 def emit_batch(self,values):
  if any(x.get('kind')=='run_finished' for x in values):
   staged=list((self.root/'.staging').iterdir())
   if len(staged)!=1:raise RuntimeError('expected one staging directory')
   (staged[0]/'recorder-receipt.json').mkdir();self.triggered=True
 def record_capability_outputs(self,values):pass
 def record_capability_receipts(self,values):pass

def worker(machine,rep):
 spec=importlib.util.spec_from_file_location('ce1_helpers',HELPER);h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h);base=MACHINES/machine/'fixtures/paper'
 if machine!='chip8':base/='ce1'
 c=tomllib.loads((base/'cohort.toml').read_text());w=c['workload'][0];artifact=(MACHINES/machine/'fixtures'/w['artifact_path']).read_bytes();digest=hashlib.sha256(artifact).hexdigest()
 if digest!=w['sha256']:raise ValueError('fixture digest mismatch')
 obs=h.observation_request({'normalized_events':'selected','frames':'hashes'},c);config=h.machine_configuration(machine,c['configuration']);schedule={'schema':h.INPUT_SCHEDULE_SCHEMA,'entries':[]};controls={'frame_limit':2,'step_limit':None,'bundle_limits':[]}
 import glassvm
 prepared=glassvm.Runtime.discover().prepare(machine,artifact,configuration=config,input_schedule=schedule,execution_controls=controls,observation=obs)
 with tempfile.TemporaryDirectory(prefix='glassvm-e1-f8f-') as d:
  path=Path(d)/'published';sink=Collision(Path(d));result=prepared.execute(sinks=[sink],file_recorder=glassvm.FileRecorder(str(path)))
  files=[{'path':str(x.relative_to(d)),'type':'file' if x.is_file() else 'directory'} for x in Path(d).rglob('*')];collision_file=not path.exists()
 return {'case':'F8-F','machine':machine,'repetition':rep,'artifact':{'path':w['artifact_path'],'sha256':digest},'request':{'configuration':config,'schedule':schedule,'controls':controls,'observation':obs},'triggered':sink.triggered,'published_absent':collision_file,'result':result,'files_before_cleanup':files}
def main():
 p=argparse.ArgumentParser();p.add_argument('--worker',choices=['chip8','pico8','tic80']);p.add_argument('--repetition',type=int);p.add_argument('--output-dir',type=Path,default=OUT);a=p.parse_args()
 if a.worker:print(json.dumps(worker(a.worker,a.repetition)));return
 if a.output_dir.exists() and any(a.output_dir.iterdir()):raise SystemExit('output directory not empty')
 a.output_dir.mkdir(parents=True,exist_ok=True);rows=[]
 for machine in ('chip8','pico8','tic80'):
  for rep in range(1,4):
   proc=subprocess.run([sys.executable,'-I',str(Path(__file__).resolve()),'--worker',machine,'--repetition',str(rep)],text=True,capture_output=True)
   row=json.loads(proc.stdout) if proc.returncode==0 else {'machine':machine,'repetition':rep,'worker_failure':{'returncode':proc.returncode,'stdout':proc.stdout,'stderr':proc.stderr}}
   (a.output_dir/f'{machine}-r{rep}.json').write_text(json.dumps(row,indent=2,sort_keys=True)+'\n');rows.append(row);r=row.get('result',{});actual=tuple((r.get(k) or {}).get('status') for k in ('machine_execution','evidence_fulfillment','python_sink_delivery','recorder_finalization','publication'));expected=('completed','complete','complete','failed','not_attempted')
   ok=actual==expected and row.get('triggered') and row.get('published_absent') and not r.get('published_run')
   print(machine,rep,'pass' if ok else f'unexpected {actual}',flush=True)
   if not ok:(a.output_dir/'partial.json').write_text(json.dumps(rows,indent=2)+'\n');raise SystemExit('unexpected F8-F outcome')
 rev=lambda root:subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip();wheels=Path('/tmp/glassvm-f1-local-wheels')
 m={'case':'F8-F','source':{'glassvm':rev(ROOT),'machines':rev(MACHINES)},'packages':{x:importlib.metadata.version(x) for x in ('glassvm','glassvm-chip8','glassvm-pico8','glassvm-tic80')},'wheel_sha256':{x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in wheels.glob('*.whl')},'host':platform.platform(),'python':sys.version,'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'trials':len(rows),'rows':rows}
 (a.output_dir/'manifest.json').write_text(json.dumps(m,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':main()
