"""Load generator for a LOCAL copy of the API. Never point it at production.

First used on 1 Jan 2027 (PROJECT_STATUS, "Load test for a larger inflow"). The stack it expects:
  1. An empty Postgres database with every migration applied and the app role provisioned
     (`alembic upgrade head`, `python -m app.scripts.provision_db_role`, `python -m app.scripts.seed`),
     a Redis, and the API started as production starts it, with the rate limits lifted because every
     request comes from one address:
       VS_RATE_LIMIT_PER_MINUTE, VS_AUTH_RATE_LIMIT_PER_MINUTE, VS_AUTH_ACCOUNT_RATE_LIMIT_PER_MINUTE,
       VS_REGISTER_RATE_LIMIT_PER_MINUTE, VS_REFRESH_RATE_LIMIT_PER_MINUTE = 100000000
       taskset -c 0-3 gunicorn app.main:app --worker-class uvicorn.workers.UvicornWorker --workers 3 --bind 127.0.0.1:8794
     No mail settings in its environment, so nothing is sent.
  2. One member registered through the API (email template@example.com, password $MEMBER_PW), its user and
     tenant ids written to template.json beside seed_scale.py, then `seed_scale.py 10000 30000`.
  3. This file, on other cores than the API:  MEMBER_PW=... taskset -c 6-13 python load.py <mode> ...

Modes:
  baseline                     every request of every screen, one member at a time
  steps <seconds> <n,n,...>    n members at once with no pauses: where the API saturates
  register|login <total> <at a time>
  soak <seconds> <members> [ramp]   members at a human pace (2-8 s between actions); sign-ins spread over `ramp` s
  mixed <seconds> <members> <sign-ins a second>   members browsing while a stream of sign-ins arrives
"""
import asyncio, json, os, random, statistics, sys, time
import httpx

BASE = os.environ.get("LOAD_BASE", "http://127.0.0.1:8794/api/v1")
PW = os.environ["MEMBER_PW"]; N = int(os.environ.get("LOAD_MEMBERS", "10000"))
HDR = {"X-Requested-With": "VidhiSangh"}
uid = lambda g: __import__("uuid").UUID(__import__("hashlib").md5(f"u{g}".encode()).hexdigest())
pid = lambda i: __import__("uuid").UUID(__import__("hashlib").md5(f"p{i}".encode()).hexdigest())
gid = lambda j: __import__("uuid").UUID(__import__("hashlib").md5(f"g{j}".encode()).hexdigest())
def my_group(g):
    """A group this seeded member belongs to (see seed_scale.py), else the big one's id (403 for a non-member)."""
    j = (g - 1) // 53
    if 1 <= j <= 300 and (g - 1) % 53 <= 20 + (j % 100): return gid(j)
    return gid(1)
def open_post(lo, hi):
    i = random.randint(lo, hi)
    return pid(i + 1 if i % 7 == 0 else i)  # every seventh post is for connections only

class Stats:
    def __init__(self): self.t = {}; self.err = {}; self.codes = {}; self.exc = {}
    arm = 0.0
    def add(self, name, dt, code):
        if time.time() - dt < Stats.arm and name != "POST /auth/login": return
        self.t.setdefault(name, []).append(dt)
        if code >= 400 or code == 0:
            self.err[name] = self.err.get(name, 0) + 1; self.codes[code] = self.codes.get(code, 0) + 1
    def merge(self, o):
        for k, v in o["t"].items(): self.t.setdefault(k, []).extend(v)
        for k, v in o["err"].items(): self.err[k] = self.err.get(k, 0) + v
        for k, v in o["codes"].items(): self.codes[int(k)] = self.codes.get(int(k), 0) + v
        for k, v in o.get("exc", {}).items(): self.exc[k] = self.exc.get(k, 0) + v
    def dump(self): return {"t": self.t, "err": self.err, "codes": self.codes, "exc": self.exc}

def pct(xs, p):
    xs = sorted(xs); return xs[min(len(xs) - 1, int(len(xs) * p))] * 1000

