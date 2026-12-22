"""D2.translated only. Initial-view fixture owner, witness and restricted observer."""
import ctypes, fcntl, grp, json, os, pwd, re, secrets, signal
import select, socket, stat, struct, sys, threading, time
from pathlib import Path
from contextlib import ExitStack

from .contract import ROOT, digest, check, checkpoint, Failed, Blocked, require as prerequisite
from .observe import observe

A, B = ROOT / 'a', ROOT / 'b'
MAX_ID = (1 << 32) - 1
Unverified = ValueError
LIMIT = 8192
CAPS = ('CapInh','CapPrm','CapEff','CapBnd','CapAmb')
MAX_STATUS = 32768
def require(condition, reason='invalid'):
    if not condition:
        raise ValueError(reason)
def unique(pairs):
    require(len(pairs)==len(dict(pairs)), 'duplicate')
    return dict(pairs)


def ranges(text):
    require(0 < len(text) <= 32768 and text.endswith("\n"), "map bounds")
    rows = []
    for line in text.splitlines():
        require(re.fullmatch(r"[ \t]*[0-9]{1,10}[ \t]+[0-9]{1,10}[ \t]+[0-9]{1,10}[ \t]*", line),
                "map syntax")
        inside, outside, length = map(int, line.split())
        require(length > 0 and max(inside, outside) + length <= MAX_ID, "map range")
        rows.append((inside, outside, length))
    require(0 < len(rows) <= 340, "map rows")
    for axis in (0, 1):
        ordered = sorted((r[axis], r[2]) for r in rows)
        require(all(start + length <= next_start
                    for (start, length), (next_start, _) in zip(ordered, ordered[1:])),
                "map overlap")
    return tuple(sorted(rows))

def translate(mapping, ident):
    for inside, outside, length in mapping:
        if inside <= ident < inside + length:
            return outside + ident - inside
    raise Unverified("observer ID unmapped")

def integer_fields(value, length):
    fields = value.split()
    require(len(fields) == length and all(re.fullmatch(r"[0-9]{1,10}", x) for x in fields),
            "status numeric fields")
    return tuple(map(int, fields))

def process_status(raw):
    require(0 < len(raw) <= MAX_STATUS and raw.endswith("\n"), "status bounds")
    fields = dict()
    for line in raw.splitlines():
        name, sep, value = line.partition(":")
        require(sep and name not in fields, "ambiguous status")
        fields[name] = value
    needed = ("Pid", "Tgid", "PPid", "TracerPid", "Uid", "Gid", "Groups",
              "Threads", "NoNewPrivs", *CAPS)
    require(all(name in fields for name in needed), "status coverage")
    require(all(re.fullmatch(r"[0-9a-fA-F]{16}", fields[name].strip()) for name in CAPS),
            "capability format")
    caps = tuple(int(fields[name], 16) for name in CAPS)
    scalar = {name: integer_fields(fields[name], 1)[0] for name in
              ("Pid", "Tgid", "PPid", "TracerPid", "Threads", "NoNewPrivs")}
    require(scalar["Pid"] == scalar["Tgid"] and scalar["Threads"] == 1,
            "single-thread identity")
    require(not fields["Groups"].strip() and caps == (0,) * 5 and
            scalar["TracerPid"] == 0 and scalar["NoNewPrivs"] == 1, "observer profile")
    return dict(pid=scalar["Pid"], parent_pid=scalar["PPid"], tracer_pid=scalar["TracerPid"],
                uid_ids=integer_fields(fields["Uid"], 4), gid_ids=integer_fields(fields["Gid"], 4),
                groups=(), capabilities=caps, no_new_privs=True)

def bounded_text(path, limit):
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    require(0 < len(raw) <= limit and raw.endswith(b"\n"), "proc read bounds")
    return raw.decode("ascii")

def capture_subject(process, process_identity, *, self_view):
    """Sample the same subject in exactly one proc reader's coordinate view.

    process_identity is the accepted boundary.process helper. The caller
    verifies the procfs and boot anchors and supplies the fork-bound identity.
    """
    require(sys.platform == "linux", "Linux subject capture only")
    pid, start = process
    require(type(pid) is int and pid > 0 and type(start) is int and start > 0, "process pin")
    common = Path("/proc") / str(pid)
    if self_view:
        require(os.getpid() == threading.get_native_id() == pid and
                Path("/proc/thread-self").samefile(common / "task" / str(pid)),
                "thread-self association")
    path = common / "task" / str(pid)
    before = process_identity(pid)
    require(tuple(before[:2]) == process, "process start identity")
    status = process_status(bounded_text(path / "status", MAX_STATUS))
    require(status.pop("pid") == pid, "status subject")
    namespaces = {name:(path / "ns" / name).stat().st_ino for name in ("user","mnt","pid")}
    require(namespaces["mnt"] == before[2], "process mount namespace")
    maps = {key:bounded_text(path / key, 32768) for key in ("uid_map","gid_map")}
    require(process_identity(pid) == before and
            all((path / "ns" / name).stat().st_ino == inode for name,inode in namespaces.items()),
            "process sample drift")
    return dict(status, **maps, process=process, tid=pid,
                user_namespace=namespaces["user"], mount_namespace=namespaces["mnt"],
                pid_namespace=namespaces["pid"])

