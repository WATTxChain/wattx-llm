# GH0ST_B0Y on a free VPS + GitHub Pages

```
 browser ──► https://ghostboy.wattxchange.app        GitHub Pages (static export of GH0ST_B0Y/webapp)
    │
    └─ fetch + Bearer token ─► https://llm-api.wattxchange.app   Cloudflare Tunnel (no open ports)
                                   │
                         VPS ──────┴──────────────────────────────────────────────
                          ghostboy-api      Next.js API :3000  (auth, chat, nodes, payments)
                          ghostboy-genesis  Python      :8000  (7 chains + EV-LLM oracle, localhost only)
                          postgresql        :5432
                          ollama (optional) :11434
```

## 1. VPS

**Oracle Cloud Always Free** is the only free tier big enough to also run a small LLM:
create an *Ampere A1* instance (shape `VM.Standard.A1.Flex`, up to 4 OCPU / 24 GB), image **Ubuntu 24.04**.
Without Ollama, any 1 GB VM is enough. Point chat at another `OLLAMA_URL` in that case.

No ingress rules are needed: everything binds to 127.0.0.1 and leaves through the tunnel.

```bash
git clone --recurse-submodules https://github.com/WATTxChain/wattx-llm.git
cd wattx-llm
sudo deploy/vps/setup.sh \
  --frontend-origin https://ghostboy.wattxchange.app \
  --admin-wallet 0xYourAdminWallet \
  --with-ollama --ollama-model llama3.2:3b
```

Secrets are generated into `/etc/ghostboy/api.env` (DB password, `NEXTAUTH_SECRET`, `ORACLE_SECRET`).
Chain data lives in `/var/lib/ghostboy/genesis`. Re-running the script updates and rebuilds
without touching existing secrets or data.

## 2. Cloudflare Tunnel

Dashboard → Zero Trust → Networks → Tunnels → **Create tunnel** (cloudflared) → copy the token, then on the VPS:

```bash
sudo cloudflared service install <TUNNEL_TOKEN>
```

Add a **Public hostname** on that tunnel: `llm-api.wattxchange.app` → `http://127.0.0.1:3000`.
Do **not** expose `:8000`. The genesis API has unauthenticated write endpoints.

Then set the public API URL and restart:

```bash
sudo sed -i 's|^NEXTAUTH_URL=.*|NEXTAUTH_URL=https://llm-api.wattxchange.app|' /etc/ghostboy/api.env
sudo systemctl restart ghostboy-api
curl -s https://llm-api.wattxchange.app/api/chains/status | head -c 300
```

## 3. Frontend on GitHub Pages

In the `nucash-mining/GH0ST_B0Y_LLM` repo:

1. **Settings → Pages → Source: GitHub Actions**, custom domain `ghostboy.wattxchange.app`
   (DNS: `CNAME ghostboy → nucash-mining.github.io`, DNS-only / grey cloud).
2. **Settings → Secrets and variables → Actions → Variables:**

   | Variable | Value |
   |---|---|
   | `API_BASE` | `https://llm-api.wattxchange.app` |
   | `PAGES_CNAME` | `ghostboy.wattxchange.app` |
   | `WALLETCONNECT_PROJECT_ID` | from cloud.walletconnect.com |
   | `CHAIN_ID` | `11155111` |
   | `PAYMENT_RECEIVER` | ETH address for crypto payments |
   | `OLLAMA_DEFAULT_MODEL` | same as on the VPS, e.g. `llama3.2:3b` |
   | `CREDITS_PER_USD` / `PROVIDER_SHARE` / `ETH_PRICE_USD` | must match `TOKENS_PER_USD` / `PROVIDER_REVENUE_SHARE` / `ETH_PRICE_USD` on the VPS (defaults 100000 / 0.8 / 3000) |

3. Push to `main` (or run the *Deploy frontend to GitHub Pages* workflow manually).