async def call(c, st, name, method, path, **kw):
    t0 = time.perf_counter()
    try:
        r = await c.request(method, path, **kw); code = r.status_code
    except Exception as e:
        r = None; code = 0; st.exc[type(e).__name__] = st.exc.get(type(e).__name__, 0) + 1
    st.add(name, time.perf_counter() - t0, code)
    return r

async def login(c, g, st=None):
    st = st or Stats()
    r = await call(c, st, "POST /auth/login", "POST", "/auth/login", json={"email": f"load{g}@example.com", "password": PW})
    return {"Authorization": f"Bearer {r.json()['access_token']}"} if r is not None and r.status_code == 200 else None

async def open_app(c, st, h, g):
    """What the app asks for when a member opens it on Home (recorded from the real app)."""
    await asyncio.gather(
        call(c, st, "GET /auth/me", "GET", "/auth/me", headers=h),
        call(c, st, "GET /sample-data", "GET", "/sample-data", headers=h),
        call(c, st, "GET /privacy/notice", "GET", "/privacy/notice", headers=h),
        call(c, st, "GET /notifications/unread-count", "GET", "/notifications/unread-count", headers=h),
        call(c, st, "GET /profiles/me", "GET", "/profiles/me", headers=h),
        call(c, st, "GET /profiles/masters", "GET", "/profiles/masters", headers=h),
        call(c, st, "GET /network/home", "GET", "/network/home", headers=h),
        call(c, st, "GET /network/feed p1", "GET", "/network/feed", params={"page": 1, "size": 20}, headers=h),
    )

ACTIONS = [  # (weight, name, builder) — what a member does after Home
    (20, "GET /network/feed p2-5", lambda g: ("GET", "/network/feed", {"params": {"page": random.randint(2, 5), "size": 20}})),
    (10, "GET /network/people/{id}", lambda g: ("GET", f"/network/people/{uid(random.randint(1, N))}", {})),
    (10, "GET /network/users/{id}/posts", lambda g: ("GET", f"/network/users/{uid(random.randint(1, N))}/posts", {"params": {"page": 1, "size": 20}})),
    (6, "GET /profiles/{id}", lambda g: ("GET", f"/profiles/{uid(random.randint(1, N))}", {})),
    (8, "GET /network/directory", lambda g: ("GET", "/network/directory", {"params": {"page": 1, "size": 30}})),
    (6, "GET /network/connections/requests", lambda g: ("GET", "/network/connections/requests", {})),
    (5, "GET /network/connections/people", lambda g: ("GET", "/network/connections/people", {"params": {"status": "accepted"}})),
    (6, "GET /groups", lambda g: ("GET", "/groups", {"params": {"page": 1, "size": 30}})),
    (5, "GET /groups/{id}/posts", lambda g: ("GET", f"/groups/{my_group(g)}/posts", {"params": {"page": 1, "size": 20}})),
    (5, "GET /conversations", lambda g: ("GET", "/conversations", {})),
    (4, "GET /notifications", lambda g: ("GET", "/notifications", {})),
    (4, "GET /network/posts/{id}/comments", lambda g: ("GET", f"/network/posts/{open_post(29000, 29999)}/comments", {})),
    (6, "PUT reaction", lambda g: ("PUT", f"/network/posts/{open_post(29000, 29999)}/reaction", {"json": {"reaction": random.choice(["like", "celebrate", "support"])}})),
    (2, "POST comment", lambda g: ("POST", f"/network/posts/{open_post(29500, 29999)}/comments", {"json": {"body": "Noted, thank you."}})),
    (1, "POST post", lambda g: ("POST", "/network/posts", {"json": {"content": "Load test note: the list for Monday is out. #civil", "visibility": "public"}})),
    (2, "POST connect", lambda g: ("POST", f"/network/connections/{uid(random.randint(1, N))}", {"json": {}})),
]
W = [a[0] for a in ACTIONS]

