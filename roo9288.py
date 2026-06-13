#!/usr/bin/env python3
"""
Polymarket Simulation Bot
NOT REAL — educational/demo only. No real funds, no real transactions.
pip install python-dotenv
"""

import os, sys, time, random, hashlib
from datetime import datetime
from dataclasses import dataclass
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

# ── Config ────────────────────────────────────────────────────────────────────
PRIVATE_KEY   = os.getenv("PRIVATE_KEY", "")
INITIAL_BAL   = 1_000.0
TICK_INTERVAL = 2.0
MAX_BET_FRAC  = 0.06
MIN_EDGE      = 0.05
W             = 74

# ── ANSI ──────────────────────────────────────────────────────────────────────
R, BOLD, DIM      = "\033[0m", "\033[1m", "\033[2m"
GRN, RED, YLW     = "\033[92m", "\033[91m", "\033[93m"
CYN, BLU, MAG     = "\033[96m", "\033[94m", "\033[95m"

# ── Market templates ──────────────────────────────────────────────────────────
TEMPLATES = [
    ("Will BTC exceed $150k by end of 2026?",       ["Yes", "No"]),
    ("Will the Fed cut rates in Q3 2026?",           ["Yes", "No"]),
    ("Will SpaceX land on Mars before 2030?",        ["Yes", "No"]),
    ("Will ETH flip BTC in market cap 2026?",        ["Yes", "No"]),
    ("2026 World Cup Winner",                        ["Brazil", "France", "Argentina", "Other"]),
    ("Will OpenAI release GPT-5 in 2026?",           ["Yes", "No"]),
    ("US recession in H2 2026?",                     ["Yes", "No"]),
    ("Will AAPL hit $300 before year end?",          ["Yes", "No"]),
    ("Will SOL surpass ETH in total TVL?",           ["Yes", "No"]),
    ("Will AI automate >10% of US jobs by 2027?",    ["Yes", "No"]),
    ("Will Elon Musk still own X by 2027?",          ["Yes", "No"]),
    ("Will there be a nuclear test in 2026?",        ["Yes", "No"]),
    ("Will gold hit $4,000/oz by end of 2026?",      ["Yes", "No"]),
    ("Will TikTok be banned in the US in 2026?",     ["Yes", "No"]),
    ("Will a major crypto exchange fail in 2026?",   ["Yes", "No"]),
]

# ── Data ──────────────────────────────────────────────────────────────────────
@dataclass
class Outcome:
    name: str
    prob: float
    true_prob: float
    shares: float = 0.0
    avg_cost: float = 0.0

@dataclass
class Market:
    mid: str
    question: str
    outcomes: list
    volume: float
    close_tick: int
    resolved: bool = False
    winner: Optional[str] = None

@dataclass
class Trade:
    ts: datetime
    action: str
    question: str
    outcome: str
    shares: float
    price: float
    pnl: float = 0.0

# ── Wallet utils ──────────────────────────────────────────────────────────────
def derive_address(pk: str) -> str:
    seed = pk if pk else f"demo_{random.randint(0, 0xFFFFFF):06x}"
    return "0x" + hashlib.sha256(seed.encode()).hexdigest()[:40]

def short_addr(addr: str) -> str:
    return addr[:10] + "…" + addr[-6:]

# ── Market factory ────────────────────────────────────────────────────────────
def spawn_markets(n: int = 10, tick_offset: int = 0) -> list:
    pool = random.sample(TEMPLATES, min(n, len(TEMPLATES)))
    markets = []
    for i, (q, names) in enumerate(pool):
        k = len(names)
        raw = [random.random() for _ in range(k)]
        s = sum(raw)
        true_p = [v / s for v in raw]
        noisy  = [max(0.02, min(0.97, p + random.gauss(0, 0.07))) for p in true_p]
        ns = sum(noisy)
        mkt_p = [v / ns for v in noisy]
        outs = [Outcome(names[j], mkt_p[j], true_p[j]) for j in range(k)]
        markets.append(Market(
            mid        = f"m{tick_offset+i:04d}",
            question   = q,
            outcomes   = outs,
            volume     = random.uniform(5_000, 400_000),
            close_tick = tick_offset + random.randint(18, 90),
        ))
    return markets

