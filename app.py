"""
抽卡概率计算器 —— Streamlit 前端
运行方式: streamlit run app.py
"""
import platform
import time

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import streamlit as st

from core import run_simulation, POOL_CONFIGS

# ── 中文字体 ────────────────────────────────────────────────
_OS = platform.system()
if _OS == 'Darwin':
    plt.rcParams['font.sans-serif'] = ['PingFang HK', 'PingFang SC', 'Arial Unicode MS', 'Heiti TC']
elif _OS == 'Windows':
    plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']
else:
    plt.rcParams['font.sans-serif'] = ['WenQuanYi Micro Hei', 'Droid Sans Fallback', 'Noto Sans CJK SC']
plt.rcParams['axes.unicode_minus'] = False

# ── 页面配置 ────────────────────────────────────────────────
st.set_page_config(
    page_title='抽卡概率计算器',
    page_icon='🎰',
    layout='wide',
    initial_sidebar_state='expanded',
)

st.markdown("""
<style>
    .metric-card { background: #f8f9fa; border-radius: 8px; padding: 12px 16px; text-align: center; }
    .stMetric label { font-size: 0.85rem !important; }
    div[data-testid="stSidebar"] { min-width: 280px; }
</style>
""", unsafe_allow_html=True)

# ── 卡池选项映射 ────────────────────────────────────────────
POOL_LABELS = {
    '终末地':                       'default',
    '原神 角色活动祈愿（UP池）':     'genshin',
    '原神 神铸赋形（武器池）':       'genshin_weapon',
    '鸣潮 角色深潜频段（UP池）':     'wuwa',
    '鸣潮 武器深潜频段（UP武器池）': 'wuwa_weapon',
}

# ── 侧栏 ────────────────────────────────────────────────────
with st.sidebar:
    st.title('🎰 抽卡概率计算器')
    st.divider()

    pool_label = st.selectbox('选择卡池', list(POOL_LABELS.keys()), index=0)
    pool_name  = POOL_LABELS[pool_label]
    cfg        = POOL_CONFIGS[pool_name]

    max_pity = cfg['hard_pity'] - 1
    st.caption(f'保底范围：0 – {max_pity} 抽')

    initial_pity = st.number_input(
        '当前已垫抽数',
        min_value=0, max_value=max_pity, value=0, step=1,
        help=f'距离上一个6星已经抽了多少抽（0 到 {max_pity}）',
    )

    # ── 目标副本数 ───────────────────────────────────────────
    _max_c = cfg.get('max_copies', 7)
    num_copies = st.number_input(
        '目标副本数（命座/谐振）',
        min_value=1, max_value=_max_c, value=1, step=1,
        help=f'1 = 仅获得角色；每+1 = 多1命座/谐振；满命/谐 = {_max_c}',
    )

    # ── 初始失败计数器 ────────────────────────────────────────
    initial_guaranteed = False
    initial_fate       = 0
    if cfg['has_guarantee']:
        rl        = cfg['top_rarity_label']
        threshold = cfg.get('guarantee_threshold', 1)
        if threshold >= 2:
            # 原神：捕获明光三档 / 武器命定值
            fate_opts  = list(range(threshold + 1))
            fate_descs = []
            for _f in fate_opts:
                up_list = cfg.get('up_rate_by_counter')
                if up_list:
                    _r = up_list[min(_f, len(up_list) - 1)]
                    fate_descs.append(
                        f'{_f} 次 → 下个{rl}概率 {_r*100:.1f}%'
                        if _r < 1.0 else f'{_f} 次 → 下个{rl}必得（大保底）'
                    )
                else:
                    fate_descs.append(
                        f'{_f} 次 → 大保底激活' if _f >= threshold else f'{_f} 次'
                    )
            initial_fate = st.selectbox(
                '当前失败计数（已歪次数）',
                options=fate_opts,
                format_func=lambda f: fate_descs[f],
                index=0,
                help='上次抽卡会话中没中UP角色/武器的次数',
            )
            initial_guaranteed = (initial_fate >= threshold)
        else:
            initial_guaranteed = st.checkbox(
                f'已激活大保底（上次{rl}已歪）',
                value=False,
                help=f'勾选表示上次抽到的{rl}不是目标，下个{rl}将100%为目标',
            )
            initial_fate = 1 if initial_guaranteed else 0

    st.divider()
    num_simulations = st.select_slider(
        '模拟次数',
        options=[10_000, 50_000, 100_000, 200_000],
        value=100_000,
        format_func=lambda x: f'{x:,} 次',
    )

    run_btn = st.button('🚀  开始模拟', type='primary', use_container_width=True)

    st.divider()
    st.markdown('**当前卡池规则**')
    rl       = cfg['top_rarity_label']
    sp_text  = (
        f'{cfg["spark"]} 抽（仅一次）' if cfg.get('spark_one_time') and cfg['spark'] > 0
        else f'{cfg["spark"]} 抽' if cfg['spark'] > 0
        else '无'
    )
    bon_text    = f'第 {cfg["bonus_trigger"]} 抽触发 {cfg["bonus_count"]} 连' if cfg['bonus_trigger'] > 0 else '无'
    bci         = cfg.get('bonus_copy_interval', 0)
    bci_text    = f'每满 {bci} 总抽赠 1 副本' if bci > 0 else '无'
    up_list     = cfg.get('up_rate_by_counter')
    if up_list:
        gua_text = '捕获明光：' + ' → '.join(f'{r*100:.1f}%' for r in up_list)
    elif cfg['has_guarantee']:
        gua_text = f'歪{cfg.get("guarantee_threshold",1)}次 → 下个必得'
    else:
        gua_text = '无'
    st.markdown(f"""
| 参数 | 值 |
|---|---|
| 基础{rl}概率 | {cfg['base_prob']*100:.1f}% |
| 软保底起始 | 第 {cfg['soft_pity_start']} 抽 |
| 软保底递增 | +{cfg['soft_pity_increment']*100:.1f}%/抽 |
| 硬保底 | 第 {cfg['hard_pity']} 抽 |
| UP概率 | {cfg['up_rate']*100:.1f}% |
| 翻转保证 | {gua_text} |
| 大保底(Spark) | {sp_text} |
| 礼物副本 | {bci_text} |
| 额外连抽 | {bon_text} |
""")

