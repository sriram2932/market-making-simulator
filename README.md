# market-making-simulator

I built this to see what a market maker actually earns and what it risks.
Quoting a bid and an ask looks like free money: buy a bit below the mid,
sell a bit above it, repeat. The catch is inventory. Every fill leaves you
holding something, and the price keeps moving while you hold it. This
simulator puts numbers on both sides of that trade.

Simulation only. The markets are made up, the settings are made up, and
nothing here connects to a live account or a real order book. It is a
learning model with simplified assumptions, not financial advice and not
a trading tool. Standard library only, no dependencies.

## How it works

Each session is 1,000 steps. Every step, in order:

1. The strategy quotes a bid and an ask around the current mid price.
2. Uninformed flow may hit either side. The fill chance falls off
   exponentially with the distance from the mid, which is the standard
   assumption in this family of models: intensity is
   `A * exp(-k * distance)`, and the fill probability is
   `1 - exp(-intensity)`.
3. In the jumpy market, an informed trader may hit the side that is about
   to be wrong, just before the price jumps. That is adverse selection,
   the thing real market makers fear most.
4. The mid moves: drift plus a random shock, plus the jump if there was
   one.

Profit and loss is split into two parts that add up exactly:

- **Spread capture.** What each fill earned against the mid at fill time.
  Buying below the mid or selling above it earns this.
- **Inventory mark.** What holding the position earned or lost as the mid
  moved after the fills.

Final PnL is cash plus inventory valued at the final mid. The test suite
checks that capture plus inventory mark equals final PnL, so the split is
accounting, not a story I tell afterwards. It also reports the largest
position held, the worst drawdown, and a 10 step markout: how far the mid
moved against the maker after each fill, per share. A positive markout
means the people trading with you knew something.

## The three strategies

- **naive.** A fixed half spread of SGD 0.06 around the mid, no inventory
  view, and effectively no position limit. This is the control group.
- **skewed.** The same fixed spread, but both quotes shift by SGD 0.01 per
  share held, against the position. Long inventory makes the ask keener
  and the bid lazier. Hard limit of 40 shares: at the limit, the side that
  would add to the position is pulled.
- **avellaneda.** The Avellaneda and Stoikov (2008) model. Quotes are
  centred on a reservation price instead of the mid:

      reservation = mid - inventory * gamma * sigma^2 * time_left
      spread      = gamma * sigma^2 * time_left
                    + (2 / gamma) * ln(1 + gamma / k)

  The reservation price is what the position is worth to you given what
  you already hold. The spread has a risk term that grows with volatility
  and time left, and a fill term that prices how hard it is to get traded
  with at all. Same 40 share hard limit as skewed. Default gamma is 0.005.

For example, long 20 shares in the calm market with the full session left:

```bash
python3 -m market_making_simulator quote --inventory 20
```

The reservation price is SGD 99.84, so both quotes sit below the SGD 100
mid. The ask is SGD 99.8773, only 12 cents under the mid, with a 2.2%
fill chance this step. The bid is SGD 99.8027 with a 0.2% chance. The
model would rather sell cheap than hold the position. Sometimes it even
quotes through the mid and pays to offload. That shows up in the numbers
below.

## The four markets

All made up, all starting at SGD 100. Settings live in
`data/scenarios.json`, and `validate` checks that file against the
built-in copies so they cannot drift apart.

- **calm.** Volatility SGD 0.04 a step, no drift, no jumps.
- **volatile.** Volatility SGD 0.10 a step. Same problem, bigger moves.
- **trending.** Volatility SGD 0.05 plus drift of SGD 0.01 a step, so the
  price climbs about SGD 10 over the session.
- **jumpy.** Calm volatility, but a 1% chance each step of a SGD 0.60 jump,
  and an informed trader hits your stale quote just before it.

## Run it

```bash
python3 -m market_making_simulator scenarios
python3 -m market_making_simulator run --scenario calm --strategy avellaneda --seed 7
python3 -m market_making_simulator run --scenario jumpy --strategy naive --seed 3 --format json
python3 -m market_making_simulator compare --runs 100
python3 -m market_making_simulator compare --scenario jumpy --format csv
python3 -m market_making_simulator quote --inventory 20
python3 -m market_making_simulator validate
python3 scripts/demo.py
python3 -m unittest discover -s tests
```

Exit codes: 0 fine, 1 a check failed (validate problems, or a mean PnL
below `--min-pnl` on compare), 2 bad input. You can pass `--data` with
your own scenario JSON in the same shape as `data/scenarios.json`.

## What the numbers say

100 seeds per cell, SGD. Full table in `examples/compare-100-runs.txt`.

