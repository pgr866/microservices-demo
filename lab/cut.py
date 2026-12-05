import os, signal, sys
sys.path.insert(0, "azure")
import infra
os.environ["PATH"] = "/repo/lab:" + os.environ["PATH"]
def cut(*_):
    raise KeyboardInterrupt
signal.signal(signal.SIGTERM, cut)
try:
    infra.terraform("cluster", "plan")
except KeyboardInterrupt:
    print("python: cut, once terraform has ended", flush=True)
