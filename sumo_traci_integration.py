import os
import sys
import time
import argparse
import requests
import pickle
import random
import numpy as np

# ─── SUMO / TraCI Setup ────────────────────────────────────────────────
if 'SUMO_HOME' in os.environ:
    tools_path = os.path.join(os.environ['SUMO_HOME'], 'tools')
    if tools_path not in sys.path:
        sys.path.append(tools_path)
else:
    sys.exit("❌ Error: Please set the SUMO_HOME environment variable.")

import traci

# ═══════════════════════════════════════════════════════════════════════
#                         CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════

SUMO_CONFIG = os.path.join(os.path.dirname(__file__), "sumo_network", "intersection.sumocfg")
Q_TABLE_FILE = os.path.join(os.path.dirname(__file__), "q_table.pkl")

TRAFFIC_LIGHTS = {
    "TL1": {
        "north": ["J1_N_to_J1"],
        "east":  ["J2_to_J1"],
        "south": ["J1_S_to_J1"],
        "west":  ["J1_W_to_J1"],
        "green_phases": [0, 3, 6, 9], # N, E, S, W green indices
    },
    "TL2": {
        "north": ["J2_N_to_J2"],
        "east":  ["J2_E_to_J2"],
        "south": ["J2_S_to_J2"],
        "west":  ["J1_to_J2"],
        "green_phases": [0, 3, 6, 9], # N, E, S, W green indices
    }
}

# RL Hyperparameters
LEARNING_RATE = 0.1
DISCOUNT_FACTOR = 0.9
EPSILON = 0.1  # Exploration rate

# Simulation Parameters
STEP_LENGTH = 0.1
DECISION_INTERVAL = 5   # The AI makes a decision every 5 seconds
YELLOW_TIME = 3
ALL_RED_TIME = 1        # 1-second all-red clearance phase
MIN_GREEN = 5
MAX_GREEN = 60

FLASK_SERVER_URL = "http://127.0.0.1:5000/update"
SEND_TO_DASHBOARD = True

VEHICLE_CLASSES = {'car', 'bus', 'truck', 'motorcycle', 'bicycle'}

# ═══════════════════════════════════════════════════════════════════════
#                    REINFORCEMENT LEARNING AGENT
# ═══════════════════════════════════════════════════════════════════════

class QLearningAgent:
    def __init__(self, tl_id):
        self.tl_id = tl_id
        self.q_table = {}
        self.load_q_table()

    def load_q_table(self):
        if os.path.exists(Q_TABLE_FILE):
            try:
                with open(Q_TABLE_FILE, 'rb') as f:
                    self.q_table = pickle.load(f)
                print(f"✅ Loaded Q-table for {self.tl_id}")
            except Exception as e:
                print(f"⚠️ Could not load Q-table: {e}")

    def save_q_table(self):
        try:
            with open(Q_TABLE_FILE, 'wb') as f:
                pickle.dump(self.q_table, f)
        except Exception as e:
            print(f"⚠️ Could not save Q-table: {e}")

    def get_state(self, counts, current_arm_idx):
        # Discretize 4 inputs into density levels (0-2 Low, 2-6 Med, 6+ High)
        def discretize(count):
            if count < 2: return 0
            if count < 6: return 1
            return 2
        
        n, e, s, w = counts
        return (discretize(n), discretize(e), discretize(s), discretize(w), current_arm_idx)

    def choose_action(self, state, counts):
        n, e, s, w, arm_idx = state
        actual_counts = list(counts)
        current_density = actual_counts[arm_idx]
        
        # Priority logic: Stay green if current arm is busy and others are relatively clear
        other_densities = [actual_counts[i] for i in range(4) if i != arm_idx]
        max_red_side = max(other_densities) if other_densities else 0
        
        # If current green is 2x busier than the busiest red arm, stay.
        if current_density > (max_red_side * 2) + 2:
            return 0 # STAY
            
        # 2. Epsilon-greedy action selection
        if random.random() < EPSILON:
            return random.randint(0, 1)  # 0: Stay, 1: Switch
        
        if state not in self.q_table:
            self.q_table[state] = [0.0, 0.0]
        
        return np.argmax(self.q_table[state])

    def learn(self, state, action, reward, next_state):
        if state not in self.q_table:
            self.q_table[state] = [0.0, 0.0]
        if next_state not in self.q_table:
            self.q_table[next_state] = [0.0, 0.0]

        best_next_action = np.max(self.q_table[next_state])
        td_target = reward + DISCOUNT_FACTOR * best_next_action
        td_error = td_target - self.q_table[state][action]
        self.q_table[state][action] += LEARNING_RATE * td_error

