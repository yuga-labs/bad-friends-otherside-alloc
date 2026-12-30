"""Mudwater wave 2 allocation. Anyone can rerun this to check the airdrop list.

Usage:
  python3 mudwater_wave2.py
  (reads expanded_holders.csv, koda_holders.csv, mega_owners.csv and seed.txt from snapshot.py)
  or: python3 mudwater_wave2.py <expanded_holders.csv> <koda_holders.csv> <mega_owners.csv> <seed>

expanded_holders.csv / koda_holders.csv: Etherscan-style holder exports (HolderAddress, Quantity)
  taken at the snapshot block.
mega_owners.csv: token_id, owner for Mega Kodas 9901-9999 at the snapshot block.
seed: hash of the block 10 blocks after the snapshot block.

Writes airdrop_list.csv and prints SHA-256 fingerprints of every input and output.
"""
import csv, hashlib, sys
from collections import Counter

DEED_PACKS, KODA_PACKS = 2000, 500
MEGA_CAP = 5
EXCLUDED = {  # not people: team treasury, protocol and vault contracts
    "0xa858ddc0445d8131dac4d1de01f834ffcba52ef1": "Yuga Labs (Etherscan public tag)",
    "0xe8cbeccf2140238c5358e60c69203303f3a91732": "OtherdeedStrategy: DEEDSTR token contract",
    "0x5afe00ea2870004f0656db5feba14ac9a4005afe": "SAFU receipt vault contract",
}

def deed_packs(n):   return 3 if n >= 50 else 2 if n >= 15 else 1 if n >= 8 else 0
def koda_packs(reg): return 2 if reg >= 20 else 1 if reg >= 5 else 0

def sha(path): return hashlib.sha256(open(path, "rb").read()).hexdigest()

def holders(path):
    return {r["HolderAddress"].lower(): int(r["Quantity"]) for r in csv.DictReader(open(path))
            if r["HolderAddress"].lower() not in EXCLUDED}

def raffle(pool, seed, n):
    """Weighted draw, one win per wallet. key = u^(1/entries), u from sha256(seed:address)."""
    def key(a):
        h = int.from_bytes(hashlib.sha256(f"{seed}:{a}".encode()).digest(), "big")
        return ((h + 1) / (2**256 + 1)) ** (1.0 / pool[a])
    return sorted(sorted(pool), key=key, reverse=True)[:n]

def main(deed_csv, koda_csv, mega_csv, seed):
    seed = seed.lower()
    deeds, kodas = holders(deed_csv), holders(koda_csv)
    megas = Counter(r["owner"].lower() for r in csv.DictReader(open(mega_csv))
                    if r["owner"] and r["owner"].lower() not in EXCLUDED)
    out = Counter(); dp = Counter(); kp = Counter()

    # Deeds: tiers, then raffle for 1-7 deed wallets
    for a, n in deeds.items(): dp[a] += deed_packs(n)
    deed_pool = {a: n for a, n in deeds.items() if deed_packs(n) == 0}
    for a in raffle(deed_pool, "deeds:" + seed, DEED_PACKS - sum(dp.values())): dp[a] += 1

    # Kodas: Megas (capped), regular tiers, then raffle for 1-4 regular
    for a, m in megas.items(): kp[a] += min(m, MEGA_CAP)
    regular = {a: n - megas.get(a, 0) for a, n in kodas.items()}
    for a, r in regular.items(): kp[a] += koda_packs(r)
    koda_pool = {a: r for a, r in regular.items() if 1 <= r <= 4}
    for a in raffle(koda_pool, "kodas:" + seed, KODA_PACKS - sum(kp.values())): kp[a] += 1

    if sum(dp.values()) != DEED_PACKS or sum(kp.values()) != KODA_PACKS:
        sys.exit(f"Totals don't add up (deeds {sum(dp.values())}/{DEED_PACKS}, kodas {sum(kp.values())}/{KODA_PACKS}). "
                 "The guaranteed tiers use more packs than exist, or the raffle pool is too small. Stop and check the inputs.")
    with open("airdrop_list.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["address", "deed_packs", "koda_packs", "total_packs"])
        for a in sorted(set(dp) | set(kp)):
            if dp[a] + kp[a]: w.writerow([a, dp[a], kp[a], dp[a] + kp[a]])
    print("seed:", seed)
    for p in (deed_csv, koda_csv, mega_csv, "airdrop_list.csv"): print(f"sha256 {sha(p)}  {p}")
    print(f"deed packs {sum(dp.values())}  koda packs {sum(kp.values())}  wallets {sum(1 for a in set(dp)|set(kp) if dp[a]+kp[a])}")

if __name__ == "__main__":
    args = sys.argv[1:5] or ["expanded_holders.csv", "koda_holders.csv", "mega_owners.csv"]
    if len(args) == 3: args.append(open("seed.txt").read().strip())
    main(*args)
