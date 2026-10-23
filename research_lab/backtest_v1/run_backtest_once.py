"""CLI: symbol list + date range -> aggregate backtest report JSON."""
import argparse
from decimal import Decimal
import json
from pathlib import Path

from .backtest_engine import run as run_mean_reversion_backtest
from .backtest_engine_momentum_v1 import run as run_momentum_backtest
from .backtest_engine_trend_v1 import run as run_trend_backtest
from .kline_loader import load as load_klines
from .strategy_mean_reversion_v1 import signals as mean_reversion_signals
from .strategy_momentum_v1 import signals as momentum_signals
from .strategy_trend_following_v1 import signals as trend_following_signals

COMMISSION_RATE = Decimal('0.0004')
SLIPPAGE_BP = Decimal('6')
STOP_BUFFER_PCT = Decimal('0.005')
TIMEOUT_BARS = 48
ATR_STOP_MULTIPLIER = Decimal('2.0')
MOMENTUM_STOP_ATR_MULTIPLIER = Decimal('1.0')
MOMENTUM_TARGET_ATR_MULTIPLIER = Decimal('2.0')
MOMENTUM_TIMEOUT_BARS = 24


SIDE_COLUMNS = {
    'mean_reversion': ('long_candidate', 'short_candidate'),
    'trend_following': ('long_cross', 'short_cross'),
    'momentum': ('long_signal', 'short_signal'),
}


def filter_side(df, side, long_col, short_col):
    """Restriction-only: zeroes out the unwanted side's signal column BEFORE
    the engine runs, so a suppressed side never occupies the
    one-position-at-a-time slot either - not just dropped from the trade
    list afterward. side='both' returns an unmodified copy.
    """
    out = df.copy()
    if side == 'long':
        out[short_col] = False
    elif side == 'short':
        out[long_col] = False
    return out


def run_strategy(df, strategy, **kwargs):
    side = kwargs.get('side', 'both')
    if strategy == 'mean_reversion':
        signaled = mean_reversion_signals(
            df, require_both=kwargs.get('require_both', True),
            require_ranging=kwargs.get('require_ranging', False),
            regime_threshold=kwargs.get('regime_threshold', 2.0))
        if side != 'both':
            signaled = filter_side(signaled, side, *SIDE_COLUMNS['mean_reversion'])
        return run_mean_reversion_backtest(
            signaled, commission_rate=COMMISSION_RATE, slippage_bp=SLIPPAGE_BP,
            stop_buffer_pct=Decimal(str(kwargs.get('stop_buffer_pct', STOP_BUFFER_PCT))),
            timeout_bars=TIMEOUT_BARS)
    if strategy == 'trend_following':
        signaled = trend_following_signals(
            df, fast_period=kwargs.get('fast_period', 10),
            slow_period=kwargs.get('slow_period', 50),
            atr_period=kwargs.get('atr_period', 14))
        # Unlike mean_reversion/momentum, trend_following's reverse-cross
        # EXIT reads the same long_cross/short_cross columns as entry, so
        # filter_side() (which zeroes a column) would also silence the exit
        # signal for the kept side. Restrict only new ENTRIES via entry_side,
        # leaving both raw columns intact for the engine's exit check.
        return run_trend_backtest(
            signaled, commission_rate=COMMISSION_RATE, slippage_bp=SLIPPAGE_BP,
            atr_stop_multiplier=Decimal(str(kwargs.get('atr_stop_multiplier', ATR_STOP_MULTIPLIER))),
            entry_side=side)
    if strategy == 'momentum':
        signaled = momentum_signals(
            df, ema_period=kwargs.get('ema_period', 20),
            volume_period=kwargs.get('volume_period', 20),
            volume_multiplier=kwargs.get('volume_multiplier', 1.5),
            atr_period=kwargs.get('atr_period', 14))
        if side != 'both':
            signaled = filter_side(signaled, side, *SIDE_COLUMNS['momentum'])
        return run_momentum_backtest(
            signaled, commission_rate=COMMISSION_RATE, slippage_bp=SLIPPAGE_BP,
            stop_atr_multiplier=Decimal(str(kwargs.get('stop_atr_multiplier', MOMENTUM_STOP_ATR_MULTIPLIER))),
            target_atr_multiplier=Decimal(str(kwargs.get('target_atr_multiplier', MOMENTUM_TARGET_ATR_MULTIPLIER))),
            timeout_bars=kwargs.get('momentum_timeout_bars', MOMENTUM_TIMEOUT_BARS))
    raise ValueError(f'unknown strategy: {strategy}')


