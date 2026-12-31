"""Install the pinned CPU runtime and a verified Qwen3 1.7B model locally."""
import hashlib
import subprocess
import sys
import urllib.request

from local_writer import MODEL,ROOT

SHA256 = '3d0b790534fe4b79525fc3692950408dca41171676ed7e21db57af5c65ef6ab6'
URL = 'https://registry.ollama.ai/v2/library/qwen3/blobs/sha256:'+SHA256


def verified(path):
    if not path.exists():
        return False
    with path.open('rb') as file:
        return hashlib.file_digest(file,'sha256').hexdigest()==SHA256


def install():
    ROOT.mkdir(exist_ok=True)
    if not verified(MODEL):
        partial=MODEL.with_suffix('.part')
        with urllib.request.urlopen(URL,timeout=90) as source,partial.open('wb') as target:
            while block:=source.read(1024*1024):
                target.write(block)
        if not verified(partial):
            raise ValueError('模型下载校验失败')
        partial.replace(MODEL)
    subprocess.run([sys.executable,'-m','pip','install','--target',str(ROOT/'writer_lib'),
                    '--only-binary=:all:','--extra-index-url','https://abetlen.github.io/llama-cpp-python/whl/cpu',
                    'llama-cpp-python==0.3.38'],check=True)


if __name__=='__main__':
    install()