No custom domain? Leave `PAGES_CNAME` empty, set `PAGES_BASE_PATH=/GH0ST_B0Y_LLM`, and use
`--frontend-origin https://nucash-mining.github.io` on the VPS.

Local static build: `cd GH0ST_B0Y/webapp && NEXT_PUBLIC_API_BASE=https://llm-api.wattxchange.app npm run build:pages` → `out/`.

## How auth works when split

Pages is a different origin from the API, so cookies aren't used. Signing in (`POST /api/session`
with a signed wallet message) returns a NextAuth-encrypted JWT. The frontend keeps it in
localStorage and sends `Authorization: Bearer …`. API routes accept that header or the normal
NextAuth cookie (`src/lib/session.ts`), so a full-stack deploy still works too.

- Sign-in messages must contain the wallet address and a timestamp under 10 minutes old (replay protection).
- **Email sign-in is off** (`ALLOW_EMAIL_LOGIN=false`). It has no password or verification, so anyone could claim any email.
- **Admin** = signed-in wallet listed in `ADMIN_WALLETS`. It is no longer email-based.

## What runs where (pages → data)

| Page | Data | Notes |
|---|---|---|
| `/stats` | `GET /api/market` | capacity (registered / online / in use / free), what's needed most, provider pool |
| `/explorer`, `/explorer/<chain>`, `/explorer/<chain>/block?id=` | `GET /api/explorer/*` → genesis API `/explorer/*` | read-only proxy with a path whitelist; payload keys that may hold user data are redacted |
| `/contribute` | `/api/market`, `POST /api/nodes/contribute` | allocation builder + payment calculator; the agent enforces VRAM/CPU limits from its heartbeat |
| `/pricing` | `POST /api/subscriptions` (ETH), Stripe checkout | per-model input/output pricing; plans can't include more usage than price ÷ `PROVIDER_REVENUE_SHARE` |
| `/vault` | user's own storage | wallet-derived AES-256-GCM; files live in a local folder, IndexedDB or the user's `gh0st-vault` server |

Users who want their vault on their own machine/VPS run the bundled server (ciphertext only):

```bash
curl -fsSLO https://ghostboy.wattxchange.app/gh0st-vault.mjs
node gh0st-vault.mjs --origin https://ghostboy.wattxchange.app     # prints an access token
```

Stripe (optional): webhook events `checkout.session.completed` **and** `invoice.paid` (renewals grant each month).

## Merged mining the 7 chains with WATTx

Each genesis chain is secured by one WATTx algorithm: CPU←RandomX, GPU←kHeavyHash, MEMORY←Ethash,
STORAGE←Equihash, NETWORK←X11, INPUT←SHA256d, OUTPUT←Scrypt. Settings: `/etc/ghostboy/genesis.env`.

**WATTx daemon side:** run `wattxd` (branch `genesis-aux-merged-mining` or later) with

```ini
genesisaux=127.0.0.1:8000
genesisauxsecret=<GENESIS_AUX_SECRET from /etc/ghostboy/genesis.env>
```

The built-in multi-algo merged stratum then adds the commitment to every WATTx coinbase and
forwards each accepted share that meets the matching chain's target. `-genesisaux` only accepts
localhost (the secret travels over plain HTTP), and if the genesis API is down the stratum simply
mines WATTx without the commitment.

What the daemon does, for reference (all on localhost `:8000`):

1. `GET /auxpow/work` → `commitment` (hex). Put it **once** in the coinbase of every WATTx job
   (scriptSig or an OP_RETURN output). It's `"GNSS"` + the merkle root of the 7 chains' templates.
   Re-fetch when it changes (new genesis tip, queued records, or every ~30 s).
