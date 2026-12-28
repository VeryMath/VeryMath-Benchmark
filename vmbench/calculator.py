from __future__ import annotations

import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


GUARD = Path(__file__).resolve().with_name("isolated.sb")
BOOT = """import ctypes, sys, resource, json, os
resource.setrlimit(resource.RLIMIT_CPU,(8,9))
resource.setrlimit(resource.RLIMIT_FSIZE,(2097152,2097152))
resource.setrlimit(resource.RLIMIT_NOFILE,(64,64))
paths=json.loads(sys.argv[1])
sys.path.insert(0,paths['PACKAGES'])
os.chdir(paths['INPUT'])
lib=ctypes.CDLL('/usr/lib/libsandbox.1.dylib')
apply=lib.sandbox_init_with_parameters
apply.argtypes=(ctypes.c_char_p,ctypes.c_uint64,ctypes.POINTER(ctypes.c_char_p),ctypes.POINTER(ctypes.c_char_p))
apply.restype=ctypes.c_int
error=ctypes.c_char_p()
parameters=[s.encode() for pair in paths.items() for s in pair]
args=(ctypes.c_char_p*(len(parameters)+1))(*parameters,None)
if apply(sys.argv[2].encode(),0,args,ctypes.byref(error))!=0:
    print('calculator sandbox rejected')
    sys.exit(78)
watch=sys.argv[3]
del sys.argv[1:]
if watch:
    import atexit
    target,fn=json.loads(watch)
    called=[]
    seen={}
    def trace(frame,event,value):
        if event=='call' and frame.f_code.co_name==fn:
            file=frame.f_code.co_filename
            if file not in seen:
                seen[file]=os.path.realpath(file)==target
            if seen[file]:
                called.append(True)
                sys.setprofile(None)
    @atexit.register
    def finish():
        sys.setprofile(None)
        with open(os.path.join(paths['SCRATCH'],'calls.json'),'w') as stream:
            json.dump(bool(called),stream)
    sys.setprofile(trace)
exec(compile(sys.stdin.read(),'<math>', 'exec'),{'__name__':'__main__'})
"""


def compute(source: str, interpreter: Path, materials: Path, scratch: Path, watch=None):
    if sys.platform!="darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        raise RuntimeError("The calculator requires the macOS sandbox. No unrestricted execution.")
    if not source.strip() or len(source.encode())>12000:
        raise ValueError("Use 1 to 12000 bytes of Python")
    version=subprocess.run([interpreter,"-I","-B","-c",
                            "import sys,sysconfig,json;print(json.dumps([sys.base_prefix,sysconfig.get_path('purelib')]))"],
                           env={"PATH":"/usr/bin:/bin"},text=True,capture_output=True,timeout=8,check=True)
    base,site=json.loads(version.stdout)
    with TemporaryDirectory(dir=scratch) as folder:
        work=Path(folder).resolve()
        params={"RUNTIME_LIB":str(Path(base).resolve()/"lib"),
                "PACKAGES":str(Path(site).resolve()),"INPUT":str(materials.resolve(strict=True)),
                "SCRATCH":str(work)}
        command=[str(interpreter.resolve()),"-I","-S","-B","-c",BOOT,json.dumps(params),GUARD.read_text(),
                 json.dumps(watch) if watch else ""]
        env={"PATH":"/usr/bin:/bin","HOME":str(work),"TMPDIR":str(work),"OPENBLAS_NUM_THREADS":"1",
             "OMP_NUM_THREADS":"1","VECLIB_MAXIMUM_THREADS":"1","LC_ALL":"en_US.UTF-8"}
        with subprocess.Popen(command,env=env,cwd=work,start_new_session=True,stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as proc:
            data=bytearray()
            reason=""
            end=time.monotonic()+15
            with selectors.DefaultSelector() as events:
                events.register(proc.stdout,selectors.EVENT_READ)
                proc.stdin.write(source.encode())
                proc.stdin.close()
                while True:
                    remaining=end-time.monotonic()
                    if remaining<=0 or not events.select(remaining):
                        reason="time limit"
                        break
                    block=os.read(proc.stdout.fileno(),4096)
                    if not block:
                        break
                    data.extend(block)
                    if len(data)>8000:
                        reason="output limit"
                        break
            if reason and proc.poll() is None:
                os.killpg(proc.pid,signal.SIGKILL)
            code=proc.wait(timeout=3)
            if code==78:
                raise RuntimeError("Calculator isolation unavailable")
            output=bytes(data[:8000]).decode("utf-8","replace")
            for label,location in params.items():
                output=output.replace(location,"<"+label+">")
            result={"exit":code,"output":output,"limit":reason}
            if watch:
                trace=work/"calls.json"
                if trace.is_symlink() or (trace.exists() and (not trace.is_file() or trace.stat().st_size>8)):
                    raise ValueError("Invalid reference-call record")
                result["reference_called"]=trace.is_file() and json.loads(trace.read_bytes()) is True
            return result
