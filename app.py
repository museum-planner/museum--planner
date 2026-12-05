import json
import math

import streamlit as st
import plotly.graph_objects as go

from planner import load_museum, search, one_go

st.set_page_config(
    page_title="博物馆参观策略" ,
    page_icon="🏛️",
    layout="wide",
)

MODE_MAP = {"多看展品": "exhibit", "多看文字": "text", "均衡": "balanced","沉浸式观展":"immerse"}


@st.cache_data
def get_rooms():
    return load_museum()


@st.cache_data
def run_planner(stamina, mode, budget, interests):
    museum, rooms = get_rooms()

    p = {
        "name": "你的方案",
        "stamina": stamina,
        "mode": mode,
        "time_budget": budget,
        "interests": list(interests),
        "rest_min": 20,
    }

    if mode == "text":
        max_info = max(0.75 * r["text_panels"] + 0.25 * math.sqrt(r["exhibits"]) for r in rooms.values())
    elif mode == "exhibit":
        max_info = max(0.20 * r["text_panels"] + 0.80 * math.sqrt(r["exhibits"]) for r in rooms.values())
    elif mode == "immerse":
        max_info = max(0.90 * r["text_panels"] + 0.80 * math.sqrt(r["exhibits"]) for r in rooms.values())
    else:
        max_info = max(0.50 * r["text_panels"] + 0.50 * math.sqrt(r["exhibits"]) for r in rooms.values())

    best_list = search(rooms, p, max_info)
    if not best_list:
        return None, None

    base = one_go(list(rooms.keys()), rooms, p, max_info)
    return best_list[0], base


def timeline_html(best, rooms):
    html = ['<div style="display:flex;height:52px;border-radius:8px;overflow:hidden;'
            'font-size:12px;line-height:1.25;box-shadow:0 1px 3px rgba(0,0,0,.08)">']
    for item in best["plan"]:
        if item[0] == "skip":
            continue
        if item[0] == "visit":
            room = rooms[item[1]]
            minutes = item[4]
            bg = "#376559" if room.get("must_see") else "#527468"
            html.append(
                f'<div style="flex:{minutes};background:{bg};color:#fff;'
                f'display:flex;flex-direction:column;align-items:center;justify-content:center;'
                f'padding:2px;border-right:1px solid rgba(255,255,255,.3);overflow:hidden">'
                f'<b>{room["name"]}</b><span style="font-size:11px;opacity:.85">{minutes} 分</span></div>'
            )
        else:
            r = round(item[4])
            html.append(
                f'<div style="flex:{r};background:#e0b93c;color:#2b2412;'
                f'display:flex;align-items:center;justify-content:center;'
                f'border-right:1px solid rgba(255,255,255,.3);font-weight:600">{r}"</div>"'
            )
    html.append("</div>")
    return "".join(html)