# ── 主区域 ──────────────────────────────────────────────────
st.title(f'🎰 {cfg["display_name"]}  抽卡概率模拟')

# 触发模拟
if run_btn:
    with st.spinner(f'正在进行 {num_simulations:,} 次模拟，请稍候…'):
        t0    = time.perf_counter()
        stats = run_simulation(
            initial_pity, num_simulations, pool_name,
            initial_guaranteed,
            num_copies=num_copies,
            initial_fate=initial_fate,
        )
        elapsed = time.perf_counter() - t0
    st.session_state['stats']   = stats
    st.session_state['elapsed'] = elapsed

# 显示结果
if 'stats' in st.session_state:
    stats   = st.session_state['stats']
    elapsed = st.session_state.get('elapsed', 0)

    _nc  = stats.get('num_copies', 1)
    _rl  = stats['cfg']['top_rarity_label']
    _copy_word = '副本' if _nc == 1 else f'{_nc} 副本（命座/谐振）'
    st.success(
        f'模拟完成，耗时 {elapsed:.2f} 秒 | 卡池：{stats["cfg"]["display_name"]} | '
        f'目标：{_copy_word}'
    )

    # ── 核心指标 ─────────────────────────────────────────────
    st.subheader('📊 核心统计')
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric('均值抽数',        f'{stats["mean_pulls"]:.1f}')
    c2.metric('中位数抽数',      f'{stats["median_pulls"]:.0f}')
    c3.metric('标准差',          f'{stats["stdev_pulls"]:.1f}')
    c4.metric(f'平均{_rl}数',   f'{stats["mean_stars"]:.2f}')
    if stats['cfg']['spark'] > 0 and _nc == 1:
        c5.metric('大保底触发率', f'{stats["spark_rate"]*100:.1f}%')
    else:
        c5.metric('大保底触发率', 'N/A')

    # ── 数据表格 ─────────────────────────────────────────────
    st.subheader('📋 详细数据')
    col_t1, col_t2 = st.columns(2)

    with col_t1:
        _cap = f'分位数分布（X% 的玩家在 N 抽内获得全部 {_nc} 个副本）'
        st.caption(_cap)
        df_pct = pd.DataFrame({
            '百分位': [f'{p}%' for p in stats['percentiles']],
            '所需抽数上限': [f'{v} 抽' for v in stats['percentiles'].values()],
        })
        st.dataframe(df_pct, hide_index=True, use_container_width=True)

    with col_t2:
        timing = stats['timing_stats']
        if timing:
            _t_cap = '各副本到手时机' if _nc > 1 else f'{_rl}出货时机'
            st.caption(f'{_t_cap}（均值 / 常见区间 / 宽区间）')
            _copy_col = '副本序号' if _nc > 1 else f'{_rl}序号'
            df_timing = pd.DataFrame([
                {
                    _copy_col:         f'第 {n} 个',
                    '均值':             f'{ts["mean"]:.0f} 抽',
                    '常见区间 25-75%':  f'{ts["p25"]:.0f} – {ts["p75"]:.0f} 抽',
                    '宽区间 10-90%':    f'{ts["p10"]:.0f} – {ts["p90"]:.0f} 抽',
                }
                for n, ts in timing.items()
            ])
            st.dataframe(df_timing, hide_index=True, use_container_width=True)

    # ── 图表 ─────────────────────────────────────────────────
    st.subheader('📉 图表分析')

    pulls    = stats['pulls']
    max_pull = stats['max_pull']
    n        = stats['num_simulations']
    counts   = np.bincount(pulls, minlength=max_pull + 1)
    cum_pct  = np.cumsum(counts) / n * 100
    x        = np.arange(1, max_pull + 1)

    fig_col1, fig_col2 = st.columns(2)

    # 频率分布直方图
    with fig_col1:
        fig1, ax1 = plt.subplots(figsize=(6, 4))
        ax1.bar(x, counts[1:], color='steelblue', alpha=0.75, width=1.0)
        ax1.axvline(stats['mean_pulls'],   color='red',       linestyle='--', linewidth=1.5,
                    label=f'均值: {stats["mean_pulls"]:.1f}')
        ax1.axvline(stats['median_pulls'], color='limegreen', linestyle='--', linewidth=1.5,
                    label=f'中位数: {stats["median_pulls"]:.0f}')
        ax1.set_title('抽数频率分布')
        ax1.set_xlabel('所需抽数')
        ax1.set_ylabel('模拟次数')
        ax1.set_xlim(0, max_pull + 2)
        ax1.legend(fontsize=9)
        ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f'{int(v):,}'))
        plt.tight_layout()
        st.pyplot(fig1)
        plt.close(fig1)

    # 累积概率曲线 CDF
    with fig_col2:
        fig2, ax2 = plt.subplots(figsize=(6, 4))
        ax2.plot(x, cum_pct[1:], color='darkorange', linewidth=2)
        ax2.set_title('累积出货概率 (CDF)')
        ax2.set_xlabel('所需抽数')
        ax2.set_ylabel('累积概率 (%)')
        ax2.set_xlim(0, max_pull + 2)
        ax2.set_ylim(0, 105)
        ax2.grid(True, linestyle='--', alpha=0.5)

        for p, v in stats['percentiles'].items():
            if p in (25, 50, 75, 90):
                ax2.plot(v, p, 'ro', markersize=5, zorder=5)
                offset_y = -8 if p > 75 else 5
                ax2.annotate(f'{p}%: {v}抽', xy=(v, p),
                             xytext=(v + 2, p + offset_y), fontsize=8,
                             arrowprops=dict(arrowstyle='->', color='black', lw=0.8))

        spark = stats['cfg']['spark']
        if spark > 0 and spark <= len(cum_pct):
            spark_pct_val = 100 - cum_pct[spark - 1]
            ax2.text(max_pull * 0.65, 8,
                     f'大保底 ({spark}抽)\n触发率: {spark_pct_val:.2f}%',
                     fontsize=8, bbox=dict(facecolor='tomato', alpha=0.15, boxstyle='round'))

        plt.tight_layout()
        st.pyplot(fig2)
        plt.close(fig2)

    # 各副本 / 各出货时机分布图
    timing = stats['timing_stats']
    if timing:
        _rl2   = stats['cfg']['top_rarity_label']
        _nc2   = stats.get('num_copies', 1)
        _item  = '副本' if _nc2 > 1 else _rl2
        st.subheader(f'⏱️ 各{_item}到手时机分布')
        bar_colors  = ['#4fc3f7', '#81c784', '#ffb74d', '#e57373', '#ce93d8', '#80cbc4', '#fff176']
        n_pos       = len(timing)
        fig_h       = max(3.0, n_pos * 1.4)

        fig3, ax3 = plt.subplots(figsize=(11, fig_h))

        for i, (n_star, ts) in enumerate(timing.items()):
            color = bar_colors[i % len(bar_colors)]
            y     = n_pos - 1 - i

            ax3.barh(y, ts['p90'] - ts['p10'], left=ts['p10'],
                     height=0.35, color=color, alpha=0.28)
            ax3.barh(y, ts['p75'] - ts['p25'], left=ts['p25'],
                     height=0.58, color=color, alpha=0.85)
            ax3.plot([ts['mean'], ts['mean']], [y - 0.38, y + 0.38],
                     color='white', linewidth=2.5, zorder=5)
            ax3.plot([ts['mean'], ts['mean']], [y - 0.38, y + 0.38],
                     color='#c62828', linewidth=1.5, zorder=6)
            ax3.text(min(ts['p90'] + 2, max_pull + 2), y,
                     f'  均值 {ts["mean"]:.0f}抽  |  常见 {ts["p25"]:.0f}–{ts["p75"]:.0f}抽',
                     va='center', fontsize=9)

        ax3.set_yticks(range(n_pos - 1, -1, -1))
        ax3.set_yticklabels([f'第 {n} 个{_item}' for n in timing], fontsize=10)
        ax3.set_xlabel('累计总抽数')
        ax3.set_title(f'各{_item}到手时机分布\n（深色 = 25%–75% 常见区间  |  浅色 = 10%–90%  |  竖线 = 均值）')
        ax3.set_xlim(0, max_pull + 55)
        ax3.set_ylim(-0.8, n_pos - 0.2)
        ax3.grid(True, axis='x', linestyle='--', alpha=0.4)

        # X 轴刻度：根据卡池动态设置
        if spark > 0:
            ticks = sorted(set([0, spark // 4, spark // 2, spark * 3 // 4, spark]))
            ax3.set_xticks(ticks)
            ax3.axvline(spark, color='tomato', linestyle=':', linewidth=1.2, alpha=0.7,
                        label=f'大保底 ({spark}抽)')
            ax3.legend(fontsize=9)
        else:
            ax3.set_xticks(
                list(range(0, cfg['hard_pity'] * 2 + 1, cfg['hard_pity'] // 2))
            )

        plt.tight_layout()
        st.pyplot(fig3)
        plt.close(fig3)

else:
    # 未模拟时显示欢迎界面
    st.info('👈 在左侧设置参数后点击「开始模拟」即可查看结果')

    st.subheader('📖 当前卡池规则')
    _w_rl   = cfg['top_rarity_label']
    _w_up_l = cfg.get('up_rate_by_counter')
    if _w_up_l:
        _w_gua = '捕获明光：' + ' → '.join(f'{r*100:.1f}%' for r in _w_up_l)
    elif cfg['has_guarantee']:
        _thr   = cfg.get('guarantee_threshold', 1)
        _w_gua = f'歪{_thr}次后必得（大保底）'
    else:
        _w_gua = '无'
    _w_sp  = (
        f'{cfg["spark"]} 抽必得UP（仅一次）' if cfg.get('spark_one_time') and cfg['spark'] > 0
        else f'{cfg["spark"]} 抽必得UP' if cfg['spark'] > 0
        else '无天井'
    )
    _w_bci = f'每满 {cfg["bonus_copy_interval"]} 总抽额外赠 1 副本' if cfg.get('bonus_copy_interval', 0) > 0 else ''
    _w_bon = f'第 {cfg["bonus_trigger"]} 抽赠送额外 {cfg["bonus_count"]} 连' if cfg['bonus_trigger'] > 0 else ''
    _extras = '\n'.join(f'- {t}' for t in [_w_bci, _w_bon] if t)
    st.markdown(f"""
**{cfg['display_name']}**
- 基础{_w_rl}概率：{cfg['base_prob']*100:.1f}%，软保底第 {cfg['soft_pity_start']} 抽起（+{cfg['soft_pity_increment']*100:.1f}%/抽），第 {cfg['hard_pity']} 抽必出{_w_rl}
- UP 概率：{cfg['up_rate']*100:.1f}%  |  翻转保证：{_w_gua}
- 大保底：{_w_sp}
{_extras}
""")