# ═══════════════════════════════════════════════════════════════════════
#                    DETECTION & CONTROL FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════

def get_counts(tl_id):
    """Get vehicle counts for North, East, South, West arms."""
    c = TRAFFIC_LIGHTS[tl_id]
    n = sum(traci.edge.getLastStepVehicleNumber(e) for e in c["north"])
    e = sum(traci.edge.getLastStepVehicleNumber(e) for e in c["east"])
    s = sum(traci.edge.getLastStepVehicleNumber(e) for e in c["south"])
    w = sum(traci.edge.getLastStepVehicleNumber(e) for e in c["west"])
    
    waiting = sum(traci.edge.getLastStepHaltingNumber(e) for e in c["north"]+c["east"]+c["south"]+c["west"])
    return (n, e, s, w), waiting

def switch_phase(tl_id, current_green_idx):
    """Rotate to the next green phase clockwise: 0 -> 3 -> 6 -> 9 -> 0."""
    green_phases = TRAFFIC_LIGHTS[tl_id]["green_phases"]
    curr_idx = green_phases.index(current_green_idx)
    next_idx = (curr_idx + 1) % 4
    next_green_p = green_phases[next_idx]
    
    # Yellow (p+1) -> All-Red (p+2)
    y_p = current_green_idx + 1
    r_p = current_green_idx + 2
    
    # 1. Yellow Transition
    traci.trafficlight.setPhase(tl_id, y_p)
    for _ in range(int(YELLOW_TIME / STEP_LENGTH)):
        traci.simulationStep()
    
    # 2. All-Red Clearance
    traci.trafficlight.setPhase(tl_id, r_p)
    for _ in range(int(ALL_RED_TIME / STEP_LENGTH)):
        traci.simulationStep()
    
    traci.trafficlight.setPhase(tl_id, next_green_p)
    return next_green_p

def send_to_dashboard(tl_id, ns_count, ew_count, mode, action_taken=None):
    if not SEND_TO_DASHBOARD: return
    try:
        # Get global simulation stats
        total_vehicles = traci.vehicle.getIDCount()
        
        # Get specific junction stats
        tl_config = TRAFFIC_LIGHTS[tl_id]
        waiting_ns = sum(traci.edge.getLastStepHaltingNumber(e) for e in tl_config["ns_edges"])
        waiting_ew = sum(traci.edge.getLastStepHaltingNumber(e) for e in tl_config["ew_edges"])
        
        # Get current phase state
        current_phase = traci.trafficlight.getPhase(tl_id)
        phase_state = traci.trafficlight.getRedYellowGreenState(tl_id)

        data = {
            "type": "simulation_stats",
            "tl_id": tl_id,
            "ns_count": ns_count,
            "ew_count": ew_count,
            "waiting_ns": waiting_ns,
            "waiting_ew": waiting_ew,
            "total_vehicles": total_vehicles,
            "current_phase": current_phase,
            "phase_state": phase_state,
            "action": "SWITCH" if action_taken == 1 else "STAY",
            "timestamp": time.strftime("%H:%M:%S"),
            "mode": mode
        }
        requests.post(FLASK_SERVER_URL, json=data, timeout=1)
    except Exception as e:
        # print(f"Dashboard error: {e}")
        pass

# ═══════════════════════════════════════════════════════════════════════
#                         MAIN LOOP
# ═══════════════════════════════════════════════════════════════════════

