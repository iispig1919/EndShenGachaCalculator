"""
抽卡模拟核心模块
包含卡池配置、通用模拟函数和批量统计函数。
"""
import os
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np

# ── 卡池配置表 ─────────────────────────────────────────────
POOL_CONFIGS: dict[str, dict] = {

    # ── 终末地 ──────────────────────────────────────────────
    # 规则：0.8% 基础；第65抽软保底 +5%/抽；第80抽硬保底；50%UP
    # 大保底：120抽内未出UP则保证，此大保底一生只用一次（spark_one_time=True）
    # 礼物副本：每累计240抽赠送一个副本，不重置保底（bonus_copy_interval=240）
    # 第30抽赠额外10连（不计入保底）
    'default': {
        'display_name':        '终末地',
        'top_rarity_label':    '6★',
        'base_prob':           0.008,
        'soft_pity_start':     65,
        'soft_pity_increment': 0.05,
        'hard_pity':           80,
        'up_rate':             0.5,
        'up_rate_by_counter':  None,    # None = 使用 up_rate + guarantee_threshold 机制
        'has_guarantee':       False,
        'guarantee_threshold': 0,
        'limited_spook_rate':  2 / 7,
        'spark':               120,
        'spark_one_time':      True,    # 大保底仅能触发一次（后续副本无保底）
        'bonus_copy_interval': 240,     # 每满240总抽赠一个副本（不重置保底）
        'bonus_trigger':       30,      # 第30抽赠额外10连（不计入保底）
        'bonus_count':         10,
        'max_copies':          6,       # 满命 = 6 个角色
    },

    # ── 原神：角色活动祈愿（UP 池）────────────────────────────
    # 6.0起引入"捕获明光"：失败计数器三档
    #   Counter 0 → 50%；Counter 1 → 66.7%；Counter 2 → 100%
    # 最多歪2次，第3次保证（guarantee_threshold=2）
    'genshin': {
        'display_name':        '原神 角色活动祈愿（UP池）',
        'top_rarity_label':    '5★',
        'base_prob':           0.006,
        'soft_pity_start':     74,
        'soft_pity_increment': 0.06,
        'hard_pity':           90,
        'up_rate':             0.5,
        'up_rate_by_counter':  [0.5, 2 / 3, 1.0],  # 捕获明光三档概率
        'has_guarantee':       True,
        'guarantee_threshold': 2,       # 歪2次 → 第3次必得（同 up_rate_by_counter[-1]=1.0）
        'limited_spook_rate':  0.0,
        'spark':               0,       # 无天井；最多 3×90=270 抽内必得
        'spark_one_time':      False,
        'bonus_copy_interval': 0,
        'bonus_trigger':       0,
        'bonus_count':         0,
        'max_copies':          7,       # C0–C6 满命座 = 7 个角色
    },

    # ── 原神：神铸赋形（武器池）────────────────────────────────
    # 5★ 0.7%；第63抽软保底；第80抽硬保底
    # 命定值：目标武器 37.5%（2件UP各37.5%，25%常驻）
    # 歪2次 → 第3次必得目标武器（guarantee_threshold=2）
    'genshin_weapon': {
        'display_name':        '原神 神铸赋形（武器池）',
        'top_rarity_label':    '5★',
        'base_prob':           0.007,
        'soft_pity_start':     63,
        'soft_pity_increment': 0.06,
        'hard_pity':           80,
        'up_rate':             0.375,
        'up_rate_by_counter':  None,
        'has_guarantee':       True,
        'guarantee_threshold': 2,
        'limited_spook_rate':  0.0,
        'spark':               0,
        'spark_one_time':      False,
        'bonus_copy_interval': 0,
        'bonus_trigger':       0,
        'bonus_count':         0,
        'max_copies':          1,       # 武器无命座概念，通常只抽1把
    },

    # ── 鸣潮：角色深潜频段（UP 池）──────────────────────────────
    # 5★ 0.8%；第67抽软保底 +7.63%/抽；第80抽硬保底；50/50+歪1次保证
    'wuwa': {
        'display_name':        '鸣潮 角色深潜频段（UP池）',
        'top_rarity_label':    '5★',
        'base_prob':           0.008,
        'soft_pity_start':     67,
        'soft_pity_increment': 0.0763,
        'hard_pity':           80,
        'up_rate':             0.5,
        'up_rate_by_counter':  None,
        'has_guarantee':       True,
        'guarantee_threshold': 1,
        'limited_spook_rate':  0.0,
        'spark':               0,
        'spark_one_time':      False,
        'bonus_copy_interval': 0,
        'bonus_trigger':       0,
        'bonus_count':         0,
        'max_copies':          7,       # S0–S6 满谐振 = 7 个角色
    },

    # ── 鸣潮：武器深潜频段（UP 武器池）─────────────────────────
    'wuwa_weapon': {
        'display_name':        '鸣潮 武器深潜频段（UP武器池）',
        'top_rarity_label':    '5★',
        'base_prob':           0.008,
        'soft_pity_start':     67,
        'soft_pity_increment': 0.0763,
        'hard_pity':           80,
        'up_rate':             0.5,
        'up_rate_by_counter':  None,
        'has_guarantee':       True,
        'guarantee_threshold': 1,
        'limited_spook_rate':  0.0,
        'spark':               0,
        'spark_one_time':      False,
        'bonus_copy_interval': 0,
        'bonus_trigger':       0,
        'bonus_count':         0,
        'max_copies':          1,
    },
}

