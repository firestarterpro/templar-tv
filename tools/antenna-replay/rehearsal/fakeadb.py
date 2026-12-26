"""Stand-in for an ADB server: runs the TV-side commands in local bash with shell v2 framing."""
import os,socket,struct,subprocess as sp,threading,time
LOG=os.environ['FAKE_LOG'];ENV=dict(os.environ)
def rx(s,n):
    b=b''
    while len(b)<n:
        x=s.recv(n-len(b))
        if not x:raise ConnectionError
        b+=x
    return b
def serve(s):
    p=None
    try:
        while True:
            q=rx(s,int(rx(s,4),16)).decode();s.sendall(b'OKAY')
            if q.startswith('host:transport:'):continue
            c=q.split(':',1)[1]
            if c.startswith('logcat'):c=f'tail -n 0 -F {LOG} 2>/dev/null'
            break
        p=sp.Popen(['bash','-c',c],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,env=ENV);L=threading.Lock()
        def pump(f,k):
            while d:=os.read(f.fileno(),65536):
                with L:
                    try:s.sendall(struct.pack('<BI',k,len(d))+d)
                    except OSError:return
            if k==1:
                try:s.close()
                except OSError:pass
        for f,k in((p.stdout,1),(p.stderr,2)):threading.Thread(target=pump,args=(f,k),daemon=True).start()
        while True:
            k,n=struct.unpack('<BI',rx(s,5));d=rx(s,n)
            if k==0:p.stdin.write(d);p.stdin.flush()
    except(OSError,ConnectionError,ValueError):pass
    finally:
        if p:p.kill()
        s.close()
def start(port):
    l=socket.socket();l.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);l.bind(('127.0.0.1',port));l.listen(50)
    def go():
        while True:threading.Thread(target=serve,args=(l.accept()[0],),daemon=True).start()
    threading.Thread(target=go,daemon=True).start()
