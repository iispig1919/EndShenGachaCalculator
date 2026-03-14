"""
终末地 抽卡模拟器（展示实际角色卡片）
运行方式: streamlit run gacha.py --server.port 8504
"""
import base64
import json
import os
import random
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

POOL_FILE = 'data/pool.json'

# ── 稀有度样式 ───────────────────────────────────────────────
RARITY_STYLE = {
    6: {
        'bg':     'linear-gradient(145deg, #ffd700 0%, #e65c00 100%)',
        'color':  '#3d1f00',
        'border': '#ffd700',
        'glow':   '0 0 18px rgba(255,215,0,.55), 0 4px 14px rgba(0,0,0,.3)',
        'stars':  '★★★★★★',
    },
    5: {
        'bg':     'linear-gradient(145deg, #e040fb 0%, #6a1b9a 100%)',
        'color':  '#fff',
        'border': '#ce93d8',
        'glow':   '0 0 14px rgba(206,147,216,.4), 0 4px 14px rgba(0,0,0,.3)',
        'stars':  '★★★★★',
    },
    4: {
        'bg':     'linear-gradient(145deg, #42a5f5 0%, #1565c0 100%)',
        'color':  '#fff',
        'border': '#90caf9',
        'glow':   '0 4px 14px rgba(0,0,0,.25)',
        'stars':  '★★★★',
    },
}


# ── I/O helpers ─────────────────────────────────────────────