# ── Portfolio ─────────────────────────────────────────────────────────────────
class Portfolio:
    def __init__(self):
        self.balance       = INITIAL_BAL
        self.trades: list  = []
        self.realized_pnl  = 0.0

    def buy(self, mkt: Market, idx: int, usd: float) -> Optional[Trade]:
        out = mkt.outcomes[idx]
        if usd < 0.5 or usd > self.balance or out.prob <= 0:
            return None
        shares = usd / out.prob
        out.avg_cost = (out.avg_cost * out.shares + usd) / (out.shares + shares)
        out.shares  += shares
        self.balance -= usd
        mkt.volume   += usd * 7
        t = Trade(datetime.now(), "BUY", mkt.question[:38], out.name, shares, out.prob)
        self.trades.append(t)
        return t

    def sell(self, mkt: Market, idx: int, shares: float) -> Optional[Trade]:
        out = mkt.outcomes[idx]
        if shares <= 0 or shares > out.shares:
            return None
        proceeds  = shares * out.prob
        pnl       = proceeds - out.avg_cost * shares
        self.balance      += proceeds
        self.realized_pnl += pnl
        out.shares -= shares
        t = Trade(datetime.now(), "SELL", mkt.question[:38], out.name, shares, out.prob, pnl)
        self.trades.append(t)
        return t

    def resolve(self, mkt: Market):
        for out in mkt.outcomes:
            if out.shares > 0:
                if out.name == mkt.winner:
                    pnl = out.shares - out.avg_cost * out.shares
                    self.balance      += out.shares
                    self.realized_pnl += pnl
                out.shares = out.avg_cost = 0.0

    def unrealized(self, markets: list) -> float:
        return sum(
            o.shares * (o.prob - o.avg_cost)
            for m in markets if not m.resolved
            for o in m.outcomes if o.shares > 0
        )

    def total_value(self, markets: list) -> float:
        pos = sum(
            o.shares * o.prob
            for m in markets if not m.resolved
            for o in m.outcomes if o.shares > 0
        )
        return self.balance + pos

    def win_rate(self) -> float:
        sells = [t for t in self.trades if t.action == "SELL"]
        if not sells:
            return 0.0
        wins = sum(1 for t in sells if t.pnl > 0)
        return wins / len(sells) * 100

# ── Kelly strategy ────────────────────────────────────────────────────────────
class Kelly:
    @staticmethod
    def fraction(true_p: float, mkt_p: float) -> float:
        if not (0 < mkt_p < 1):
            return 0.0
        b = (1 - mkt_p) / mkt_p
        f = (true_p * b - (1 - true_p)) / b
        return max(0.0, min(f, MAX_BET_FRAC))

    def run(self, pf: Portfolio, markets: list) -> int:
        n = 0
        for mkt in markets:
            if mkt.resolved:
                continue
            for i, out in enumerate(mkt.outcomes):
                edge = out.true_prob - out.prob
                if edge > MIN_EDGE:
                    bet = pf.balance * self.fraction(out.true_prob, out.prob)
                    if pf.buy(mkt, i, bet):
                        n += 1
                elif out.shares > 0 and edge < -0.03:
                    if pf.sell(mkt, i, out.shares * 0.55):
                        n += 1
        return n

# ── Price engine ──────────────────────────────────────────────────────────────
def tick_prices(markets: list):
    for mkt in markets:
        if mkt.resolved:
            continue
        raw = [
            max(0.01, o.prob + (o.true_prob - o.prob) * 0.03 + random.gauss(0, 0.009))
            for o in mkt.outcomes
        ]
        s = sum(raw)
        for i, o in enumerate(mkt.outcomes):
            o.prob = raw[i] / s

def resolve_due(markets: list, pf: Portfolio, tick: int):
    for mkt in markets:
        if mkt.resolved or tick < mkt.close_tick:
            continue
        r, cumul, winner = random.random(), 0.0, mkt.outcomes[-1].name
        for out in mkt.outcomes:
            cumul += out.true_prob
            if r <= cumul:
                winner = out.name
                break
        mkt.winner, mkt.resolved = winner, True
        pf.resolve(mkt)

# ── Renderer ──────────────────────────────────────────────────────────────────
def prob_bar(p: float, w: int = 16) -> str:
    n = int(p * w)
    return f"{CYN}{'█' * n}{DIM}{'░' * (w - n)}{R}"

def cpnl(v: float) -> str:
    s = f"+${v:,.2f}" if v >= 0 else f"-${abs(v):,.2f}"
    return (GRN if v >= 0 else RED) + s + R

def top(char="═"):    print(CYN + "╔" + char*(W-2) + "╗" + R)
def mid(char="═"):    print(CYN + "╠" + char*(W-2) + "╣" + R)
def sep():            print(CYN + "║" + "─"*(W-2) + "║" + R)
def bot_line():       print(CYN + "╚" + "═"*(W-2) + "╝" + R)
def row(s=""):        print(f"{CYN}║{R} {s}")

