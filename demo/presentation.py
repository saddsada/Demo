"""Small HTML presentation helpers; dynamic text is escaped before rendering."""
from html import escape
from pathlib import Path

import streamlit as st


def e(value):
    return escape(str(value), quote=True)


def html(content):
    st.markdown(content, unsafe_allow_html=True)


def style():
    css = (Path(__file__).parent / 'assets/workspace.css').read_text(encoding='utf-8')
    html('<style>' + css + '</style>')


def heading(number, title, subtitle=''):
    html(f'<div class="section-heading"><span class="section-index">{e(number)}</span>'
         f'<div><h2>{e(title)}</h2><p>{e(subtitle)}</p></div></div>')


def empty(symbol, title, detail):
    html(f'<div class="empty-state"><span class="empty-symbol" aria-hidden="true">{e(symbol)}</span>'
         f'<strong>{e(title)}</strong><p>{e(detail)}</p></div>')


def header(state, configured):
    html('<div class="workspace-nav"><div class="brand"><span class="brand-mark" aria-hidden="true">S</span>'
         '售后工作台<small>Support Studio</small></div>'
         f'<span class="nav-label">{ "AI 已配置" if configured else "AI 待配置" } · 演示环境</span></div>')
    html('<div class="hero"><div class="hero-kicker">SUPPORT, WITH CLARITY.</div>'
         '<h1>售后 Agent 工作台</h1><p>从物流查证到客诉处理，<br>把每一步判断，变成看得见的依据。</p>'
         '<div class="hero-tags"><span>真实 AI 工具调用</span><span>可追溯处理依据</span><span>确认后模拟执行</span></div></div>')
    html('<div class="overview">'
         '<div class="overview-card"><div class="overview-label">覆盖业务场景</div><div class="overview-value">03<small>个</small></div></div>'
         f'<div class="overview-card"><div class="overview-label">本次会话提问</div><div class="overview-value">{state["question_count"]:02d}<small>/ 20</small></div></div>'
         f'<div class="overview-card"><div class="overview-label">已模拟处理</div><div class="overview-value">{len(state["records"]):02d}<small>笔</small></div></div>'
         '</div>')


def package_card(package, item_names):
    delivered = package['status'] == 'delivered'
    html(f'<div class="package-heading"><strong>{e(package["tracking_no"])}</strong>'
         f'<span class="pill {"green" if delivered else "blue"}">{"已妥投" if delivered else "运输中"}</span></div>'
         f'<div class="package-meta">{e(package["carrier"])} · {e("、".join(item_names))}</div>')
    events = ''.join(f'<div class="timeline-item"><time>{e(event["at"][:16].replace("T", " "))}</time>'
                     f'<p>{e(event["text"])}</p></div>' for event in package['events'])
    html(f'<div class="timeline">{events}</div>')
