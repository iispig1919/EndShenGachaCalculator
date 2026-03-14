"""
抽卡模拟器 —— 纯文字输出版
用法: python simulate.py [垫抽数] [-n 次数] [--pool 卡池] [--guaranteed]
"""
import argparse
import sys
import time

import numpy as np

from core import run_simulation, POOL_CONFIGS


def print_results(stats: dict) -> None:
    cfg      = stats['cfg']
    n        = stats['num_simulations']
    pity     = stats['initial_pity']
    pulls    = stats['pulls']
    max_pull = stats['max_pull']
    spark    = cfg['spark']

    counts  = np.bincount(pulls, minlength=max_pull + 1)
    cum_pct = np.cumsum(counts) / n * 100

    print(f"\n{'='*56}")
    print(f"  {cfg['display_name']}  |  次数: {n:,}  |  初始垫抽: {pity}")
    if stats['initial_guaranteed']:
        print(f"  ⚑ 翻转保证已激活（上次6星已歪）")
    print(f"{'='*56}")
    print(f"  期望抽数 (均值)    : {stats['mean_pulls']:.2f}")
    print(f"  中位数抽数         : {stats['median_pulls']:.0f}")
    print(f"  标准差 (风险指标)  : {stats['stdev_pulls']:.2f}")
    print(f"  平均获得6星数      : {stats['mean_stars']:.2f}")
    if cfg['limited_spook_rate'] > 0:
        print(f"  平均歪往期限定次数 : {stats['mean_limited']:.2f}")

    print(f"\n  {'─'*44}")
    print(f"  抽数分位分布:")
    for p, v in stats['percentiles'].items():
        bar = '█' * int(p / 5)
        print(f"    {p:>3}% 的玩家在 {v:>4} 抽内出货  {bar}")

    if spark > 0:
        print(f"\n  大保底（{spark}抽）触发概率: {stats['spark_rate']*100:.2f}%")

    # ── 各6★出货时机 ────────────────────────────────────────
    timing_stats = stats.get('timing_stats', {})
    if timing_stats:
        print(f"\n  {'─'*44}")
        print(f"  各6★出货时机（均值 / 常见区间 / 宽区间）:")
        for pos, ts in timing_stats.items():
            print(f"  第{pos}个6★  "
                  f"均值 {ts['mean']:>5.1f}抽  "
                  f"常见区间 {ts['p25']:>3.0f}-{ts['p75']:>3.0f}抽  "
                  f"(10%-90%: {ts['p10']:>3.0f}-{ts['p90']:>3.0f}抽)")

    # ── 关键区段分布表 ───────────────────────────────────────
    soft_start = cfg['soft_pity_start']
    hard_pity  = cfg['hard_pity']
    ranges_to_show = (
        set(range(1, 11))
        | set(range(soft_start - 1, hard_pity + 2))
        | set(range(max(max_pull - 5, 1), max_pull + 1))
    )

    print(f"\n  {'─'*44}")
    print(f"  详细分布（关键区段）:")
    print(f"  {'抽数':>4}  {'人数':>8}  {'单抽占比':>8}  {'累计占比':>8}")

    last = 0
    for i in range(1, max_pull + 1):
        show = (i in ranges_to_show) or (counts[i] > n * 0.02)
        if show:
            if i > last + 1 and last != 0:
                print(f"  {'...':>4}")
            print(f"  {i:>4}  {counts[i]:>8,}  {counts[i]/n*100:>7.2f}%  {cum_pct[i]:>7.2f}%")
            last = i


def main() -> None:
    pool_choices = list(POOL_CONFIGS.keys())

    parser = argparse.ArgumentParser(
        description='游戏抽卡概率模拟器（纯文字输出）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            '示例:\n'
            '  python simulate.py 30\n'
            '  python simulate.py 0 -n 200000 --pool arknights\n'
            '  python simulate.py 0 --pool arknights_limited --guaranteed\n'
        ),
    )
    parser.add_argument(
        'pity', nargs='?', type=int, default=None,
        help='上一个6星后已垫的抽数（默认交互输入）',
    )
    parser.add_argument(
        '-n', '--simulations', type=int, default=100_000, metavar='N',
        help='蒙特卡洛模拟次数（默认: 100000）',
    )
    parser.add_argument(
        '--pool', choices=pool_choices, default='default',
        help=f'卡池选择（默认: default）  可选: {pool_choices}',
    )
    parser.add_argument(
        '--guaranteed', action='store_true',
        help='翻转保证已激活（上次6星歪了），仅对 arknights_limited 有效',
    )
    args = parser.parse_args()

    cfg      = POOL_CONFIGS[args.pool]
    max_pity = cfg['hard_pity'] - 1

    pity = args.pity
    if pity is None:
        try:
            raw  = input(f"请输入已垫抽数 (0–{max_pity}，默认为0): ").strip()
            pity = int(raw) if raw else 0
        except (ValueError, EOFError):
            print("输入无效，使用默认值 0")
            pity = 0

    if not (0 <= pity <= max_pity):
        print(f"错误: 垫抽数应在 0 到 {max_pity} 之间，当前输入: {pity}", file=sys.stderr)
        sys.exit(1)

    print(f"卡池: {cfg['display_name']}  |  模拟次数: {args.simulations:,}")
    t0    = time.perf_counter()
    stats = run_simulation(pity, args.simulations, args.pool, args.guaranteed)
    elapsed = time.perf_counter() - t0
    print(f"模拟完成，耗时 {elapsed:.2f}s")

    print_results(stats)


if __name__ == '__main__':
    main()