# 向后兼容：保留旧常量（使用默认卡池的值）
_DEF               = POOL_CONFIGS['default']
BASE_PROB          = _DEF['base_prob']
SOFT_PITY_START    = _DEF['soft_pity_start']
HARD_PITY          = _DEF['hard_pity']
SPARK              = _DEF['spark']
BONUS_PULL_TRIGGER = _DEF['bonus_trigger']
BONUS_PULL_COUNT   = _DEF['bonus_count']
UP_RATE            = _DEF['up_rate']
LIMITED_SPOOK_RATE = _DEF['limited_spook_rate']


class _RandPool:
    """预批量生成随机数，减少 Python 调用开销。"""
    _CHUNK = 8192

    def __init__(self, rng: np.random.Generator):
        self._rng = rng
        self._buf = rng.random(self._CHUNK)
        self._i   = 0

    def rand(self) -> float:
        if self._i >= self._CHUNK:
            self._buf = self._rng.random(self._CHUNK)
            self._i   = 0
        v = float(self._buf[self._i])
        self._i += 1
        return v


def simulate_copies(
    initial_pity: int,
    num_copies: int,
    pool: _RandPool,
    cfg: dict,
    initial_fate: int = 0,
) -> tuple[int, int, list]:
    """
    在单次卡池会话中模拟获取 num_copies 个目标角色/武器。

    参数:
        initial_pity:  继承的保底计数（上次出金后已累积抽数）
        num_copies:    目标副本数（1=首次，7=满命/满谐）
        pool:          随机数池
        cfg:           卡池配置字典
        initial_fate:  初始失败计数器值
                       0=未歪，1=歪过一次，2+=已大保底（视卡池最大值而定）

    返回:
        (banner_total_pulls, total_stars, copy_timeline, star_timeline)
        copy_timeline[i] = 第 i+1 个副本出现时的累计总抽数
        star_timeline[i] = 第 i+1 个高稀有度（无论是否为UP）出现时的累计总抽数
    """
    base_prob     = cfg['base_prob']
    soft_start    = cfg['soft_pity_start']
    soft_inc      = cfg['soft_pity_increment']
    hard_pity     = cfg['hard_pity']
    spark         = cfg['spark']
    spark_once    = cfg.get('spark_one_time', False)
    up_rate_list  = cfg.get('up_rate_by_counter', None)
    up_rate       = cfg['up_rate']
    has_guarantee = cfg['has_guarantee']
    gua_threshold = cfg.get('guarantee_threshold', 1 if has_guarantee else 0)
    b_copy_intv   = cfg.get('bonus_copy_interval', 0)
    b_trigger     = cfg['bonus_trigger']
    b_count       = cfg['bonus_count']
    spook_rate    = cfg['limited_spook_rate']

    pity_counter     = initial_pity
    banner_pulls     = 0       # 本次会话总抽数
    copy_pulls       = initial_pity  # 当前副本内抽数（用于 spark 计数，继承初始垫抽）
    total_stars      = 0
    copies_got       = 0
    fate_counter     = initial_fate
    spark_used       = False
    spark_fires      = 0       # 本次会话 spark 触发次数
    bonus_triggered  = False   # bonus_trigger 每次 banner 只生效一次
    copy_timeline: list[int] = []
    star_timeline: list[int] = []   # 所有出金（含歪）的时机，用于单抽模式的统计
    next_bonus    = b_copy_intv if b_copy_intv > 0 else 0

    def _up_rate_now() -> float:
        """根据当前失败计数返回实际 UP 概率。"""
        if up_rate_list:
            return up_rate_list[min(fate_counter, len(up_rate_list) - 1)]
        if has_guarantee and fate_counter >= gua_threshold:
            return 1.0
        return up_rate

    def _record_copy():
        nonlocal copies_got, copy_pulls, fate_counter
        copies_got  += 1
        copy_pulls   = 0
        fate_counter = 0
        copy_timeline.append(banner_pulls)

    while copies_got < num_copies:
        banner_pulls += 1
        pity_counter += 1
        copy_pulls   += 1

        # ── 礼物副本（每 bonus_copy_interval 总抽赠一个，不重置保底）────
        if b_copy_intv > 0 and banner_pulls >= next_bonus:
            next_bonus += b_copy_intv
            copies_got += 1
            fate_counter = 0
            copy_pulls   = 0   # Bug 3 fix: 获得副本时重置 spark 计数器
            copy_timeline.append(banner_pulls)
            if copies_got >= num_copies:
                break
            continue

        # ── 大保底 Spark（spark_once=True 则仅一生可用一次）─────────────
        if spark > 0 and copy_pulls == spark and (not spark_once or not spark_used):
            total_stars  += 1
            star_timeline.append(banner_pulls)
            pity_counter  = 0
            spark_used    = True
            spark_fires  += 1
            _record_copy()
            if copies_got >= num_copies:
                break
            continue

        # ── 第 b_trigger 抽赠额外连抽（终末地第30抽赠10连，每次 banner 仅触发一次）──
        if b_trigger > 0 and copy_pulls == b_trigger and not bonus_triggered:
            bonus_triggered = True
            for _ in range(b_count):
                if pool.rand() < base_prob:
                    total_stars += 1
                    star_timeline.append(banner_pulls)
                    if pool.rand() < _up_rate_now():
                        _record_copy()
                    else:
                        if has_guarantee:
                            fate_counter += 1
                        if spook_rate > 0 and pool.rand() < spook_rate:
                            pass  # spook 计数（当前不单独统计）
                    break  # 额外连抽仅计第一个出金

            if copies_got >= num_copies:
                break

        # ── 概率计算 ──────────────────────────────────────────────────
        if pity_counter < soft_start:
            prob = base_prob
        elif pity_counter < hard_pity:
            prob = min(base_prob + (pity_counter - soft_start + 1) * soft_inc, 1.0)
        else:
            prob = 1.0

        # ── 抽卡判定 ──────────────────────────────────────────────────
        if pool.rand() < prob:
            total_stars  += 1
            star_timeline.append(banner_pulls)
            pity_counter  = 0

            if up_rate <= 0:
                _record_copy()
            elif pool.rand() < _up_rate_now():
                _record_copy()
            else:
                if has_guarantee:
                    fate_counter += 1
                if spook_rate > 0 and pool.rand() < spook_rate:
                    pass

    return banner_pulls, total_stars, copy_timeline, star_timeline, spark_fires


