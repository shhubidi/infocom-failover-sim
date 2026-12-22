# Multi-Site Network Failover & SPOF Simulator

An offline, interactive simulator for analyzing network connectivity, routing resilience, and Single Points of Failure (SPOFs) in a multi-site telecommunications network.

The project models an illustrative telecom topology as a weighted, undirected graph. Users can simulate equipment outages and link cuts, observe alternative routing paths, evaluate VoIP controller failover, and assess the impact of additional network redundancy.

## Features

- Interactive network topology visualization with color-coded node and link statuses.
- Custom node and link failure simulation, including simultaneous failures.
- Weighted shortest-path calculation using Dijkstra's algorithm.
- Automatic backup-path selection when the primary path becomes unavailable.
- Primary VoIP, hot-standby, ESS and local LSP controller selection.
- Detection of node SPOFs (articulation points) and link SPOFs (bridges).
- Identification of disconnected network islands and their surviving controllers.
- Comparison of normal and active routing costs.
- Optional backup radio link for evaluating redundancy improvements.
- Per-site reachability and failover reports with CSV export.
- Offline graph rendering using embedded visualization resources.

## Technology Stack

| Technology | Purpose |
| --- | --- |
| Python 3.13 | Simulation logic and application runtime |
| NetworkX | Graph modeling, shortest paths, connectivity and SPOF detection |
| Streamlit | Interactive web dashboard |
| PyVis | Interactive network visualization |
| Pandas | Tabular results and CSV export |
| JSON | Configurable network topology and link attributes |

## System Architecture

```mermaid
flowchart TD
    A["topology.json: nodes, links and costs"] --> B["engine.py: construct baseline graph"]
    U["User: failure selections and source/target"] --> C["Simulation engine"]
    B --> C
    C --> D["Remove failed nodes and links"]
    D --> E["Shortest-path and connected-component analysis"]
    D --> F["SPOF analysis and controller selection"]
    E --> G["app.py: Streamlit dashboard"]
    F --> G
    G --> H["PyVis visualization"]
    G --> I["Per-site status table and CSV export"]
```

The engine maintains a healthy baseline graph (including any optional backup link) and creates a separate active graph by removing failed equipment and connections. It calculates routing paths and surviving controllers without modifying the original topology.

## Network Model

The supplied example contains 10 nodes and 13 undirected links. It represents primary and standby VoIP cores, a hub router, a fiber multiplexer, a backup ESS, field sites, a radio relay and remote endpoints.

The topology includes LAN, optical fiber (OFC), radio, VSAT and TDMA links. Each link has an illustrative routing cost, capacity label and shared-fate group.

Routing cost is an abstract weight, not a measured latency or bandwidth. Capacity and shared-fate groups are descriptive attributes; they do not currently affect route selection or automatically trigger correlated outages.

## Algorithms and Failover Logic

### 1. Weighted shortest-path routing

NetworkX computes the minimum total-cost path between the selected source and destination using Dijkstra-based weighted routing. Following a failure, the active path is recalculated and compared with the healthy baseline.

This illustrates the cost-based routing principle used by link-state routing protocols such as OSPF; it is not a full OSPF protocol implementation.

### 2. Single Point of Failure detection

- **Node SPOF (articulation point):** A node whose removal increases the number of connected components.
- **Link SPOF (bridge):** A link whose removal increases the number of connected components.

The engine calculates both baseline and post-failure SPOFs. The dashboard highlights baseline SPOFs for the configured topology.

### 3. Network islands and VoIP survivability

NetworkX identifies the connected components of the active graph. Each component independently selects an available controller using this priority:

1. Primary VoIP core
2. Hot-standby VoIP core
3. Emergency/backup ESS
4. Local LSP
5. Isolated (no survival server)

When the selected source fails or becomes unreachable, the engine checks whether a surviving controller in the destination's connected component can provide a path.

## Simulation Scenarios

| Preset | What it demonstrates |
| --- | --- |
| Custom / Healthy | Normal connectivity and baseline routing |
| Primary Fiber Cut | Alternative path after the main hub-to-fiber link fails |
| Field Fiber Cut | VSAT fallback for a field site |
| Primary VoIP Down | Hot-standby controller takeover |
| Both Cores Down | Backup ESS takeover |
| Hub Router Down | Network partitioning and independent controller selection |
| Dual Cut isolating LSP-1 | Local LSP survivability |
| Bridge Cut | Isolation of a downstream network segment |

The optional backup radio link between LSP-2 and RELAY-1 allows users to compare the topology before and after a redundancy improvement.

## Dashboard Legend

| Color / style | Meaning |
| --- | --- |
| Green | Active routing path |
| Blue | Online node outside the selected active path |
| Orange | Local LSP survivability |
| Red | Failed or isolated nodes / failed links |
| Gold border or dashed gold link | Baseline node or link SPOF |

## Project Structure

```text
infocom_failover_sim/
├── app.py              # Streamlit UI and PyVis visualization
├── engine.py           # Graph, routing, SPOF and failover logic
├── topology.json       # Sample anonymized nodes and link definitions
├── requirements.txt   # Python dependencies
├── .gitignore         # Excluded local/generated files
└── README.md          # Project documentation
```

## Getting Started

### Prerequisites

- Python 3.13 (the version used for the project's local setup)
- Git
- A terminal and web browser

### Installation (Windows Command Prompt)

1. Clone this repository using its GitHub clone URL.

   ```cmd
   git clone YOUR_REPOSITORY_URL
   cd infocom-failover-sim
   ```

   Replace the placeholder with the repository's HTTPS URL. If you already have the project files locally, open that directory instead.

2. Create and activate a virtual environment.

   ```cmd
   python3.13 -m venv .venv
   .venv\Scripts\activate
   ```

   If your installation uses the Windows Python launcher instead, use `py -3.13 -m venv .venv` for the first command.

3. Install dependencies.

   ```cmd
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   ```

4. Launch the simulator.

   ```cmd
   python -m streamlit run app.py
   ```

5. Open [http://localhost:8501](http://localhost:8501) in your browser.

### Run the simulation engine independently

```cmd
python engine.py
```

This runs the engine's predefined demonstration scenarios and prints the path status, routing costs and SPOFs to the terminal.

## Usage

1. Choose a healthy baseline or a predefined failure scenario from the sidebar.
2. Select the source and destination nodes.
3. Add or remove simulated node and link failures.
4. Inspect the resulting routing path, path cost, network islands and controller status.
5. Toggle the recommended backup link to evaluate improved resilience.
6. Download the per-site results as a CSV report.

## Scope and Limitations

- This is an educational, graph-based network simulation, not a live network monitoring or packet-level emulation tool.
- VoIP takeover is represented through role-based controller priority rather than real signaling or registration.
- Costs, names and topology attributes are illustrative and anonymized; no live network data is required.
- Routing does not simulate congestion, packet loss, convergence time or physical-layer behavior.

## Future Enhancements

- Shared-risk link group and correlated failure simulation.
- Routing cost and redundancy optimization.
- Configurable topology editor and import/export.
- Automated scenario tests and comparative resilience reports.
- Performance modeling for latency, bandwidth and congestion.

## Author

**Shubham Chitrakar**