def direct_user_parent(pid, initial_namespace_fd, request):
    """Verify NS_GET_PARENT against an already pinned initial namespace handle."""
    require(sys.platform == "linux" and type(pid) is int and pid > 0 and request == 0xb702,
            "namespace ioctl ABI")
    child = os.open(Path("/proc") / str(pid) / "ns/user", os.O_RDONLY | os.O_CLOEXEC)
    try:
        parent = fcntl.ioctl(child, request)
        try:
            a, b = os.fstat(parent), os.fstat(initial_namespace_fd)
            require((a.st_dev,a.st_ino) == (b.st_dev,b.st_ino), "namespace parent identity")
            return a.st_ino
        finally:
            os.close(parent)
    finally:
        os.close(child)

def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()

def decode(raw, limit=LIMIT):
    require(0 < len(raw) <= limit, "boundary.size")
    value = json.loads(raw, object_pairs_hook=unique)
    require(type(value) is dict and encode(value) == raw, "boundary.encoding")
    return value

def remaining(end):
    left = end - time.monotonic_ns()
    require(left > 0, "boundary.deadline")
    return min(5, left / 1e9)

def send(sock, value, end):
    raw = encode(value)
    require(len(raw) <= LIMIT, "boundary.size")
    sock.settimeout(remaining(end))
    require(sock.send(raw) == len(raw), "boundary.short-send")

def receive(sock, end):
    sock.settimeout(remaining(end))
    raw, ancillary, flags, _ = sock.recvmsg(LIMIT, 0)
    require(not ancillary and not flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC),
            "boundary.truncated")
    return decode(raw)

def process(pid):
    base = Path("/proc") / str(pid)
    fields = (base / "stat").read_text().rsplit(")", 1)[1].split()
    require(fields[0] not in ("Z", "X", "x"), "boundary.dead-peer")
    return [pid, int(fields[19]), (base / "ns/mnt").stat().st_ino]


UIDMAP, GIDMAP = "0 0 1\n1000 45000 1\n","1001 45001 1\n"
INNER,OUTER = (1000,1001),(45000,45001)
KERNEL = "6.12.117+deb13-arm64"
PROC = Path("/proc")
BOOT = PROC/"sys/kernel/random/boot_id"
NS = ("user","pid","mnt")
libc = ctypes.CDLL(None,use_errno=True)
now,SEC = time.monotonic_ns,10**9
NEWUSER = 0x10000000
ROOT_FS,PROC_FS,IDMAP = 0xef53,0x9fa0,0x00100000
PTR = 1<<19
SETUP = PTR|(1<<7)|(1<<6)|(1<<31)|(1<<8)

def must(rc):
    if rc!=0:
        raise OSError(ctypes.get_errno(),"kernel call")

def fdset():
    return sorted(int(x) for x in os.listdir('/proc/self/fd')
                  if os.path.exists('/proc/self/fd/'+x))

def prctl(code,arg):
    must(libc.prctl(code,arg,0,0,0))

def limit_caps(mask,last):
    require(31<=last<=63,'cap ABI')
    prctl(38,1)
    prctl(47,4)
    for bit in range(last+1):
        if not mask&(1<<bit):
            prctl(24,bit)
    if mask:
        set_caps(mask)
        verify_caps(mask)

def set_caps(mask):
    head=(ctypes.c_uint32*2)(0x20080522,0)
    body=(ctypes.c_uint32*6)(mask,mask,0,0,0,0)
    must(libc.capset(head,body))

def verify_caps(mask):
    fields=dict(l.split(':',1) for l in (PROC/'self/status').read_text().splitlines())
    require([int(fields[k],16) for k in CAPS]==[0,mask,mask,mask,0] and
            int(fields['NoNewPrivs'])==1 and not fields['Groups'].strip(),'authority')

