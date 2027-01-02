#!/usr/bin/env python3
"""Screening engine tests. No network, no database — a synthetic frame.

    python tests/test_screen.py
"""

import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd

from app import screen
from app.screen import ScreenError
from app.universe import EASTERN

# ipo_age_years is this_year - ipo_year, read in exchange time same as
# derive() — computed once here so the synthetic ipo_year values below
# stay correct no matter what day this suite runs.
_THIS_YEAR = datetime.now(EASTERN).year

PASS = FAIL = 0


def check(label, condition, detail=""):
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  ok   {label}")
    else:
        FAIL += 1
        print(f"  FAIL {label}  {detail}")


_ONES = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
         "seven": 7, "eight": 8, "nine": 9}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}


def _word_to_int(word):
    """'thirty-nine' -> 39. Covers the range this count lives in."""
    tens, _, ones = word.lower().partition("-")
    return _TENS.get(tens, 0) + _ONES.get(ones, 0)


def frame():
    """Six rows chosen so every filter has both a hit and a miss."""
    return pd.DataFrame([
        # symbol  sector        price   chg   vol      mcap   pe    relvol
        ("NVDA", "Technology",  184.22,  1.84, 182e6, 4.51e12, 52.1, 1.20,
         -1.0, 12.0, 0.0, 3.0),
        ("AAPL", "Technology",  241.90, -0.31,  44e6, 3.62e12, 36.4, 0.80,
         -8.0, 5.0, 0.55, 45.0),
        ("XOM",  "Energy",      118.40,  3.42,  21e6, 5.10e11, 14.2, 2.40,
         -2.0, 3.0, 3.20, 2.0),
        ("PENNY", "Health Care",   0.42, -7.10, 900e3, 4.10e7, np.nan, 6.10,
         -78.0, -20.0, 0.0, np.nan),
        ("JNJ",  "Health Care", 162.10,  0.12,   6e6, 3.90e11, 24.8, 0.60,
         -4.0, 1.0, 3.05, 90.0),
        ("SPY",  None,          739.09,  0.42,  38e6, np.nan,  np.nan, 0.90,
         -0.5, 8.0, 1.10, np.nan),
    ], columns=["symbol", "sector", "price", "change_pct", "volume",
                "market_cap", "pe", "rel_volume", "pct_from_52w_high",
                "pct_from_sma50", "dividend_yield", "earnings_days"])


def syms(df):
    return sorted(df["symbol"].tolist())