def simulate_one(
    initial_pity: int,
    pool: _RandPool,
    cfg: dict,
    initial_guaranteed: bool = False,
) -> tuple[int, int, int, list]:
    """向后兼容包装：模拟获取 1 个副本。"""
    gua_threshold = cfg.get('guarantee_threshold', 1 if cfg['has_guarantee'] else 0)
    initial_fate  = gua_threshold if (cfg['has_guarantee'] and initial_guaranteed) else 0

    total_pulls, total_stars, copy_timeline, star_timeline, _ = simulate_copies(
        initial_pity, 1, pool, cfg, initial_fate,
    )
    return total_pulls, total_stars, 0, star_timeline


def _simulation_worker(args: tuple) -> tuple:
    """多进程 worker：运行一批模拟并返回聚合结果。必须定义在模块顶层以支持 pickle。"""
    chunk_size, pool_name, initial_pity, num_copies, initial_fate = args
    cfg = POOL_CONFIGS[pool_name]
    rp  = _RandPool(np.random.default_rng())   # 每个进程独立 RNG，互不干扰

    pulls       = np.empty(chunk_size, dtype=np.int32)
    stars       = np.empty(chunk_size, dtype=np.int32)
    timing: dict[int, list] = defaultdict(list)
    spark_fires = 0

    for i in range(chunk_size):
        p, s, copy_tl, star_tl, sf = simulate_copies(
            initial_pity, num_copies, rp, cfg, initial_fate,
        )
        pulls[i]     = p
        stars[i]     = s
        spark_fires += sf
        timeline = star_tl if num_copies == 1 else copy_tl
        for idx, t in enumerate(timeline):
            timing[idx + 1].append(t)

    return pulls, stars, dict(timing), spark_fires


# 低于此阈值时进程启动开销大于收益，直接单线程跑
_MP_THRESHOLD = 20_000


