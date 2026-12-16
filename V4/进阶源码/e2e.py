"""Only run against a temporary local test database."""
import os,tempfile,subprocess,threading,time,socket
from pathlib import Path
import uvicorn,asyncio,sys

def main():
    with tempfile.TemporaryDirectory() as td:
        os.environ['STUDIO_DATA']=td
        if '--handoff' in sys.argv:
            import re
            ids=[]
            for mode in ('write','read'):
                output=subprocess.check_output([sys.executable,__file__,'--worker',mode],timeout=110)
                print(output.decode('utf8').strip())
                ids.append(re.search(rb'Harness (?:write|read) ([a-f0-9]{32})',output)[1])
            if ids[0]!=ids[1]:raise ValueError('重启前后批次不同')
        else:
            import desk
            run(desk,'late.cjs','discount')

def run(desk,script,mode):
    sock=socket.socket()
    sock.bind(('127.0.0.1',0))
    url='http://127.0.0.1:'+str(sock.getsockname()[1])
    server=uvicorn.Server(uvicorn.Config(desk.app,log_level='error',timeout_graceful_shutdown=2))
    def serve():
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            runner.run(server.serve(sockets=[sock]))
    th=threading.Thread(target=serve)
    th.start()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        subprocess.run(['node',script,url,mode],check=True,timeout=90)
    finally:
        server.should_exit=True
        th.join()
if __name__=='__main__':
    if sys.argv[1:2]==['--worker'] and os.environ.get('STUDIO_DATA'):
        import desk
        run(desk,'handoff.cjs',sys.argv[2])
    else:main()