def main():
    df = frame()
    # The aliases the evaluator leans on.
    df["mktcap"] = df["market_cap"]
    df["chg"] = df["change_pct"]
    df["sma50"] = df["price"] / (1 + df["pct_from_sma50"] / 100)
    df["sma200"] = df["sma50"] * 0.95
    df["sma_spread"] = (df["sma50"] - df["sma200"]) / df["sma200"] * 100
    df["eps_ttm"] = df["price"] / df["pe"]
    df["earnings_yield"] = df["eps_ttm"] / df["price"] * 100
    # Yahoo's scale: 1 is Strong Buy, 5 is Strong Sell. NVDA is a strong
    # buy, AAPL a plain buy, JNJ a hold, XOM a sell; PENNY and SPY carry
    # no analyst coverage at all.
    df["analyst_rating"] = [1.3, 2.1, 3.8, np.nan, 3.0, np.nan]
    df["quote_type"] = ["EQUITY"] * 5 + ["ETF"]
    # XOM gapped up and held it on real volume; NVDA gapped as big but gave
    # it back; AAPL held a gap too small to matter for relvol.
    df["gap_pct"] = [5.0, 4.5, 4.5, np.nan, np.nan, np.nan]
    df["gap_held"] = [False, True, True, None, None, None]
    # XOM yields enough but pays out more than it earns; JNJ yields enough
    # and covers it comfortably. Only JNJ should clear "Covered Dividend".
    df["payout_ratio"] = [np.nan, np.nan, 110.0, np.nan, 45.0, np.nan]
    # JNJ is quietly building volume on a flat tape; NVDA has the volume
    # but is too choppy, AAPL and SPY are flat but volume isn't building.
    df["volume_trend"] = [160.0, 90.0, 200.0, 300.0, 135.0, 110.0]
    # XOM and PENNY turn over a big slice of their float today; AAPL and
    # JNJ barely move theirs; NVDA and SPY sit in between.
    df["turnover_pct"] = [1.2, 0.3, 6.5, 8.0, 0.1, 3.0]
    df["atr_pct"] = [5.0, 1.5, 4.0, 15.0, 1.8, 1.0]
    # Day range, hand-picked so XOM sits near today's high, SPY near
    # today's low, and the rest fall in between.
    df["day_low"] = [180.0, 238.0, 114.0, 0.40, 161.0, 738.0]
    df["day_high"] = [186.0, 242.5, 118.6, 0.50, 163.0, 750.0]
    df["day_range_pct"] = ((df["price"] - df["day_low"])
                           / (df["day_high"] - df["day_low"]) * 100)
    # Where price sits in the 52-week range — NVDA near its 52w high,
    # PENNY near its 52w low, the rest spread across the middle.
    df["pct_52w_range"] = [96.0, 65.0, 40.0, 3.0, 55.0, 50.0]
    # XOM trades well below its sector's average P/E, NVDA well above its
    # own; AAPL and JNJ sit close enough to theirs to be unremarkable.
    # NVDA's estimates point to strong growth, AAPL and JNJ to modest
    # growth, XOM to a decline; PENNY and SPY carry no forward estimate.
    df["eps_growth"] = [35.0, 8.0, -5.0, np.nan, 15.0, np.nan]
    # P/E over eps_growth, same formula derive() uses: NVDA's high
    # multiple is cheap next to its growth, AAPL's modest multiple is
    # expensive next to its, JNJ sits in between; XOM's growth is
    # negative and PENNY/SPY carry no P/E, so all three stay null.
    df["peg"] = [52.1 / 35.0, 36.4 / 8.0, np.nan, np.nan, 24.8 / 15.0, np.nan]
    df["pe_spread"] = [30.0, -5.0, -35.0, np.nan, -10.0, np.nan]
    # Same shape as pe_spread but independent values, so a test that
    # confused the two columns would still fail.
    df["pb_spread"] = [25.0, -8.0, -30.0, np.nan, -12.0, np.nan]
    # NVDA runs well ahead of its own sector today, XOM well behind;
    # AAPL and JNJ are close enough to their sector's move to be
    # unremarkable, same shape as pe_spread/pb_spread above but
    # independent values.
    df["rs_sector"] = [6.0, -1.0, -5.0, np.nan, 1.0, np.nan]
    # Deliberately disagrees with rs_sector above: XOM lags its own
    # sector but beats the whole tape, and JNJ is unremarkable against
    # its sector while quietly losing to the market — proof the two
    # readings aren't the same number twice.
    df["rs_market"] = [1.0, -1.0, 4.0, np.nan, -4.0, np.nan]
    # Deliberately disagrees with rel_volume above: NVDA's 3-month
    # baseline is still inflated by an old spike while this week has
    # actually gone quiet, and AAPL's 3-month figure looks unremarkable
    # while the last 10 days alone are building — the faster read
    # `volume_trend` exists to catch and `relvol` can't.
    df["rel_volume_10d"] = [0.40, 2.00, 1.00, 1.00, 1.00, 1.00]
    df["industry"] = ["Semiconductors", "Computer Manufacturing",
                      "Integrated oil", "Biotechnology: Laboratory",
                      "Pharmaceutical", None]

    print("\nliterals and aliases")
    check("suffix 10b expands",
          "10000000000.0" in screen.normalize("mcap > 10b"),
          screen.normalize("mcap > 10b"))
    check("suffix 500k expands",
          "500000.0" in screen.normalize("vol > 500k"))
    check("percent literal dropped",
          screen.normalize("chg > 3%") == "chg > 3")
    check("sma50 is not mangled by the suffix rule",
          screen.normalize("fromsma50 > 0") == "fromsma50 > 0",
          screen.normalize("fromsma50 > 0"))
    check("CAPS AND lowered", "and" in screen.normalize("chg>1 AND vol>1k"))
    check("single = becomes ==",
          screen.normalize('sector = "Energy"') == 'sector == "Energy"')
    check("alias mcap -> market_cap", screen.resolve("mcap") == "market_cap")
    check("alias relvol -> rel_volume", screen.resolve("RelVol") == "rel_volume")

    print("\nnumeric filters")
    check("mcap > 10b", syms(df[screen.mask(df, "mcap > 10b")]) ==
          ["AAPL", "JNJ", "NVDA", "XOM"],
          syms(df[screen.mask(df, "mcap > 10b")]))
    check("chg > 3 and relvol > 2",
          syms(df[screen.mask(df, "chg > 3 and relvol > 2")]) == ["XOM"])
    check("chained 2 < pe < 30",
          syms(df[screen.mask(df, "2 < pe < 30")]) == ["JNJ", "XOM"],
          syms(df[screen.mask(df, "2 < pe < 30")]))
    check("arithmetic price / sma50 > 1.05",
          "NVDA" in syms(df[screen.mask(df, "price / sma50 > 1.05")]))
    check("negative threshold from52high > -5",
          syms(df[screen.mask(df, "from52high > -5")]) ==
          ["JNJ", "NVDA", "SPY", "XOM"],
          syms(df[screen.mask(df, "from52high > -5")]))
    check("not operator",
          "PENNY" not in syms(df[screen.mask(df, "not (price < 1)")]))
    check("or operator",
          syms(df[screen.mask(df, "chg > 3 or chg < -5")]) ==
          ["PENNY", "XOM"])
    check("empty expression selects all",
          int(screen.mask(df, "").sum()) == len(df))

    print("\nmissing values")
    check("NaN pe excluded from pe < 25",
          syms(df[screen.mask(df, "pe < 25")]) == ["JNJ", "XOM"],
          syms(df[screen.mask(df, "pe < 25")]))
    check("NaN mcap excluded from mcap > 0",
          "SPY" not in syms(df[screen.mask(df, "mcap > 0")]))
    check("unknown column yields no rows, not a crash",
          int(screen.mask(df.drop(columns=["pe"]), "pe > 0").sum()) == 0)

    print("\ntext filters")
    check("sector equality is case-insensitive",
          syms(df[screen.mask(df, 'sector == "technology"')]) ==
          ["AAPL", "NVDA"])
    check("sector in list",
          syms(df[screen.mask(df, 'sector in ("Energy", "Health Care")')]) ==
          ["JNJ", "PENNY", "XOM"],
          syms(df[screen.mask(df, 'sector in ("Energy", "Health Care")')]))
    check("substring search in industry",
          syms(df[screen.mask(df, '"semi" in industry')]) == ["NVDA"])
    check("!= keeps rows with a null sector out of the wrong bucket",
          "AAPL" not in syms(df[screen.mask(df, 'sector != "Technology"')]))
    check("quote_type filter",
          syms(df[screen.mask(df, 'type == "ETF"')]) == ["SPY"])

    print("\nrejected expressions")
    for bad, why in [
        ('__import__("os").system("dir")', "call"),
        ("df.drop(columns=['pe'])", "attribute"),
        ("price.__class__", "dunder attribute"),
        ("[x for x in price]", "comprehension"),
        ("price if pe else vol", "conditional"),
        ("lambda x: x", "lambda"),
        ("open('secrets.txt')", "builtin call"),
        ("price[0]", "subscript"),
        ("nosuchfield > 3", "unknown field"),
        ("price >", "syntax error"),
    ]:
        try:
            screen.mask(df, bad)
            check(f"rejects {why}", False, f"{bad!r} was accepted")
        except ScreenError:
            check(f"rejects {why}", True)
        except Exception as exc:  # noqa: BLE001
            check(f"rejects {why} cleanly", False,
                  f"raised {type(exc).__name__} instead of ScreenError: {exc}")

    print("\nrun(): sort and paginate")
    page, total = screen.run(df, "mcap > 0", sort="market_cap",
                             descending=True, limit=2)
    check("total counts all matches", total == 5, f"total={total}")
    check("page is limited", len(page) == 2)
    check("sorted by market cap desc",
          page["symbol"].tolist() == ["NVDA", "AAPL"],
          page["symbol"].tolist())
    page2, _ = screen.run(df, "mcap > 0", sort="market_cap", limit=2, offset=2)
    check("offset pages forward",
          page2["symbol"].tolist() == ["XOM", "JNJ"],
          page2["symbol"].tolist())
    asc, _ = screen.run(df, "", sort="price", descending=False, limit=1)
    check("ascending sort", asc["symbol"].tolist() == ["PENNY"])
    nan_last, _ = screen.run(df, "", sort="pe", descending=False, limit=6)
    check("NaN sorts last in both directions",
          nan_last["symbol"].tolist()[0] == "XOM",
          nan_last["symbol"].tolist())

    print("\ndropdown bar")
    expr = screen.filters_to_expr({"cap": "Large >10B", "chg": "Up 3%+"})
    check("filters compile to an expression",
          "mcap > 10b" in expr and "chg > 3" in expr, expr)
    check("compiled expression evaluates",
          syms(df[screen.mask(df, expr)]) == ["XOM"], expr)
    check("Any is ignored",
          screen.filters_to_expr({"cap": "Any", "chg": "Up 3%+"}) == "chg > 3")
    check("empty selection means no filter",
          screen.filters_to_expr({}) == "")
    check("every preset parses",
          all(isinstance(screen.mask(df, e), pd.Series)
              for _, e in screen.PRESETS))
    gapgo = dict(screen.PRESETS)["Gap-and-Go"]
    check("gap-and-go wants the gap held, not just made",
          syms(df[screen.mask(df, gapgo)]) == ["XOM"],
          syms(df[screen.mask(df, gapgo)]))
    covdiv = dict(screen.PRESETS)["Covered Dividend"]
    check("covered dividend wants the payout safe, not just the yield high",
          syms(df[screen.mask(df, covdiv)]) == ["JNJ"],
          syms(df[screen.mask(df, covdiv)]))
    quiacc = dict(screen.PRESETS)["Quiet Accumulation"]
    check("quiet accumulation wants rising volume on a flat, tight tape, "
          "not just one or the other",
          syms(df[screen.mask(df, quiacc)]) == ["JNJ"],
          syms(df[screen.mask(df, quiacc)]))
    check("every dropdown option parses",
          all(isinstance(screen.mask(df, frag), pd.Series)
              for _, _, opts in screen.FILTER_SPECS
              for _, frag in opts))
    # The README names every dropdown in prose and states a count up
    # front. Each new filter commit bumps FILTER_SPECS but easily misses
    # one or both of those — the exact drift that kept needing its own
    # "fix the README's dropdown count" commit. Catch it in CI instead.
    readme = (Path(__file__).resolve().parent.parent
              / "README.md").read_text()
    stated, named = re.search(
        r"(\w[\w-]*) Finviz-style dropdowns \(([^)]*)\)", readme).groups()
    check("README's dropdown count and name list match the code",
          _word_to_int(stated) == len(screen.FILTER_SPECS)
          == named.count(",") + 1,
          (stated, _word_to_int(stated), named.count(",") + 1,
           len(screen.FILTER_SPECS)))
    wild = screen.filters_to_expr({"atr": "Wild 6%+"})
    check("ATR dropdown picks only the name realized moving that hard",
          syms(df[screen.mask(df, wild)]) == ["PENNY"],
          syms(df[screen.mask(df, wild)]))
    quiet = screen.filters_to_expr({"atr": "Quiet <2%"})
    check("and the quiet bucket catches the rest of that same range",
          syms(df[screen.mask(df, quiet)]) == ["AAPL", "JNJ", "SPY"],
          syms(df[screen.mask(df, quiet)]))
    building10 = screen.filters_to_expr({"relvol10": "Over 1.5"})
    check("10-day rel volume dropdown catches AAPL building, not NVDA "
          "whose 3-month baseline is still inflated by an old spike",
          syms(df[screen.mask(df, building10)]) == ["AAPL"],
          syms(df[screen.mask(df, building10)]))
    cooling10 = screen.filters_to_expr({"relvol10": "Under 0.5"})
    check("and the under-0.5 bucket catches NVDA, not AAPL",
          syms(df[screen.mask(df, cooling10)]) == ["NVDA"],
          syms(df[screen.mask(df, cooling10)]))
    building = screen.filters_to_expr({"voltrend": "Building 120%+"})
    check("volume trend dropdown catches everyone building, not just JNJ",
          syms(df[screen.mask(df, building)]) ==
          ["JNJ", "NVDA", "PENNY", "XOM"],
          syms(df[screen.mask(df, building)]))
    drying = screen.filters_to_expr({"voltrend": "Drying up <100%"})
    check("and the drying-up bucket catches the one name below it",
          syms(df[screen.mask(df, drying)]) == ["AAPL"],
          syms(df[screen.mask(df, drying)]))
    uncovered = screen.filters_to_expr({"payout": "Uncovered 100%+"})
    check("payout dropdown catches the dividend not covered by earnings",
          syms(df[screen.mask(df, uncovered)]) == ["XOM"],
          syms(df[screen.mask(df, uncovered)]))
    covered = screen.filters_to_expr({"payout": "Covered <75%"})
    check("and the covered bucket catches the one that's safe",
          syms(df[screen.mask(df, covered)]) == ["JNJ"],
          syms(df[screen.mask(df, covered)]))
    extreme = screen.filters_to_expr({"turnoverpct": "Extreme 5%+"})
    check("turnover dropdown catches the names churning most of their float",
          syms(df[screen.mask(df, extreme)]) == ["PENNY", "XOM"],
          syms(df[screen.mask(df, extreme)]))
    quiet_to = screen.filters_to_expr({"turnoverpct": "Quiet <0.5%"})
    check("and the quiet bucket catches the ones barely trading their float",
          syms(df[screen.mask(df, quiet_to)]) == ["AAPL", "JNJ"],
          syms(df[screen.mask(df, quiet_to)]))
    strong = screen.filters_to_expr({"epsgrowth": "Strong growth 20%+"})
    check("EPS growth dropdown catches the one estimate pointing up sharply",
          syms(df[screen.mask(df, strong)]) == ["NVDA"],
          syms(df[screen.mask(df, strong)]))
    shrinking = screen.filters_to_expr({"epsgrowth": "Shrinking"})
    check("and the shrinking bucket catches the one estimate pointing down",
          syms(df[screen.mask(df, shrinking)]) == ["XOM"],
          syms(df[screen.mask(df, shrinking)]))
    cheap_peg = screen.filters_to_expr({"peg": "Expensive 2+"})
    check("PEG dropdown catches the one multiple expensive next to its "
          "own growth",
          syms(df[screen.mask(df, cheap_peg)]) == ["AAPL"],
          syms(df[screen.mask(df, cheap_peg)]))
    fair_peg = screen.filters_to_expr({"peg": "Fair 1-2"})
    check("and the fair bucket catches the two priced in line with theirs",
          syms(df[screen.mask(df, fair_peg)]) == ["JNJ", "NVDA"],
          syms(df[screen.mask(df, fair_peg)]))
    rich = screen.filters_to_expr({"pespread": "Rich (20%+ above)"})
    check("P/E vs sector dropdown catches the one priced well above peers",
          syms(df[screen.mask(df, rich)]) == ["NVDA"],
          syms(df[screen.mask(df, rich)]))
    cheap = screen.filters_to_expr({"pespread": "Cheap (20%+ below)"})
    check("and the cheap bucket catches the one priced well below them",
          syms(df[screen.mask(df, cheap)]) == ["XOM"],
          syms(df[screen.mask(df, cheap)]))
    rich_pb = screen.filters_to_expr({"pbspread": "Rich (20%+ above)"})
    check("P/B vs sector dropdown catches the one priced well above peers",
          syms(df[screen.mask(df, rich_pb)]) == ["NVDA"],
          syms(df[screen.mask(df, rich_pb)]))
    cheap_pb = screen.filters_to_expr({"pbspread": "Cheap (20%+ below)"})
    check("and the cheap bucket catches the one priced well below them",
          syms(df[screen.mask(df, cheap_pb)]) == ["XOM"],
          syms(df[screen.mask(df, cheap_pb)]))
    rich_ey = screen.filters_to_expr({"eyield": "Rich 6%+"})
    check("earnings yield dropdown catches the name cheapest on its own "
          "earnings, not just lowest P/E",
          syms(df[screen.mask(df, rich_ey)]) == ["XOM"],
          syms(df[screen.mask(df, rich_ey)]))
    thin_ey = screen.filters_to_expr({"eyield": "Thin <3%"})
    check("and the thin bucket catches the ones priced for growth",
          syms(df[screen.mask(df, thin_ey)]) == ["AAPL", "NVDA"],
          syms(df[screen.mask(df, thin_ey)]))
    strong_buy = screen.filters_to_expr({"rating": "Buy <2.5"})
    check("analyst rating dropdown catches both names Wall Street likes, "
          "not the hold or the sell",
          syms(df[screen.mask(df, strong_buy)]) == ["AAPL", "NVDA"],
          syms(df[screen.mask(df, strong_buy)]))
    sell_rated = screen.filters_to_expr({"rating": "Sell 3.5+"})
    check("and the sell bucket catches the one Wall Street is bearish on, "
          "not the hold sitting just below it",
          syms(df[screen.mask(df, sell_rated)]) == ["XOM"],
          syms(df[screen.mask(df, sell_rated)]))
    beating = screen.filters_to_expr({"rs": "Beating by 3%+"})
    check("RS vs sector dropdown catches the one running ahead of its peers",
          syms(df[screen.mask(df, beating)]) == ["NVDA"],
          syms(df[screen.mask(df, beating)]))
    lagging = screen.filters_to_expr({"rs": "Lagging by 3%+"})
    check("and the lagging bucket catches the one running behind them",
          syms(df[screen.mask(df, lagging)]) == ["XOM"],
          syms(df[screen.mask(df, lagging)]))
    beating_mkt = screen.filters_to_expr({"rsmkt": "Beating by 3%+"})
    check("RS vs market dropdown catches XOM, not NVDA — a different "
          "name than the sector version of this filter picks",
          syms(df[screen.mask(df, beating_mkt)]) == ["XOM"],
          syms(df[screen.mask(df, beating_mkt)]))
    lagging_mkt = screen.filters_to_expr({"rsmkt": "Lagging by 3%+"})
    check("and the lagging bucket catches JNJ, who looked unremarkable "
          "against its own sector",
          syms(df[screen.mask(df, lagging_mkt)]) == ["JNJ"],
          syms(df[screen.mask(df, lagging_mkt)]))
    near_high = screen.filters_to_expr(
        {"dayrange": "Near day's high (>90%)"})
    check("day range dropdown catches the one closing on today's high",
          syms(df[screen.mask(df, near_high)]) == ["XOM"],
          syms(df[screen.mask(df, near_high)]))
    near_low = screen.filters_to_expr({"dayrange": "Near day's low (<10%)"})
    check("and the near-low bucket catches the one sitting on today's low",
          syms(df[screen.mask(df, near_low)]) == ["SPY"],
          syms(df[screen.mask(df, near_low)]))
    near_52_high = screen.filters_to_expr(
        {"pos52": "Near 52w high (>90%)"})
    check("52-week range dropdown catches the one near its own 52w high",
          syms(df[screen.mask(df, near_52_high)]) == ["NVDA"],
          syms(df[screen.mask(df, near_52_high)]))
    near_52_low = screen.filters_to_expr({"pos52": "Near 52w low (<10%)"})
    check("and the near-low bucket catches the one near its own 52w low",
          syms(df[screen.mask(df, near_52_low)]) == ["PENNY"],
          syms(df[screen.mask(df, near_52_low)]))
    check("describe splits top-level ands",
          screen.describe("mcap > 10b and chg > 3") ==
          ["mcap > 10b", "chg > 3"],
          screen.describe("mcap > 10b and chg > 3"))
    check("describe keeps a parenthesised or intact",
          screen.describe("(chg > 3 or chg < -3) and vol > 1m") ==
          ["chg > 3 or chg < -3", "vol > 1m"],
          screen.describe("(chg > 3 or chg < -3) and vol > 1m"))

    print("\nADR detection")
    from app.universe import derive
    adr_df = derive(pd.DataFrame({
        "symbol": ["BABA", "SONY", "ADSE", "AAPL", "SHEL", "SPOT", "NONE",
                   "UADR"],
        "name": ["Alibaba Group Holding Limited American Depositary Shares",
                 "Sony Group Corporation American Depositary Shares",
                 # The trap: 'ADS-TEC' contains ADS but is an Irish
                 # ordinary-share listing, not a depositary receipt.
                 "ADS-TEC ENERGY PLC Ordinary Shares",
                 "Apple Inc. Common Stock",
                 "Shell PLC American Depositary Shares (each representing two)",
                 "Spotify Technology S.A. Ordinary Shares",
                 None,
                 # No "American" — used to slip through entirely.
                 "Some Foreign Bank Depositary Receipt"],
        "country": ["China", "Japan", "Ireland", "United States",
                    "Netherlands", "Luxembourg", None, "Japan"],
        "price": [150.0, 25.0, 8.0, 240.0, 70.0, 500.0, 1.0, 12.0],
        "change_pct": [2.0, 1.0, -1.0, 0.5, 3.0, -2.0, 0.0, 0.5],
        "volume": [5e6, 2e6, 1e5, 40e6, 3e6, 1e6, 5e5, 2e5],
        "market_cap": [275e9, 133e9, 3e8, 3.6e12, 240e9, 100e9, 1e7, 5e9],
        "avg_volume_3m": [4e6] * 8, "week52_high": [200.0] * 8,
        "week52_low": [50.0] * 8, "sma50": [140.0] * 8, "sma200": [130.0] * 8,
        "earnings_ts": [np.nan] * 8,
    }))
    adrs = sorted(adr_df[adr_df["is_adr"]]["symbol"].tolist())
    check("ADRs are found", adrs == ["BABA", "SHEL", "SONY", "UADR"], adrs)
    check("an unsponsored ADR without 'American' in the name is still "
          "caught", "UADR" in adrs)
    check("ADS-TEC is not an ADR — 'ADS' in a company name is not a "
          "security type", "ADSE" not in adrs)
    check("ordinary shares of a foreign company are not ADRs",
          "SPOT" not in adrs)
    check("a US common stock is not an ADR", "AAPL" not in adrs)
    check("a null name does not crash the match",
          bool(adr_df.loc[adr_df.symbol == "NONE", "is_adr"].iloc[0]) is False)
    check("`adr` is usable bare in an expression",
          sorted(adr_df[screen.mask(adr_df, "adr")]["symbol"]) == adrs)
    check("`not adr` inverts it",
          "AAPL" in adr_df[screen.mask(adr_df, "not adr")]["symbol"].tolist())
    check("ADR + country composes",
          adr_df[screen.mask(adr_df, 'adr and country == "China"')
                 ]["symbol"].tolist() == ["BABA"])
    print("\nsector relative strength")
    from app.universe import derive as _derive
    # A and B agree the Technology sector is up 10%; C and D put Energy
    # down 10%, so the market as a whole nets to flat even though neither
    # sector is. HALTED has no change_pct — a partial refresh or a trading
    # halt — but carries most of Technology's market cap.
    sec = _derive(pd.DataFrame({
        "symbol": ["A", "B", "C", "D", "HALTED"],
        "name": ["A", "B", "C", "D", "H"],
        "sector": ["Technology", "Technology", "Energy", "Energy",
                  "Technology"],
        "price": [100.0] * 5,
        "change_pct": [10.0, 10.0, -10.0, -10.0, np.nan],
        "volume": [1e6] * 5, "avg_volume_3m": [1e6] * 5,
        "market_cap": [1e9, 1e9, 1e9, 1e9, 8e9],
        "week52_high": [120.0] * 5, "week52_low": [80.0] * 5,
        "sma50": [100.0] * 5, "sma200": [100.0] * 5,
        "earnings_ts": [np.nan] * 5,
    }))
    secrow = dict(zip(sec["symbol"], sec.to_dict("records"), strict=True))
    check("a name with no change_pct does not drag the sector average "
          "toward flat just by having a market cap",
          abs(secrow["A"]["sector_change_pct"] - 10.0) < 1e-9,
          secrow["A"]["sector_change_pct"])
    check("a stock in line with its sector reads zero relative strength",
          abs(secrow["A"]["rs_sector"]) < 1e-9, secrow["A"]["rs_sector"])
    check("a halted name with no change_pct gets no relative strength either",
          pd.isna(secrow["HALTED"]["rs_sector"]))
    check("a flat market, unlike a flat sector, is a genuinely different "
          "baseline — A beats the tape even though it is level with its "
          "own sector", abs(secrow["A"]["rs_market"] - 10.0) < 1e-9,
          secrow["A"]["rs_market"])
    check("a halted name gets no market-relative strength either",
          pd.isna(secrow["HALTED"]["rs_market"]))
    check("HALTED's 8b cap outranks A and B's 1b within Technology",
          secrow["HALTED"]["cap_rank_sector"] == 1,
          secrow["HALTED"]["cap_rank_sector"])
    check("A and B tie for 2nd in Technology behind HALTED",
          secrow["A"]["cap_rank_sector"] == 2
          and secrow["B"]["cap_rank_sector"] == 2)
    check("C and D tie for 1st in the separate Energy sector — rank is "
          "per-sector, not tape-wide",
          secrow["C"]["cap_rank_sector"] == 1
          and secrow["D"]["cap_rank_sector"] == 1)
    check("Technology, up 10%, leads the tape over Energy, down 10%",
          secrow["A"]["sector_rank"] == 1
          and secrow["C"]["sector_rank"] == 2)
    check("everyone in a sector shares its rank",
          secrow["HALTED"]["sector_rank"] == secrow["A"]["sector_rank"])
    secup = screen.filters_to_expr({"sectorchg": "Sector up 3%+"})
    check("sector-today dropdown catches Technology's +10% move, rank "
          "aside", sorted(sec[screen.mask(sec, secup)]["symbol"]) ==
          ["A", "B", "HALTED"],
          sorted(sec[screen.mask(sec, secup)]["symbol"]))
    secdown = screen.filters_to_expr({"sectorchg": "Sector down 3%+"})
    check("and the down bucket catches Energy's -10%, the mirror case",
          sorted(sec[screen.mask(sec, secdown)]["symbol"]) == ["C", "D"],
          sorted(sec[screen.mask(sec, secdown)]["symbol"]))

    # The dropdown's "bottom 3" bucket assumes the full fixed 12-sector
    # taxonomy, so it needs all 12 present to mean anything.
    twelve = _derive(pd.DataFrame({
        "symbol": [f"S{i}" for i in range(1, 13)],
        "name": [f"S{i}" for i in range(1, 13)],
        "sector": ["Technology", "Health Care", "Finance", "Energy",
                  "Consumer Discretionary", "Consumer Staples",
                  "Industrials", "Basic Materials", "Real Estate",
                  "Telecommunications", "Utilities", "Miscellaneous"],
        "price": [100.0] * 12, "change_pct": list(range(12, 0, -1)),
        "volume": [1e6] * 12, "avg_volume_3m": [1e6] * 12,
        "market_cap": [1e9] * 12,
        "week52_high": [120.0] * 12, "week52_low": [80.0] * 12,
        "sma50": [100.0] * 12, "sma200": [100.0] * 12,
        "earnings_ts": [np.nan] * 12,
    }))
    top3 = screen.filters_to_expr({"secrank": "Top 3 sectors today"})
    check("top-3 bucket catches the three strongest sectors, not the rest",
          sorted(twelve[screen.mask(twelve, top3)]["sector"]) ==
          sorted(["Technology", "Health Care", "Finance"]))
    bottom3 = screen.filters_to_expr({"secrank": "Bottom 3 sectors today"})
    check("bottom-3 bucket catches the three weakest, the mirror of top-3",
          sorted(twelve[screen.mask(twelve, bottom3)]["sector"]) ==
          sorted(["Telecommunications", "Utilities", "Miscellaneous"]))

    # Twelve names in one sector, distinct caps, so rank runs 1 (largest)
    # to 12 (smallest) and the top/outside buckets each have a clean,
    # unambiguous answer.
    ranked = _derive(pd.DataFrame({
        "symbol": [f"R{i}" for i in range(1, 13)],
        "name": [f"R{i}" for i in range(1, 13)],
        "sector": ["Technology"] * 12,
        "price": [100.0] * 12, "change_pct": [0.0] * 12,
        "volume": [1e6] * 12, "avg_volume_3m": [1e6] * 12,
        "market_cap": [float(13 - i) * 1e9 for i in range(1, 13)],
        "week52_high": [120.0] * 12, "week52_low": [80.0] * 12,
        "sma50": [100.0] * 12, "sma200": [100.0] * 12,
        "earnings_ts": [np.nan] * 12,
    }))
    largest = screen.filters_to_expr({"caprank": "Sector's largest"})
    check("'sector's largest' bucket catches only the #1 cap in the sector",
          ranked[screen.mask(ranked, largest)]["symbol"].tolist() == ["R1"])
    top3cap = screen.filters_to_expr({"caprank": "Top 3 by cap in sector"})
    check("'top 3 by cap' bucket catches the three biggest, not the rest",
          sorted(ranked[screen.mask(ranked, top3cap)]["symbol"]) ==
          ["R1", "R2", "R3"])
    outside10 = screen.filters_to_expr({"caprank": "Outside the top 10"})
    check("'outside top 10' bucket catches only the two smallest",
          sorted(ranked[screen.mask(ranked, outside10)]["symbol"]) ==
          ["R11", "R12"])

    check("alias is_adr also resolves", screen.resolve("is_adr") == "is_adr")
    check("ADRs narrow before re-pricing — domicile does not drift",
          "is_adr" in screen.STATIC_SAFE)

    print("\ntime-adjusted relative volume")
    import datetime
    from zoneinfo import ZoneInfo

    from app import universe as U
    ET = ZoneInfo("America/New_York")
    OPEN = datetime.datetime(2026, 7, 28, 9, 30, tzinfo=ET)
    def at(h, m):
        return U.session_fraction(
            datetime.datetime(2026, 7, 28, h, m, tzinfo=ET))

    def after_open(minutes):
        return U.session_fraction(OPEN + datetime.timedelta(minutes=minutes))

    check("nothing expected before the open — a closed market compares "
          "full day to full day", at(8, 0) == 1.0)
    check("half the day by roughly 13:00",
          0.40 < at(13, 0) < 0.55, at(13, 0))
    check("the curve only rises",
          all(after_open(m) <= after_open(m + 30) + 1e-9
              for m in range(30, 360, 30)))
    check("volume is front-loaded, not spread evenly — an even split would "
          "put 23% on the board by 11:00",
          at(11, 0) > 0.23, at(11, 0))
    check("the divisor is floored, so the first minutes can't report 250x",
          at(9, 32) >= U.MIN_SESSION_FRACTION, at(9, 32))
    check("after the close it is the whole day again", at(17, 0) == 1.0)

    def vol_frame(state):
        return pd.DataFrame({
            "symbol": ["X"], "name": ["X Corp"], "sector": ["Technology"],
            "price": [100.0], "change_pct": [1.0],
            "volume": [500_000.0], "avg_volume_3m": [1_000_000.0],
            # Half its three-month average, but twice its last two weeks:
            # the case the 3m ratio alone reads as a quiet day.
            "avg_volume_10d": [250_000.0],
            "market_cap": [1e10], "week52_high": [150.0],
            "week52_low": [50.0], "sma50": [95.0], "sma200": [90.0],
            "earnings_ts": [np.nan], "market_state": [state]})

    live = vol_frame("REGULAR")
    adjusted = derive(live)
    check("during the session, relvol is scaled by the elapsed fraction",
          adjusted["rel_volume"].iloc[0] >= adjusted["rel_volume_raw"].iloc[0],
          (adjusted["rel_volume"].iloc[0], adjusted["rel_volume_raw"].iloc[0]))
    check("the raw ratio is kept alongside it",
          abs(adjusted["rel_volume_raw"].iloc[0] - 0.5) < 1e-9,
          adjusted["rel_volume_raw"].iloc[0])

    closed = derive(vol_frame("CLOSED"))
    check("a closed market is not adjusted",
          abs(closed["rel_volume"].iloc[0] - 0.5) < 1e-9,
          closed["rel_volume"].iloc[0])
    check("a market holiday cannot inflate readings — the venue's state "
          "decides, not the wall clock",
          closed["session_fraction"].iloc[0] == 1.0)

    # 500k against a 250k ten-day average is 2.0 — the same tape the
    # three-month ratio calls 0.5. Both readings are true; they answer
    # different questions, which is the point of carrying both.
    check("the ten-day ratio is volume over the 10-day average",
          abs(closed["rel_volume_10d"].iloc[0] - 2.0) < 1e-9,
          closed["rel_volume_10d"].iloc[0])
    check("and it disagrees with the three-month one, as it should",
          closed["rel_volume"].iloc[0] < 1 < closed["rel_volume_10d"].iloc[0],
          (closed["rel_volume"].iloc[0], closed["rel_volume_10d"].iloc[0]))
    check("during the session it is scaled by the elapsed fraction too",
          adjusted["rel_volume_10d"].iloc[0] >= 2.0,
          adjusted["rel_volume_10d"].iloc[0])
    check("relvol10 resolves", screen.resolve("relvol10") == "rel_volume_10d")
    check("today's volume only rises, so it is never prefiltered on a "
          "stale snapshot",
          "rel_volume_10d" in screen.LIVE_COLUMNS
          and "rel_volume_10d" not in screen.STATIC_SAFE)
    check("a snapshot taken before the 10-day column existed derives "
          "rather than raising",
          derive(pd.DataFrame({
              "symbol": ["X"], "name": ["X"], "sector": ["T"], "price": [1.0],
              "change_pct": [0.0], "volume": [1.0], "avg_volume_3m": [1.0],
              "market_cap": [1.0], "week52_high": [1.0], "week52_low": [1.0],
              "sma50": [1.0], "sma200": [1.0], "earnings_ts": [np.nan],
          }))["rel_volume_10d"].isna().all())

    print("\nearnings timing")
    def when_for(hour, minute=0):
        ts = datetime.datetime(2026, 7, 29, hour, minute,
                               tzinfo=ET).timestamp()
        f = pd.DataFrame({
            "symbol": ["X"], "name": ["X"], "sector": ["T"], "price": [10.0],
            "change_pct": [0.0], "volume": [1.0], "avg_volume_3m": [1.0],
            "market_cap": [1.0], "week52_high": [1.0], "week52_low": [1.0],
            "sma50": [1.0], "sma200": [1.0], "earnings_ts": [ts]})
        return derive(f)["earnings_when"].iloc[0]
    check("08:30 ET is before the open", when_for(8, 30) == "BMO",
          when_for(8, 30))
    check("16:00 ET is after the close", when_for(16, 0) == "AMC",
          when_for(16, 0))
    check("11:00 ET is during market hours", when_for(11, 0) == "DMH")
    check("09:29 is still before the open", when_for(9, 29) == "BMO")
    check("a missing date stays null rather than defaulting",
          derive(pd.DataFrame({
              "symbol": ["X"], "name": ["X"], "sector": ["T"], "price": [1.0],
              "change_pct": [0.0], "volume": [1.0], "avg_volume_3m": [1.0],
              "market_cap": [1.0], "week52_high": [1.0], "week52_low": [1.0],
              "sma50": [1.0], "sma200": [1.0], "earnings_ts": [np.nan],
          }))["earnings_when"].iloc[0] is None)
    check("`when` is screenable", screen.resolve("when") == "earnings_when")

    print("\nearnings-soon overnight exposure")
    from app.universe import _earnings_soon
    idx = ["AMC_OPEN", "AMC_SHUT", "AMC_WAIT", "AMC_NIGHT", "AMC_PREV_EVE",
           "AMC_WEEKEND", "BMO_SHUT", "BMO_OPEN", "BMO_NOSTATE", "NOSTATE",
           "DMH_SOON", "DMH_NOSTATE"]
    days = pd.Series([0.3] * 12, index=idx)
    when = pd.Series(
        ["AMC", "AMC", "AMC", "AMC", "AMC", "AMC", "BMO", "BMO", "BMO",
         "AMC", "DMH", "DMH"],
        index=idx)
    state = pd.Series(["REGULAR", "POST", "PRE", "PREPRE", "POSTPOST",
                       "CLOSED", "PRE", "REGULAR", None, None,
                       "REGULAR", None], index=idx)
    soon = _earnings_soon(days, when, state)
    check("AMC tonight while the session is open is overnight risk",
          soon["AMC_OPEN"] is True)
    check("that AMC report is still live risk once the session has shut, "
          "not safe again just because the close has passed",
          soon["AMC_SHUT"] is True)
    check("AMC tonight is not yet risk this morning, before today's own "
          "session has opened — the whole regular day is still ahead to "
          "exit before tonight's close",
          soon["AMC_WAIT"] is False)
    check("same AMC report is not yet risk in the small hours before "
          "today's own pre-market has even opened, not just once PRE "
          "has started",
          soon["AMC_NIGHT"] is False)
    check("same AMC report is not yet risk the evening before, either — "
          "POSTPOST is still hours ahead of tomorrow's own regular "
          "session, not the report's own POSTPOST after the print",
          soon["AMC_PREV_EVE"] is False)
    check("a Monday AMC report is not yet risk from a Sunday CLOSED "
          "venue — Monday's whole regular session is still ahead to "
          "exit before that close, same as the evening-before case",
          soon["AMC_WEEKEND"] is False)
    check("BMO before tomorrow's open, session already shut, is risk",
          soon["BMO_SHUT"] is True)
    check("BMO before tomorrow's open is the same overnight risk while "
          "the session is still open, not just once it has shut",
          soon["BMO_OPEN"] is True)
    check("BMO is risk even with no market_state to read at all — it "
          "happens before any open, so it needs no session check, "
          "unlike AMC below which genuinely can't tell without one",
          soon["BMO_NOSTATE"] is True)
    check("no session state to read is null, not a guess, for AMC, "
          "which actually needs it",
          soon["NOSTATE"] is None)
    check("a report due during tomorrow's regular session is not "
          "tonight's risk even under 24h out — the open stands between "
          "a holder and the release the whole way, so there is no "
          "stretch of being unable to trade before it prints",
          soon["DMH_SOON"] is False)
    check("DMH needs no session state either, for the same reason BMO "
          "doesn't — it is always false on its own, never null",
          soon["DMH_NOSTATE"] is False)
    check("soon resolves and is live, not static-safe",
          screen.resolve("soon") == "earnings_soon"
          and "earnings_soon" in screen.LIVE_COLUMNS
          and "earnings_soon" not in screen.STATIC_SAFE)
    soon_df = pd.DataFrame({
        "earnings_soon": soon, "earnings_when": when}).reset_index(
            names="symbol")
    risk_f = screen.filters_to_expr({"soon": "Reporting within 24h"})
    check("earnings-risk dropdown catches every BMO/AMC name under 24h "
          "out, on the correct side of the session boundary, not the "
          "ones still a full session away or already past it",
          syms(soon_df[screen.mask(soon_df, risk_f)]) ==
          ["AMC_OPEN", "AMC_SHUT", "BMO_NOSTATE", "BMO_OPEN", "BMO_SHUT"],
          syms(soon_df[screen.mask(soon_df, risk_f)]))
    clear_f = screen.filters_to_expr({"soon": "Clear — not within 24h"})
    check("the clear bucket excludes NOSTATE too — an AMC report with no "
          "session state to read is unknown risk, not cleared risk",
          "NOSTATE" not in syms(soon_df[screen.mask(soon_df, clear_f)])
          and "AMC_OPEN" not in syms(soon_df[screen.mask(soon_df, clear_f)]),
          syms(soon_df[screen.mask(soon_df, clear_f)]))

    print("\nanalyst rating")
    from app.universe import _rating
    check("Yahoo's score-and-label string parses to just the score",
          _rating("2.3 - Buy") == 2.3, _rating("2.3 - Buy"))
    check("a single-word label parses the same way",
          _rating("1.8 - Strong Buy") == 1.8, _rating("1.8 - Strong Buy"))
    check("a bare number still passes through unchanged",
          _rating(2.3) == 2.3, _rating(2.3))
    check("nothing to parse stays null, not a guess", _rating(None) is None)

    print("\ndollar volume and day range")
    dv = derive(pd.DataFrame({
        # A $2 stock and a $200 stock on identical share volume: the pair
        # the whole metric exists to tell apart.
        "symbol": ["CHEAP", "DEAR", "FLAT", "NOTRADE"],
        "name": ["C", "D", "F", "N"], "sector": ["T"] * 4,
        "price": [2.0, 200.0, 50.0, 10.0],
        "change_pct": [0.0] * 4,
        "volume": [40e6, 40e6, 1e6, 0.0],
        "avg_volume_3m": [20e6, 10e6, 2e6, 1e6],
        "market_cap": [1e9] * 4,
        # CHEAP is being sold into the low, DEAR is closing on its high,
        # FLAT never moved, NOTRADE sits a third of the way up.
        "day_low": [1.9, 190.0, 50.0, 9.0],
        "day_high": [2.5, 200.0, 50.0, 12.0],
        # CHEAP gapped up 5%, DEAR gapped down 3%, FLAT and NOTRADE opened
        # unchanged from yesterday's close.
        "open": [2.1, 194.0, 50.0, 10.0],
        "prev_close": [2.0, 200.0, 50.0, 10.0],
        "week52_high": [3.0, 250.0, 60.0, 15.0],
        "week52_low": [1.0, 100.0, 40.0, 8.0],
        "sma50": [2.0, 200.0, 50.0, 10.0],
        "sma200": [2.0, 200.0, 50.0, 10.0],
        "earnings_ts": [np.nan] * 4,
        # CHEAP IPO'd this year, DEAR two years ago, FLAT fifteen years
        # ago, NOTRADE's listing year is simply unknown.
        "ipo_year": [_THIS_YEAR, _THIS_YEAR - 2, _THIS_YEAR - 15, np.nan],
    }))
    row = dict(zip(dv["symbol"], dv.to_dict("records"), strict=True))
    check("dollar volume is price x volume",
          row["CHEAP"]["dollar_volume"] == 80e6, row["CHEAP"]["dollar_volume"])
    check("same share volume, 100x the money",
          row["DEAR"]["dollar_volume"] == 8e9, row["DEAR"]["dollar_volume"])
    check("average dollar volume prices the average day",
          row["DEAR"]["avg_dollar_volume"] == 2e9)
    check("dvol resolves", screen.resolve("dvol") == "dollar_volume")
    check("turnover resolves too", screen.resolve("TurnOver") == "dollar_volume")
    check("avgdvol resolves", screen.resolve("avgdvol") == "avg_dollar_volume")
    check("dvol screens on money, not shares",
          syms(dv[screen.mask(dv, "dvol > 1b")]) == ["DEAR"],
          syms(dv[screen.mask(dv, "dvol > 1b")]))
    check("suffix works on dollar amounts",
          "1000000000.0" in screen.normalize("dvol > 1b"))

    check("sold into the low reads near 0",
          abs(row["CHEAP"]["day_range_pct"] - 100 / 6) < 1e-9,
          row["CHEAP"]["day_range_pct"])
    check("closing on the high reads 100",
          abs(row["DEAR"]["day_range_pct"] - 100.0) < 1e-9,
          row["DEAR"]["day_range_pct"])
    check("a zero-width range is null, not 50",
          row["FLAT"]["day_range_pct"] != row["FLAT"]["day_range_pct"],
          row["FLAT"]["day_range_pct"])
    check("dayrange resolves", screen.resolve("dayrange") == "day_range_pct")
    check("dayrange screens", syms(dv[screen.mask(dv, "dayrange > 25")]) ==
          ["DEAR", "NOTRADE"],
          syms(dv[screen.mask(dv, "dayrange > 25")]))
    check("a frame with no high/low derives rather than raising",
          derive(pd.DataFrame({
              "symbol": ["X"], "name": ["X"], "sector": ["T"], "price": [1.0],
              "change_pct": [0.0], "volume": [1.0], "avg_volume_3m": [1.0],
              "market_cap": [1.0], "week52_high": [1.0], "week52_low": [1.0],
              "sma50": [1.0], "sma200": [1.0], "earnings_ts": [np.nan],
          }))["day_range_pct"].isna().all())

    print("\n52-week range position")
    check("sitting at the midpoint of the range reads 50",
          abs(row["CHEAP"]["pct_52w_range"] - 50.0) < 1e-9,
          row["CHEAP"]["pct_52w_range"])
    check("closer to the low end of a wide range reads well under 50",
          abs(row["DEAR"]["pct_52w_range"] - 200 / 3) < 1e-9,
          row["DEAR"]["pct_52w_range"])
    check("distinct from pct_from_52w_high: NOTRADE is 33% off its high "
          "but only 29% up its range, because the range itself is wide",
          abs(row["NOTRADE"]["pct_52w_range"] - 200 / 7) < 1e-9,
          row["NOTRADE"]["pct_52w_range"])
    check("pos52 resolves", screen.resolve("pos52") == "pct_52w_range")
    check("pct_52w_range needs a live price, so it isn't prefiltered on a stale one",
          "pct_52w_range" in screen.LIVE_COLUMNS
          and "pct_52w_range" not in screen.STATIC_SAFE)

    print("\n52-week range width")
    check("DEAR's range is 150% of its low: (250-100)/100",
          abs(row["DEAR"]["range_52w_width"] - 150.0) < 1e-9,
          row["DEAR"]["range_52w_width"])
    check("NOTRADE's narrower range reads smaller even though its position "
          "in the range is similar to CHEAP's",
          row["NOTRADE"]["range_52w_width"] < row["CHEAP"]["range_52w_width"],
          (row["NOTRADE"]["range_52w_width"], row["CHEAP"]["range_52w_width"]))
    check("width52 resolves", screen.resolve("width52") == "range_52w_width")
    check("range_52w_width depends only on the two slow endpoints, so it "
          "narrows safely stale",
          "range_52w_width" in screen.STATIC_SAFE
          and "range_52w_width" not in screen.LIVE_COLUMNS)
    tight = screen.filters_to_expr({"width52": "Tight <60%"})
    check("width52 dropdown catches FLAT's narrow 50% range",
          syms(dv[screen.mask(dv, tight)]) == ["FLAT"],
          syms(dv[screen.mask(dv, tight)]))
    wide = screen.filters_to_expr({"width52": "Wide 120%+"})
    check("and the wide bucket catches both names past 120%, "
          "DEAR's 150% and CHEAP's 200%",
          syms(dv[screen.mask(dv, wide)]) == ["CHEAP", "DEAR"],
          syms(dv[screen.mask(dv, wide)]))

    print("\nIPO age")
    check("this year's listing reads 0", row["CHEAP"]["ipo_age_years"] == 0,
          row["CHEAP"]["ipo_age_years"])
    check("an unknown listing year stays null, not zero",
          row["NOTRADE"]["ipo_age_years"] != row["NOTRADE"]["ipo_age_years"],
          row["NOTRADE"]["ipo_age_years"])
    check("ipoage resolves", screen.resolve("ipoage") == "ipo_age_years")
    new_f = screen.filters_to_expr({"ipoage": "New — IPO'd this year"})
    check("the new-listing dropdown catches only CHEAP, not DEAR's two "
          "years or NOTRADE's unknown year",
          syms(dv[screen.mask(dv, new_f)]) == ["CHEAP"],
          syms(dv[screen.mask(dv, new_f)]))
    seasoned_f = screen.filters_to_expr({"ipoage": "Seasoned — 10+ years"})
    check("the seasoned bucket catches FLAT's fifteen years, not DEAR's two",
          syms(dv[screen.mask(dv, seasoned_f)]) == ["FLAT"],
          syms(dv[screen.mask(dv, seasoned_f)]))

    print("\ngap percent")
    check("gapped up 5%", abs(row["CHEAP"]["gap_pct"] - 5.0) < 1e-9,
          row["CHEAP"]["gap_pct"])
    check("gapped down 3%", abs(row["DEAR"]["gap_pct"] - (-3.0)) < 1e-9,
          row["DEAR"]["gap_pct"])
    check("opened flat is a real zero, not null",
          row["FLAT"]["gap_pct"] == 0.0, row["FLAT"]["gap_pct"])
    check("gap resolves", screen.resolve("gap") == "gap_pct")
    check("gap screens", syms(dv[screen.mask(dv, "gap > 3")]) == ["CHEAP"],
          syms(dv[screen.mask(dv, "gap > 3")]))
    check("gap needs a live open, so it isn't prefiltered on a stale one",
          "gap_pct" in screen.LIVE_COLUMNS and "gap_pct" not in screen.STATIC_SAFE)
    check("a frame with no open/prev_close derives rather than raising",
          derive(pd.DataFrame({
              "symbol": ["X"], "name": ["X"], "sector": ["T"], "price": [1.0],
              "change_pct": [0.0], "volume": [1.0], "avg_volume_3m": [1.0],
              "market_cap": [1.0], "week52_high": [1.0], "week52_low": [1.0],
              "sma50": [1.0], "sma200": [1.0], "earnings_ts": [np.nan],
          }))["gap_pct"].isna().all())
    gapup = screen.filters_to_expr({"gap": "Gapped up 4%+"})
    check("gap dropdown catches the one that gapped up hard, not the one "
          "that merely gapped",
          syms(dv[screen.mask(dv, gapup)]) == ["CHEAP"],
          syms(dv[screen.mask(dv, gapup)]))
    gapdown = screen.filters_to_expr({"gap": "Gapped down 2%+"})
    check("and the down bucket catches the one that gapped down, not the "
          "flat one",
          syms(dv[screen.mask(dv, gapdown)]) == ["DEAR"],
          syms(dv[screen.mask(dv, gapdown)]))

    print("\ngap filled")
    check("gap up retraded through the prior close: filled",
          row["CHEAP"]["gap_filled"] is True, row["CHEAP"]["gap_filled"])
    check("gap down retraded back up through the prior close: filled",
          row["DEAR"]["gap_filled"] is True, row["DEAR"]["gap_filled"])
    check("no gap at all reads null, not False",
          row["FLAT"]["gap_filled"] is None, row["FLAT"]["gap_filled"])
    check("gap up that never came back down reads not filled",
          derive(pd.DataFrame({
              "symbol": ["X"], "name": ["X"], "sector": ["T"], "price": [1.0],
              "change_pct": [0.0], "volume": [1.0], "avg_volume_3m": [1.0],
              "market_cap": [1.0], "week52_high": [1.0], "week52_low": [1.0],
              "sma50": [1.0], "sma200": [1.0], "earnings_ts": [np.nan],
              "open": [11.0], "prev_close": [10.0],
              "day_low": [10.5], "day_high": [11.5],
          }))["gap_filled"].iloc[0] is False)
    check("gapfilled resolves", screen.resolve("gapfilled") == "gap_filled")
    check("gap_filled needs today's high/low, so it isn't prefiltered stale",
          "gap_filled" in screen.LIVE_COLUMNS
          and "gap_filled" not in screen.STATIC_SAFE)
    gfd = derive(pd.DataFrame({
        "symbol": ["FILLED", "UNFILLED", "FLAT"],
        "name": ["FILLED", "UNFILLED", "FLAT"], "sector": ["T"] * 3,
        "price": [1.0] * 3, "change_pct": [0.0] * 3,
        "volume": [1.0] * 3, "avg_volume_3m": [1.0] * 3,
        "market_cap": [1.0] * 3, "week52_high": [1.0] * 3,
        "week52_low": [1.0] * 3, "sma50": [1.0] * 3, "sma200": [1.0] * 3,
        "earnings_ts": [np.nan] * 3,
        "open": [11.0, 11.0, 10.0], "prev_close": [10.0, 10.0, 10.0],
        "day_low": [9.8, 10.5, 9.8], "day_high": [11.5, 11.5, 10.2],
    }))
    filled_f = screen.filters_to_expr(
        {"gapfilled": "Filled — retraded the prior close"})
    check("gap-filled dropdown catches the one whose low retraded the "
          "prior close, not the one that gapped and held",
          syms(gfd[screen.mask(gfd, filled_f)]) == ["FILLED"],
          syms(gfd[screen.mask(gfd, filled_f)]))
    unfilled_f = screen.filters_to_expr(
        {"gapfilled": "Held — never came back"})
    check("the held bucket catches the gap that stayed open, not the "
          "flat open with nothing to fill",
          syms(gfd[screen.mask(gfd, unfilled_f)]) == ["UNFILLED"],
          syms(gfd[screen.mask(gfd, unfilled_f)]))

    print("\ngap held")
    check("CHEAP's low broke below its own open: the gap didn't hold, "
          "even though it never fully filled back to the prior close",
          row["CHEAP"]["gap_held"] is False, row["CHEAP"]["gap_held"])
    check("DEAR's high broke back above its own open",
          row["DEAR"]["gap_held"] is False, row["DEAR"]["gap_held"])
    check("no gap at all reads null, not False",
          row["FLAT"]["gap_held"] is None, row["FLAT"]["gap_held"])
    check("a gap up that never gave back the open reads held",
          derive(pd.DataFrame({
              "symbol": ["X"], "name": ["X"], "sector": ["T"], "price": [1.0],
              "change_pct": [0.0], "volume": [1.0], "avg_volume_3m": [1.0],
              "market_cap": [1.0], "week52_high": [1.0], "week52_low": [1.0],
              "sma50": [1.0], "sma200": [1.0], "earnings_ts": [np.nan],
              "open": [11.0], "prev_close": [10.0],
              "day_low": [11.2], "day_high": [12.0],
          }))["gap_held"].iloc[0] is True)
    check("gapheld resolves", screen.resolve("gapheld") == "gap_held")
    check("gap_held needs today's high/low, so it isn't prefiltered stale",
          "gap_held" in screen.LIVE_COLUMNS
          and "gap_held" not in screen.STATIC_SAFE)
    ghd = derive(pd.DataFrame({
        "symbol": ["HELD", "BROKE", "FLAT"],
        "name": ["HELD", "BROKE", "FLAT"], "sector": ["T"] * 3,
        "price": [1.0] * 3, "change_pct": [0.0] * 3,
        "volume": [1.0] * 3, "avg_volume_3m": [1.0] * 3,
        "market_cap": [1.0] * 3, "week52_high": [1.0] * 3,
        "week52_low": [1.0] * 3, "sma50": [1.0] * 3, "sma200": [1.0] * 3,
        "earnings_ts": [np.nan] * 3,
        "open": [11.0, 11.0, 10.0], "prev_close": [10.0, 10.0, 10.0],
        "day_low": [11.2, 10.5, 9.8], "day_high": [12.0, 11.5, 10.2],
    }))
    held_f = screen.filters_to_expr({"gapheld": "Held"})
    check("gap-held dropdown catches the one whose low never broke the "
          "open, not the one that gapped and gave it back",
          syms(ghd[screen.mask(ghd, held_f)]) == ["HELD"],
          syms(ghd[screen.mask(ghd, held_f)]))
    broke_f = screen.filters_to_expr(
        {"gapheld": "Broke — gave back the open"})
    check("the broke bucket catches the gap that failed, not the flat "
          "open with nothing to hold",
          syms(ghd[screen.mask(ghd, broke_f)]) == ["BROKE"],
          syms(ghd[screen.mask(ghd, broke_f)]))

    print("\nextended-hours confirmation")
    from app.universe import derive as _derive_ext
    ext = _derive_ext(pd.DataFrame({
        "symbol": ["UP", "REVERSE", "QUIET"],
        "name": ["UP", "REVERSE", "QUIET"], "sector": ["T"] * 3,
        "price": [1.0] * 3, "change_pct": [2.0, 2.0, 1.0],
        "ext_change_pct": [1.5, -1.0, np.nan],
        "volume": [1.0] * 3, "avg_volume_3m": [1.0] * 3,
        "market_cap": [1.0] * 3, "week52_high": [1.0] * 3,
        "week52_low": [1.0] * 3, "sma50": [1.0] * 3, "sma200": [1.0] * 3,
        "earnings_ts": [np.nan] * 3})).set_index("symbol")
    check("still bid after hours confirms the close",
          ext.loc["UP", "ext_confirms"] is True)
    check("fading after hours does not confirm",
          ext.loc["REVERSE", "ext_confirms"] is False)
    check("no extended print reads null, not False",
          ext.loc["QUIET", "ext_confirms"] is None)
    check("confirms resolves and stays live, not static-safe",
          screen.resolve("confirms") == "ext_confirms"
          and "ext_confirms" in screen.LIVE_COLUMNS
          and "ext_confirms" not in screen.STATIC_SAFE)
    ext_r = ext.reset_index()
    confirms_f = screen.filters_to_expr(
        {"extconfirms": "Confirms — still bid with the close"})
    check("ext-confirms dropdown catches the one still bid with the "
          "close, not the one fading it or the one with no print at all",
          syms(ext_r[screen.mask(ext_r, confirms_f)]) == ["UP"],
          syms(ext_r[screen.mask(ext_r, confirms_f)]))
    fades_f = screen.filters_to_expr(
        {"extconfirms": "Fades — against the close"})
    check("the fades bucket catches the reversal, not the quiet name "
          "with no extended print to compare",
          syms(ext_r[screen.mask(ext_r, fades_f)]) == ["REVERSE"],
          syms(ext_r[screen.mask(ext_r, fades_f)]))

    print("\nintraday percent")
    check("gapped up but sold off since the open reads negative",
          abs(row["CHEAP"]["intraday_pct"] - (-100 / 21)) < 1e-9,
          row["CHEAP"]["intraday_pct"])
    check("distinct from chg: CHEAP is flat on the day yet moved intraday",
          row["CHEAP"]["chg"] == 0.0 and row["CHEAP"]["intraday_pct"] != 0.0,
          (row["CHEAP"]["chg"], row["CHEAP"]["intraday_pct"]))
    check("gapped down but ran since the open reads positive",
          abs(row["DEAR"]["intraday_pct"] - 300 / 97) < 1e-9,
          row["DEAR"]["intraday_pct"])
    check("opened at price is a real zero, not null",
          row["FLAT"]["intraday_pct"] == 0.0, row["FLAT"]["intraday_pct"])
    check("intraday resolves", screen.resolve("intraday") == "intraday_pct")
    check("sinceopen resolves too", screen.resolve("sinceopen") == "intraday_pct")
    check("intraday needs a live price and today's open, so it isn't prefiltered stale",
          "intraday_pct" in screen.LIVE_COLUMNS
          and "intraday_pct" not in screen.STATIC_SAFE)
    check("a frame with no open derives rather than raising",
          derive(pd.DataFrame({
              "symbol": ["X"], "name": ["X"], "sector": ["T"], "price": [1.0],
              "change_pct": [0.0], "volume": [1.0], "avg_volume_3m": [1.0],
              "market_cap": [1.0], "week52_high": [1.0], "week52_low": [1.0],
              "sma50": [1.0], "sma200": [1.0], "earnings_ts": [np.nan],
          }))["intraday_pct"].isna().all())
    intraup = screen.filters_to_expr({"intraday": "Up 2%+"})
    check("intraday dropdown catches the one that ran since the open, not "
          "the one that merely gapped down",
          syms(dv[screen.mask(dv, intraup)]) == ["DEAR"],
          syms(dv[screen.mask(dv, intraup)]))
    intradown = screen.filters_to_expr({"intraday": "Down 2%+"})
    check("and the down bucket catches the one that sold off since the "
          "open, even though it gapped up",
          syms(dv[screen.mask(dv, intradown)]) == ["CHEAP"],
          syms(dv[screen.mask(dv, intradown)]))

    print("\ntrue range")
    tr = derive(pd.DataFrame({
        "symbol": ["NORMAL", "GAPPED"], "name": ["N", "G"], "sector": ["T"] * 2,
        "price": [82.0, 82.0], "change_pct": [0.0] * 2,
        "volume": [1e6] * 2, "avg_volume_3m": [1e6] * 2, "market_cap": [1e9] * 2,
        # NORMAL trades a plain 4-point bar. GAPPED opens far below
        # yesterday's close and then sits still — a bar that looks tiny
        # (high-low = 4) but only because most of the move already
        # happened overnight.
        "day_high": [84.0, 82.0], "day_low": [80.0, 78.0],
        "prev_close": [83.0, 100.0], "open": [83.0, 80.0],
        "week52_high": [90.0, 120.0], "week52_low": [70.0, 70.0],
        "sma50": [82.0, 82.0], "sma200": [82.0, 82.0],
        "earnings_ts": [np.nan] * 2,
    }))
    trrow = dict(zip(tr["symbol"], tr.to_dict("records"), strict=True))
    check("ordinary day: true range is just the high/low bar",
          trrow["NORMAL"]["true_range"] == 4.0, trrow["NORMAL"]["true_range"])
    check("gap day: true range captures the overnight gap the bar misses",
          trrow["GAPPED"]["true_range"] == 22.0, trrow["GAPPED"]["true_range"])
    check("tr resolves", screen.resolve("tr") == "true_range")
    check("true range needs today's high/low, so it isn't prefiltered on a stale one",
          "true_range" in screen.LIVE_COLUMNS
          and "true_range" not in screen.STATIC_SAFE)
    check("a frame with no high/low derives rather than raising",
          derive(pd.DataFrame({
              "symbol": ["X"], "name": ["X"], "sector": ["T"], "price": [1.0],
              "change_pct": [0.0], "volume": [1.0], "avg_volume_3m": [1.0],
              "market_cap": [1.0], "week52_high": [1.0], "week52_low": [1.0],
              "sma50": [1.0], "sma200": [1.0], "earnings_ts": [np.nan],
          }))["true_range"].isna().all())

    print("\natr percent")
    check("ordinary day as a percent of price",
          abs(trrow["NORMAL"]["atr_pct"] - 4 / 82 * 100) < 1e-9,
          trrow["NORMAL"]["atr_pct"])
    check("gap day reads far larger once scaled by price",
          abs(trrow["GAPPED"]["atr_pct"] - 22 / 82 * 100) < 1e-9,
          trrow["GAPPED"]["atr_pct"])
    check("atr resolves", screen.resolve("atr") == "atr_pct")
    check("atr_pct needs today's range and price, so it isn't prefiltered "
          "on a stale one",
          "atr_pct" in screen.LIVE_COLUMNS
          and "atr_pct" not in screen.STATIC_SAFE)

    print("\nsma spread")
    ss = derive(pd.DataFrame({
        "symbol": ["CROSSED", "BELOW"], "name": ["C", "B"], "sector": ["T"] * 2,
        "price": [100.0, 100.0], "change_pct": [0.0] * 2,
        "volume": [1e6] * 2, "avg_volume_3m": [1e6] * 2, "market_cap": [1e9] * 2,
        "week52_high": [110.0] * 2, "week52_low": [90.0] * 2,
        "sma50": [110.0, 95.0], "sma200": [100.0, 100.0],
        "earnings_ts": [np.nan] * 2,
    }))
    ssrow = dict(zip(ss["symbol"], ss.to_dict("records"), strict=True))
    check("above the 200-day: spread is positive and sized",
          abs(ssrow["CROSSED"]["sma_spread"] - 10.0) < 1e-9,
          ssrow["CROSSED"]["sma_spread"])
    check("below the 200-day: spread is negative",
          abs(ssrow["BELOW"]["sma_spread"] - (-5.0)) < 1e-9,
          ssrow["BELOW"]["sma_spread"])
    check("smaspread resolves", screen.resolve("smaspread") == "sma_spread")
    check("sma_spread depends only on two slow-moving averages, so it "
          "narrows safely stale",
          "sma_spread" in screen.STATIC_SAFE
          and "sma_spread" not in screen.LIVE_COLUMNS)
    crossed = screen.filters_to_expr({"smaspread": "Crossed 5%+"})
    check("SMA spread dropdown catches the name that's pulled away from "
          "its 200-day",
          syms(ss[screen.mask(ss, crossed)]) == ["CROSSED"],
          syms(ss[screen.mask(ss, crossed)]))
    below = screen.filters_to_expr({"smaspread": "Below 200-day"})
    check("and the below bucket catches the one still under it",
          syms(ss[screen.mask(ss, below)]) == ["BELOW"],
          syms(ss[screen.mask(ss, below)]))

    print("\nearnings yield")
    ey = derive(pd.DataFrame({
        "symbol": ["EARNER", "LOSER"], "name": ["E", "L"], "sector": ["T"] * 2,
        "price": [50.0, 50.0], "change_pct": [0.0] * 2,
        "volume": [1e6] * 2, "avg_volume_3m": [1e6] * 2, "market_cap": [1e9] * 2,
        "week52_high": [60.0] * 2, "week52_low": [40.0] * 2,
        "sma50": [50.0] * 2, "sma200": [50.0] * 2,
        "eps_ttm": [2.5, -1.0], "pe": [20.0, np.nan],
        "earnings_ts": [np.nan] * 2,
    }))
    eyrow = dict(zip(ey["symbol"], ey.to_dict("records"), strict=True))
    check("profitable name: yield is eps over price, as a percent",
          abs(eyrow["EARNER"]["earnings_yield"] - 5.0) < 1e-9,
          eyrow["EARNER"]["earnings_yield"])
    check("loss-making name: yield stays negative where P/E goes undefined",
          abs(eyrow["LOSER"]["earnings_yield"] - (-2.0)) < 1e-9,
          eyrow["LOSER"]["earnings_yield"])
    check("eyield resolves", screen.resolve("eyield") == "earnings_yield")
    check("earnings yield divides by today's price, so it goes stale "
          "with it like pct_from_sma50 does",
          "earnings_yield" in screen.LIVE_COLUMNS
          and "earnings_yield" not in screen.STATIC_SAFE)

    print("\neps growth")
    eg = derive(pd.DataFrame({
        "symbol": ["GROWER", "RECOVERING"], "name": ["G", "R"], "sector": ["T"] * 2,
        "price": [50.0, 50.0], "change_pct": [0.0] * 2,
        "volume": [1e6] * 2, "avg_volume_3m": [1e6] * 2, "market_cap": [1e9] * 2,
        "week52_high": [60.0] * 2, "week52_low": [40.0] * 2,
        "sma50": [50.0] * 2, "sma200": [50.0] * 2,
        "eps_ttm": [2.0, -1.0], "eps_forward": [2.5, -0.5],
        "earnings_ts": [np.nan] * 2,
    }))
    egrow = dict(zip(eg["symbol"], eg.to_dict("records"), strict=True))
    check("profitable name: growth is forward over trailing, as a percent",
          abs(egrow["GROWER"]["eps_growth"] - 25.0) < 1e-9,
          egrow["GROWER"]["eps_growth"])
    check("loss narrowing toward zero still reads as growth, not decline",
          abs(egrow["RECOVERING"]["eps_growth"] - 50.0) < 1e-9,
          egrow["RECOVERING"]["eps_growth"])
    check("epsgrowth resolves", screen.resolve("epsgrowth") == "eps_growth")
    check("eps growth tracks two estimates, not price, so it narrows safely stale",
          "eps_growth" in screen.STATIC_SAFE
          and "eps_growth" not in screen.LIVE_COLUMNS)

    print("\npeg")
    pg = derive(pd.DataFrame({
        "symbol": ["GROWER", "DECLINER", "LOSSCO"],
        "name": ["G", "D", "L"], "sector": ["T"] * 3,
        "price": [50.0, 50.0, 50.0], "change_pct": [0.0] * 3,
        "volume": [1e6] * 3, "avg_volume_3m": [1e6] * 3, "market_cap": [1e9] * 3,
        "week52_high": [60.0] * 3, "week52_low": [40.0] * 3,
        "sma50": [50.0] * 3, "sma200": [50.0] * 3,
        "pe": [20.0, 15.0, -20.0],
        "eps_ttm": [2.0, 2.0, -2.5], "eps_forward": [2.5, 1.5, -1.0],
        "earnings_ts": [np.nan] * 3,
    }))
    pgrow = dict(zip(pg["symbol"], pg.to_dict("records"), strict=True))
    check("growing name: peg is P/E over the growth rate eps_growth supplies",
          abs(pgrow["GROWER"]["peg"] - 0.8) < 1e-9, pgrow["GROWER"]["peg"])
    check("shrinking estimates: peg stays null rather than flip sign into "
          "a fake bargain",
          np.isnan(pgrow["DECLINER"]["peg"]), pgrow["DECLINER"]["peg"])
    check("a loss-maker's negative P/E is already meaningless, so peg "
          "stays null even while it narrows its losses, rather than "
          "landing on a small negative number a 'peg < 1' screen would "
          "read as a bargain",
          np.isnan(pgrow["LOSSCO"]["peg"]), pgrow["LOSSCO"]["peg"])
    check("peg tracks the same slow-moving inputs as pe and eps_growth, so "
          "it narrows safely stale",
          "peg" in screen.STATIC_SAFE and "peg" not in screen.LIVE_COLUMNS)

    print("\npe spread")
    ps = derive(pd.DataFrame({
        "symbol": ["CHEAP", "LOSER"], "name": ["C", "L"], "sector": ["T"] * 2,
        "price": [50.0] * 2, "change_pct": [0.0] * 2,
        "volume": [1e6] * 2, "avg_volume_3m": [1e6] * 2, "market_cap": [1e9] * 2,
        "week52_high": [60.0] * 2, "week52_low": [40.0] * 2,
        "sma50": [50.0] * 2, "sma200": [50.0] * 2,
        "pe": [10.0, -5.0], "earnings_ts": [np.nan] * 2,
    }))
    psrow = dict(zip(ps["symbol"], ps.to_dict("records"), strict=True))
    # Sole positive P/E in its sector, so it *is* the average: spread is 0.
    check("the only profitable name in its sector is its own average",
          abs(psrow["CHEAP"]["pe_spread"]) < 1e-9, psrow["CHEAP"]["pe_spread"])
    check("a loss-making name has no multiple to compare, so it stays null",
          np.isnan(psrow["LOSER"]["pe_spread"]), psrow["LOSER"]["pe_spread"])
    check("pespread resolves", screen.resolve("pespread") == "pe_spread")
    check("pe spread tracks pe, itself static-safe, so it narrows safely stale",
          "pe_spread" in screen.STATIC_SAFE
          and "pe_spread" not in screen.LIVE_COLUMNS)

    print("\npb spread")
    bs = derive(ps.assign(pb=[2.0, -3.0]))
    bsrow = dict(zip(bs["symbol"], bs.to_dict("records"), strict=True))
    check("sole positive-book name in its sector is its own average: 0",
          abs(bsrow["CHEAP"]["pb_spread"]) < 1e-9)
    check("negative book value has no multiple to compare, stays null",
          np.isnan(bsrow["LOSER"]["pb_spread"]))
    check("pbspread resolves", screen.resolve("pbspread") == "pb_spread")
    check("pb spread tracks pb, itself static-safe",
          "pb_spread" in screen.STATIC_SAFE
          and "pb_spread" not in screen.LIVE_COLUMNS)

    print("\npayout ratio")
    pr = derive(pd.DataFrame({
        "symbol": ["COVERED", "LOSER"], "name": ["C", "L"], "sector": ["T"] * 2,
        "price": [50.0, 50.0], "change_pct": [0.0] * 2,
        "volume": [1e6] * 2, "avg_volume_3m": [1e6] * 2, "market_cap": [1e9] * 2,
        "week52_high": [60.0] * 2, "week52_low": [40.0] * 2,
        "sma50": [50.0] * 2, "sma200": [50.0] * 2,
        "eps_ttm": [4.0, -1.0], "dividend_rate": [1.0, 1.0],
        "earnings_ts": [np.nan] * 2,
    }))
    prrow = dict(zip(pr["symbol"], pr.to_dict("records"), strict=True))
    check("profitable name: payout is dividend over trailing eps, as a percent",
          abs(prrow["COVERED"]["payout_ratio"] - 25.0) < 1e-9,
          prrow["COVERED"]["payout_ratio"])
    check("loss-making name: payout stays null rather than a fake positive number",
          np.isnan(prrow["LOSER"]["payout_ratio"]), prrow["LOSER"]["payout_ratio"])
    check("payout resolves", screen.resolve("payout") == "payout_ratio")
    check("payout ratio tracks dividend and trailing eps, not price, so it "
          "narrows safely stale",
          "payout_ratio" in screen.STATIC_SAFE
          and "payout_ratio" not in screen.LIVE_COLUMNS)

    pr2 = derive(pd.DataFrame({
        "symbol": ["RAISED", "NOCAL"], "name": ["R", "N"], "sector": ["T"] * 2,
        "price": [50.0, 50.0], "change_pct": [0.0] * 2,
        "volume": [1e6] * 2, "avg_volume_3m": [1e6] * 2, "market_cap": [1e9] * 2,
        "week52_high": [60.0] * 2, "week52_low": [40.0] * 2,
        "sma50": [50.0] * 2, "sma200": [50.0] * 2,
        "eps_ttm": [4.0, 4.0], "dividend_rate": [1.0, 1.0],
        "div_annual_amount": [2.0, np.nan], "earnings_ts": [np.nan] * 2,
    }))
    pr2row = dict(zip(pr2["symbol"], pr2.to_dict("records"), strict=True))
    check("a payer that just raised uses Nasdaq's new indicated rate, not "
          "Yahoo's stale trailing one",
          abs(pr2row["RAISED"]["payout_ratio"] - 50.0) < 1e-9,
          pr2row["RAISED"]["payout_ratio"])
    check("no indicated rate on the calendar falls back to trailing dividend_rate",
          abs(pr2row["NOCAL"]["payout_ratio"] - 25.0) < 1e-9,
          pr2row["NOCAL"]["payout_ratio"])

    print("\nturnover")
    tv = derive(pd.DataFrame({
        "symbol": ["ACTIVE", "NOFLOAT"], "name": ["A", "N"], "sector": ["T"] * 2,
        "price": [50.0, 50.0], "change_pct": [0.0] * 2,
        "volume": [2e6, 1e6], "avg_volume_3m": [1e6] * 2, "market_cap": [1e9] * 2,
        "week52_high": [60.0] * 2, "week52_low": [40.0] * 2,
        "sma50": [50.0] * 2, "sma200": [50.0] * 2,
        "shares_outstanding": [40e6, 0.0],
        "earnings_ts": [np.nan] * 2,
    }))
    tvrow = dict(zip(tv["symbol"], tv.to_dict("records"), strict=True))
    check("turnover is today's volume over shares outstanding, as a percent",
          abs(tvrow["ACTIVE"]["turnover_pct"] - 5.0) < 1e-9,
          tvrow["ACTIVE"]["turnover_pct"])
    check("zero shares outstanding stays null rather than a division blow-up",
          np.isnan(tvrow["NOFLOAT"]["turnover_pct"]), tvrow["NOFLOAT"]["turnover_pct"])
    check("turnoverpct resolves", screen.resolve("turnoverpct") == "turnover_pct")
    check("turnover tracks today's volume, which only rises, so it needs "
          "live re-pricing before it narrows a screen",
          "turnover_pct" in screen.LIVE_COLUMNS
          and "turnover_pct" not in screen.STATIC_SAFE)

    print("\nvolume trend")
    vt = derive(pd.DataFrame({
        "symbol": ["HOT", "QUIET"], "name": ["H", "Q"], "sector": ["T"] * 2,
        "price": [50.0, 50.0], "change_pct": [0.0] * 2,
        "volume": [1e6] * 2, "market_cap": [1e9] * 2,
        "week52_high": [60.0] * 2, "week52_low": [40.0] * 2,
        "sma50": [50.0] * 2, "sma200": [50.0] * 2,
        "avg_volume_10d": [3e6, 0.5e6], "avg_volume_3m": [2e6, 2e6],
        "earnings_ts": [np.nan] * 2,
    }))
    vtrow = dict(zip(vt["symbol"], vt.to_dict("records"), strict=True))
    check("recent pace running above the quarterly baseline",
          abs(vtrow["HOT"]["volume_trend"] - 150.0) < 1e-9,
          vtrow["HOT"]["volume_trend"])
    check("recent pace running below the quarterly baseline",
          abs(vtrow["QUIET"]["volume_trend"] - 25.0) < 1e-9,
          vtrow["QUIET"]["volume_trend"])
    check("voltrend resolves", screen.resolve("voltrend") == "volume_trend")
    check("volume trend tracks two rolling averages, not today's tape, so "
          "it narrows safely stale",
          "volume_trend" in screen.STATIC_SAFE
          and "volume_trend" not in screen.LIVE_COLUMNS)

    # Today's dollar volume only rises, so prefiltering on a stale one would
    # drop the names that have since crossed the line. The average looks
    # like a standing fact but multiplies a static volume by a live price,
    # so it waits for a live quote too, same as the raw figure.
    static, live = screen.split_live("avgdvol > 20m and dvol > 100m")
    check("neither dollar-volume line narrows before re-pricing",
          static == "", static)
    check("both wait for live quotes",
          live == "avgdvol > 20000000.0 and dvol > 100000000.0", live)
    check("day range position is live",
          "day_range_pct" in screen.LIVE_COLUMNS)
    check("today's dollar volume is never prefiltered",
          "dollar_volume" not in screen.STATIC_SAFE)
    check("nor is its average, which bakes in today's price",
          "avg_dollar_volume" in screen.LIVE_COLUMNS
          and "avg_dollar_volume" not in screen.STATIC_SAFE)

    dvol_filter = screen.filters_to_expr({"dvol": "Over $10M"})
    check("the dropdown compiles", dvol_filter == "avgdvol > 10m", dvol_filter)
    check("and what it compiles to is screenable",
          syms(dv[screen.mask(dv, dvol_filter)]) == ["CHEAP", "DEAR", "FLAT"],
          syms(dv[screen.mask(dv, dvol_filter)]))
    # Every preset has to parse, or it lands in the saved list as a screen
    # that errors the moment anyone clicks it.
    bad = []
    for name, expr in screen.PRESETS:
        try:
            screen.mask(dv, expr)
        except ScreenError as exc:
            bad.append(f"{name}: {exc}")
    check("every preset still parses", not bad, bad)

    print("\ncountry grouping")
    cs = screen.country_summary(adr_df)
    check("every row with a country is placed",
          cs["placed"] == 7, cs["placed"])
    check("rows with no country are counted, not bucketed",
          cs["unplaced"] == 1, cs["unplaced"])
    check("placed plus unplaced is the whole frame",
          cs["placed"] + cs["unplaced"] == cs["total"])
    check("no liquidity floor on the map — small markets stay whole",
          len(cs["countries"]) == 6, len(cs["countries"]))
    by_name = {c["name"]: c for c in cs["countries"]}
    check("group carries a count", by_name["China"]["count"] == 1)
    check("group carries market cap",
          abs(by_name["China"]["market_cap"] - 275e9) < 1)
    check("group carries breadth",
          by_name["China"]["advancing"] == 1
          and by_name["China"]["declining"] == 0)
    check("countries are ranked by change",
          [c["name"] for c in cs["countries"]][0] == "Netherlands",
          [c["name"] for c in cs["countries"]])

    print("\ncap-weighted averages")
    weighted = derive(pd.DataFrame({
        "symbol": ["BIG", "TINY"], "sector": ["Technology"] * 2,
        "country": ["United States"] * 2, "name": ["Big Co", "Tiny Co"],
        "price": [100.0, 1.0], "change_pct": [1.0, -50.0],
        "volume": [1e7, 1e7], "market_cap": [1e12, 1e6],
        "avg_volume_3m": [1e7] * 2, "week52_high": [200.0] * 2,
        "week52_low": [1.0] * 2, "sma50": [90.0] * 2, "sma200": [80.0] * 2,
        "earnings_ts": [np.nan] * 2,
    }))
    grp = screen.group_summary(weighted, "sector")[0]
    check("a microcap collapse does not drag the sector down",
          abs(grp["change_pct"] - 1.0) < 0.01, grp["change_pct"])
    check("a plain mean would have said otherwise",
          abs((1.0 + -50.0) / 2 - grp["change_pct"]) > 20)

    halted = derive(pd.DataFrame({
        "symbol": ["BIG", "SMALL"], "sector": ["Technology"] * 2,
        "country": ["United States"] * 2, "name": ["Big Co", "Small Co"],
        "price": [100.0, 50.0], "change_pct": [np.nan, 10.0],
        "volume": [1e7, 1e7], "market_cap": [9e11, 1e11],
        "avg_volume_3m": [1e7] * 2, "week52_high": [200.0] * 2,
        "week52_low": [1.0] * 2, "sma50": [90.0] * 2, "sma200": [80.0] * 2,
        "earnings_ts": [np.nan] * 2,
    }))
    grp = screen.group_summary(halted, "sector")[0]
    check("a halted name's missing change does not drag the group toward "
          "flat while still counting its market cap",
          abs(grp["change_pct"] - 10.0) < 0.01, grp["change_pct"])
    check("the halted name's own cap still counts toward the group total",
          abs(grp["market_cap"] - 1e12) < 1, grp["market_cap"])

    all_halted = derive(pd.DataFrame({
        "symbol": ["BIG", "SMALL"], "sector": ["Energy"] * 2,
        "country": ["United States"] * 2, "name": ["Big Co", "Small Co"],
        "price": [100.0, 50.0], "change_pct": [np.nan, np.nan],
        "volume": [1e7, 1e7], "market_cap": [9e11, 1e11],
        "avg_volume_3m": [1e7] * 2, "week52_high": [200.0] * 2,
        "week52_low": [1.0] * 2, "sma50": [90.0] * 2, "sma200": [80.0] * 2,
        "earnings_ts": [np.nan] * 2,
    }))
    grp = screen.group_summary(all_halted, "sector")[0]
    check("a group with no priced member reports null, not a fake 0%",
          grp["change_pct"] is None, grp["change_pct"])
    check("but a fully halted sector is not a $0 sector",
          abs(grp["market_cap"] - 1e12) < 1, grp["market_cap"])
    check("that null group still sorts without crashing",
          screen.group_summary(pd.concat([weighted, all_halted]),
                               "sector"))

    print("\nserialization")
    recs = screen.to_records(df, ["symbol", "pe", "market_cap"])
    check("NaN becomes null", recs[3]["pe"] is None, recs[3])
    check("floats survive", abs(recs[0]["market_cap"] - 4.51e12) < 1)
    import json
    check("output is JSON-serializable",
          json.loads(json.dumps(recs))[0]["symbol"] == "NVDA")

    summary = screen.market_summary(df)
    check("summary counts advancers", summary["advancing"] == 4,
          summary["advancing"])
    check("summary counts decliners", summary["declining"] == 2)
    check("summary ranks sectors",
          [s["sector"] for s in summary["sectors"]][0] == "Energy",
          summary["sectors"])

    print(f"\n{PASS} passed, {FAIL} failed\n")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