def run_simulation(use_gui=True):
    sumo_binary = "sumo-gui" if use_gui else "sumo"
    sumo_path = os.path.join(os.environ['SUMO_HOME'], 'bin', sumo_binary + '.exe')
    if not os.path.exists(sumo_path):
        sumo_path = os.path.join(os.environ['SUMO_HOME'], 'bin', sumo_binary)
    
    sumo_cmd = [sumo_path, "-c", SUMO_CONFIG, "--start", "--quit-on-end"]
    traci.start(sumo_cmd)
    
    print("=" * 65)
    print("  🚦 REINFORCEMENT LEARNING Traffic Control (Q-Learning)")
    print(f"  Roads: 3 Lanes per side | Decision: Every {DECISION_INTERVAL}s")
    print("=" * 65)

    agents = {tl_id: QLearningAgent(tl_id) for tl_id in TRAFFIC_LIGHTS}
    tl_states = {tl_id: {"phase": 0, "last_action_time": 0, "green_start_time": 0} for tl_id in TRAFFIC_LIGHTS}
    
    try:
        while traci.simulation.getMinExpectedNumber() > 0:
            traci.simulationStep()
            current_time = traci.simulation.getTime()

            for tl_id, agent in agents.items():
                if current_time - tl_states[tl_id]["last_action_time"] >= DECISION_INTERVAL:
                    # 1. Observe State
                    counts, total_waiting = get_counts(tl_id)
                    current_phase = tl_states[tl_id]["phase"]
                    
                    # Convert phase index (0,3,6,9) to arm index (0,1,2,3)
                    arm_idx = TRAFFIC_LIGHTS[tl_id]["green_phases"].index(current_phase)
                    state = agent.get_state(counts, arm_idx)
                    
                    # 2. Check for Forced Switch (Max Green Rule)
                    green_duration = current_time - tl_states[tl_id]["green_start_time"]
                    
                    if green_duration >= MAX_GREEN:
                        print(f"⚠️ {tl_id}: MAX GREEN REACHED. Forcing SWITCH.")
                        action = 1
                    else:
                        # 3. AI chooses action
                        action = agent.choose_action(state, counts)
                    
                    # 4. Reward Logic
                    # Reward keeping green if that specific arm is busy
                    current_arm_count = counts[arm_idx]
                    other_arms_total = sum(counts) - current_arm_count
                    
                    reward = (current_arm_count - other_arms_total) - (total_waiting * 0.2)
                    
                    if action == 1: # Switch to next arm clockwise
                        arm_names = ["NORTH", "EAST", "SOUTH", "WEST"]
                        old_arm = arm_names[arm_idx]
                        new_phase = switch_phase(tl_id, current_phase)
                        new_arm_idx = TRAFFIC_LIGHTS[tl_id]["green_phases"].index(new_phase)
                        new_arm = arm_names[new_arm_idx]
                        print(f"🤖 {tl_id}: RL Switching {old_arm} ➡️ {new_arm} (Waiting: {total_waiting})")
                        tl_states[tl_id]["phase"] = new_phase
                        tl_states[tl_id]["green_start_time"] = traci.simulation.getTime()
                    
                    tl_states[tl_id]["last_action_time"] = traci.simulation.getTime()
                    
                    # 5. Learn
                    next_counts, _ = get_counts(tl_id)
                    next_arm_idx = TRAFFIC_LIGHTS[tl_id]["green_phases"].index(tl_states[tl_id]["phase"])
                    next_state = agent.get_state(next_counts, next_arm_idx)
                    agent.learn(state, action, reward, next_state)
                    
                    # Dashboard update
                    send_to_dashboard(tl_id, counts[0], counts[1], "RL", action_taken=action)

        for agent in agents.values():
            agent.save_q_table()
            
    except KeyboardInterrupt:
        print("\n⚠️ Simulation interrupted.")
    finally:
        traci.close()
        print("✅ Simulation ended and Q-table saved.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-gui", action="store_true")
    args = parser.parse_args()
    run_simulation(use_gui=not args.no_gui)