def aggregate_report(all_trades):
    def summarize(trades):
        n = len(trades)
        win_values = [t['net_pnl_pct'] for t in trades if t['net_pnl_pct'] > 0]
        loss_values = [t['net_pnl_pct'] for t in trades if t['net_pnl_pct'] <= 0]
        wins = len(win_values)
        net_sum = sum((t['net_pnl_pct'] for t in trades), Decimal('0'))
        avg_win = (sum(win_values, Decimal('0')) / len(win_values)) if win_values else None
        avg_loss = (sum(loss_values, Decimal('0')) / len(loss_values)) if loss_values else None
        return dict(
            trade_count=n, win_count=wins,
            win_rate=(wins / n if n else None),
            net_pnl_pct_sum=net_sum,
            net_pnl_pct_mean=(net_sum / n if n else None),
            avg_win_pct=avg_win,
            avg_loss_pct=avg_loss,
            payoff_ratio=(avg_win / abs(avg_loss) if avg_win is not None and avg_loss else None),
        )
    per_symbol = {symbol: summarize(trades) for symbol, trades in all_trades.items()}
    all_flat = [t for trades in all_trades.values() for t in trades]
    overall = summarize(all_flat)
    overall['by_side'] = {
        side: summarize([t for t in all_flat if t.get('side') == side])
        for side in ('long', 'short')
    }
    return dict(per_symbol=per_symbol, overall=overall)


def _json_default(value):
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f'not JSON serializable: {type(value)}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--symbols-file', required=True)
    parser.add_argument('--timeframe', default='15m')
    parser.add_argument('--start', required=True)
    parser.add_argument('--end', required=True)
    parser.add_argument('--parquet-root', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--strategy', choices=('mean_reversion', 'trend_following', 'momentum'), default='mean_reversion')
    parser.add_argument('--stop-buffer-pct', type=str, default=str(STOP_BUFFER_PCT))
    parser.add_argument('--require-both', dest='require_both', action='store_true', default=True)
    parser.add_argument('--no-require-both', dest='require_both', action='store_false')
    parser.add_argument('--require-ranging', dest='require_ranging', action='store_true', default=False)
    parser.add_argument('--regime-threshold', type=float, default=2.0)
    parser.add_argument('--fast-period', type=int, default=10)
    parser.add_argument('--slow-period', type=int, default=50)
    parser.add_argument('--atr-period', type=int, default=14)
    parser.add_argument('--atr-stop-multiplier', type=str, default=str(ATR_STOP_MULTIPLIER))
    parser.add_argument('--ema-period', type=int, default=20)
    parser.add_argument('--volume-period', type=int, default=20)
    parser.add_argument('--volume-multiplier', type=float, default=1.5)
    parser.add_argument('--stop-atr-multiplier', type=str, default=str(MOMENTUM_STOP_ATR_MULTIPLIER))
    parser.add_argument('--target-atr-multiplier', type=str, default=str(MOMENTUM_TARGET_ATR_MULTIPLIER))
    parser.add_argument('--momentum-timeout-bars', type=int, default=MOMENTUM_TIMEOUT_BARS)
    parser.add_argument('--side', choices=('both', 'long', 'short'), default='both')
    args = parser.parse_args()

    symbols = [line.strip() for line in Path(args.symbols_file).read_text().splitlines() if line.strip()]
    all_trades = {}
    for symbol in symbols:
        df = load_klines(symbol, args.timeframe, args.start, args.end, args.parquet_root)
        if df.empty:
            all_trades[symbol] = []
            continue
        all_trades[symbol] = run_strategy(
            df, args.strategy, stop_buffer_pct=args.stop_buffer_pct, require_both=args.require_both,
            require_ranging=args.require_ranging, regime_threshold=args.regime_threshold,
            fast_period=args.fast_period, slow_period=args.slow_period, atr_period=args.atr_period,
            atr_stop_multiplier=args.atr_stop_multiplier, ema_period=args.ema_period,
            volume_period=args.volume_period, volume_multiplier=args.volume_multiplier,
            stop_atr_multiplier=args.stop_atr_multiplier, target_atr_multiplier=args.target_atr_multiplier,
            momentum_timeout_bars=args.momentum_timeout_bars, side=args.side)

    report = aggregate_report(all_trades)
    report['meta'] = dict(timeframe=args.timeframe, start=args.start, end=args.end,
                           symbol_count=len(symbols), strategy=args.strategy, side=args.side)
    if args.strategy == 'mean_reversion':
        report['meta'].update(stop_buffer_pct=args.stop_buffer_pct, require_both=args.require_both,
                               require_ranging=args.require_ranging, regime_threshold=args.regime_threshold)
    elif args.strategy == 'trend_following':
        report['meta'].update(fast_period=args.fast_period, slow_period=args.slow_period,
                               atr_period=args.atr_period, atr_stop_multiplier=args.atr_stop_multiplier)
    else:
        report['meta'].update(ema_period=args.ema_period, volume_period=args.volume_period,
                               volume_multiplier=args.volume_multiplier, atr_period=args.atr_period,
                               stop_atr_multiplier=args.stop_atr_multiplier,
                               target_atr_multiplier=args.target_atr_multiplier,
                               momentum_timeout_bars=args.momentum_timeout_bars)
    Path(args.out).write_text(json.dumps(report, indent=2, default=_json_default))
    print(f"wrote {args.out}: overall trade_count={report['overall']['trade_count']} "
          f"win_rate={report['overall']['win_rate']}")


if __name__ == '__main__':
    main()
