"""
卡池管理后台
运行方式: streamlit run admin.py --server.port 8503
"""
import base64
import json
import os
import uuid
from pathlib import Path

import streamlit as st

POOL_FILE  = 'data/pool.json'
AVATAR_DIR = 'data/avatars'
os.makedirs(AVATAR_DIR, exist_ok=True)
os.makedirs('data', exist_ok=True)

_EMPTY_POOL = {
    'banner_name': '终末地',
    'up_6star':    [],
    'pool_6star':  [],
    'pool_5star':  [],
    'pool_4star':  [],
}

# ── I/O helpers ─────────────────────────────────────────────

def load_pool() -> dict:
    try:
        with open(POOL_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {k: (list(v) if isinstance(v, list) else v) for k, v in _EMPTY_POOL.items()}


def save_pool(pool: dict) -> None:
    with open(POOL_FILE, 'w', encoding='utf-8') as f:
        json.dump(pool, f, ensure_ascii=False, indent=2)


def save_avatar(uploaded) -> str:
    ext      = Path(uploaded.name).suffix.lower()
    filename = f'{uuid.uuid4().hex}{ext}'
    filepath = os.path.join(AVATAR_DIR, filename)
    with open(filepath, 'wb') as f:
        f.write(uploaded.getbuffer())
    return filepath


def avatar_html(path: str, size: int = 56) -> str:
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
                f'border-radius:8px;border:1px solid #ddd;">'
            )
        except Exception:
            pass
    return (
        f'<div style="width:{size}px;height:{size}px;border-radius:8px;'
        f'background:#e0e0e0;display:flex;align-items:center;'
        f'justify-content:center;color:#9e9e9e;font-size:{size // 3}px;">?</div>'
    )


# ── Page ────────────────────────────────────────────────────

st.set_page_config(page_title='卡池管理后台', page_icon='⚙️', layout='wide')
st.title('⚙️ 卡池管理后台')
st.caption('配置抽卡模拟器的卡池内容，所有修改立即保存，刷新抽卡页面后生效。')

pool = load_pool()

tab_settings, tab_up6, tab_std6, tab_5star, tab_4star = st.tabs([
    '⚙️ 基本设置',
    '🌟 六星 UP',
    '⭐ 六星 普通',
    '💜 五星',
    '💙 四星',
])

# ── 基本设置 ─────────────────────────────────────────────────

with tab_settings:
    st.subheader('卡池名称')
    with st.form('form_banner'):
        new_name = st.text_input('名称', value=pool.get('banner_name', '终末地'))
        if st.form_submit_button('💾 保存', type='primary'):
            pool['banner_name'] = new_name.strip() or '终末地'
            save_pool(pool)
            st.success(f'✅ 已保存：{pool["banner_name"]}')
            st.rerun()

    st.divider()
    st.subheader('当前卡池概览')
    c1, c2, c3, c4 = st.columns(4)
    c1.metric('六星 UP',  len(pool.get('up_6star',   [])))
    c2.metric('六星 普通', len(pool.get('pool_6star', [])))
    c3.metric('五星',     len(pool.get('pool_5star',  [])))
    c4.metric('四星',     len(pool.get('pool_4star',  [])))


# ── 通用角色管理组件 ─────────────────────────────────────────

def char_manager(pool_key: str, label: str, color: str) -> None:
    """可复用的角色列表 + 添加表单组件。"""
    chars: list = pool.get(pool_key, [])

    # ── 已有角色列表 ──────────────────────────────────────────
    if chars:
        header_cols = st.columns([1, 5, 1])
        header_cols[0].markdown('**头像**')
        header_cols[1].markdown('**角色名**')
        header_cols[2].markdown('**操作**')
        st.divider()

        delete_idx = None
        for i, char in enumerate(chars):
            c_img, c_name, c_del = st.columns([1, 5, 1])
            with c_img:
                st.markdown(avatar_html(char.get('avatar', '')), unsafe_allow_html=True)
            with c_name:
                st.markdown(f'**{char["name"]}**')
                if char.get('avatar') and os.path.exists(char['avatar']):
                    st.caption(f'📁 {os.path.basename(char["avatar"])}')
            with c_del:
                if st.button('🗑️', key=f'del_{pool_key}_{i}', help='删除'):
                    delete_idx = i
            st.divider()

        if delete_idx is not None:
            removed = pool[pool_key].pop(delete_idx)
            save_pool(pool)
            st.success(f'已删除：{removed["name"]}')
            st.rerun()
    else:
        st.info(f'暂无角色，请在下方添加。')

    # ── 添加新角色表单 ────────────────────────────────────────
    with st.expander(f'➕ 添加 {label} 角色', expanded=len(chars) == 0):
        with st.form(key=f'form_add_{pool_key}', clear_on_submit=True):
            new_name   = st.text_input('角色名字 *', placeholder='请输入角色名字')
            new_avatar = st.file_uploader(
                '头像图片（可选，支持 PNG / JPG / WEBP）',
                type=['png', 'jpg', 'jpeg', 'webp'],
            )
            submitted = st.form_submit_button('✅ 添加', type='primary')

        if submitted:
            if not new_name.strip():
                st.error('角色名字不能为空')
            else:
                avatar_path = ''
                if new_avatar is not None:
                    avatar_path = save_avatar(new_avatar)
                pool.setdefault(pool_key, []).append({
                    'name':   new_name.strip(),
                    'avatar': avatar_path,
                })
                save_pool(pool)
                st.success(f'✅ 已添加：{new_name.strip()}')
                st.rerun()


with tab_up6:
    st.subheader(f'🌟 六星 UP 角色  （共 {len(pool.get("up_6star", []))} 个）')
    st.caption('抽到六星时，有 50% 概率为此列表中的角色。')
    char_manager('up_6star', '六星 UP', '#FFD700')

with tab_std6:
    st.subheader(f'⭐ 普通六星角色  （共 {len(pool.get("pool_6star", []))} 个）')
    st.caption('抽到六星歪掉时，从此列表中随机选取。')
    char_manager('pool_6star', '普通六星', '#FFA000')

with tab_5star:
    st.subheader(f'💜 五星角色  （共 {len(pool.get("pool_5star", []))} 个）')
    st.caption('基础概率 8%，从此列表中随机选取。')
    char_manager('pool_5star', '五星', '#AB47BC')

with tab_4star:
    st.subheader(f'💙 四星角色  （共 {len(pool.get("pool_4star", []))} 个）')
    st.caption('基础概率 91.2%，从此列表中随机选取。')
    char_manager('pool_4star', '四星', '#1976D2')