def run_simulation(
    initial_pity: int,
    num_simulations: int = 100_000,
    pool_name: str = 'default',
    initial_guaranteed: bool = False,
    num_copies: int = 1,
    initial_fate: int | None = None,
) -> dict:
    """
    运行 num_simulations 次蒙特卡洛模拟，返回完整统计数据字典。

    参数:
        initial_pity:       继承的保底计数
        num_simulations:    模拟次数
        pool_name:          卡池名称（POOL_CONFIGS 中的键）
        initial_guaranteed: 旧接口兼容：True = 已激活大保底（fate=threshold）
        num_copies:         目标副本数（1–7）
        initial_fate:       初始失败计数器（None 则由 initial_guaranteed 推导）

    返回字段（核心）:
        cfg               卡池配置字典
        num_copies        本次模拟目标副本数
        pulls             每次模拟所需总抽数 (numpy int32)
        stars             每次模拟获得的高稀有度总数
        mean_pulls / median_pulls / stdev_pulls
        mean_stars
        percentiles       {10: val, 25: val, ..., 99: val}
        spark_count / spark_rate
        timing_stats      {1: {mean,p10,p25,p75,p90}, 2: ...}  各副本到手时机
        max_pull          图表 X 轴上限
    """
    cfg = POOL_CONFIGS[pool_name]

    # 推导初始失败计数器
    if initial_fate is None:
        gua_threshold = cfg.get('guarantee_threshold', 1 if cfg['has_guarantee'] else 0)
        initial_fate  = gua_threshold if (cfg['has_guarantee'] and initial_guaranteed) else 0

    copy_timing: dict[int, list] = defaultdict(list)
    n_workers = min(os.cpu_count() or 1, 8)
    use_mp    = num_simulations >= _MP_THRESHOLD and n_workers > 1

    if use_mp:
        base   = num_simulations // n_workers
        chunks = [base] * n_workers
        chunks[-1] += num_simulations - base * n_workers   # 余数补到最后一块
        args_list = [
            (c, pool_name, initial_pity, num_copies, initial_fate)
            for c in chunks
        ]
        with ProcessPoolExecutor(max_workers=n_workers) as executor:
            worker_results = list(executor.map(_simulation_worker, args_list))

        pulls             = np.concatenate([r[0] for r in worker_results])
        stars             = np.concatenate([r[1] for r in worker_results])
        total_spark_fires = sum(r[3] for r in worker_results)
        for r in worker_results:
            for idx, times in r[2].items():
                copy_timing[idx].extend(times)
    else:
        rp    = _RandPool(np.random.default_rng())
        pulls = np.empty(num_simulations, dtype=np.int32)
        stars = np.empty(num_simulations, dtype=np.int32)
        total_spark_fires = 0
        for i in range(num_simulations):
            p, s, copy_tl, star_tl, sf = simulate_copies(
                initial_pity, num_copies, rp, cfg, initial_fate,
            )
            pulls[i]      = p
            stars[i]      = s
            total_spark_fires += sf
            timeline = star_tl if num_copies == 1 else copy_tl
            for idx, t in enumerate(timeline):
                copy_timing[idx + 1].append(t)

    pct_levels  = [10, 25, 50, 75, 90, 95, 99]
    percentiles = {p: int(np.percentile(pulls, p)) for p in pct_levels}

    spark       = cfg['spark']
    spark_count = total_spark_fires if spark > 0 else 0

    timing_stats: dict[int, dict] = {}
    for n in sorted(copy_timing.keys()):
        arr = np.array(copy_timing[n], dtype=np.int32)
        if len(arr) < num_simulations * 0.01:
            break
        timing_stats[n] = {
            'count':  len(arr),
            'mean':   float(np.mean(arr)),
            'median': float(np.median(arr)),
            'p10':    float(np.percentile(arr, 10)),
            'p25':    float(np.percentile(arr, 25)),
            'p75':    float(np.percentile(arr, 75)),
            'p90':    float(np.percentile(arr, 90)),
        }

    max_pull = (spark if spark > 0 and num_copies == 1 else int(np.max(pulls)))

    return {
        'cfg':                cfg,
        'num_simulations':    num_simulations,
        'num_copies':         num_copies,
        'initial_pity':       initial_pity,
        'initial_guaranteed': initial_guaranteed,
        'pulls':              pulls,
        'stars':              stars,
        'limited':            np.zeros(num_simulations, dtype=np.int32),
        'mean_pulls':         float(np.mean(pulls)),
        'median_pulls':       float(np.median(pulls)),
        'stdev_pulls':        float(np.std(pulls, ddof=1)),
        'mean_stars':         float(np.mean(stars)),
        'mean_limited':       0.0,
        'percentiles':        percentiles,
        'spark_count':        spark_count,
        'spark_rate':         spark_count / num_simulations,
        'timing_stats':       timing_stats,
        'max_pull':           max_pull,
    }
