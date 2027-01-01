"""Fill a LOCAL load-test database: N members cloned from one registered member, with a network around them.

Usage (see load.py for the whole recipe): VS_POSTGRES_USER=<admin> VS_POSTGRES_PASSWORD=... python seed_scale.py 10000 30000
Reads template.json ({"user": "<id>", "tenant": "<id>"}) beside this file; the database name is vidhisangh_load.
Every seeded member signs in as load<N>@example.com with the template member's password.
"""
import asyncio, json, os, sys
import asyncpg

N = int(sys.argv[1]); POSTS = int(sys.argv[2])
T = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "template.json")))

async def cols(c, table):
    return [r["column_name"] for r in await c.fetch("select column_name from information_schema.columns where table_schema='public' and table_name=$1 order by ordinal_position", table)]

async def clone(c, table, key, over):
    """One row per g in 1..N, copied from the template's row, with `over` replacing the named columns."""
    names = await cols(c, table)
    exprs = [over.get(n, f"t.{n}") for n in names]
    sql = f"insert into {table} ({', '.join(names)}) select {', '.join(exprs)} from {table} t, generate_series(1, {N}) g where t.{key} = $1"
    return await c.execute(sql, T["tenant"] if key in ("id_t", "tenant_id") else T["user"])

CITY = "array['Delhi','Mumbai','Prayagraj','Lucknow','Chennai','Kolkata','Bengaluru','Hyderabad','Pune','Jaipur','Patna','Bhopal','Indore','Chandigarh','Kochi','Guwahati','Ahmedabad','Nagpur','Jabalpur','Ranchi','Cuttack','Jodhpur','Gwalior','Madurai','Aurangabad','Shimla','Dehradun','Raipur','Srinagar','Jammu']"
AREA = "array['Civil','Criminal','Family','Taxation','Corporate','Labour','Consumer','Property','Arbitration','Constitutional','Banking','Insolvency']"
PICK = lambda arr, seed: f"({arr})[1 + (abs(hashtext({seed})) % array_length({arr}, 1))]"