def curve_figure(best, base):
    fig = go.Figure()

    if base:
        fig.add_trace(go.Scatter(
            x=[p[0] for p in base["trail"]], y=[p[1] for p in base["trail"]],
            mode="lines", name="一口气看完",
            line=dict(color="#d98a68", width=2, dash="dot"),
        ))

    fig.add_trace(go.Scatter(
        x=[p[0] for p in best["trail"]], y=[p[1] for p in best["trail"]],
        mode="lines+markers", name="本系统方案",
        line=dict(color="#1f4a3f", width=3),
        marker=dict(size=5),
    ))

    fig.add_hline(y=60, line_dash="dash", line_color="#b45f3f", opacity=.45,
                  annotation_text="60 分：开始看不进", annotation_position="bottom right")
    fig.add_hline(y=75, line_dash="dash", line_color="#8d4227", opacity=.35,
                  annotation_text="75 分：身体开始抗议", annotation_position="top right")

    fig.update_layout(
        height=320,
        margin=dict(l=10, r=10, t=30, b=10),
        xaxis_title="馆内第几分钟",
        yaxis_title="疲劳值",
        yaxis=dict(range=[0, 110]),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        font=dict(family="PingFang SC, Microsoft YaHei, sans-serif", size=12),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


museum_name, rooms = get_rooms()
st.title("🏛️ 博物馆参观策略")
st.caption(f"{museum_name}")

with st.sidebar:
    st.subheader("你的情况")

    stamina = st.slider("体力", 1, 5, 3,
                        help="1 = 老人小孩 / 膝盖不好;3 = 普通成年人;5 = 经常运动")

    mode_cn = st.radio("你更想怎么看", list(MODE_MAP.keys()), index=0,
                       help="选\"多看展品\"的人，在每个厅待得短、看得快；选\"多看文字\"的人会一块块读说明牌；选\"沉浸式观展\"的人既会专注欣赏文物，也会认真读说明牌")

    budget = st.slider("计划待多久（分钟）", 90, 480, step=15,
                       help="从进馆到出馆的总时间，含休息")

    all_tags = sorted({t for r in rooms.values() for t in r["tags"]})
    interests = st.multiselect("感兴趣的主题", all_tags,
                               default=[t for t in ["何尊", "礼制", "工艺"] if t in all_tags])

best, base = run_planner(stamina, MODE_MAP[mode_cn], budget, tuple(interests))

if best is None:
    st.error(f"在 {budget} 分钟内安排不出可行方案。把时间放宽一点，或者少勾几个兴趣主题。")
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.metric("馆内总时长", f"{best['minutes']} 分钟")
c2.metric("疲劳峰值", best["peak"],
          delta=f"{best['peak'] - (base['peak'] if base else 0):.0f} vs 不歇",
          delta_color="inverse")
c3.metric("体验达成率", f"{best['score']}%",
          delta=f"{best['score'] - (base['score'] if base else 0):+.1f}%")
c4.metric("分段数", len(best["segs"]))

st.divider()

st.subheader("你的节奏")
st.markdown(timeline_html(best, rooms), unsafe_allow_html=True)

st.write("")
seg_idx = 0
for item in best["plan"]:
    if item[0] == "visit":
        rid = item[1]
        if seg_idx < len(best["segs"]) and rid == best["segs"][seg_idx][0]:
            names = " → ".join(rooms[r]["name"] for r in best["segs"][seg_idx])
            st.markdown(f"第 {seg_idx + 1} 段{names}")
            seg_idx += 1
        st.caption(f"· {rooms[rid]['name']}({rooms[rid]['sub']})待 {item[4]} 分钟")
    elif item[0] == "rest":
        st.markdown(
            f"<div style='background:#fdf6e3;border-left:3px solid #e0b93c;"
            f"padding:8px 14px;border-radius:0 6px 6px 0;margin:4px 0 12px'>"
            f"<b>坐下歇 {item[4]:.0f} 分钟</b>疲劳 {item[5]:.0f} → {item[3]:.0f}</div>",
            unsafe_allow_html=True,
        )

st.divider()

st.subheader("疲劳曲线")
fig = curve_figure(best,base)
try:
    st.plotly_chart(fig,width="stretch")
except TypeError:
    st.plotly_chart(fig,use_container_width=True)
st.caption("虚线是\"如果一口气看完\"会走成什么样。两条线的差距，就是这 20 分钟休息的价值。")

with st.expander("如果一口气看完会怎样"):
    if base:
        d1, d2, d3 = st.columns(3)
        d1.metric("时长", f"{base['minutes']} 分钟")
        d2.metric("疲劳峰值", base["peak"])
        d3.metric("体验达成率", f"{base['score']}%")
        st.write("它的路线是：")
        visited = [rooms[item[1]]["name"] for item in base["plan"] if item[0] == "visit"]
        st.write(" → ".join(visited))
        st.caption("这是大多数人的真实做法——一路看下去，不专门停下来。代价是后半程基本看不进去。")
