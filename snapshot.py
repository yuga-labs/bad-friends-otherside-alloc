"""Mudwater wave 2 snapshot: reads who owns every Otherdeed Expanded and Koda
directly from Ethereum at one block, and gets the raffle seed.

Usage:
  python3 snapshot.py <ethereum RPC URL> <snapshot block number>

Writes, in the current folder:
  expanded_holders.csv   HolderAddress, Quantity
  koda_holders.csv       HolderAddress, Quantity
  mega_owners.csv        token_id, owner   (Mega Kodas 9901-9999)
  seed.txt               hash of block (snapshot + 10), the raffle seed

Needs only Python 3 (no extra packages). Any Ethereum mainnet RPC works
(Alchemy, Infura, QuickNode, your own node...). Anyone who runs this with the
same block gets the same files.
"""
import csv, json, sys, time, urllib.error, urllib.request
from collections import Counter

EXPANDED = "0x790b2cf29ed4f310bf7641f013c65d4560d28371"
KODA = "0xe012baf811cf9c05c408e879c399960d1f305903"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"  # same address on every chain
ID_RANGE = range(0, 100001)      # every token ID either collection can use; missing IDs are skipped
MEGA_IDS = range(9901, 10000)
SEED_OFFSET = 10
BATCH = 250
OWNER_OF = bytes.fromhex("6352211e")
AGGREGATE3 = bytes.fromhex("82ad56cb")

def word(n): return n.to_bytes(32, "big")

def encode_aggregate3(target, token_ids):
    """aggregate3((address,bool,bytes)[]) calling ownerOf(id) on target, failures allowed."""
    n = len(token_ids)
    addr = word(int(target, 16))
    elem = []
    for t in token_ids:
        cd = OWNER_OF + word(t)                       # 36 bytes
        elem.append(addr + word(1) + word(0x60) + word(len(cd)) + cd + b"\0" * 28)
    heads = b"".join(word(n * 32 + i * len(elem[0])) for i in range(n))
    return AGGREGATE3 + word(0x20) + word(n) + heads + b"".join(elem)

def decode_aggregate3(data):
    """Returns a list of owner addresses (None where ownerOf failed)."""
    rd = lambda p: int.from_bytes(data[p:p + 32], "big")
    base = rd(0)
    n = rd(base)
    start = base + 32
    out = []
    for i in range(n):
        e = start + rd(start + i * 32)
        ok, off = rd(e), rd(e + 32)
        ln = rd(e + off)
        ret = data[e + off + 32: e + off + 32 + ln]
        out.append("0x" + ret[12:32].hex() if ok and ln == 32 else None)
    return out

class RPC:
    def __init__(self, url): self.url, self.i, self.ok = url, 0, 0
    def call(self, method, params):
        self.i += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self.i, "method": method, "params": params}).encode()
        headers = {"Content-Type": "application/json", "User-Agent": "mudwater-snapshot/1.0"}
        for attempt in range(6):
            try:
                req = urllib.request.Request(self.url, body, headers)
                r = json.load(urllib.request.urlopen(req, timeout=60))
                if "error" in r: raise RuntimeError(r["error"])
                self.ok += 1
                return r["result"]
            except urllib.error.HTTPError as e:
                detail = e.read()[:300].decode(errors="replace")
                if e.code in (401, 403) and (self.ok == 0 or attempt == 5):
                    sys.exit(f"The RPC refused the {method} call: HTTP {e.code} {e.reason}. {detail}\n"
                             "Check that the URL includes your API key and that the key is active for Ethereum mainnet.")
                if attempt == 5: sys.exit(f"{method} failed: HTTP {e.code} {e.reason}. {detail}")
                print(f"  {method}: HTTP {e.code}, waiting and retrying", file=sys.stderr); time.sleep(3 * 2 ** attempt)
            except Exception as e:
                if attempt == 5: sys.exit(f"{method} failed: {e}")
                print(f"  {method}: {e}, retrying", file=sys.stderr); time.sleep(2 ** attempt)

def owners(rpc, contract, ids, block):
    ids = list(ids); res = {}
    for k in range(0, len(ids), BATCH):
        chunk = ids[k:k + BATCH]
        data = "0x" + encode_aggregate3(contract, chunk).hex()
        raw = rpc.call("eth_call", [{"to": MULTICALL3, "data": data}, hex(block)])
        for t, o in zip(chunk, decode_aggregate3(bytes.fromhex(raw[2:]))):
            if o: res[t] = o
        print(f"  {contract[:10]}… token {chunk[-1]:>6}: {len(res)} found", file=sys.stderr, end="\r")
        time.sleep(0.2)  # stay under free-tier rate limits
    print(file=sys.stderr)
    return res

def write_holders(path, own):
    c = Counter(own.values())
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["HolderAddress", "Quantity"])
        for a, n in sorted(c.items(), key=lambda x: (-x[1], x[0])): w.writerow([a, n])
    return len(own), len(c)

def main(url, block):
    block = int(block); rpc = RPC(url)
    latest = int(rpc.call("eth_blockNumber", []), 16)
    if block > latest: sys.exit(f"Block {block} hasn't been mined yet (latest is {latest}).")
    print(f"Snapshot at block {block}", file=sys.stderr)

    exp = owners(rpc, EXPANDED, ID_RANGE, block)
    kod = owners(rpc, KODA, ID_RANGE, block)
    t, h = write_holders("expanded_holders.csv", exp); print(f"Otherdeed Expanded: {t} tokens, {h} wallets")
    t, h = write_holders("koda_holders.csv", kod); print(f"Kodas: {t} tokens, {h} wallets")
    with open("mega_owners.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["token_id", "owner"])
        for i in MEGA_IDS: w.writerow([i, kod.get(i, "")])
    print(f"Mega Kodas on the Koda contract: {sum(1 for i in MEGA_IDS if i in kod)} of 99")

    seed_block = block + SEED_OFFSET
    if seed_block > latest:
        print(f"Seed block {seed_block} isn't mined yet. Wait about {(seed_block - latest) * 12}s and run:\n"
              f"  python3 snapshot.py <RPC URL> {block} --seed-only")
        return
    seed = rpc.call("eth_getBlockByNumber", [hex(seed_block), False])["hash"]
    open("seed.txt", "w").write(seed + "\n")
    print(f"Seed (hash of block {seed_block}): {seed}")

def seed_only(url, block):
    rpc = RPC(url); seed_block = int(block) + SEED_OFFSET
    b = rpc.call("eth_getBlockByNumber", [hex(seed_block), False])
    if not b: sys.exit(f"Block {seed_block} isn't mined yet.")
    open("seed.txt", "w").write(b["hash"] + "\n")
    print(f"Seed (hash of block {seed_block}): {b['hash']}")

if __name__ == "__main__":
    if len(sys.argv) < 3: sys.exit(__doc__)
    (seed_only if "--seed-only" in sys.argv else main)(sys.argv[1], sys.argv[2])