async def main():
    c = await asyncpg.connect(host="localhost", user=os.environ["VS_POSTGRES_USER"], password=os.environ["VS_POSTGRES_PASSWORD"], database="vidhisangh_load")
    await c.execute("set app.bypass_rls='on'; set synchronous_commit=off")
    uid = "md5('u' || g)::uuid"; tid = "md5('t' || g)::uuid"
    async with c.transaction():
        names = await cols(c, "tenants"); ex = [{"id": tid, "slug": "'load-' || g", "name": "'Chambers ' || g"}.get(n, f"t.{n}") for n in names]
        print("tenants", await c.execute(f"insert into tenants ({', '.join(names)}) select {', '.join(ex)} from tenants t, generate_series(1,{N}) g where t.id=$1", T["tenant"]))
        over = {"id": uid, "tenant_id": tid, "email": "'load' || g || '@example.com'", "full_name": "'Adv. Member ' || g", "is_email_verified": "true",
                "created_at": "now() - (g % 400) * interval '1 day'"}
        names = await cols(c, "users")
        for n in names:
            if n.startswith("email_verification_") and n not in over: over[n] = "0" if n.endswith(("attempts", "reminders")) else "null"
        ex = [over.get(n, f"t.{n}") for n in names]
        print("users", await c.execute(f"insert into users ({', '.join(names)}) select {', '.join(ex)} from users t, generate_series(1,{N}) g where t.id=$1", T["user"]))
        names = await cols(c, "user_roles"); ex = [{"id": "gen_random_uuid()", "user_id": uid, "tenant_id": tid}.get(n, f"t.{n}") for n in names]
        print("user_roles", await c.execute(f"insert into user_roles ({', '.join(names)}) select {', '.join(ex)} from user_roles t, generate_series(1,{N}) g where t.user_id=$1", T["user"]))
        names = await cols(c, "network_identities")
        over = {"id": "gen_random_uuid()", "user_id": uid, "tenant_id": tid, "display_name": "'Adv. Member ' || g", "headline": f"'Advocate, ' || {PICK(CITY, "'c' || g")} || ' · ' || {PICK(AREA, "'a' || g")}",
                "city": PICK(CITY, "'c' || g"), "is_verified": "(g % 3 = 0)", "discoverable": "true", "public_handle": "null"}
        ex = [over.get(n, f"t.{n}") for n in names]
        print("identities", await c.execute(f"insert into network_identities ({', '.join(names)}) select {', '.join(ex)} from network_identities t, generate_series(1,{N}) g where t.user_id=$1", T["user"]))
        print("profiles", await c.execute(f"""insert into professional_profiles (id, tenant_id, user_id, headline, bio, city, state, practice_areas, courts, languages, verification_status, professional_role, year_of_enrollment)
            select gen_random_uuid(), {tid}, {uid}, 'Advocate, ' || {PICK(CITY, "'c' || g")}, 'Practising since ' || (1990 + g % 34) || '. Matters before the High Court and the district courts.', {PICK(CITY, "'c' || g")}, 'State ' || (g % 28),
                   json_build_array({PICK(AREA, "'a' || g")}, {PICK(AREA, "'b' || g")}), json_build_array('High Court of ' || {PICK(CITY, "'c' || g")}, 'District Court'), json_build_array('English','Hindi'),
                   case when g % 3 = 0 then 'verified' else 'unverified' end, 'advocate', 1990 + g % 34 from generate_series(1,{N}) g"""))
        # Connections: each member with the next k members (k 5..34), accepted; plus one pending request from further away.
        print("connections", await c.execute(f"""insert into connections (id, requester_id, addressee_id, status, responded_at, created_at)
            select gen_random_uuid(), md5('u' || g)::uuid, md5('u' || (1 + (g + k - 1) % {N}))::uuid, 'accepted', now(), now() - (g % 200) * interval '1 day'
            from generate_series(1,{N}) g, generate_series(1,34) k where k <= 5 + (g % 30)"""))
        print("pending", await c.execute(f"""insert into connections (id, requester_id, addressee_id, status, created_at)
            select gen_random_uuid(), md5('u' || (1 + (g + 500 + j * 37) % {N}))::uuid, md5('u' || g)::uuid, 'pending', now() - j * interval '1 hour'
            from generate_series(1,{N}) g, generate_series(1,2) j"""))
        print("follows", await c.execute(f"""insert into follows (id, follower_id, followee_id) select gen_random_uuid(), md5('u' || g)::uuid, md5('u' || (1 + (g * 7 + k * 131) % {N}))::uuid
            from generate_series(1,{N}) g, generate_series(1,5) k where (g * 7 + k * 131) % {N} + 1 <> g on conflict do nothing"""))
        # Posts: some members write far more than others (a tenth of them write most posts), over the last 90 days.
        print("posts", await c.execute(f"""insert into posts (id, author_id, author_name, author_headline, post_type, content, visibility, hashtags, like_count, comment_count, created_at)
            select md5('p' || i)::uuid, md5('u' || a)::uuid, 'Adv. Member ' || a, 'Advocate', 'text',
                   'Update ' || i || ': ' || repeat('The bench took up the matter after lunch and the order is reserved. ', 1 + i % 6) || '#' || {PICK(AREA, "'h' || i")},
                   case when i % 7 = 0 then 'connections' else 'public' end, json_build_array(lower({PICK(AREA, "'h' || i")})), 0, 0,
                   now() - (i::float / {POSTS}) * interval '90 days'
            from (select i, case when i % 3 = 0 then 1 + (i * 7919) % {N} else 1 + ((i * 7919) % ({N} / 10)) * 10 end as a from generate_series(1,{POSTS}) i) s"""))
        print("reactions", await c.execute(f"""insert into post_reactions (id, post_id, user_id, reaction, created_at)
            select gen_random_uuid(), md5('p' || i)::uuid, md5('u' || (1 + (i * 31 + k * 977) % {N}))::uuid, (array['like','like','like','celebrate','support','insightful','curious'])[1 + (i + k) % 7], now() - (i::float / {POSTS}) * interval '90 days'
            from generate_series(1,{POSTS}) i, generate_series(1,40) k where k <= (i % 11) + (case when i % 50 = 0 then 29 else 0 end) on conflict do nothing"""))
        print("comments", await c.execute(f"""insert into post_comments (id, post_id, author_id, author_name, body, created_at)
            select gen_random_uuid(), md5('p' || i)::uuid, md5('u' || (1 + (i * 17 + k * 389) % {N}))::uuid, 'Adv. Member ' || (1 + (i * 17 + k * 389) % {N}), 'Thank you for sharing this; the same point came up before our bench last week.', now() - (i::float / {POSTS}) * interval '90 days'
            from generate_series(1,{POSTS}) i, generate_series(1,12) k where k <= (i % 5)"""))
        await c.execute("update posts p set like_count = (select count(*) from post_reactions r where r.post_id = p.id), comment_count = (select count(*) from post_comments m where m.post_id = p.id)")
        # Groups: 300, one very large (a fifth of all members), the rest 20-120 members.
        G = 300
        print("groups", await c.execute(f"""insert into groups (id, slug, name, description, group_type, visibility, owner_id, member_count, post_count, invite_code)
            select md5('g' || j)::uuid, 'load-group-' || j, 'Bar Association ' || j, 'Members of the bar.', 'bar_association', case when j % 4 = 0 then 'private' else 'public' end, md5('u' || j)::uuid, 0, 0, 'lg' || j from generate_series(1,{G}) j"""))
        print("memberships", await c.execute(f"""insert into group_memberships (id, group_id, user_id, member_name, member_headline, role, status)
            select gen_random_uuid(), md5('g' || j)::uuid, md5('u' || (1 + (j * 53 + k) % {N}))::uuid, 'Adv. Member ' || (1 + (j * 53 + k) % {N}), 'Advocate', case when k = 0 then 'owner' else 'member' end, 'active'
            from generate_series(1,{G}) j, generate_series(0, {N} / 5) k where k <= case when j = 1 then {N} / 5 else 20 + (j % 100) end on conflict do nothing"""))
        print("group posts", await c.execute(f"""insert into group_posts (id, group_id, author_id, author_name, content, created_at)
            select gen_random_uuid(), md5('g' || (1 + (i * i) % {G}))::uuid, md5('u' || (1 + ((1 + (i * i) % {G}) * 53 + i % 20) % {N}))::uuid, 'Adv. Member', 'Notice ' || i || ': the cause list for Monday is out.', now() - (i::float / 20000) * interval '60 days'
            from generate_series(1,20000) i"""))
        await c.execute("update groups g set member_count = (select count(*) from group_memberships m where m.group_id = g.id), post_count = (select count(*) from group_posts p where p.group_id = g.id)")
        print("notifications", await c.execute(f"""insert into notifications (id, user_id, type, actor_id, actor_name, message, link, is_read, created_at)
            select gen_random_uuid(), md5('u' || g)::uuid, 'connection_request', md5('u' || (1 + (g + k) % {N}))::uuid, 'Adv. Member', 'Adv. Member wants to connect with you.', '/app/network', k > 3, now() - k * interval '5 hours'
            from generate_series(1,{N}) g, generate_series(1,20) k"""))
    await c.execute("analyze")
    for t in ("users", "network_identities", "professional_profiles", "connections", "follows", "posts", "post_reactions", "post_comments", "groups", "group_memberships", "group_posts", "notifications"):
        print(t, await c.fetchval(f"select count(*) from {t}"))
    await c.close()

asyncio.run(main())