def load_pool() -> dict:
    try:
        with open(POOL_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {
            'banner_name': '终末地',
            'up_6star':    [],
            'pool_6star':  [],
            'pool_5star':  [],
            'pool_4star':  [],
        }


def img_html(path: str, size: int = 76) -> str:
    """Return <img> tag with base64-encoded image, or a star placeholder."""
    if path and os.path.exists(path):
        ext = Path(path).suffix.lower().lstrip('.')
        if ext == 'jpg':
            ext = 'jpeg'
        try:
            with open(path, 'rb') as f:
                b64 = base64.b64encode(f.read()).decode()
            return (
                f'<img src="data:image/{ext};base64,{b64}" '
                f'style="width:{size}px;height:{size}px;object-fit:cover;'
                f'border-radius:10px;display:block;margin:0 auto;">'
            )
        except Exception:
            pass
    star = {6: '✦', 5: '✦', 4: '✦'}.get(size, '✦')
    return (
        f'<div style="width:{size}px;height:{size}px;border-radius:10px;'
        f'background:rgba(255,255,255,.18);display:flex;align-items:center;'
        f'justify-content:center;font-size:{size // 2}px;margin:0 auto;">✦</div>'
    )


def cards_html(results: list) -> str:
    """Return a complete HTML document containing pull result cards."""
    inner = ''
    for r in results:
        n   = r.get('rarity', 4)
        st_ = RARITY_STYLE.get(n, RARITY_STYLE[4])
        up_badge = (
            '<div style="position:absolute;top:5px;right:5px;background:#e53935;'
            'color:#fff;border-radius:4px;padding:1px 7px;font-size:10px;'
            'font-weight:700;letter-spacing:.5px;line-height:18px;">UP!</div>'
            if r.get('is_up') else ''
        )
        inner += f"""
        <div style="
            background:{st_['bg']};
            border:2px solid {st_['border']};
            border-radius:14px;
            box-shadow:{st_['glow']};
            padding:12px 8px 10px;
            text-align:center;
            color:{st_['color']};
            min-width:100px;
            max-width:115px;
            position:relative;
            flex-shrink:0;
        ">
            {up_badge}
            {img_html(r.get('avatar', ''), 76)}
            <div style="font-weight:700;font-size:13px;margin-top:8px;
                        word-break:break-all;line-height:1.35;">
                {r.get('name', '???')}
            </div>
            <div style="font-size:11px;letter-spacing:2px;margin-top:4px;
                        opacity:.85;">
                {st_['stars']}
            </div>
        </div>"""

    return f"""<!DOCTYPE html>
<html><head><style>
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{
    background: transparent;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
                 "Microsoft YaHei", sans-serif;
}}
</style></head>
<body>
<div style="display:flex;flex-wrap:wrap;gap:12px;
            justify-content:center;padding:12px 4px;">
    {inner}
</div>
</body></html>"""


def render_cards(results: list) -> None:
    """Render pull cards using components.html (reliable cross-environment)."""
    n_rows = max(1, (len(results) + 4) // 5)   # 每行最多5张
    height = n_rows * 210 + 40
    components.html(cards_html(results), height=height, scrolling=False)


# ── Pull logic ───────────────────────────────────────────────

def calc_6star_prob(pity: int) -> float:
    if pity <= 64:
        return 0.008
    if pity < 80:
        return min(0.008 + (pity - 64) * 0.05, 1.0)
    return 1.0


def do_pulls(n: int, pity: int, pool: dict) -> tuple[list, int]:
    """Execute n pulls and return (results, new_pity)."""
    BASE_5 = 0.08
    results = []

    up_pool  = pool.get('up_6star',   [])
    std6     = pool.get('pool_6star', [])
    pool5    = pool.get('pool_5star', [])
    pool4    = pool.get('pool_4star', [])

    # Fallback placeholders when pool is empty
    _ph6  = {'name': '（未配置六星）',  'avatar': ''}
    _ph5  = {'name': '（未配置五星）',  'avatar': ''}
    _ph4  = {'name': '（未配置四星）',  'avatar': ''}

    for _ in range(n):
        pity  += 1
        p6     = calc_6star_prob(pity)
        p5     = min(BASE_5, max(0.0, 1.0 - p6))
        roll   = random.random()

        if roll < p6:
            # ── 六星 ─────────────────────────────────────────
            pity = 0
            if up_pool and std6:
                is_up = random.random() < 0.5
                char  = random.choice(up_pool if is_up else std6).copy()
            elif up_pool:
                char  = random.choice(up_pool).copy();  is_up = True
            elif std6:
                char  = random.choice(std6).copy();     is_up = False
            else:
                char  = _ph6.copy();                    is_up = False
            char.update(rarity=6, is_up=is_up)

        elif roll < p6 + p5:
            # ── 五星 ─────────────────────────────────────────
            char = (random.choice(pool5).copy() if pool5 else _ph5.copy())
            char.update(rarity=5, is_up=False)

        else:
            # ── 四星 ─────────────────────────────────────────
            char = (random.choice(pool4).copy() if pool4 else _ph4.copy())
            char.update(rarity=4, is_up=False)

        results.append(char)

    return results, pity


# ── Page setup ───────────────────────────────────────────────

st.set_page_config(
    page_title='终末地 抽卡模拟',
    page_icon='🎰',
    layout='wide',
)

st.markdown("""
<style>
    div[data-testid="stSidebar"] { min-width: 260px; }
    .stButton > button { font-size: 15px !important; }
</style>
""", unsafe_allow_html=True)

# ── Session state ────────────────────────────────────────────

for k, v in [
    ('pity',        0),
    ('total_pulls', 0),
    ('history',     []),
    ('counts',      {4: 0, 5: 0, 6: 0}),
    ('last_results', None),
]:
    if k not in st.session_state:
        st.session_state[k] = v

pool = load_pool()

# ── Sidebar ──────────────────────────────────────────────────

with st.sidebar:
    st.title('📊 当前状态')

    p6_now = calc_6star_prob(st.session_state.pity) * 100
    st.progress(
        min(st.session_state.pity / 80, 1.0),
        text=f'保底进度 {st.session_state.pity} / 80',
    )

    m1, m2 = st.columns(2)
    m1.metric('当前垫抽', st.session_state.pity)
    m2.metric('总抽数',   st.session_state.total_pulls)
    st.caption(f'当前六星概率：{p6_now:.1f}%　距硬保底：{max(0, 80 - st.session_state.pity)} 抽')

    st.divider()

    if st.session_state.total_pulls > 0:
        t  = st.session_state.total_pulls
        sc = st.session_state.counts
        st.markdown('**稀有度统计**')
        st.markdown(f"""
| 稀有度 | 次数 | 实际概率 |
|:---:|:---:|:---:|
| ★★★★★★ | {sc.get(6,0)} | {sc.get(6,0)/t*100:.1f}% |
| ★★★★★  | {sc.get(5,0)} | {sc.get(5,0)/t*100:.1f}% |
| ★★★★   | {sc.get(4,0)} | {sc.get(4,0)/t*100:.1f}% |
""")

    st.divider()
    if st.button('🔄 重置记录', use_container_width=True):
        st.session_state.update(
            pity=0, total_pulls=0,
            history=[], counts={4:0, 5:0, 6:0},
            last_results=None,
        )
        st.rerun()

    st.divider()
    st.caption('后台管理：')
    st.code('streamlit run admin.py\n    --server.port 8503', language='bash')

# ── Main ─────────────────────────────────────────────────────

st.title(f'🎰 {pool["banner_name"]}')

# 卡池信息条
up_names = '、'.join(c['name'] for c in pool.get('up_6star', []))
i1, i2, i3, i4 = st.columns(4)
i1.info(f'**UP六星**\n{up_names or "未设置"}')
i2.info(f'**六星 UP 概率**\n0.8%（含软保底）')
i3.info(f'**五星概率**\n8.0%')
i4.info(f'**四星概率**\n91.2%')

st.divider()

# ── 空池提示 ─────────────────────────────────────────────────
_all_chars = (
    pool.get('up_6star', []) + pool.get('pool_6star', []) +
    pool.get('pool_5star', []) + pool.get('pool_4star', [])
)
if not _all_chars:
    st.warning(
        '⚠️ 当前卡池尚未配置任何角色，抽卡结果将显示占位符。\n\n'
        '请先在 **后台管理**（`streamlit run admin.py --server.port 8503`）'
        ' 中添加角色名字和头像。',
        icon='⚙️',
    )

# ── 抽卡按钮 ─────────────────────────────────────────────────

b1, b2, _ = st.columns([1, 1, 4])
pull_1  = b1.button('✨ 抽一次',   type='primary', use_container_width=True)
pull_10 = b2.button('✨✨ 抽十次', type='primary', use_container_width=True)

if pull_1 or pull_10:
    n = 1 if pull_1 else 10
    results, st.session_state.pity = do_pulls(n, st.session_state.pity, pool)
    st.session_state.total_pulls  += n
    for r in results:
        st.session_state.counts[r['rarity']] = (
            st.session_state.counts.get(r['rarity'], 0) + 1
        )
    st.session_state.last_results = results
    st.session_state.history.insert(0, {
        'results':   results,
        'end_pull':  st.session_state.total_pulls,
    })

# ── 最新结果 ─────────────────────────────────────────────────

if st.session_state.last_results:
    st.subheader('🎁 本次结果')
    render_cards(st.session_state.last_results)
    for r in st.session_state.last_results:
        if r['rarity'] == 6:
            flag = '　🎉 **UP角色！**' if r.get('is_up') else ''
            st.success(f'✨ 获得六星：**{r["name"]}**{flag}')

# ── 历史记录 ─────────────────────────────────────────────────

history = st.session_state.history
skip    = 1 if (pull_1 or pull_10) else 0   # 已显示最新一批，历史跳过第0条

if len(history) > skip:
    st.divider()
    st.subheader('📜 历史记录')
    for batch in history[skip:20]:
        n_r   = len(batch['results'])
        start = batch['end_pull'] - n_r + 1
        has6  = any(r['rarity'] == 6 for r in batch['results'])
        label = f'第 {start} – {batch["end_pull"]} 抽{"  ⭐ 含六星" if has6 else ""}'
        with st.expander(label, expanded=False):
            render_cards(batch['results'])