2. For each share whose algorithm matches a chain and meets that chain's `target`, `POST /auxpow/submit`:
   ```json
   {"chain":"input","work_hash":"<from work>","aux_branch":["…","…","…"],
    "header":"<full WATTx header hex>","coinbase":"<coinbase tx hex>",
    "coinbase_branch":["<sibling hashes, internal order>"],"pow_hash":"<share PoW hash, internal order>"}
   ```
   Send `X-Aux-Secret: $GENESIS_AUX_SECRET` for shares only the stratum can verify (RandomX, kHeavyHash,
   Ethash, Equihash, X11, or any WATTx header that is itself merge-mined). Solo SHA256d/Scrypt headers are
   checked natively and need no secret; confirmed WATTx blocks are checked against the node when
   `GENESIS_WATTX_RPC_URL` is set.
3. Each block records how its work was proven (`native`, `wattx-chain`, `attested`); the explorer shows it.
   A WATTx header can secure at most one genesis block.

`GET /auxpow/status` shows targets, queued records and merge-mined counts per chain.

## Peer-to-peer sync between genesis nodes

Run the genesis API on more than one box and the nodes keep all 7 chains in step. The chain
with the most cumulative proof-of-work wins, and every block from a peer is re-verified before it's
stored. Settings live in `/etc/ghostboy/genesis.env`. Installs created before this section existed
need the `GENESIS_P2P_*` lines added by hand (see `setup.sh`).

1. **Expose only the sync endpoints.** `GENESIS_P2P_LISTEN=127.0.0.1:8010` starts a second listener that
   serves nothing but `/p2p/*`. On the Cloudflare tunnel, add a public hostname such as
   `genesis-p2p.wattxchange.app` → `http://127.0.0.1:8010`. Keep `:8000` private.
2. Set `GENESIS_P2P_URL=https://genesis-p2p.wattxchange.app` (used in announcements) and list the
   other nodes in `GENESIS_PEERS`. Then `sudo systemctl restart ghostboy-genesis`.
3. Check: `curl -s localhost:8000/p2p/status` lists peers, sync stats and recent log lines.

What a node accepts from a peer:

| Block | Accepted when |
|---|---|
| Merge-mined, `native` (solo SHA256d/Scrypt) | always, PoW recomputed locally |
| Merge-mined, `wattx-chain` | the parent is confirmed by **our** WATTx node (`GENESIS_WATTX_RPC_URL`), otherwise only from `GENESIS_TRUSTED_PEERS` |
| Merge-mined, `attested` (pool-validated shares) | only from `GENESIS_TRUSTED_PEERS` |
| Self-mined X25X | proof verifies with ≥ `GENESIS_P2P_MIN_X25X_DIFFICULTY` leading zero bytes (default 1, what the API mines at); never when `GENESIS_MERGE_MINING=enforce` |

Every merge-mined block's target must equal the target computed from the chain's own history, so
a peer can't make its blocks cheaper. Its timestamp must come after the median of the previous 11
blocks and be no more than 2 hours ahead. A peer that sends an invalid block is banned for an hour.
A block this node just can't check (attested, from an untrusted peer) isn't held against the peer.
The chain stops at the last block it could verify.

Reorgs happen automatically up to `GENESIS_P2P_MAX_REORG` blocks (default 500). Dropped blocks are
saved to `$GENESIS_HOME/orphans/<chain>/*.json` first, and their records go back into the
merged-mining queue.

Nodes refuse to peer unless they share the same genesis block, `GENESIS_AUX_BLOCK_SECONDS`, `GENESIS_P2P_MIN_X25X_DIFFICULTY` and
`GENESIS_MERGE_MINING` mode. **Everything written on-chain is replicated in full to peers.** The
explorer's field redaction doesn't apply to sync, so keep private data (vaults, GH0ST.MD) off-chain,
as it is now. To run a private node group, set the same `GENESIS_P2P_KEY` on every member.

## Operations

```bash
systemctl status ghostboy-genesis ghostboy-api ollama cloudflared
journalctl -u ghostboy-api -f
cd ~/wattx-llm && git pull --recurse-submodules && sudo deploy/vps/setup.sh   # update
```

Stripe webhook (if used): `https://llm-api.wattxchange.app/api/payments/stripe/webhook`.
