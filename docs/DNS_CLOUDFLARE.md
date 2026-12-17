# Moving vidhisangh.com DNS to Cloudflare (runbook, prepared 17 December 2026)

**Why.** The zone is served by one machine, the app server (`ns1` and `ns2` are both `203.193.166.109`),
with response-rate limiting. Receivers that look up SPF, DKIM and DMARC in a burst sometimes get no answer,
the DKIM check fails and the invitation goes to spam (mail-tester 3.8/10 on 22 Nov; `_dmarc.news` has been
`p=none` since). Cloudflare's free DNS answers from hundreds of anycast servers. Nothing else changes: the
app, mail (Titan, Brevo) and TLS stay where they are; **every record stays "DNS only" (grey cloud)**.

**Done 17 Dec 2026 evening**: zone added by the owner (Free), 21 records imported DNS-only, `verify` matches every record except the CAA extras from Universal SSL; `python3-certbot-dns-cloudflare` installed and `/etc/letsencrypt/cloudflare.ini` (root, 600) written. Cloudflare nameservers: `anastasia.ns.cloudflare.com`, `theo.ns.cloudflare.com`.

**17 Dec 2026 ~20:30 IST**: the owner changed the nameservers at PDR; the .com registry lists anastasia/theo; public resolvers still cached ns1/ns2 (old NS TTL); Cloudflare zone `pending` until its check. `certbot reconfigure … --authenticator dns-cloudflare` passed its dry run and is saved (renewal no longer touches BIND). Still to do: once `dig NS vidhisangh.com @1.1.1.1` shows Cloudflare and the zone is `active`, disable Universal SSL (owner), re-run `verify`, mail-tester one invitation, set `_dmarc.news` to `p=quarantine`, and after 48 h retire BIND (step 6) and remove the stale `manual_auth_hook`/`manual_cleanup_hook` lines from the renewal conf.

**What is ready.** `infra/dns/vidhisangh.com.cloudflare.zone` (the live zone minus SOA/NS/glue and the
transient ACME records) and `infra/dns/cloudflare_dns.py` (status / import / unproxy / verify through the
Cloudflare API with a scoped token; `verify` compares every record's answer from the new nameservers with
BIND's). Registrar: PDR Ltd (PublicDomainRegistry; the reseller login the owner used to buy the domain).
Expiry 11 July 2027.

## Steps

1. **Owner: Cloudflare account and site.** dash.cloudflare.com → Add a site → `vidhisangh.com` → Free plan.
   Cloudflare scans and shows the nameserver pair it assigned (two names like `ada.ns.cloudflare.com`).
   Do not change anything at the registrar yet.
2. **Owner: API token.** My Profile → API Tokens → Create Token → "Edit zone DNS" template, zone resource
   limited to `vidhisangh.com`. Hand the token over privately (not in chat); it goes in the environment only.
3. **Import and check.** From this repo:
   ```
   CLOUDFLARE_API_TOKEN=… python3 infra/dns/cloudflare_dns.py status      # the zone exists, which nameservers
   CLOUDFLARE_API_TOKEN=… python3 infra/dns/cloudflare_dns.py import      # the zone file, proxied=false
   CLOUDFLARE_API_TOKEN=… python3 infra/dns/cloudflare_dns.py unproxy     # belt and braces: grey-cloud all
   python3 infra/dns/cloudflare_dns.py verify <ns1.cloudflare> <ns2.cloudflare>   # must print "all records match"
   ```
   Cloudflare's import skips NS records and may add nothing for the apex NS; that is expected. If the scan
   added proxied A records before the import, `unproxy` fixes them.
4. **Certificates first.** Renewal is `dns-01` through a hook that writes into BIND
   (`/usr/local/sbin/acme-dns-auth.sh`); it stops working the moment BIND is no longer authoritative.
   `http-01` is not an option: on 17 Dec Let's Encrypt's secondary validators got **403 from a hop before
   nginx** (nginx logged 200 for the validators that reached it; the 403 ones never appeared in the log),
   so some hosting-side filter answers foreign requests on port 80. Switch to the Cloudflare DNS plugin:
   ```
   sudo apt-get install -y python3-certbot-dns-cloudflare
   sudo install -m 600 /dev/null /etc/letsencrypt/cloudflare.ini
   printf 'dns_cloudflare_api_token = %s\n' "$TOKEN" | sudo tee /etc/letsencrypt/cloudflare.ini >/dev/null
   sudo certbot reconfigure --cert-name vidhisangh.com --authenticator dns-cloudflare \
        --dns-cloudflare-credentials /etc/letsencrypt/cloudflare.ini --dns-cloudflare-propagation-seconds 30
   ```
   `reconfigure` performs a dry run and only saves on success, and the dry run can only pass **after step 5
   has propagated**: Let's Encrypt looks `_acme-challenge` up at the nameservers the registry lists, so while
   those are still ns1/ns2 (BIND) the record the plugin wrote into Cloudflare is invisible. Install the
   plugin and the credentials file before the switch (done 17 Dec), run `reconfigure` once `dig NS
   vidhisangh.com @1.1.1.1` shows Cloudflare. Until then the BIND hook keeps working. Current certificate
   expires 7 March 2027 (renews from ~5 Feb).
   **Universal SSL**: Cloudflare adds CAA records for its own CAs (comodoca, digicert, pki.goog, ssl.com) to any
   zone with CAA records while Universal SSL is on. We are DNS-only and want Let's Encrypt only: dashboard →
   SSL/TLS → Edge Certificates → **Disable Universal SSL** (the DNS token cannot do it). `verify` then matches.
5. **Owner: nameservers at the registrar.** PDR/reseller panel → Domain → Name Servers → replace
   `ns1.vidhisangh.com` / `ns2.vidhisangh.com` with the two Cloudflare names. Also delete the **child
   nameserver (glue) records** `ns1`/`ns2` there once the move is confirmed (step 7). Propagation: the .com
   registry updates within minutes; resolvers follow within the old NS TTL (up to 48 h for some).
6. **Keep BIND running** for 48 hours (it keeps answering resolvers that still have the old NS cached), then
   `sudo systemctl disable --now named` and close port 53 in ufw/nftables. Remove the BIND ACME hook files
   and the `$INCLUDE` line only after a successful certbot dry run on the new plugin.
7. **Confirm and tighten.** `dig NS vidhisangh.com @1.1.1.1` shows Cloudflare; `dig TXT brevo1._domainkey.news.vidhisangh.com`
   answers from anywhere; mail-tester on one invitation (send `message_for` to the test address from the
   server) should show `dkim=pass dmarc=pass`. Then set `_dmarc.news` back to `p=quarantine` (Cloudflare
   dashboard or API) and, after a clean week, consider `p=reject`. Brevo: Senders & Domains → re-check the
   domain so its status turns green.
8. **Record** the date in PROJECT_STATUS, mark the DNS item in FUTURE_DELIVERABLES done, and update the
   nginx template comment ("TLS: Let's Encrypt via certbot dns-01 (Cloudflare)").

## Things that must not change
- No proxying (orange cloud): the API's rate limiter, webhooks (Brevo, Razorpay), the WebSocket and
  the apps' certificate pinning expectations all assume the real server IP; mail CNAMEs cannot be proxied.
- `CAA 0 issue "letsencrypt.org"` stays; Cloudflare's own certificates are not used while DNS-only.
- The registrar stays PDR; only the nameservers move.