async def member(c, st, g, stop, think, ramp=0.0):
    if ramp: await asyncio.sleep(random.uniform(0, ramp))
    h = await login(c, g, st if ramp else None)
    if not h: st.add("login failed", 0, 0); return
    t_login = time.time()
    while time.time() < stop:
        if time.time() - t_login > 600:
            h = await login(c, g) or h; t_login = time.time()
        await open_app(c, st, h, g)
        for _ in range(random.randint(3, 8)):
            if time.time() >= stop: break
            if think: await asyncio.sleep(random.uniform(*think))
            _, name, build = random.choices(ACTIONS, weights=W)[0]
            m, p, kw = build(g)
            await call(c, st, name, m, p, headers=h, **kw)
        if think: await asyncio.sleep(random.uniform(*think))

async def run_members(users, seconds, think, offset, ramp=0.0):
    st = Stats(); Stats.arm = time.time() + ramp; stop = time.time() + ramp + seconds
    lim = httpx.Limits(max_connections=max(20, users * 8), max_keepalive_connections=max(20, users * 8))
    async with httpx.AsyncClient(base_url=BASE, timeout=30, headers=HDR, limits=lim) as c:
        await asyncio.gather(*(member(c, st, offset + i * 7 + 1, stop, think, ramp) for i in range(users)))
    return st.dump()

def report(st, seconds, title, detail=True):
    allt = [x for k, v in st.t.items() if k != "POST /auth/login" for x in v]
    n = len(allt); errs = sum(v for k, v in st.err.items())
    line = f"{title}: {n} requests in {seconds}s = {n / seconds:.0f}/s; median {pct(allt, .5):.0f} ms, p95 {pct(allt, .95):.0f} ms, p99 {pct(allt, .99):.0f} ms; errors {errs} {dict(st.codes) if st.codes else ''} {dict(st.exc) if st.exc else ''}"
    print(line, flush=True)
    if detail:
        for k in sorted(st.t, key=lambda k: -pct(st.t[k], .95)):
            v = st.t[k]; print(f"    {k:38s} n={len(v):6d} median {pct(v, .5):6.0f}  p95 {pct(v, .95):6.0f}  max {max(v) * 1000:6.0f} ms  errors {st.err.get(k, 0)}")
    return {"title": title, "rps": n / seconds, "p50": pct(allt, .5), "p95": pct(allt, .95), "p99": pct(allt, .99), "errors": errs, "n": n}

def worker(args):
    users, seconds, think, offset, ramp = args
    return asyncio.run(run_members(users, seconds, think, offset, ramp))

