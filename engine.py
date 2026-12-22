"""Core graph engine for the Anonymized Network Failover & SPOF Simulator."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx

# VoIP control priority inside each connected island (highest -> lowest)
PRIORITY_ROLES: list[tuple[str, str]] = [
    ("core_primary", "Primary Active"),
    ("core_standby", "Hot-Standby"),
    ("ess",          "ESS Takeover"),
    ("lsp",          "Local LSP Only"),
]


def edge_key(u: str, v: str) -> tuple[str, str]:
    """Canonical undirected edge identifier."""
    return (u, v) if u <= v else (v, u)


def load_topology(path: str | Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_graph(
    data: dict[str, Any],
    extra_edges: list[dict[str, Any]] | None = None,
) -> nx.Graph:
    G = nx.Graph()
    for n in data["nodes"]:
        G.add_node(n["id"], **n)
    for e in data["edges"]:
        G.add_edge(e["u"], e["v"], **e)
    for e in extra_edges or []:
        if not G.has_edge(e["u"], e["v"]):
            G.add_edge(e["u"], e["v"], **e)
    return G


def detect_spofs(G: nx.Graph) -> tuple[list[str], list[tuple[str, str]]]:
    """Return (articulation_points, bridges) using NetworkX (Hopcroft-Tarjan)."""
    node_spofs = sorted(nx.articulation_points(G)) if G.number_of_nodes() >= 3 else []
    link_spofs = sorted(edge_key(u, v) for u, v in nx.bridges(G))
    return node_spofs, link_spofs


def _island_controller(G: nx.Graph, component: set[str]) -> tuple[str | None, str]:
    for role_key, mode_label in PRIORITY_ROLES:
        candidates = sorted(n for n in component if G.nodes[n].get("role") == role_key)
        if candidates:
            return candidates[0], mode_label
    return None, "Isolated (No Survival Server)"


def simulate(
    data: dict[str, Any],
    failed_nodes: list[str] | set[str] | None = None,
    failed_edges: list[tuple[str, str]] | None = None,
    source: str = "CORE-1",
    target: str = "LSP-1",
    extra_edges: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Simulate node/link failures, per-island VoIP failover, and shortest backup paths."""
    failed_n = set(failed_nodes or [])
    failed_e = {edge_key(u, v) for u, v in (failed_edges or [])}

    base_G = build_graph(data, extra_edges=extra_edges)
    base_node_spofs, base_link_spofs = detect_spofs(base_G)

    active_G = base_G.copy()
    active_G.remove_nodes_from([n for n in failed_n if active_G.has_node(n)])
    active_G.remove_edges_from([e for e in failed_e if active_G.has_edge(*e)])

    # Resolve surviving VoIP controller independently for each connected island
    node_to_ctrl: dict[str, tuple[str | None, str]] = {}
    islands: list[dict[str, Any]] = []
    for comp in sorted(nx.connected_components(active_G), key=len, reverse=True):
        ctrl, mode = _island_controller(active_G, comp)
        islands.append({"nodes": sorted(comp), "controller": ctrl, "mode": mode})
        for n in comp:
            node_to_ctrl[n] = (ctrl, mode)

    # Healthy baseline path (weighted shortest path = Dijkstra, like OSPF costs)
    base_path, base_cost = None, None
    if base_G.has_node(source) and base_G.has_node(target) and nx.has_path(base_G, source, target):
        base_path = nx.shortest_path(base_G, source, target, weight="cost")
        base_cost = nx.shortest_path_length(base_G, source, target, weight="cost")

    # Active path after failures
    active_path, active_cost, effective_src, status_level = None, None, source, "error"
    if target in failed_n:
        path_status = f"Target {target} is DOWN"
    elif (
        source not in failed_n
        and active_G.has_node(source)
        and active_G.has_node(target)
        and nx.has_path(active_G, source, target)
    ):
        active_path = nx.shortest_path(active_G, source, target, weight="cost")
        active_cost = nx.shortest_path_length(active_G, source, target, weight="cost")
        if active_path == base_path:
            path_status = "Normal (Primary Path)"
            status_level = "success"
        else:
            path_status = "Failover (Backup Path Active)"
            status_level = "warning"
    else:
        tgt_ctrl, tgt_mode = node_to_ctrl.get(target, (None, "Isolated (No Survival Server)"))
        if tgt_ctrl is not None and active_G.has_node(target) and nx.has_path(active_G, tgt_ctrl, target):
            effective_src = tgt_ctrl
            active_path = nx.shortest_path(active_G, tgt_ctrl, target, weight="cost")
            active_cost = nx.shortest_path_length(active_G, tgt_ctrl, target, weight="cost")
            reason = f"{source} DOWN" if source in failed_n else f"{source} unreachable"
            path_status = f"{reason} -> {tgt_mode} ({tgt_ctrl})"
            status_level = "warning"
        else:
            path_status = f"Isolated — No path from {source} and no survival server"

    active_path_edges = (
        {edge_key(active_path[i], active_path[i + 1]) for i in range(len(active_path) - 1)}
        if active_path and len(active_path) > 1
        else set()
    )

    primary_candidates = [n["id"] for n in data["nodes"] if n["role"] == "core_primary"]
    primary_id = primary_candidates[0] if primary_candidates else source

    site_rows: list[dict[str, Any]] = []
    for n in data["nodes"]:
        nid = n["id"]
        if nid in failed_n:
            site_rows.append(
                {"Node": nid, "Role": n["role"], "Status": "DOWN", "Controller": "—", "Path": "—", "Cost": None}
            )
            continue
        ctrl, mode = node_to_ctrl[nid]
        if ctrl is None:
            site_rows.append(
                {"Node": nid, "Role": n["role"], "Status": mode, "Controller": "None", "Path": "Disconnected", "Cost": None}
            )
            continue
        p = nx.shortest_path(active_G, ctrl, nid, weight="cost")
        c = nx.shortest_path_length(active_G, ctrl, nid, weight="cost")
        norm_p = (
            nx.shortest_path(base_G, primary_id, nid, weight="cost")
            if base_G.has_node(primary_id) and nx.has_path(base_G, primary_id, nid)
            else None
        )
        if ctrl == primary_id and p == norm_p:
            status = "Normal"
        elif mode == "Primary Active":
            status = "Rerouted (Backup Path)"
        else:
            status = mode
        site_rows.append(
            {
                "Node": nid,
                "Role": n["role"],
                "Status": status,
                "Controller": ctrl,
                "Path": " -> ".join(p),
                "Cost": c,
            }
        )

    active_node_spofs, active_link_spofs = detect_spofs(active_G)

    return {
        "base_path": base_path,
        "base_cost": base_cost,
        "active_path": active_path,
        "active_cost": active_cost,
        "active_path_edges": active_path_edges,
        "effective_source": effective_src,
        "path_status": path_status,
        "status_level": status_level,
        "base_node_spofs": base_node_spofs,
        "base_link_spofs": base_link_spofs,
        "active_node_spofs": active_node_spofs,
        "active_link_spofs": active_link_spofs,
        "islands": islands,
        "site_rows": site_rows,
    }