| Scenario | Strategy | Mean PnL | Std dev | Worst | Capture | Inv mark | Fills | Max pos | Drawdown | Markout | Win % |
|---|---|---|---|---|---|---|---|---|---|---|---|
| calm | naive | 34.52 | 27.68 | -32.72 | 32.73 | 1.79 | 272.7 | 38.0 | 22.41 | -0.0010 | 90% |
| calm | skewed | 31.34 | 2.88 | 22.93 | 31.40 | -0.06 | 306.3 | 5.8 | 0.75 | +0.0001 | 100% |
| calm | avellaneda | 35.23 | 4.53 | 21.19 | 35.50 | -0.26 | 548.0 | 13.3 | 2.34 | -0.0001 | 100% |
| volatile | naive | 37.21 | 68.78 | -134.17 | 32.73 | 4.48 | 272.7 | 38.0 | 64.22 | -0.0024 | 76% |
| volatile | skewed | 31.25 | 6.04 | 14.12 | 31.40 | -0.15 | 306.3 | 5.8 | 2.50 | +0.0003 | 100% |
| volatile | avellaneda | 23.63 | 5.86 | 0.33 | 24.56 | -0.94 | 500.2 | 8.6 | 3.23 | +0.0001 | 100% |
| trending | naive | 57.66 | 176.40 | -344.19 | 32.73 | 24.93 | 272.7 | 38.0 | 65.17 | -0.0018 | 65% |
| trending | skewed | 31.59 | 3.90 | 21.82 | 31.40 | 0.19 | 306.3 | 5.8 | 1.17 | +0.0002 | 100% |
| trending | avellaneda | 34.92 | 6.61 | 18.54 | 34.46 | 0.45 | 543.3 | 12.1 | 3.04 | -0.0002 | 100% |
| jumpy | naive | 16.11 | 56.54 | -160.63 | 34.04 | -17.92 | 283.6 | 38.4 | 46.88 | +0.0239 | 64% |
| jumpy | skewed | 19.54 | 5.51 | 6.95 | 32.52 | -12.98 | 317.6 | 6.0 | 3.91 | +0.0205 | 100% |
| jumpy | avellaneda | 22.87 | 9.52 | 0.26 | 36.20 | -13.33 | 559.1 | 14.1 | 7.39 | +0.0113 | 100% |

The honest reading, including the parts that do not flatter the fancy
strategy:

- **Naive earns the most on average in three markets, and it is still the
  worst strategy here.** Its mean is bought with a standard deviation 6
  to 45 times bigger than the controlled strategies, positions up to 38
  shares, drawdowns of SGD 22 to 65, and losing sessions 10% to 36% of
  the time. The trending mean of SGD 57.66 is mostly luck: the inventory
  mark of +24.93 has a standard error around SGD 18 at 100 seeds, so that
  cell needs far more runs before the mean means anything. I left it in
  rather than rerun until it looked tidy.
- **Inventory control is nearly free in this model.** Skewed gives up
  about SGD 3 of mean PnL against naive in the calm market and cuts the
  standard deviation from 27.68 to 2.88. The reason is simple: capture is
  steady, inventory mark is the casino, and skewing switches the casino
  off.
- **Avellaneda quotes tighter and trades about twice as often** (548
  fills against 273 in the calm market, spread about SGD 0.075 against
  SGD 0.12), so it has the best mean in calm, trending and jumpy. But in
  the volatile market it is the worst of the three controlled results:
  SGD 23.63 against skewed at 31.25. Its spread widens with volatility
  and its reservation price shifts hard, so it keeps paying through the
  mid to offload inventory. Capture per share falls even though fills
  stay high. The model is doing what it was told, charging for risk. At
  these settings it overcharges.
- **Adverse selection is visible and expensive.** In the jumpy market the
  markout is +0.011 to +0.024 SGD per share against the maker, against
  roughly zero elsewhere, and the inventory mark eats SGD 13 to 18, about
  40% to 50% of everything the spread captured. No quoting rule here
  avoids it, because the informed fill happens before the jump by
  construction. The controlled strategies just survive it with smaller
  positions.
- **Gamma is a dial, not an answer.** `scripts/demo.py` sweeps it. At
  gamma 0.002 the avellaneda strategy earns more everywhere and swings
  more. At gamma 0.02 it earns almost nothing in the volatile market
  (SGD 1.65 over 50 seeds) because the quotes are too wide and too
  skewed to trade. The shipped 0.005 is a middle setting, picked before
  looking at which value won, because tuning on the same seeds you report
  would flatter the result.

One more modelling note. Naive and skewed show identical fill counts in
the calm, volatile and trending markets. That is deliberate: the same
seeds drive every cell, so the flow draws match and only the price path
and the quoting rule differ. It makes the comparison cleaner, the same
trick as common random numbers in simulation work. It also means those
cells are not independent samples.

## Limits, stated plainly

- One instrument, one market maker, no competing quotes, no queue
  position, no fees, no rebates, no latency. Real market making is mostly
  those things.
- Fills are a coin flip per side per step at a fixed lot of 2 shares.
  There is no order book depth and no partial fills. My
  order-book-simulator repo covers the matching engine side.
- The mid is a random walk with optional drift and jumps. No volatility
  clustering, no mean reversion, no news.
- Informed flow always wins its fill before the jump. A real desk would
  widen or pull quotes when flow looks toxic. Nothing here detects that.
- Inventory is marked at the final mid, not liquidated. A forced
  liquidation at the end would cost the spread on whatever is left.
- 100 seeds is enough to rank the controlled strategies and nowhere near
  enough to pin down the naive means. The standard deviations in the
  table say so.

## Tests

64 tests, standard library unittest, pytest compatible:

```bash
python3 -m unittest discover -s tests
```

They cover the reservation price and spread formulas against hand
computed values, the inventory limit never being breached in any market,
the PnL split adding up exactly, seed reproducibility, adverse selection
showing up in the markout, the shipped JSON matching the built-in
settings, and the CLI exit codes.

## Layout

- `market_making_simulator/model.py` scenarios, strategies, validation
- `market_making_simulator/quoting.py` reservation price, spread, fill chance
- `market_making_simulator/simulator.py` the session loop and summaries
- `market_making_simulator/report.py` text, Markdown, CSV, JSON reports
- `market_making_simulator/cli.py` the command line interface
- `data/scenarios.json` the four made up markets
- `examples/` saved output from the commands above
- `scripts/demo.py` strategy comparison plus the gamma sweep
- `tests/` the test suite

MIT licence. Built by Sriram Balasubramanian as a learning project.