def map_write(pid,name,value):
    fd=os.open(PROC/str(pid)/name,os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        require(os.write(fd,value.encode())==len(value),'short map')
    finally:
        os.close(fd)

def ns(pid):
    return {k:(PROC/str(pid)/'ns'/k).stat().st_ino for k in NS}

def pin_ns(stack,pid,kind):
    fd=os.open(PROC/str(pid)/'ns'/kind,os.O_RDONLY|os.O_CLOEXEC)
    stack.callback(os.close,fd)
    require(os.fstat(fd).st_ino==ns(pid)[kind],'namespace pin')
    return fd

def delegated(raw,ident):
    for line in raw.splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        who,start,count=line.split(':')
        require(who and start.isdecimal() and count.isdecimal() and int(count)>0
                and not int(start)<=ident<int(start)+int(count),'delegation conflict')

def identities():
    for lookup,ident in zip((pwd.getpwuid,grp.getgrgid),OUTER):
        try:
            lookup(ident)
        except KeyError:
            pass
        else:
            raise ValueError('NSS conflict')
    require(all(u.pw_uid!=45000 and u.pw_gid!=45001 for u in pwd.getpwall())
            and all(g.gr_gid!=45001 for g in grp.getgrall()),'local identity')
    for name,ident in zip(('subuid','subgid'),OUTER):
        p=Path('/etc')/name
        if os.path.lexists(p):
            info=p.lstat()
            require(stat.S_ISREG(info.st_mode) and not info.st_uid and
                    not info.st_mode&0o022 and info.st_size<=65536,'delegations')
            delegated(p.read_text(),ident)
    for t in PROC.glob('[0-9]*/task/[0-9]*/status'):
        try:
            fields=dict(line.split(':',1) for line in bounded_text(t,MAX_STATUS).splitlines())
        except (FileNotFoundError,ProcessLookupError):
            continue
        for k,v in [('Uid',45000),('Gid',45001),('Groups',45001)]:
            require(v not in map(int,fields[k].split()),'live identity conflict')

def devstr(dev):
    return f'{os.major(dev)}:{os.minor(dev)}'

def statmount_fields(raw,unique_id,old,dev,magic):
    size,_,mask,major,minor,kind,_,_,mid,parent,legacy,oldparent,attr=struct.unpack_from(
        '<IIQIIQIIQQIIQ',raw)
    require(72<=size<=len(raw) and mask&3==3 and mid==unique_id and mid>0
            and legacy==old and devstr(dev)==f'{major}:{minor}' and kind==magic
            and not attr&IDMAP,'statmount mapping')
    return [mid,legacy,attr,kind,major,minor,mask]

def mount_evidence(fd,meta,magic):
    # Linux arm64 statx(AT_EMPTY_PATH) -> statmount(SB_BASIC|MNT_BASIC).
    x=ctypes.create_string_buffer(256)
    must(libc.statx(fd,b'',0x1000,0x4100,x))
    require(struct.unpack_from('<I',x)[0]&0x4100==0x4100 and
            struct.unpack_from('<Q',x,32)[0]==meta.st_ino,'statx support')
    mid=struct.unpack_from('<Q',x,144)[0]
    req=ctypes.create_string_buffer(struct.pack('<IIQQ',24,0,mid,3))
    buf=ctypes.create_string_buffer(1024)
    must(libc.syscall(457,req,buf,1024,0))
    old,=[int(l.split()[1]) for l in bounded_text(PROC/'self/fdinfo'/str(fd),4096).splitlines()
          if re.fullmatch(r'mnt_id:\s+[0-9]+',l)]
    return statmount_fields(buf.raw,mid,old,meta.st_dev,magic)

def obj(fd,magic=ROOT_FS):
    s=os.fstat(fd)
    require(stat.S_ISDIR(s.st_mode),'directory')
    return [devstr(s.st_dev),s.st_ino,s.st_mode,s.st_uid,s.st_gid,mount_evidence(fd,s,magic)]

def anchor(stack,path):
    fd=os.open(path,os.O_PATH|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    stack.callback(os.close,fd)
    return fd

def roots(stack,leaf):
    return {str(p):anchor(stack,p) for p in [*reversed(leaf.parents),leaf,PROC,A,B]}

def snapshot(fds,leaf):
    def sample():
        return {k:obj(v,PROC_FS if k=='/proc' else ROOT_FS) for k,v in fds.items()}
    objects=sample()
    lines=bounded_text(PROC/'self/mountinfo',1<<20).splitlines()
    require(not any(row.split()[4].startswith(('/proc/self/', '/proc/thread-self/', '/proc/1/'))
                    or re.match(r'^/proc/[0-9]+(?:/|$)',row.split()[4]) for row in lines),
            'proc overlay')
    rows={}
    for name,item in objects.items():
        row,=[l for l in lines if l.split()[0]==str(item[5][1])]
        f,fs=row.split(' - ')
        cols=f.split()
        kind='proc' if name=='/proc' else 'ext4'
        require(len(row)<1024 and cols[2:5]==[item[0],'/', mountpoint(name,leaf)]
                and fs.split()[0]==kind and 'idmapped' not in cols[5].split(',')
                and len(cols)==6,'mount row')
        rows[cols[4]]=row
        if name not in (str(leaf),str(A)):
            require(item[3]==0 and not item[2]&0o022,'ancestor')
    require(objects==sample() and set(rows)=={'/','/proc',str(A),str(B),str(leaf)},'descriptor drift')
    return dict(objects=objects,rows=rows)

def packet(run,phase,subject,data=None):
    return dict(run=run,phase=phase,subject=list(subject),data=data)

def expect(sock,run,subject,phase,until):
    p=receive(sock,until)
    require(encode(p)==encode(packet(run,phase,subject,p['data'])) and now()<until,'phase')
    return p['data']

def match(view,subject,pins,reader):
    uid,gid=reader
    require(tuple(view['process'])==tuple(subject[:2]) and view['tid']==subject[0]
            and view['parent_pid']==pins['supervisor'][0] and not view['tracer_pid']
            and view['user_namespace']==pins['child']!=pins['user']
            and view['mount_namespace']==pins['mnt']==subject[2]
            and view['pid_namespace']==pins['pid'],'task binding')
    require(view['groups'] in ((), []) and encode(view['capabilities']) == encode([0]*5) and
            view['no_new_privs'] is True,'observer privilege')
    for kind,value,table in [('uid',uid,UIDMAP),('gid',gid,GIDMAP)]:
        require(list(view[kind+'_ids'])==[value]*4 and
                ranges(view[kind+'_map'])==ranges(table),'identity translation')

def projected(objects,leaf):
    item=objects[str(leaf)]
    require(item[2:5]==[stat.S_IFDIR|0o700,*OUTER], 'initial leaf')
    require([translate(ranges(table),v) for table,v in zip((UIDMAP,GIDMAP),INNER)]
            ==item[3:5],'projection')
    return [*item[:3],*INNER,item[5]]

def check_pair(sample,pins,leaf):
    child,outer=sample['child'],sample['outer']
    for view,coords in [(child,INNER),(outer,OUTER)]:
        match(view['task'],pins['subject'],pins,coords)
        require(view['boot']==pins['boot'] and view['rows']==pins['control']['rows'],'boot/rows')
    require(outer['objects']==pins['control']['objects'] and
            set(outer['objects'])==set(child['objects'])==
            {str(p) for p in [*leaf.parents,leaf,PROC,A,B]},'object coverage')
    inner=projected(outer['objects'],leaf)
    for key,record in outer['objects'].items():
        other=child['objects'][key]
        require(len(record)==6 and len(record[5])==7 and record[5][6]&3==3
                and record[5][3]==(PROC_FS if key=='/proc' else ROOT_FS)
                and record[5][0]>0 and record[5][1]>0 and not record[5][2]&IDMAP
                and record[0]==f'{record[5][4]}:{record[5][5]}','mount evidence')
        point=mountpoint(key,leaf)
        row=outer['rows'][point]
        fields,fs=row.split(' - ')
        cols=fields.split()
        require(len(cols)==6 and cols[2:5]==[record[0],'/',point]
                and int(cols[0])==record[5][1] and 'idmapped' not in cols[5].split(',')
                and fs.split()[0]==('proc' if point=='/proc' else 'ext4')
                and record[5]==outer['objects'][point][5],'row association')
        if key in (str(leaf),str(A)):
            require(other==inner[:5]+[record[5]],'inner owner')
        else:
            require(record[3]==other[3]==0 and record[4]==0 and other[4]==pins['overflow']
                    and record[:4]==other[:4] and record[5]==other[5],'root anchor')
    require(sample['direct']==pins['user'],'namespace relationship')
    return inner

def sample(fds,leaf,subject,self_view):
    view=snapshot(fds,leaf)
    view.update(boot=BOOT.read_text().strip(),
                task=capture_subject(tuple(subject[:2]),process,self_view=self_view))
    return view

def timer(end):
    left=end-now()
    require(left>0,'deadline')
    signal.setitimer(signal.ITIMER_REAL,left/SEC)

# A normal exit alone never certifies a result. Each hop requires a bound
# terminal message, an independent matching wait status, EOF and a deadline.
EXIT = {'ok': 0, 'failed': 2, 'blocked': 3, 'unknown': 4}
REPORT_LIMIT = 49152
CONTEXT = None  # Set only in the forked worker before creating its observer.


def completion(action, evidence):
    try:
        action()
    except BaseException as exc:
        kind = ('failed' if isinstance(exc, Failed) else
                'blocked' if isinstance(exc, Blocked) else 'unknown')
        code = checkpoint(exc, 'translated.interrupted')
    else:
        kind, code = 'ok', None
    return dict(kind=kind, checkpoint=code, evidence=evidence)


def validate_completion(msg):
    require(type(msg) is dict and set(msg) == {'kind', 'checkpoint', 'evidence'}
            and type(msg['evidence']) is dict and type(msg['kind']) is str and msg['kind'] in EXIT, 'terminal schema')
    code = msg['checkpoint']
    require(code is None if msg['kind'] == 'ok' else
            type(code) is str and re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', code), 'terminal checkpoint')
    return EXIT[msg['kind']]


def resolve(msg, status):
    expected = validate_completion(msg)
    require(type(status) is int and status == expected << 8, 'terminal exit mismatch')
    code = msg['checkpoint']
    if expected == 2:
        check(False, code)
    if expected == 3:
        prerequisite(False, code)
    require(expected == 0, 'uncertain completion')
    return msg['evidence']


def observer(sock,output,run,leaf,boot_end,end,last,parent):
    timer(boot_end)
    prctl(1,signal.SIGKILL)
    require(os.getppid()==parent and os.getgroups()==[], 'parent')
    with open('/dev/null','r+b',buffering=0) as null:
        for i in range(3):
            os.dup2(null.fileno(),i)
    require(fdset()==sorted([0,1,2,sock.fileno(),output.fileno()]),'inherited fds')
    subject=process(os.getpid())
    must(libc.unshare(NEWUSER))
    send(sock,packet(run,'created',subject,ns('self')),boot_end)
    require(expect(sock,run,subject,'mapped',boot_end) is None,'mapping grant')
    limit_caps(0,last)
    os.setresgid(1001,1001,1001)
    os.setresuid(1000,1000,1000)
    set_caps(0)
    prctl(1,signal.SIGKILL)
    require(os.getppid()==parent and not os.getgroups(),'observer parent')
    verify_caps(0)
    require(now()<boot_end,'bootstrap expired')
    initial=fdset()
    with ExitStack() as stack:
        fds=roots(stack,leaf)
        send(sock,packet(run,'W0',subject,sample(fds,leaf,subject,True)),boot_end)
        require(expect(sock,run,subject,'observe',boot_end) is None,'observation')
        timer(end)
        facts = {}
        msg = completion(lambda: acquire(leaf, end, facts), facts)
        send(output, packet(run, 'walks', subject, msg), end)
        send(sock,packet(run,'W1',subject,sample(fds,leaf,subject,True)),end)
        require(expect(sock,run,subject,'finish',end) is None,'finish')
    require(fdset()==initial,'observer descriptors')
    send(sock,packet(run,'closed',subject),end)
    return validate_completion(msg)

def exchange(sock,output,pins,fds,leaf,initial,boot_end,end,report):
    run,subject=pins['run'],pins['subject']
    def hold(name,until):
        child=expect(sock,run,subject,name,until)
        require(process(os.getpid())==pins['supervisor'] and process(subject[0])==subject,
                'association')
        verify_caps(PTR)
        pair=dict(child=child,outer=sample(fds,leaf,subject,False),
                  direct=direct_user_parent(subject[0],initial,0xb702))
        report['before' if name == 'W0' else 'after'] = pair
        check_pair(pair,pins,leaf)
        verify_scratch(pair['outer'],leaf,CONTEXT[0])
        require(now()<until,'sample expiry')
        return pair
    before=hold('W0',boot_end)
    require(not select.select([sock,output],[],[],0)[0],'premature packet')
    ready=now()
    require(ready<boot_end,'bootstrap deadline')
    timer(end)
    send(sock,packet(run,'observe',subject),boot_end)
    report['ready'] = ready
    msg = expect(output, run, subject, 'walks', end)
    validate_completion(msg)
    report['observation'] = msg
    after=hold('W1',end)
    require(before==after,'window mismatch')
    send(sock,packet(run,'finish',subject),end)
    require(expect(sock,run,subject,'closed',end) is None,'close')


def witness(leaf,run,last,end,boot,outer,report):
    start=now()
    boot_end=min(start+5*SEC,end)
    timer(boot_end)
    os.setgroups([])
    limit_caps(SETUP,last)
    with ExitStack() as stack:
        a,b=socket.socketpair(type=socket.SOCK_SEQPACKET)
        c,d=socket.socketpair(type=socket.SOCK_SEQPACKET)
        for sock in (a,b,c,d):
            stack.callback(sock.close)
        parent=os.getpid()
        pid=os.fork()
        if not pid:
            try:
                a.close()
                c.close()
                code = observer(b,d,run,leaf,boot_end,end,last,parent)
                b.close()
                d.close()
                os._exit(code)
            except BaseException:
                os._exit(81)
        b.close()
        d.close()
        try:
            subject=process(pid)
            initial=pin_ns(stack,'self','user')
            pin_ns(stack,'self','mnt')
            pin_ns(stack,'self','pid')
            ids=ns('self')
            require(ids['mnt']!=outer['mnt'] and all(ids[k]==outer[k] for k in ('user','pid')),
                    'private mounts')
            child=expect(a,run,subject,'created',boot_end)
            user=pin_ns(stack,pid,'user')
            require(child==ns(pid) and child==dict(ids,user=os.fstat(user).st_ino)
                    and child['user']!=ids['user'] and process(pid)==subject and
                    direct_user_parent(pid,initial,0xb702)==ids['user'],'direct child')
            map_write(pid,'setgroups','deny\n')
            map_write(pid,'uid_map',UIDMAP)
            map_write(pid,'gid_map',GIDMAP)
            require((PROC/str(pid)/'setgroups').read_text().strip()=='deny','setgroups')
            limit_caps(PTR,last)
            send(a,packet(run,'mapped',subject),boot_end)
            fds=roots(stack,leaf)
            pins=dict(ids,child=child['user'],boot=boot,subject=subject,run=run,
                      supervisor=process(parent),control=snapshot(fds,leaf),
                      overflow=int((PROC/'sys/kernel/overflowgid').read_text()))
            report.update(pins=pins,start=start,bootstrap_end=boot_end,end=end)
            exchange(a,c,pins,fds,leaf,initial,boot_end,end,report)
            timer(end)
            require(a.recv(1)==c.recv(1)==b'','trailing packet')
            require(snapshot(fds,leaf)==pins['control'],'final anchors')
        finally:
            a.close()
            c.close()
            # The child only has protocol waits and a hard timer. No retries.
            waited, status = os.waitpid(pid, 0)
            report['observer_status'] = status
            require(waited == pid, 'observer wait')
        resolve(report['observation'], status)


def released(pins):
    # Check for surviving tasks or explicit namespace handles after both reaps.
    targets={f"user:[{pins['child']}]"}
    for p in PROC.iterdir():
        if not p.name.isdecimal():
            continue
        try:
            for path in (p/'ns/user',p/'ns/mnt',*(p/'fd').iterdir()):
                try:
                    require(os.readlink(path) not in targets,'residual namespace')
                except (FileNotFoundError,ProcessLookupError):
                    continue
        except (ProcessLookupError,FileNotFoundError):
            continue
    require(not (PROC/'thread-self/children').read_text().strip() and
            not any((PROC/str(pins[k][0])).exists() for k in ('supervisor','subject')),
            'child still present')


def mountpoint(key,leaf):
    return key if key in map(str,(PROC,A,B,leaf)) else '/'

def verify_scratch(view,leaf,p):
    o=view['objects']
    a,b,l=(o[str(k)] for k in (A,B,leaf))
    check(a[:5]==l[:5] and a[1]==b[1]==2,'translated.attachment')
    check(len({o[str(k)][5][0] for k in (Path('/'),A,B,leaf,PROC)})==5,'translated.ids')
    for k,role in [(A,'a'),(B,'b'),(leaf,'a')]:
        row=view['rows'][str(k)].split()
        check(row[2]==p[role]['device'] and int(row[1])==o['/'][5][1]
              and set(row[5].split(','))>={'rw','nodev','nosuid','noexec'}
              and o[str(k)][5][2]&15==14 and row[-1].split(',')[0]=='rw','translated.scratch')

def acquire(leaf,end,facts):
    p,reference=CONTEXT
    check(reference['source']=='a' and reference['valid'] and reference['leaf'][3:]==OUTER,
          'translated.reference')
    inner=dict(p,uid=INNER[0],gid=INNER[1])
    ref=dict(reference,leaf=(*reference['leaf'][:3],*INNER))
    from .mapping import thread_sample
    for key,table in [('uid_map',UIDMAP),('gid_map',GIDMAP)]:
        raw=(PROC/'thread-self'/key).read_bytes()
        require(ranges(raw.decode('ascii'))==ranges(table),'approved observer map')
        inner[key]=digest(raw)
    before=thread_sample(inner)
    observe(inner,leaf,None,end/SEC,ref,facts)
    after=thread_sample(inner)
    check(before==after,'translated.thread-samples')
    facts['thread_samples']=[before,after]

RESULT_KEYS = set("""access after before capacity checks conversions cycles descriptors_threads
endian exhaustion floors indices iteration kernel libc maps maximum_seconds namespace peak
python readiness retry rss sample_errors state terminal thread_samples tid uuid walks widths""".split())


def compare_provider(result, pins, leaf, child):
    # Only a complete record can establish a contradiction or a successful walk.
    require(set(result) == RESULT_KEYS and all(v is not None for v in result.values())
            and type(result['cycles']) is int and type(result['iteration']) is int
            and result['cycles'] == result['iteration'] == 1
            and result['before'] == result['after'] and result['before']
            and result['checks'] and len(result['capacity']) == 1 and len(result['uuid']) == 2
            and result['terminal'] == 'present' and result['access']
            and len(result['access']) == len(result['indices'])
            and result['state'] == 'coherent', 'incomplete observation')
    require(len(result['thread_samples']) == 2
            and result['thread_samples'][0] == result['thread_samples'][1], 'thread samples')
    for sample in result['thread_samples']:
        check(sample['tid'] == sample['pid'] == pins['subject'][0]
              and sample['parent'] == pins['supervisor'][0]
              and sample['namespace'] == result['namespace'] and sample['uid'] == [1000]*4
              and sample['gid'] == [1001]*4, 'translated.thread')
    check(result['tid'] == pins['subject'][0] and result['namespace'] == dict(
          user=pins['child'], mnt=pins['mnt'], pid=pins['pid']), 'translated.provider')
    for k, raw in [('uid', UIDMAP), ('gid', GIDMAP)]:
        check(result['maps'][k] == raw.split(), 'translated.provider-map')

    # check_pair already verified projection, unique mount IDs and legacy
    # fdinfo association for every child anchor against the initial view.
    expected = []
    for path in (*reversed(leaf.parents), leaf):
        dev, ino, mode, uid, gid, mount = child['objects'][str(path)]
        expected.append([mode, uid, gid, os.makedev(*map(int, dev.split(':'))), ino, mount[1]])
    conversions = [[i, len(expected)-1, expected[-1], expected[-1]] for i in (1, 2)]

    def descriptor(d):
        return type(d) is list and len(d) == 6 and all(type(v) is int for v in d)

    require(type(result['walks']) is list and len(result['walks']) == 2
            and all(type(w) is list and len(w) == len(expected) and
                    all(descriptor(d) for d in w) for w in result['walks'])
            and len(result['conversions']) == 2
            and all(type(c) is list and len(c) == 4 and type(c[0]) is type(c[1]) is int
                    and descriptor(c[2]) and descriptor(c[3]) for c in result['conversions']), 'incomplete walks')
    check(result['walks'] == [expected, expected]
          and encode(result['conversions']) == encode(conversions), 'translated.provider-descriptors')


def reconcile(data, p, leaf, run, supervisor, end):
    pins = data['pins']
    require(encode(pins['supervisor']) == encode(supervisor) and pins['run'] == run
            and pins['mnt'] == p['namespace'] == supervisor[2]
            and pins['user'] == p['user_namespace'] and pins['boot'] == p['boot']
            and pins['overflow'] == 65534 and data['end'] == end and now() < end
            and data['start'] < data['ready'] < data['bootstrap_end'] <= end
            and data['bootstrap_end'] <= data['start'] + 5*SEC, 'supervisor binding')
    require(encode(data['before']) == encode(data['after']), 'window mismatch')
    pair = data['before']
    check_pair(pair, pins, leaf)
    verify_scratch(pair['outer'], leaf, p)
    facts = resolve(data['observation'], data['observer_status'])
    compare_provider(facts, pins, leaf, pair['child'])


def work(p, leaf, run, end, report):
    witness(leaf, run, int((PROC/'sys/kernel/cap_last_cap').read_text()),
            end, p['boot'], ns(1), report)
    require(fdset() == [0, 1, 2] and not (PROC/'thread-self/children').read_text().strip(),
            'worker release')
    reconcile(report, p, leaf, run, process(os.getpid()), end)


def worker(channel, p, leaf, reference, run, end):
    global CONTEXT
    timer(end)
    # Do not start setup until the fixture owner has independently pinned us.
    require(channel.recv(1) == b'G', 'parent grant')
    os.dup2(channel.fileno(), 1)
    channel.close()
    CONTEXT = (p, reference)
    report = {}
    msg = completion(lambda: work(p, leaf, run, end, report), report)
    raw = encode(packet(run, 'worker', process(os.getpid()), msg))
    require(0 < len(raw) <= REPORT_LIMIT, 'worker size')
    with os.fdopen(1, 'wb') as stream:
        stream.write(raw)
    return validate_completion(msg)


def transfer(p, leaf, reference, run, end):
    with ExitStack() as stack:
        parent, child = socket.socketpair()
        stack.callback(parent.close)
        stack.callback(child.close)
        pid = os.fork()
        if not pid:
            try:
                parent.close()
                os._exit(worker(child, p, leaf, reference, run, end))
            except BaseException:
                os._exit(81)  # No valid terminal record.
        child.close()
        try:
            supervisor = process(pid)
            require(supervisor[2] == p['namespace'] and supervisor[1] > 0, 'worker identity')
            parent.sendall(b'G')
            with parent.makefile('rb') as stream:
                raw = stream.read(REPORT_LIMIT + 1)
        finally:
            parent.close()
            waited, status = os.waitpid(pid, 0)
            require(waited == pid, 'worker wait')
        return raw, status, supervisor


def finish(raw, status, supervisor, p, leaf, run, end, record):
    record['supervisor_pin'] = supervisor
    frame = decode(raw, REPORT_LIMIT)
    msg = frame['data']
    require(raw == encode(packet(run, 'worker', supervisor, msg)) and now() < end, 'worker frame')
    expected_worker = validate_completion(msg)
    data = msg['evidence']
    # Reserve room for the restored control and the unchanged record metadata.
    if len(json.dumps(msg, allow_nan=False)) > 24576:
        record['oversize'] = dict(digest=digest(raw), checkpoint=msg['checkpoint'])
        if 'observation' in data:
            observation = data['observation']
            validate_completion(observation)
            if len(encode(observation)) <= LIMIT:
                record['observations'] = observation['evidence']
        raise ValueError('action budget')
    record['translated'] = msg
    record['worker_exit'] = os.waitstatus_to_exitcode(status)
    if 'observation' in data:
        inner = data['observation']
        expected = validate_completion(inner)
        record['observations'] = inner.pop('evidence')
        observed = data['observer_status']
        record['child_exit'] = os.waitstatus_to_exitcode(observed)
        require(type(observed) is int and observed == expected << 8, 'observer exit mismatch')
        if expected:
            require(msg['kind'] == inner['kind'] and msg['checkpoint'] == inner['checkpoint']
                    and data['before'] == data['after'], 'inconsistent terminal records')
    require(status == expected_worker << 8, 'worker exit mismatch')
    # Only a verified scratch contradiction can precede the observer result.
    # A typed message with its underlying observation stripped is incomplete.
    if msg['kind'] != 'unknown':
        pins = data['pins']
        require(encode(pins['supervisor']) == encode(supervisor) and pins['run'] == run
                and pins['boot'] == p['boot'] and pins['mnt'] == p['namespace'], 'worker pin')
        if msg['checkpoint'] in ('translated.attachment', 'translated.ids', 'translated.scratch'):
            pair = data.get('after', data['before'])
            check_pair(pair, pins, leaf)
            verify_scratch(pair['outer'], leaf, p)
            raise ValueError('unconfirmed scratch failure')
        require('observation' in data and data['before'] == data['after'], 'missing observation')
        if msg['kind'] == 'ok':
            require(data['observation']['kind'] == 'ok', 'missing success')
    resolve(msg, status)
    # Reconstruct the observer envelope in memory without duplicating it on disk.
    observation = dict(data['observation'], evidence=record['observations'])
    reconcile(dict(data, observation=observation), p, leaf, run, supervisor, end)
    released(data['pins'])


def collect(p, leaf, reference, deadline, record):
    end = int(deadline*SEC)
    check(tuple(p[k] for k in ('uid', 'gid')) == OUTER
          and leaf == ROOT/p['run']/'parent'/'leaf', 'translated.context')
    require(fdset() == [0, 1, 2], 'unexpected runner descriptor')
    run = secrets.token_hex(16)
    raw, status, supervisor = transfer(p, leaf, reference, run, end)
    finish(raw, status, supervisor, p, leaf, run, end, record)


def check_parent(p):
    require(os.getresuid()==(0,0,0) and ns(1)['user']==ns('self')['user']==4026531837
            and ns(1)['pid']==ns('self')['pid'] and os.uname().release==KERNEL
            and tuple(p[k] for k in ('uid','gid'))==OUTER,'parent')
    for name in ('uid_map','gid_map'):
        raw=(PROC/'self'/name).read_bytes()
        require(raw==(PROC/'1'/name).read_bytes() and raw.split()==[b'0',b'0',b'4294967295'],'parent map')
    identities()

def check_provenance(p, proof, regression):
    # Both role pins belong to the separately reviewed release receipt.
    pins = regression.get('d2')
    prerequisite(type(pins) is dict and set(pins) == {'collector', 'compressor', 'rehearsal'}
                 and all(type(v) is str and re.fullmatch('[a-f0-9]{64}', v) for v in pins.values())
                 and len(set(pins.values())) == 3, 'translated.release')
    expected = dict(uid=UIDMAP, gid=GIDMAP, inner=list(INNER), rehearsal=pins['rehearsal'])
    prerequisite(proof.get('prior_record') == pins[p['role']]
                 and encode(proof.get('translation')) == encode(expected), 'translated.provenance')