def run_parallel(users, seconds, think, procs=6, ramp=0.0):
    from multiprocessing import Pool
    per = [users // procs + (1 if i < users % procs else 0) for i in range(procs)]
    jobs = [(u, seconds, think, 1000 * i, ramp) for i, u in enumerate(per) if u]
    with Pool(len(jobs)) as p: outs = p.map(worker, jobs)
    st = Stats()
    for o in outs: st.merge(o)
    return st

async def baseline():
    st = Stats()
    async with httpx.AsyncClient(base_url=BASE, timeout=30, headers=HDR) as c:
        for g in (4242, 17, 9001, 10):  # ordinary members, and one who writes a lot
            h = await login(c, g, st)
            for _ in range(8):
                await call(c, st, "GET /auth/me", "GET", "/auth/me", headers=h)
                for name, path, params in [("GET /sample-data", "/sample-data", None), ("GET /privacy/notice", "/privacy/notice", None), ("GET /notifications/unread-count", "/notifications/unread-count", None),
                                           ("GET /profiles/me", "/profiles/me", None), ("GET /profiles/masters", "/profiles/masters", None), ("GET /network/home", "/network/home", None),
                                           ("GET /network/feed p1", "/network/feed", {"page": 1, "size": 20}), ("GET /network/trending", "/network/trending", None), ("POST /auth/ws-ticket", None, None)]:
                    if path is None: await call(c, st, name, "POST", "/auth/ws-ticket", headers=h)
                    else: await call(c, st, name, "GET", path, params=params, headers=h)
                for _, name, build in ACTIONS:
                    m, p, kw = build(g); await call(c, st, name, m, p, headers=h, **kw)
    report(st, 1, "one member at a time", detail=True)

async def burst(kind, total, conc):
    st = Stats(); sem = asyncio.Semaphore(conc); tag = int(time.time()) % 100000
    async with httpx.AsyncClient(base_url=BASE, timeout=60, headers=HDR, limits=httpx.Limits(max_connections=conc + 5)) as c:
        async def one(i):
            async with sem:
                if kind == "register":
                    await call(c, st, "POST /auth/register", "POST", "/auth/register", json={"organisation_name": f"New Chambers {tag}-{i}", "practice_type": "individual", "full_name": f"Adv. New Member {i}", "email": f"new{tag}x{i}@example.com", "password": PW, "accept_terms": True})
                else:
                    await call(c, st, "POST /auth/login", "POST", "/auth/login", json={"email": f"load{1 + (i * 13) % N}@example.com", "password": PW})
        t0 = time.perf_counter(); await asyncio.gather(*(one(i) for i in range(total))); dt = time.perf_counter() - t0
    k = "POST /auth/register" if kind == "register" else "POST /auth/login"; v = st.t[k]
    print(f"{kind}: {total} at {conc} at a time: {total / dt:.1f}/s; median {pct(v, .5):.0f} ms, p95 {pct(v, .95):.0f} ms, max {max(v) * 1000:.0f} ms; errors {st.err.get(k, 0)} {dict(st.codes) if st.codes else ''}", flush=True)

async def signin_stream(rate, seconds, delay):
    """`rate` sign-ins a second for `seconds`, starting after `delay`: the stream members browsing must live with."""
    st = Stats(); await asyncio.sleep(delay); stop = time.time() + seconds; i = 0; tasks = []
    async with httpx.AsyncClient(base_url=BASE, timeout=30, headers=HDR, limits=httpx.Limits(max_connections=200)) as c:
        while time.time() < stop:
            i += 1
            tasks.append(asyncio.create_task(call(c, st, "sign-in stream", "POST", "/auth/login", json={"email": f"load{5000 + (i * 13) % 4000}@example.com", "password": PW})))
            await asyncio.sleep(1 / rate)
        await asyncio.gather(*tasks)
    return st.dump()

def stream_worker(args): return asyncio.run(signin_stream(*args))

if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "baseline": asyncio.run(baseline())
    elif mode in ("register", "login"): asyncio.run(burst(mode, int(sys.argv[2]), int(sys.argv[3])))
    elif mode == "steps":
        secs = int(sys.argv[2]); out = []
        for users in [int(x) for x in sys.argv[3].split(",")]:
            st = run_parallel(users, secs, None); out.append(report(st, secs, f"{users} members at once, no pauses", detail=(users == int(sys.argv[3].split(",")[-1]))))
            time.sleep(3)
        json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "steps.json"), "w"))
    elif mode == "mixed":
        from multiprocessing import Pool
        secs, users, rate = int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]); ramp = 40.0
        with Pool(1) as sp:
            fut = sp.apply_async(stream_worker, ((rate, secs, ramp),))
            st = run_parallel(users, secs, (2.0, 8.0), procs=5, ramp=ramp); so = fut.get()
        v = so["t"].get("sign-in stream", [])
        print(f"sign-ins alongside: {len(v)} at {rate:g}/s; median {pct(v, .5):.0f} ms, p95 {pct(v, .95):.0f} ms; errors {sum(so['err'].values())} {so['codes'] or ''}", flush=True)
        st.t.pop("POST /auth/login", None)
        report(st, secs, f"{users} members browsing while {rate:g} sign-ins a second arrive", detail=False)
    elif mode == "soak":
        secs, users = int(sys.argv[2]), int(sys.argv[3]); ramp = float(sys.argv[4]) if len(sys.argv) > 4 else 60.0; st = run_parallel(users, secs, (2.0, 8.0), ramp=ramp); report(st, secs, f"{users} members with 2-8 s between actions, {secs // 60} min")
