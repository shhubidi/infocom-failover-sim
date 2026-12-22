"""Streamlit + PyVis UI for the Offline Network Failover & SPOF Simulator."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st
from pyvis.network import Network

from engine import edge_key, load_topology, simulate

st.set_page_config(page_title="Failover & SPOF Simulator", layout="wide")

DATA_PATH = Path(__file__).with_name("topology.json")
data = load_topology(DATA_PATH)

st.title("Multi-Site Network Failover & SPOF Simulator")
st.caption(data["meta"]["note"])

# --- Sidebar Controls ---
st.sidebar.header("Simulation Controls")

all_node_ids = [n["id"] for n in data["nodes"]]
all_edge_map = {
    f"{e['u']} -- {e['v']} ({e['type']}, cost {e['cost']})": (e["u"], e["v"])
    for e in data["edges"]
}

presets = {
    "Custom / Healthy": ([], [], "CORE-1", "LSP-1", False),
    "1. Primary Fiber Cut (HUB-RTR -- OFC-MUX)": ([], [("HUB-RTR", "OFC-MUX")], "CORE-1", "LSP-1", False),
    "2. Field Fiber Cut (HUB-RTR -- LSP-2)": ([], [("HUB-RTR", "LSP-2")], "CORE-1", "LSP-2", False),
    "3. Primary VoIP Down (CORE-1)": (["CORE-1"], [], "CORE-1", "LSP-1", False),
    "4. Both Cores Down (ESS Takeover)": (["CORE-1", "CORE-2"], [], "CORE-1", "LSP-1", False),
    "5. Hub Router Down (Split Island)": (["HUB-RTR"], [], "CORE-1", "LSP-1", False),
    "6. Dual Cut isolating LSP-1": ([], [("OFC-MUX", "LSP-1"), ("ESS-HUB", "LSP-1")], "CORE-1", "WELL-1", False),
    "7. Bridge Cut (LSP-1 -- RELAY-1)": ([], [("LSP-1", "RELAY-1")], "CORE-1", "WELL-1", False),
}

preset_name = st.sidebar.selectbox("Quick Scenario Preset", list(presets.keys()))
p_nodes, p_edges, p_src, p_tgt, p_fix = presets[preset_name]
p_edge_labels = [
    lbl for lbl, pair in all_edge_map.items() if edge_key(*pair) in {edge_key(*e) for e in p_edges}
]

# Keying widgets by preset_name resets defaults cleanly whenever you switch presets
source = st.sidebar.selectbox("Source Node", all_node_ids, index=all_node_ids.index(p_src), key=f"src_{preset_name}")
target = st.sidebar.selectbox("Target Node", all_node_ids, index=all_node_ids.index(p_tgt), key=f"tgt_{preset_name}")

failed_nodes = st.sidebar.multiselect("Fail Nodes", all_node_ids, default=p_nodes, key=f"fn_{preset_name}")
failed_edge_labels = st.sidebar.multiselect("Fail Links", list(all_edge_map.keys()), default=p_edge_labels, key=f"fe_{preset_name}")
failed_edges = [all_edge_map[lbl] for lbl in failed_edge_labels]

apply_fix = st.sidebar.toggle(
    "Add recommended backup link (LSP-2 -- RELAY-1, Radio cost 10)",
    value=p_fix,
    key=f"fix_{preset_name}",
)
extra_edges = (
    [{"u": "LSP-2", "v": "RELAY-1", "type": "R", "cost": 10, "capacity": "Medium", "shared_fate_group": "MW-BACKUP"}]
    if apply_fix
    else []
)

# --- Run Simulation ---
res = simulate(
    data,
    failed_nodes=failed_nodes,
    failed_edges=failed_edges,
    source=source,
    target=target,
    extra_edges=extra_edges,
)

# --- Top Metrics Row ---
c1, c2, c3, c4 = st.columns(4)
c1.metric("Active Path Cost", f"{res['active_cost']}" if res["active_cost"] is not None else "ISOLATED")
c2.metric("Normal Cost", f"{res['base_cost']}" if res["base_cost"] is not None else "N/A")
c3.metric("Baseline Node SPOFs", str(len(res["base_node_spofs"])))
c4.metric("Baseline Link SPOFs", str(len(res["base_link_spofs"])))

banner = f"**{res['path_status']}**"
if res["active_path"]:
    banner += f" — Path: `{' -> '.join(res['active_path'])}`"

if res["status_level"] == "success":
    st.success(banner)
elif res["status_level"] == "warning":
    st.warning(banner)
else:
    st.error(banner)


def build_pyvis_html() -> str:
    # cdn_resources="in_line" embeds vis.js directly so the app runs completely offline
    net = Network(
        height="540px",
        width="100%",
        bgcolor="#0e1117",
        font_color="#e6edf3",
        cdn_resources="in_line",
    )
    net.toggle_physics(False)

    failed_n_set = set(failed_nodes)
    failed_e_set = {edge_key(*e) for e in failed_edges}
    path_nodes = set(res["active_path"] or [])
    path_edges = res["active_path_edges"]
    spof_n_set = set(res["base_node_spofs"])
    spof_e_set = set(res["base_link_spofs"])
    status_by_node = {r["Node"]: r["Status"] for r in res["site_rows"]}

    for n in data["nodes"]:
        nid = n["id"]
        status = status_by_node.get(nid, "Unknown")
        if nid in failed_n_set:
            bg, border = "#dc2626", "#fecaca"
        elif "Isolated" in status:
            bg, border = "#991b1b", "#f87171"
        elif status == "Local LSP Only":
            bg, border = "#ea580c", "#fed7aa"
        elif nid in path_nodes:
            bg, border = "#16a34a", "#bbf7d0"
        else:
            bg, border = "#2563eb", "#93c5fd"

        border_width = 5 if nid in spof_n_set else 2
        if nid in spof_n_set and nid not in failed_n_set:
            border = "#facc15"

        tag = " [SPOF]" if nid in spof_n_set else ""
        title = f"{nid}{tag} | Role: {n['role']} | Status: {status}"
        net.add_node(
            nid,
            label=n["label"] + (" *" if nid in spof_n_set else ""),
            title=title,
            x=n["x"] * 1.4,
            y=n["y"] * 1.0,
            physics=False,
            shape="box",
            margin=10,
            borderWidth=border_width,
            color={"background": bg, "border": border},
            font={"color": "#ffffff", "size": 12},
        )

    for e in list(data["edges"]) + list(extra_edges):
        u, v = e["u"], e["v"]
        ek = edge_key(u, v)
        is_failed = (u in failed_n_set or v in failed_n_set or ek in failed_e_set)
        is_active = ek in path_edges
        is_bridge = ek in spof_e_set

        if is_failed:
            color, width, dashes = "#ef4444", 2, True
        elif is_active:
            color, width, dashes = "#22c55e", 5, False
        elif is_bridge:
            color, width, dashes = "#facc15", 3, True
        else:
            color, width, dashes = "#64748b", 2, False

        label = f"{e['type']}({e['cost']})"
        title = (
            f"{u} -- {v} | {e['type']} | Cost: {e['cost']} | "
            f"Cap: {e['capacity']} | Group: {e.get('shared_fate_group', 'N/A')}"
        )
        if is_bridge:
            title += " | BRIDGE (Link SPOF)"
        net.add_edge(
            u, v,
            label=label,
            title=title,
            color=color,
            width=width,
            dashes=dashes,
            font={"color": "#cbd5e1", "size": 11, "strokeWidth": 0},
        )

    # Return HTML string directly (avoids Windows write_html encoding errors)
    return net.generate_html()


st.iframe(build_pyvis_html(), height=560, width="stretch")

st.markdown(
    "**Legend:** Green = active path · Blue = online standby · Orange = Local LSP survival · "
    "Red = failed / isolated · Gold border or dashed gold link = baseline **SPOF** (cut vertex / bridge)"
)

# --- Details & Export Table ---
left, right = st.columns([2, 1])

with left:
    st.subheader("Per-Site Reachability & Failover Status")
    df = pd.DataFrame(res["site_rows"])
    st.dataframe(df, width="stretch", hide_index=True)
    st.download_button(
        "Download Scenario CSV (for Report)",
        df.to_csv(index=False).encode("utf-8"),
        file_name="failover_scenario.csv",
        mime="text/csv",
    )

with right:
    st.subheader("SPOF & Island Summary")
    st.markdown(f"**Node SPOFs (cut vertices):** `{res['base_node_spofs'] or ['None']}`")
    st.markdown(
        "**Link SPOFs (bridges):** "
        + (", ".join(f"`{u}--{v}`" for u, v in res["base_link_spofs"]) or "`None`")
    )
    st.markdown(f"**Connected Islands:** `{len(res['islands'])}`")
    for idx, isl in enumerate(res["islands"], start=1):
        ctrl_txt = isl["controller"] or "None"
        st.write(f"Island {idx} — **{isl['mode']}** (`{ctrl_txt}`): {', '.join(isl['nodes'])}")
    if not apply_fix:
        st.info(
            "Tip: Toggle **Add recommended backup link** in the sidebar to see "
            "`LSP-1` and `LSP-1--RELAY-1` stop being SPOFs."
        )