def render(b):
    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()
    pf, mkts = b.portfolio, b.markets
    upnl  = pf.unrealized(mkts)
    tpnl  = pf.realized_pnl + upnl
    tval  = pf.total_value(mkts)
    buys  = sum(1 for t in pf.trades if t.action == "BUY")
    sells = sum(1 for t in pf.trades if t.action == "SELL")

    top()
    row(BOLD + YLW + "  POLYMARKET BOT  ·  SIMULATION ONLY — NO REAL FUNDS OR TRANSACTIONS  ".center(W-4) + R)
    mid()
    row(f"Wallet : {CYN}{short_addr(b.address)}{R}   Tick: {BOLD}{b.tick_n}{R}   "
        f"Interval: {TICK_INTERVAL}s   Strategy: {MAG}Kelly Criterion{R}")
    row(f"Balance: {BOLD}${pf.balance:,.2f}{R}   "
        f"Portfolio: {BOLD}${tval:,.2f}{R}   "
        f"Total P&L: {cpnl(tpnl)}")
    row(f"Realized: {cpnl(pf.realized_pnl)}   "
        f"Unrealized: {cpnl(upnl)}   "
        f"Win Rate: {GRN}{pf.win_rate():.1f}%{R}   "
        f"Trades: B:{GRN}{buys}{R} S:{YLW}{sells}{R}")
    mid()
    row(BOLD + "ACTIVE MARKETS" + R)
    sep()

    active   = [m for m in mkts if not m.resolved]
    resolved = [m for m in mkts if m.resolved]

    for mkt in active[:6]:
        has_pos    = any(o.shares > 0 for o in mkt.outcomes)
        dot        = f"{GRN}◆{R}" if has_pos else f"{DIM}◇{R}"
        ticks_left = max(0, mkt.close_tick - b.tick_n)
        row(f"{dot} {BOLD}{mkt.question[:54]}{R}  {DIM}~{ticks_left} ticks left{R}")
        for out in mkt.outcomes:
            edge   = out.true_prob - out.prob
            ec     = GRN if edge > 0.02 else (RED if edge < -0.02 else DIM)
            pos_s  = f"  {GRN}{out.shares:.1f}sh @ {out.avg_cost:.3f}{R}" if out.shares > 0 else ""
            row(f"   {out.name:<14} {prob_bar(out.prob)} {out.prob:.3f}  "
                f"{ec}edge:{edge:+.3f}{R}{pos_s}")
        row(f"   {DIM}vol: ${mkt.volume:>12,.0f}{R}")

    if resolved:
        sep()
        row(f"{BOLD}RESOLVED ({len(resolved)}){R}")
        for m in resolved[-5:]:
            row(f"  {DIM}{m.question[:50]}{R}  →  {GRN}{m.winner}{R}")

    mid()
    row(BOLD + "RECENT TRADES" + R)
    sep()

    recent = list(reversed(pf.trades[-8:]))
    if not recent:
        row(f"{DIM}Scanning for opportunities…{R}")
    for t in recent:
        ac    = GRN if t.action == "BUY" else YLW
        pnl_s = f"  {cpnl(t.pnl)}" if t.pnl else ""
        row(f"{DIM}{t.ts.strftime('%H:%M:%S')}{R}  "
            f"{ac}{t.action:<4}{R}  "
            f"{t.shares:>7.1f}sh  "
            f"{t.outcome:<12} @ {t.price:.3f}  "
            f"{DIM}{t.question[:28]}{R}{pnl_s}")

    mid()
    row(f"{DIM}Ctrl+C to stop   Active: {len(active)}   Resolved: {len(resolved)}   "
        f"Iteration #{b.tick_n}{R}")
    bot_line()

# ── Bot ───────────────────────────────────────────────────────────────────────
class Bot:
    def __init__(self):
        self.address   = derive_address(PRIVATE_KEY)
        self.portfolio = Portfolio()
        self.markets   = spawn_markets(10, 0)
        self.strategy  = Kelly()
        self.tick_n    = 0

    def step(self):
        tick_prices(self.markets)
        resolve_due(self.markets, self.portfolio, self.tick_n)
        n_resolved = sum(m.resolved for m in self.markets)
        if n_resolved >= 3:
            self.markets = [m for m in self.markets if not m.resolved]
            self.markets += spawn_markets(n_resolved, self.tick_n)
        self.strategy.run(self.portfolio, self.markets)
        self.tick_n += 1

    def run(self):
        if not PRIVATE_KEY:
            print(f"{YLW}[WARN] No PRIVATE_KEY found in .env — running in demo mode.{R}")
            time.sleep(1.0)
        try:
            while True:
                self.step()
                render(self)
                time.sleep(TICK_INTERVAL)
        except KeyboardInterrupt:
            rpnl = self.portfolio.realized_pnl
            print(f"\n{CYN}Bot stopped after {self.tick_n} ticks.{R}  "
                  f"Realized P&L: {cpnl(rpnl)}\n")

# ── Entry ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    Bot().run()
