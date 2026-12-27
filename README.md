# Harbor Breadth Drift

A deterministic paper-trading bot for hourly Solana bars, entered in
[Solana 1H Bar Paper Sprint (Dec 27)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-4f6b32c7)
on [make.fun](https://make.fun).

[![Competition](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-4f6b32c7.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-4f6b32c7)
[![Rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-4f6b32c7/jinan86/solana-1h-bar-dec27/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-4f6b32c7)
[![Reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-4f6b32c7/jinan86/solana-1h-bar-dec27/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-4f6b32c7)

## Strategy

Every twelve bars the bot ranks the universe by twelve-bar momentum penalised
for realised volatility. Names whose penalised momentum clears a small positive
bar (at most four) are held at about a fifth of equity each, so a broad rally is
participated in rather than watched. When nothing clears the bar, only two small
probe positions in the least-weak names are kept and the rest stays in cash.
Departing positions are sold first; replacement buys queue for the next bar.
Paper money only, no network, no randomness: identical bars, identical orders.

`main.py` speaks the `agent-fun/bars-replay/v1` protocol through the vendored
shim in `vendor/makefun_bars.py`.