if __name__ == "__main__":
    topo = load_topology(Path(__file__).with_name("topology.json"))
    backup_link = [
        {"u": "LSP-2", "v": "RELAY-1", "type": "R", "cost": 10, "capacity": "Medium", "shared_fate_group": "MW-BACKUP"}
    ]
    scenarios = [
        ("0. Healthy Baseline", [], [], "CORE-1", "LSP-1", None),
        ("1. Primary Fiber Cut", [], [("HUB-RTR", "OFC-MUX")], "CORE-1", "LSP-1", None),
        ("2. Field Fiber Cut (VSAT Fallback)", [], [("HUB-RTR", "LSP-2")], "CORE-1", "LSP-2", None),
        ("3. Primary VoIP Down (Hot-Standby)", ["CORE-1"], [], "CORE-1", "LSP-1", None),
        ("4. Hub Router Down (ESS Split Island)", ["HUB-RTR"], [], "CORE-1", "LSP-1", None),
        ("5. LSP-1 Dual Link Cut (Local LSP)", [], [("OFC-MUX", "LSP-1"), ("ESS-HUB", "LSP-1")], "CORE-1", "WELL-1", None),
        ("6. Bridge Cut (Isolation)", [], [("LSP-1", "RELAY-1")], "CORE-1", "WELL-1", None),
        ("7. Bridge Cut + Backup Link Fix", [], [("LSP-1", "RELAY-1")], "CORE-1", "WELL-1", backup_link),
    ]
    for label, fn, fe, src, tgt, extra in scenarios:
        out = simulate(topo, fn, fe, src, tgt, extra)
        path_txt = " -> ".join(out["active_path"]) if out["active_path"] else "NONE"
        print(f"\n[{label}]")
        print(f"  {src} -> {tgt}: {out['path_status']}")
        print(f"  Path: {path_txt} (cost={out['active_cost']}, base={out['base_cost']})")
        print(f"  Node SPOFs: {out['base_node_spofs']} | Link SPOFs: {out['base_link_spofs']}")